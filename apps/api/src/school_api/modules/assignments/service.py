"""Assignments, submissions and grading (phase 6a).

Teacher side (inside one school, see grading.service.Actor): a teacher sets work only on
their own teacher assignments (class + subject) and sees only that work; staff with
assessment.manage see and handle all work of the school.

Learner side (across the tenant): a student sees a published (or closed) assignment of a
class they are actively enrolled in, when the audience is the whole class or they were
chosen. A group assignment is submitted once per group, by any member.

Sending work: each send is a new, immutable version with its files; the device's
`client_op_id` makes a repeated send return the version it already made. Before the due
time a student may send again (an edit); after it only when late work is accepted, and
after the teacher returns the work for correction. Graded work is final until returned.
"""

import contextlib
import hashlib
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import IO

from sqlalchemy import Select, and_, exists, func, or_, select
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError, not_found
from school_api.core.storage import StorageUnavailableError, get_store
from school_api.modules.academics.models import Classroom, Enrollment, Subject, TeacherAssignment
from school_api.modules.assignments.models import (
    Assignment,
    AssignmentAttachment,
    AssignmentGroup,
    AssignmentGroupMember,
    AssignmentStudent,
    Submission,
    SubmissionFile,
    SubmissionVersion,
)
from school_api.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentOut,
    AssignmentUpdate,
    Counts,
    FileLink,
    FileOut,
    GradeIn,
    GroupIn,
    GroupOut,
    MyAssignmentOut,
    MyAssignmentRow,
    MyGroup,
    MySubmission,
    Person,
    ReportRow,
    ReturnIn,
    StudentIn,
    StudentOut,
    SubmissionOut,
    VersionOut,
    WorkRow,
)
from school_api.modules.grading import service as grading
from school_api.modules.grading.models import Grade, GradeEvent
from school_api.modules.grading.schemas import CriterionOut
from school_api.modules.identity.models import User
from school_api.modules.jobs import service as jobs
from school_api.modules.lms import files as filetypes
from school_api.modules.lms import service as lms
from school_api.modules.notifications import events
from school_api.modules.tenancy.deps import TenantAccess

Actor = grading.Actor
invalid = grading.invalid
now = grading.now

lms.register_file_kind("aa", AssignmentAttachment)
lms.register_file_kind("sf", SubmissionFile)


def _names(db: Session, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    return {u.id: u.display_name for u in db.scalars(select(User).where(User.id.in_(wanted))).all()}


def _people(names: dict[uuid.UUID, str], ids: Iterable[uuid.UUID]) -> list[Person]:
    return sorted(
        (Person(user_id=i, display_name=names.get(i, "")) for i in ids),
        key=lambda p: p.display_name,
    )


# --- Recipients -----------------------------------------------------------------------------


def _enrolled(db: Session, a: Assignment) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(Enrollment.student_user_id).where(
                Enrollment.tenant_id == a.tenant_id,
                Enrollment.classroom_id == a.classroom_id,
                Enrollment.status == "active",
            )
        ).all()
    )


def _chosen(db: Session, a: Assignment) -> dict[uuid.UUID, str | None]:
    return {
        r.student_user_id: r.note
        for r in db.scalars(
            select(AssignmentStudent).where(AssignmentStudent.assignment_id == a.id)
        ).all()
    }


def recipients(db: Session, a: Assignment) -> set[uuid.UUID]:
    """Students the work is for now: active in the class (and chosen, if so)."""
    enrolled = _enrolled(db, a)
    if a.audience == "selected":
        return enrolled & set(_chosen(db, a))
    return enrolled


def _groups(db: Session, a: Assignment) -> list[tuple[AssignmentGroup, list[uuid.UUID]]]:
    groups = list(
        db.scalars(
            select(AssignmentGroup)
            .where(AssignmentGroup.assignment_id == a.id)
            .order_by(AssignmentGroup.name)
        ).all()
    )
    members: dict[uuid.UUID, list[uuid.UUID]] = {g.id: [] for g in groups}
    for m in db.scalars(
        select(AssignmentGroupMember).where(AssignmentGroupMember.assignment_id == a.id)
    ):
        members.setdefault(m.group_id, []).append(m.student_user_id)
    return [(g, members[g.id]) for g in groups]


def _set_students(db: Session, a: Assignment, items: list[StudentIn]) -> None:
    ids = [s.student_user_id for s in items]
    if len(set(ids)) != len(ids):
        raise invalid("A student is listed twice", "students")
    enrolled = _enrolled(db, a)
    if not set(ids) <= enrolled:
        raise invalid("Every chosen student must be in the class", "students")
    db.query(AssignmentStudent).filter(AssignmentStudent.assignment_id == a.id).delete()
    for s in items:
        db.add(
            AssignmentStudent(
                tenant_id=a.tenant_id,
                school_id=a.school_id,
                assignment_id=a.id,
                student_user_id=s.student_user_id,
                note=(s.note or "").strip() or None,
            )
        )
    db.flush()


def _set_groups(db: Session, a: Assignment, items: list[GroupIn]) -> None:
    if a.kind != "group":
        if items:
            raise invalid("Only a group assignment has groups", "groups")
        return
    names = [g.name.strip() for g in items]
    if len(set(names)) != len(names):
        raise invalid("Two groups have the same name", "groups")
    members = [s for g in items for s in g.student_user_ids]
    if len(set(members)) != len(members):
        raise invalid("A student can be in only one group", "groups")
    if not set(members) <= recipients(db, a):
        raise invalid("Every group member must be a recipient of the work", "groups")
    if db.scalar(select(exists().where(Submission.assignment_id == a.id))):
        raise AppError(409, "assignment_in_progress", "Groups cannot change once work was sent")
    db.query(AssignmentGroupMember).filter(AssignmentGroupMember.assignment_id == a.id).delete()
    db.query(AssignmentGroup).filter(AssignmentGroup.assignment_id == a.id).delete()
    db.flush()
    for name, g in zip(names, items, strict=True):
        group = AssignmentGroup(
            tenant_id=a.tenant_id, school_id=a.school_id, assignment_id=a.id, name=name
        )
        db.add(group)
        db.flush()
        for s in g.student_user_ids:
            db.add(
                AssignmentGroupMember(
                    tenant_id=a.tenant_id,
                    assignment_id=a.id,
                    student_user_id=s,
                    group_id=group.id,
                )
            )
    db.flush()


# --- Assignments (teacher side) -------------------------------------------------------------


def _scope(act: Actor) -> list[object]:
    conds: list[object] = [
        Assignment.tenant_id == act.tenant_id,
        Assignment.school_id == act.school.id,
    ]
    if not act.manager:
        conds.append(Assignment.teacher_user_id == act.user_id)
    return conds


def get_assignment(
    db: Session, act: Actor, assignment_id: uuid.UUID, *, lock: bool = False
) -> Assignment:
    stmt = select(Assignment).where(Assignment.id == assignment_id, *_scope(act))  # type: ignore[arg-type]
    if lock:
        stmt = stmt.with_for_update()
    row = db.scalar(stmt)
    if row is None:
        raise not_found("assignment")
    return row


def _check_version(row: Assignment, version: int | None) -> None:
    if version is not None and version != row.row_version:
        raise grading.stale()


def _touch(row: Assignment) -> None:
    row.updated_at = now()
    row.row_version += 1


def _labels(
    db: Session, rows: Sequence[Assignment]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, tuple[uuid.UUID, str]]]:
    classrooms = {
        c.id: c.name
        for c in db.scalars(
            select(Classroom).where(Classroom.id.in_({r.classroom_id for r in rows}))
        ).all()
    }
    subjects: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}
    for ta_id, subject_id, name in db.execute(
        select(TeacherAssignment.id, Subject.id, Subject.name)
        .join(Subject, Subject.id == TeacherAssignment.subject_id)
        .where(TeacherAssignment.id.in_({r.teacher_assignment_id for r in rows}))
    ).all():
        subjects[ta_id] = (subject_id, name)
    return classrooms, subjects


def assignment_out(db: Session, a: Assignment) -> AssignmentOut:
    return assignments_out(db, [a])[0]


def _by_assignment[T](rows: Iterable[T], key: str) -> dict[uuid.UUID, list[T]]:
    out: dict[uuid.UUID, list[T]] = {}
    for r in rows:
        out.setdefault(getattr(r, key), []).append(r)
    return out


def assignments_out(db: Session, rows: Sequence[Assignment]) -> list[AssignmentOut]:
    """The full view of each assignment, in a fixed number of queries however many there are.

    The list page asked for nine queries per assignment before (phase 13 load test,
    docs/operations/PERFORMANCE.md); this reads each related table once for all of them.
    """
    if not rows:
        return []
    ids = [a.id for a in rows]
    classrooms, subjects = _labels(db, rows)
    chosen = _by_assignment(
        db.scalars(select(AssignmentStudent).where(AssignmentStudent.assignment_id.in_(ids))),
        "assignment_id",
    )
    groups = _by_assignment(
        db.scalars(
            select(AssignmentGroup)
            .where(AssignmentGroup.assignment_id.in_(ids))
            .order_by(AssignmentGroup.name)
        ),
        "assignment_id",
    )
    members: dict[uuid.UUID, list[uuid.UUID]] = {}
    for m in db.scalars(
        select(AssignmentGroupMember).where(AssignmentGroupMember.assignment_id.in_(ids))
    ):
        members.setdefault(m.group_id, []).append(m.student_user_id)
    attachments = _by_assignment(
        db.scalars(
            select(AssignmentAttachment)
            .where(AssignmentAttachment.assignment_id.in_(ids))
            .order_by(AssignmentAttachment.created_at)
        ),
        "assignment_id",
    )
    submissions = _by_assignment(
        db.scalars(select(Submission).where(Submission.assignment_id.in_(ids))), "assignment_id"
    )
    enrolled: dict[uuid.UUID, set[uuid.UUID]] = {}
    for classroom_id, student in db.execute(
        select(Enrollment.classroom_id, Enrollment.student_user_id).where(
            Enrollment.tenant_id.in_({a.tenant_id for a in rows}),
            Enrollment.classroom_id.in_({a.classroom_id for a in rows}),
            Enrollment.status == "active",
        )
    ):
        enrolled.setdefault(classroom_id, set()).add(student)
    names = _names(
        db,
        [
            *(a.teacher_user_id for a in rows),
            *(c.student_user_id for cs in chosen.values() for c in cs),
            *(s for ms in members.values() for s in ms),
        ],
    )
    at = now()
    out: list[AssignmentOut] = []
    for a in rows:
        picked = {c.student_user_id: c.note for c in chosen.get(a.id, [])}
        own_groups = [(g, members.get(g.id, [])) for g in groups.get(a.id, [])]
        subs = submissions.get(a.id, [])
        if a.kind == "group":
            total = len(own_groups)
        else:
            current = enrolled.get(a.classroom_id, set())
            if a.audience == "selected":
                current = current & set(picked)
            total = len(current | {x.student_user_id for x in subs if x.student_user_id})
        subject_id, subject_name = subjects[a.teacher_assignment_id]
        out.append(
            AssignmentOut(
                id=a.id,
                school_id=a.school_id,
                teacher_assignment_id=a.teacher_assignment_id,
                classroom_id=a.classroom_id,
                classroom_name=classrooms.get(a.classroom_id, ""),
                subject_id=subject_id,
                subject_name=subject_name,
                teacher_user_id=a.teacher_user_id,
                teacher_name=names.get(a.teacher_user_id, ""),
                title=a.title,
                instructions=a.instructions,
                kind=a.kind,
                audience=a.audience,
                status=a.status,
                due_at=a.due_at,
                accept_late=a.accept_late,
                late_until=a.late_until,
                max_score=a.max_score,
                rubric_id=a.rubric_id,
                unit_id=a.unit_id,
                published_at=a.published_at,
                created_by_user_id=a.created_by_user_id,
                attachments=[FileOut.model_validate(f) for f in attachments.get(a.id, [])],
                students=sorted(
                    (
                        StudentOut(student_user_id=x, display_name=names.get(x, ""), note=note)
                        for x, note in picked.items()
                    ),
                    key=lambda x: x.display_name,
                ),
                groups=[
                    GroupOut(id=g.id, name=g.name, members=_people(names, m)) for g, m in own_groups
                ],
                counts=Counts(
                    recipients=total,
                    submitted=len(subs),
                    late=sum(1 for x in subs if x.late),
                    missing=max(total - len(subs), 0) if at > a.due_at else 0,
                    graded=sum(1 for x in subs if x.status == "graded"),
                ),
                row_version=a.row_version,
            )
        )
    return out


def list_assignments(
    db: Session,
    act: Actor,
    classroom_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[Assignment]:
    stmt = select(Assignment).where(*_scope(act))  # type: ignore[arg-type]
    if classroom_id is not None:
        stmt = stmt.where(Assignment.classroom_id == classroom_id)
    if status is not None:
        stmt = stmt.where(Assignment.status == status)
    return list(db.scalars(stmt.order_by(Assignment.due_at.desc(), Assignment.title)).all())


def _max_from_rubric(db: Session, act: Actor, rubric_id: uuid.UUID) -> Decimal:
    _, criteria = grading.usable_rubric(db, act, rubric_id)
    return sum((c.max_points for c in criteria), Decimal(0))


def _check_unit(
    db: Session, school_id: uuid.UUID, subject_id: uuid.UUID | None, unit_id: uuid.UUID | None
) -> None:
    # Imported late: the exam bank imports this module.
    from school_api.modules.exams.bank import check_unit

    check_unit(db, school_id, subject_id, unit_id)


def create_assignment(db: Session, act: Actor, body: AssignmentCreate) -> Assignment:
    ta = db.scalar(
        select(TeacherAssignment).where(
            TeacherAssignment.tenant_id == act.tenant_id,
            TeacherAssignment.school_id == act.school.id,
            TeacherAssignment.id == body.teacher_assignment_id,
        )
    )
    if ta is None or (not act.manager and ta.id not in act.teacher_assignment_ids):
        raise invalid("Choose one of your classes and subjects", "teacher_assignment_id")
    max_score = body.max_score
    if body.rubric_id is not None:
        max_score = _max_from_rubric(db, act, body.rubric_id)
    assert max_score is not None  # noqa: S101 - the schema requires one of the two
    _check_unit(db, act.school.id, ta.subject_id, body.unit_id)
    row = Assignment(
        tenant_id=act.tenant_id,
        school_id=act.school.id,
        teacher_assignment_id=ta.id,
        classroom_id=ta.classroom_id,
        teacher_user_id=ta.teacher_user_id,
        title=body.title.strip(),
        instructions=body.instructions,
        kind=body.kind,
        audience=body.audience,
        due_at=body.due_at,
        accept_late=body.accept_late,
        late_until=body.late_until,
        max_score=max_score,
        rubric_id=body.rubric_id,
        unit_id=body.unit_id,
        created_by_user_id=act.user_id,
    )
    db.add(row)
    db.flush()
    _set_students(db, row, body.students)
    _set_groups(db, row, body.groups)
    return row


def update_assignment(
    db: Session, act: Actor, assignment_id: uuid.UUID, body: AssignmentUpdate
) -> Assignment:
    row = get_assignment(db, act, assignment_id, lock=True)
    _check_version(row, body.row_version)
    if row.status == "closed":
        raise AppError(409, "assignment_closed", "This assignment is closed")
    fields = body.model_dump(exclude_unset=True, exclude={"row_version", "students", "groups"})
    for key in ("title", "audience", "due_at", "accept_late", "max_score"):
        if key in fields and fields[key] is None:
            raise invalid(f"{key} cannot be empty", key)
    grades_exist = grading.has_grades(db, row.id)
    if grades_exist and ({"max_score", "rubric_id"} & fields.keys()):
        raise AppError(409, "grades_exist", "Work is already graded; its scoring cannot change")
    if "rubric_id" in fields:
        if fields["rubric_id"] is not None:
            fields["max_score"] = _max_from_rubric(db, act, fields["rubric_id"])
        elif "max_score" not in fields:
            raise invalid("Without a rubric, give max_score", "max_score")
    elif row.rubric_id is not None and "max_score" in fields:
        raise invalid("With a rubric the maximum is the rubric's total", "max_score")
    if "title" in fields:
        fields["title"] = fields["title"].strip()
    if "unit_id" in fields:
        ta = db.get(TeacherAssignment, row.teacher_assignment_id)
        _check_unit(db, row.school_id, ta.subject_id if ta else None, fields["unit_id"])
    for key, value in fields.items():
        setattr(row, key, value)
    if row.late_until is not None and (row.late_until <= row.due_at or not row.accept_late):
        raise invalid("Late work needs accept_late and a time after the due time", "late_until")
    if body.students is not None:
        _set_students(db, row, body.students)
    if body.groups is not None:
        _set_groups(db, row, body.groups)
    if row.status == "published":
        _check_publishable(db, row)
    _touch(row)
    db.flush()
    return row


def _check_publishable(db: Session, a: Assignment) -> None:
    if a.audience == "selected" and not _chosen(db, a):
        raise invalid("Choose at least one student", "students")
    if a.kind == "group" and not _groups(db, a):
        raise invalid("Make at least one group", "groups")


def publish(db: Session, act: Actor, assignment_id: uuid.UUID, version: int | None) -> Assignment:
    row = get_assignment(db, act, assignment_id, lock=True)
    _check_version(row, version)
    if row.status != "draft":
        raise AppError(409, "conflict", "Only a draft can be published")
    if row.due_at <= now():
        raise invalid("The due time has already passed", "due_at")
    _check_publishable(db, row)
    row.status = "published"
    row.published_at = now()
    _touch(row)
    db.flush()
    events.assignment_published(db, row)
    return row


def close(db: Session, act: Actor, assignment_id: uuid.UUID, version: int | None) -> Assignment:
    row = get_assignment(db, act, assignment_id, lock=True)
    _check_version(row, version)
    if row.status != "published":
        raise AppError(409, "conflict", "Only a published assignment can be closed")
    row.status = "closed"
    _touch(row)
    db.flush()
    return row


def delete_assignment(db: Session, act: Actor, assignment_id: uuid.UUID) -> Assignment:
    row = get_assignment(db, act, assignment_id, lock=True)
    if db.scalar(select(exists().where(Submission.assignment_id == row.id))):
        raise AppError(
            409, "assignment_in_progress", "Work was already sent; close the assignment instead"
        )
    keys = list(
        db.scalars(
            select(AssignmentAttachment.storage_key).where(
                AssignmentAttachment.assignment_id == row.id
            )
        ).all()
    )
    db.delete(row)
    db.flush()
    if keys:
        jobs.enqueue(db, row.tenant_id, "lms.delete_objects", {"keys": keys})
    return row


# --- Files ----------------------------------------------------------------------------------


@dataclass
class StoredUpload:
    key: str
    name: str
    mime: str
    size: int
    sha256: str


def _store_file(
    settings: Settings,
    f: IO[bytes],
    file_name: str | None,
    kind: str,
    key_prefix: str,
    quota: Callable[[int], None] | None = None,
) -> StoredUpload:
    """Check and store one file. `quota`, when given, is called with the size before anything
    is written, so a plan's storage limit refuses the file without leaving it behind."""
    store = get_store(settings)
    limit = settings.assignment_max_upload_mb * 2**20
    f.seek(0)
    digest, size = hashlib.sha256(), 0
    while chunk := f.read(1024 * 1024):
        size += len(chunk)
        if size > limit:
            raise AppError(413, "content_too_large", f"A file is larger than {limit // 2**20} MB")
        digest.update(chunk)
    f.seek(0)
    if size == 0:
        raise invalid("A file is empty", "files")
    mime = filetypes.sniff(f)
    if mime is not None and kind == "submission":
        mime = filetypes.audio_or_video("audio", mime)
    if not filetypes.accepted(kind, mime):
        raise AppError(
            415,
            "unsupported_file_type",
            "This file type is not accepted",
            {"file": lms._safe_name(file_name), "allowed": sorted(filetypes.KIND_TYPES[kind])},
        )
    assert mime is not None  # noqa: S101 - accepted() is False for None
    if quota is not None:
        quota(size)
    key = f"{key_prefix}/{uuid.uuid4()}"
    store.put(key, f, mime)
    return StoredUpload(key, lms._safe_name(file_name), mime, size, digest.hexdigest())


def _quota(db: Session, tenant_id: uuid.UUID, settings: Settings) -> Callable[[int], None]:
    from school_api.modules.billing import entitlements

    return lambda size: entitlements.check_storage(db, tenant_id, size, settings)


def _drop(settings: Settings, keys: list[str]) -> None:
    with contextlib.suppress(StorageUnavailableError):
        get_store(settings).delete(keys)


def add_attachment(
    db: Session,
    act: Actor,
    assignment_id: uuid.UUID,
    f: IO[bytes],
    file_name: str | None,
    settings: Settings,
) -> AssignmentAttachment:
    row = get_assignment(db, act, assignment_id, lock=True)
    if row.status == "closed":
        raise AppError(409, "assignment_closed", "This assignment is closed")
    count = db.scalar(select(func.count()).where(AssignmentAttachment.assignment_id == row.id))
    if (count or 0) >= settings.assignment_max_files:
        raise invalid(f"At most {settings.assignment_max_files} files", "file")
    up = _store_file(
        settings,
        f,
        file_name,
        "assignment",
        f"{row.tenant_id}/{row.school_id}/assignments/{row.id}",
        _quota(db, row.tenant_id, settings),
    )
    att = AssignmentAttachment(
        tenant_id=row.tenant_id,
        school_id=row.school_id,
        assignment_id=row.id,
        storage_key=up.key,
        file_name=up.name,
        mime_type=up.mime,
        size_bytes=up.size,
        sha256=up.sha256,
        created_by_user_id=act.user_id,
    )
    db.add(att)
    _touch(row)
    db.flush()
    return att


def delete_attachment(
    db: Session, act: Actor, assignment_id: uuid.UUID, attachment_id: uuid.UUID
) -> AssignmentAttachment:
    row = get_assignment(db, act, assignment_id, lock=True)
    if row.status == "closed":
        raise AppError(409, "assignment_closed", "This assignment is closed")
    att = db.scalar(
        select(AssignmentAttachment).where(
            AssignmentAttachment.assignment_id == row.id, AssignmentAttachment.id == attachment_id
        )
    )
    if att is None:
        raise not_found("attachment")
    db.delete(att)
    _touch(row)
    db.flush()
    jobs.enqueue(db, row.tenant_id, "lms.delete_objects", {"keys": [att.storage_key]})
    return att


# --- Work and grading (teacher side) --------------------------------------------------------


def _versions(
    db: Session, submission_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[VersionOut]]:
    out: dict[uuid.UUID, list[VersionOut]] = {s: [] for s in submission_ids}
    if not submission_ids:
        return out
    versions = list(
        db.scalars(
            select(SubmissionVersion)
            .where(SubmissionVersion.submission_id.in_(submission_ids))
            .order_by(SubmissionVersion.submission_id, SubmissionVersion.version.desc())
        ).all()
    )
    files: dict[uuid.UUID, list[FileOut]] = {v.id: [] for v in versions}
    if versions:
        for f in db.scalars(
            select(SubmissionFile)
            .where(SubmissionFile.version_id.in_([v.id for v in versions]))
            .order_by(SubmissionFile.created_at)
        ):
            files[f.version_id].append(FileOut.model_validate(f))
    names = _names(db, [v.submitted_by_user_id for v in versions])
    for v in versions:
        out[v.submission_id].append(
            VersionOut(
                id=v.id,
                version=v.version,
                body=v.body,
                submitted_by_user_id=v.submitted_by_user_id,
                submitted_by_name=names.get(v.submitted_by_user_id, ""),
                created_at=v.created_at,
                late=v.late,
                files=files[v.id],
            )
        )
    return out


def work(db: Session, act: Actor, assignment_id: uuid.UUID) -> list[WorkRow]:
    """Every recipient (or group) and where their work stands, including missing work."""
    a = get_assignment(db, act, assignment_id)
    subs = list(db.scalars(select(Submission).where(Submission.assignment_id == a.id)).all())
    counts = {
        sid: n
        for sid, n in db.execute(
            select(SubmissionVersion.submission_id, func.count())
            .where(SubmissionVersion.submission_id.in_([s.id for s in subs]))
            .group_by(SubmissionVersion.submission_id)
        ).all()
    }
    grades = grading.assignment_grades(db, a.id)
    rows: list[WorkRow] = []
    if a.kind == "group":
        by_group = {s.group_id: s for s in subs}
        groups = _groups(db, a)
        names = _names(db, [m for _, ms in groups for m in ms])
        for g, members in groups:
            s = by_group.get(g.id)
            score = next((x.score for x in grades if x.student_user_id in members), None)
            rows.append(_work_row(s, None, g.id, g.name, _people(names, members), counts, score))
    else:
        by_student = {s.student_user_id: s for s in subs}
        students = recipients(db, a) | set(by_student) - {None}
        names = _names(db, students)
        score_of = {x.student_user_id: x.score for x in grades}
        for st in students:
            assert st is not None  # noqa: S101
            s = by_student.get(st)
            rows.append(
                _work_row(
                    s, st, None, names.get(st, ""), _people(names, [st]), counts, score_of.get(st)
                )
            )
    return sorted(rows, key=lambda r: r.name)


def _work_row(
    s: Submission | None,
    student: uuid.UUID | None,
    group: uuid.UUID | None,
    name: str,
    members: list[Person],
    counts: dict[uuid.UUID, int],
    score: Decimal | None,
) -> WorkRow:
    return WorkRow(
        submission_id=s.id if s else None,
        student_user_id=student,
        group_id=group,
        name=name,
        members=members,
        status=s.status if s else "not_submitted",
        late=s.late if s else False,
        versions=counts.get(s.id, 0) if s else 0,
        last_submitted_at=s.last_submitted_at if s else None,
        score=score,
    )


def _owners(db: Session, a: Assignment, s: Submission) -> tuple[str, list[uuid.UUID]]:
    if s.group_id is not None:
        g = db.scalar(select(AssignmentGroup).where(AssignmentGroup.id == s.group_id))
        members = list(
            db.scalars(
                select(AssignmentGroupMember.student_user_id).where(
                    AssignmentGroupMember.group_id == s.group_id
                )
            ).all()
        )
        return (g.name if g else ""), members
    assert s.student_user_id is not None  # noqa: S101 - one owner (check constraint)
    return "", [s.student_user_id]


def _submission(
    db: Session,
    act: Actor,
    assignment_id: uuid.UUID,
    submission_id: uuid.UUID,
    *,
    lock: bool = False,
) -> tuple[Assignment, Submission]:
    a = get_assignment(db, act, assignment_id, lock=lock)
    stmt = select(Submission).where(
        Submission.assignment_id == a.id, Submission.id == submission_id
    )
    if lock:
        stmt = stmt.with_for_update()
    s = db.scalar(stmt)
    if s is None:
        raise not_found("submission")
    return a, s


def submission_out(db: Session, a: Assignment, s: Submission) -> SubmissionOut:
    group_name, members = _owners(db, a, s)
    names = _names(db, members)
    grades = [g for g in grading.assignment_grades(db, a.id) if g.student_user_id in set(members)]
    return SubmissionOut(
        id=s.id,
        assignment_id=a.id,
        student_user_id=s.student_user_id,
        group_id=s.group_id,
        name=group_name or names.get(members[0], ""),
        members=_people(names, members),
        status=s.status,
        late=s.late,
        current_version=s.current_version,
        first_submitted_at=s.first_submitted_at,
        last_submitted_at=s.last_submitted_at,
        returned_note=s.returned_note,
        returned_at=s.returned_at,
        resubmit_until=s.resubmit_until,
        versions=_versions(db, [s.id])[s.id],
        grades=grading.grade_outs(db, grades),
        row_version=s.row_version,
    )


def get_submission(
    db: Session, act: Actor, assignment_id: uuid.UUID, submission_id: uuid.UUID
) -> SubmissionOut:
    a, s = _submission(db, act, assignment_id, submission_id)
    return submission_out(db, a, s)


def return_work(
    db: Session, act: Actor, assignment_id: uuid.UUID, submission_id: uuid.UUID, body: ReturnIn
) -> SubmissionOut:
    a, s = _submission(db, act, assignment_id, submission_id, lock=True)
    if body.row_version is not None and body.row_version != s.row_version:
        raise grading.stale()
    if a.status == "closed":
        raise AppError(409, "assignment_closed", "This assignment is closed")
    if s.status == "returned":
        raise AppError(409, "conflict", "This work is already back with the student")
    if body.resubmit_until is not None and body.resubmit_until <= now():
        raise invalid("Give a time in the future", "resubmit_until")
    s.status = "returned"
    s.returned_note = body.note.strip()
    s.returned_at = now()
    s.resubmit_until = body.resubmit_until
    s.row_version += 1
    db.flush()
    act.audit(db, "submission.returned", "submission", s.id, assignment_id=a.id)
    return submission_out(db, a, s)


def grade_work(
    db: Session, act: Actor, assignment_id: uuid.UUID, submission_id: uuid.UUID, body: GradeIn
) -> SubmissionOut:
    a, s = _submission(db, act, assignment_id, submission_id, lock=True)
    if body.row_version is not None and body.row_version != s.row_version:
        raise grading.stale()
    # The rubric chosen when the work was set, even if archived since.
    criteria = grading.criteria_of(db, a.rubric_id) if a.rubric_id is not None else None
    score = grading.score_from(a.max_score, criteria, body.score, body.criteria)
    _, members = _owners(db, a, s)
    grades = grading.write_grades(
        db,
        act,
        students=members,
        assignment_id=a.id,
        submission_id=s.id,
        rubric_id=a.rubric_id,
        max_score=a.max_score,
        score=score,
        points=body.criteria,
        feedback=(body.feedback or "").strip() or None,
        reason=body.reason,
    )
    s.status = "graded"
    s.row_version += 1
    db.flush()
    # Only now can the students see the score (my_assignments shows it once graded).
    events.grades_recorded(db, a, grades)
    return submission_out(db, a, s)


def grade_history(
    db: Session, act: Actor, assignment_id: uuid.UUID, submission_id: uuid.UUID
) -> list[GradeEvent]:
    a, s = _submission(db, act, assignment_id, submission_id)
    _, members = _owners(db, a, s)
    ids = [g.id for g in grading.assignment_grades(db, a.id) if g.student_user_id in set(members)]
    return grading.grade_history(db, ids)


def report(db: Session, act: Actor, classroom_id: uuid.UUID | None) -> list[ReportRow]:
    """Per assignment: who sent work, late or not, what is missing after the due time."""
    rows = [r for r in list_assignments(db, act, classroom_id) if r.status != "draft"]
    classrooms, subjects = _labels(db, rows)
    names = _names(db, [r.teacher_user_id for r in rows])
    counts = {o.id: o.counts for o in assignments_out(db, rows)}
    return [
        ReportRow(
            id=r.id,
            title=r.title,
            classroom_name=classrooms.get(r.classroom_id, ""),
            subject_name=subjects[r.teacher_assignment_id][1],
            teacher_name=names.get(r.teacher_user_id, ""),
            status=r.status,
            due_at=r.due_at,
            counts=counts[r.id],
        )
        for r in rows
    ]


# --- Learner side ---------------------------------------------------------------------------


def _my_assignments_stmt(
    access: TenantAccess, student_user_id: uuid.UUID | None = None
) -> Select[Assignment]:
    """The work set for the caller, or for `student_user_id` (a guardian's checked child)."""
    me = student_user_id or access.principal.user.id
    return select(Assignment).where(
        Assignment.tenant_id == access.tenant.id,
        Assignment.status.in_(("published", "closed")),
        exists().where(
            Enrollment.tenant_id == Assignment.tenant_id,
            Enrollment.classroom_id == Assignment.classroom_id,
            Enrollment.student_user_id == me,
            Enrollment.status == "active",
        ),
        or_(
            Assignment.audience == "class",
            exists().where(
                AssignmentStudent.assignment_id == Assignment.id,
                AssignmentStudent.student_user_id == me,
            ),
        ),
    )


def _my_assignment(
    db: Session, access: TenantAccess, assignment_id: uuid.UUID, *, lock: bool = False
) -> Assignment:
    stmt = _my_assignments_stmt(access).where(Assignment.id == assignment_id)
    if lock:
        stmt = stmt.with_for_update(of=Assignment)
    row = db.scalar(stmt)
    if row is None:
        raise not_found("assignment")
    return row


def _my_group(db: Session, a: Assignment, me: uuid.UUID) -> AssignmentGroup | None:
    if a.kind != "group":
        return None
    return db.scalar(
        select(AssignmentGroup)
        .join(
            AssignmentGroupMember,
            and_(
                AssignmentGroupMember.group_id == AssignmentGroup.id,
                AssignmentGroupMember.student_user_id == me,
            ),
        )
        .where(AssignmentGroup.assignment_id == a.id)
    )


def _my_submission(
    db: Session, a: Assignment, me: uuid.UUID, group: AssignmentGroup | None, *, lock: bool = False
) -> Submission | None:
    stmt = select(Submission).where(Submission.assignment_id == a.id)
    if a.kind == "group":
        if group is None:
            return None
        stmt = stmt.where(Submission.group_id == group.id)
    else:
        stmt = stmt.where(Submission.student_user_id == me)
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def submit_until(a: Assignment, s: Submission | None) -> datetime | None:
    """Until when new work is taken; None means no limit while the assignment is open."""
    if s is not None and s.status == "returned":
        return s.resubmit_until
    if a.accept_late:
        return a.late_until
    return a.due_at


def can_submit(a: Assignment, s: Submission | None, group_ok: bool, at: datetime) -> bool:
    if a.status != "published" or not group_ok:
        return False
    if s is not None and s.status == "graded":
        return False
    until = submit_until(a, s)
    return until is None or at <= until


def _status(s: Submission | None) -> str:
    return s.status if s is not None else "not_submitted"


def my_assignments(
    db: Session, access: TenantAccess, student_user_id: uuid.UUID | None = None
) -> list[MyAssignmentRow]:
    me = student_user_id or access.principal.user.id
    rows = list(db.scalars(_my_assignments_stmt(access, me).order_by(Assignment.due_at)).all())
    classrooms, subjects = _labels(db, rows)
    names = _names(db, [r.teacher_user_id for r in rows])
    grades = {
        g.assignment_id: g
        for g in db.scalars(
            select(Grade).where(
                Grade.tenant_id == access.tenant.id,
                Grade.student_user_id == me,
                Grade.assignment_id.in_([r.id for r in rows]),
            )
        ).all()
    }
    ids = [r.id for r in rows]
    my_groups: dict[uuid.UUID, AssignmentGroup] = {}
    if any(r.kind == "group" for r in rows):
        my_groups = {
            g.assignment_id: g
            for g in db.scalars(
                select(AssignmentGroup)
                .join(
                    AssignmentGroupMember,
                    and_(
                        AssignmentGroupMember.group_id == AssignmentGroup.id,
                        AssignmentGroupMember.student_user_id == me,
                    ),
                )
                .where(AssignmentGroup.assignment_id.in_(ids))
            )
        }
    group_ids = [g.id for g in my_groups.values()]
    whose = [Submission.student_user_id == me]
    if group_ids:
        whose.append(Submission.group_id.in_(group_ids))
    mine = db.scalars(
        select(Submission).where(Submission.assignment_id.in_(ids), or_(*whose))
    ).all()
    by_student = {x.assignment_id: x for x in mine if x.student_user_id == me}
    by_group = {x.group_id: x for x in mine if x.group_id is not None}
    at = now()
    out = []
    for r in rows:
        # The same answers as _my_group and _my_submission, read once for the whole list.
        group = my_groups.get(r.id) if r.kind == "group" else None
        if r.kind == "group":
            s = by_group.get(group.id) if group is not None else None
        else:
            s = by_student.get(r.id)
        g = grades.get(r.id)
        out.append(
            MyAssignmentRow(
                id=r.id,
                title=r.title,
                classroom_name=classrooms.get(r.classroom_id, ""),
                subject_name=subjects[r.teacher_assignment_id][1],
                teacher_name=names.get(r.teacher_user_id, ""),
                kind=r.kind,
                status=r.status,
                due_at=r.due_at,
                accept_late=r.accept_late,
                late_until=r.late_until,
                max_score=r.max_score,
                work_status=_status(s),
                late=s.late if s else False,
                score=g.score if g and _status(s) == "graded" else None,
                can_submit=student_user_id is None
                and can_submit(r, s, r.kind != "group" or group is not None, at),
            )
        )
    return out


def my_assignment(db: Session, access: TenantAccess, assignment_id: uuid.UUID) -> MyAssignmentOut:
    me = access.principal.user.id
    a = _my_assignment(db, access, assignment_id)
    row = next(r for r in my_assignments(db, access) if r.id == a.id)
    group = _my_group(db, a, me)
    s = _my_submission(db, a, me, group)
    note = _chosen(db, a).get(me)
    attachments = db.scalars(
        select(AssignmentAttachment)
        .where(AssignmentAttachment.assignment_id == a.id)
        .order_by(AssignmentAttachment.created_at)
    ).all()
    rubric = grading.criteria_of(db, a.rubric_id) if a.rubric_id else []
    my_group = None
    if group is not None:
        members = list(
            db.scalars(
                select(AssignmentGroupMember.student_user_id).where(
                    AssignmentGroupMember.group_id == group.id
                )
            ).all()
        )
        my_group = MyGroup(
            id=group.id, name=group.name, members=_people(_names(db, members), members)
        )
    grade = None
    if s is not None and s.status == "graded":
        g = db.scalar(select(Grade).where(Grade.assignment_id == a.id, Grade.student_user_id == me))
        if g is not None:
            grade = grading.grade_outs(db, [g])[0]
    return MyAssignmentOut(
        **row.model_dump(),
        instructions=a.instructions,
        note=note,
        attachments=[FileOut.model_validate(f) for f in attachments],
        rubric=[CriterionOut.model_validate(c) for c in rubric],
        group=my_group,
        submission=None
        if s is None
        else MySubmission(
            id=s.id,
            status=s.status,
            late=s.late,
            returned_note=s.returned_note,
            returned_at=s.returned_at,
            resubmit_until=s.resubmit_until,
            versions=_versions(db, [s.id])[s.id],
            row_version=s.row_version,
        ),
        grade=grade,
        submit_until=submit_until(a, s),
    )


def submit(
    db: Session,
    access: TenantAccess,
    assignment_id: uuid.UUID,
    client_op_id: uuid.UUID,
    body: str | None,
    uploads: Sequence[tuple[IO[bytes], str | None]],
    settings: Settings,
) -> tuple[MyAssignmentOut, bool]:
    """Send work. Returns the learner's view and whether this send was new (False: a repeat
    of an earlier send with the same client_op_id, answered without storing anything)."""
    me = access.principal.user.id
    prior = db.scalar(
        select(SubmissionVersion).where(
            SubmissionVersion.tenant_id == access.tenant.id,
            SubmissionVersion.submitted_by_user_id == me,
            SubmissionVersion.client_op_id == client_op_id,
        )
    )
    if prior is not None:
        return my_assignment(db, access, assignment_id), False
    text = (body or "").strip() or None
    if text is None and not uploads:
        raise invalid("Write an answer or attach a file", "body")
    if text is not None and len(text) > 50_000:
        raise invalid("The answer is too long", "body")
    if len(uploads) > settings.assignment_max_files:
        raise invalid(f"At most {settings.assignment_max_files} files", "files")
    # The assignment row is locked so two members of a group (or two tabs) take turns.
    a = _my_assignment(db, access, assignment_id, lock=True)
    group = _my_group(db, a, me)
    at = now()
    if a.kind == "group" and group is None:
        raise AppError(403, "not_in_group", "You are not in a group for this work yet")
    s = _my_submission(db, a, me, group, lock=True)
    if not can_submit(a, s, True, at):
        if a.status != "published":
            raise AppError(409, "assignment_closed", "This assignment is closed")
        if s is not None and s.status == "graded":
            raise AppError(409, "already_graded", "This work is graded; it can no longer change")
        raise AppError(409, "deadline_passed", "The time for sending this work has passed")
    # A repeat that raced the first one waited on the lock above; look again.
    if db.scalar(
        select(
            exists().where(
                SubmissionVersion.submitted_by_user_id == me,
                SubmissionVersion.client_op_id == client_op_id,
            )
        )
    ):
        return my_assignment(db, access, assignment_id), False
    late = at > a.due_at
    if s is None:
        s = Submission(
            tenant_id=a.tenant_id,
            school_id=a.school_id,
            assignment_id=a.id,
            student_user_id=None if group else me,
            group_id=group.id if group else None,
            status="submitted",
            current_version=0,
            first_submitted_at=at,
            last_submitted_at=at,
            late=late,
        )
        db.add(s)
        db.flush()
    version = SubmissionVersion(
        tenant_id=a.tenant_id,
        school_id=a.school_id,
        submission_id=s.id,
        version=s.current_version + 1,
        body=text,
        submitted_by_user_id=me,
        client_op_id=client_op_id,
        late=late,
    )
    db.add(version)
    db.flush()
    stored: list[str] = []
    try:
        for f, name in uploads:
            up = _store_file(
                settings,
                f,
                name,
                "submission",
                f"{a.tenant_id}/{a.school_id}/submissions/{s.id}/{version.id}",
                _quota(db, a.tenant_id, settings),
            )
            stored.append(up.key)
            db.add(
                SubmissionFile(
                    tenant_id=a.tenant_id,
                    school_id=a.school_id,
                    version_id=version.id,
                    storage_key=up.key,
                    file_name=up.name,
                    mime_type=up.mime,
                    size_bytes=up.size,
                    sha256=up.sha256,
                )
            )
        db.flush()
    except Exception:
        if stored:
            _drop(settings, stored)
        raise
    s.current_version = version.version
    s.last_submitted_at = at
    s.late = late
    s.status = "submitted"
    s.row_version += 1
    db.flush()
    return my_assignment(db, access, assignment_id), True


# --- File links -----------------------------------------------------------------------------


def _can_see_assignment_as_staff(db: Session, access: TenantAccess, a: Assignment) -> bool:
    try:
        act = grading.actor(db, access, a.school_id)
    except AppError:
        return False
    return act.manager or a.teacher_user_id == act.user_id


def file_link(
    db: Session, access: TenantAccess, file_id: uuid.UUID, kind: str, settings: Settings
) -> FileLink:
    me = access.principal.user.id
    if kind == "attachment":
        f = db.scalar(
            select(AssignmentAttachment).where(
                AssignmentAttachment.tenant_id == access.tenant.id,
                AssignmentAttachment.id == file_id,
            )
        )
        if f is None:
            raise not_found("file")
        a = db.scalar(select(Assignment).where(Assignment.id == f.assignment_id))
        assert a is not None  # noqa: S101 - FK
        learner = db.scalar(
            select(exists(_my_assignments_stmt(access).where(Assignment.id == a.id).subquery()))
        )
        if not learner and not _can_see_assignment_as_staff(db, access, a):
            raise not_found("file")
        token_kind, stored = "aa", FileOut.model_validate(f)
    else:
        sf = db.scalar(
            select(SubmissionFile).where(
                SubmissionFile.tenant_id == access.tenant.id, SubmissionFile.id == file_id
            )
        )
        if sf is None:
            raise not_found("file")
        v = db.scalar(select(SubmissionVersion).where(SubmissionVersion.id == sf.version_id))
        s = db.scalar(select(Submission).where(Submission.id == v.submission_id)) if v else None
        a = db.scalar(select(Assignment).where(Assignment.id == s.assignment_id)) if s else None
        if a is None or s is None:
            raise not_found("file")
        _, members = _owners(db, a, s)
        if me not in members and not _can_see_assignment_as_staff(db, access, a):
            raise not_found("file")
        token_kind, stored = "sf", FileOut.model_validate(sf)
    token, expires = lms.file_token(
        settings, user_id=me, tenant_id=access.tenant.id, kind=token_kind, file_id=stored.id
    )
    return FileLink(
        url=f"/api/v1/files/{token}",
        expires_at=expires,
        file=stored,
    )
