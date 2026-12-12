"""Learning content, learning paths, learner progress and offline sync (phase 5).

Two sides:
- Management, inside one school: managers (lms.content.manage) handle every item of the
  school; a teacher (lms.content.author) writes items for the classes they teach and changes
  only what they wrote.
- Learning, across the tenant: a learner sees a published item through its audience (an
  active enrollment in, or a teacher assignment to, one of its classrooms), inside its
  availability window.

Offline changes arrive as operations with a unique id. Each runs in its own savepoint and is
recorded in sync_operations first, so a replay (or a concurrent duplicate, which waits on the
primary key) is answered from the stored outcome and never applied twice. Conflict policy per
kind of data (ADR-0016): progress is merged, never overwritten; a note edit based on an older
version is a conflict and the server copy stays.
"""

import contextlib
import hashlib
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import IO, Any

import jwt
from sqlalchemy import ColumnElement, Select, and_, delete, exists, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.storage import StorageUnavailableError, get_store
from school_api.modules.academics.models import (
    Classroom,
    Enrollment,
    GradeLevel,
    Subject,
    TeacherAssignment,
)
from school_api.modules.academics.service import _get
from school_api.modules.identity.models import User
from school_api.modules.jobs import service as jobs
from school_api.modules.lms import files
from school_api.modules.lms.models import (
    Content,
    ContentAudience,
    ContentDownload,
    ContentNote,
    ContentProgress,
    ContentVersion,
    LearningPath,
    LearningPathItem,
    SyncOperation,
)
from school_api.modules.lms.schemas import (
    ChangesOut,
    ContentCreate,
    ContentOut,
    ContentUpdate,
    DownloadOut,
    LearnerContent,
    LearnerPath,
    LearnerPathItem,
    NoteOp,
    NoteOut,
    PathCreate,
    PathItemIn,
    PathItemOut,
    PathOut,
    PathUpdate,
    ProgressOp,
    ProgressOut,
    ProgressReportRow,
    SyncOp,
    SyncResult,
    VersionOut,
)
from school_api.modules.planning.models import Course, CurriculumUnit
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School

FILE_AUDIENCE = "school-ai-platform-files"
# A device clock may run ahead a little; further ahead is treated as now.
CLOCK_SKEW = timedelta(minutes=5)


def _invalid(message: str, field: str | None = None) -> AppError:
    return AppError(422, "validation_error", message, {"field": field} if field else None)


def _now() -> datetime:
    return datetime.now(UTC)


# --- Who may do what ------------------------------------------------------------------------


@dataclass(frozen=True)
class Actor:
    """The caller inside one school's content management."""

    access: TenantAccess
    school: School
    manager: bool  # lms.content.manage covers this school
    classroom_ids: frozenset[uuid.UUID]  # classes the caller teaches here (for authors)

    @property
    def user_id(self) -> uuid.UUID:
        return self.access.principal.user.id

    def can_edit(self, created_by: uuid.UUID | None) -> bool:
        return self.manager or created_by == self.user_id


def taught_classrooms(db: Session, school: School, user_id: uuid.UUID) -> frozenset[uuid.UUID]:
    return frozenset(
        db.scalars(
            select(TeacherAssignment.classroom_id).where(
                TeacherAssignment.tenant_id == school.tenant_id,
                TeacherAssignment.school_id == school.id,
                TeacherAssignment.teacher_user_id == user_id,
            )
        ).all()
    )


def actor(db: Session, access: TenantAccess, school_id: uuid.UUID) -> Actor:
    """Resolve the school for content management: 403 without either content permission,
    404 when the school is out of the caller's scope."""
    perms = access.permissions
    if Permission.LMS_CONTENT_MANAGE not in perms and Permission.LMS_CONTENT_AUTHOR not in perms:
        raise forbidden()
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None:
        raise not_found("school")
    manager = access.has_in_school(Permission.LMS_CONTENT_MANAGE, school.id)
    if not manager and not access.has_in_school(Permission.LMS_CONTENT_AUTHOR, school.id):
        raise not_found("school")
    classrooms = frozenset() if manager else taught_classrooms(db, school, access.principal.user.id)
    return Actor(access, school, manager, classrooms)


def _readable(act: Actor) -> ColumnElement[bool]:
    """Items an author may open: their own, and those published to a class they teach."""
    if act.manager:
        return Content.id.is_not(None)
    return or_(
        Content.created_by_user_id == act.user_id,
        exists().where(
            ContentAudience.content_id == Content.id,
            ContentAudience.classroom_id.in_(act.classroom_ids),
        ),
    )


# --- Content management ---------------------------------------------------------------------


def _audience(db: Session, content_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    ids = list(content_ids)
    if not ids:
        return out
    for cid, room in db.execute(
        select(ContentAudience.content_id, ContentAudience.classroom_id).where(
            ContentAudience.content_id.in_(ids)
        )
    ):
        out.setdefault(cid, []).append(room)
    return out


def _versions(db: Session, version_ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, VersionOut]:
    ids = [v for v in version_ids if v is not None]
    if not ids:
        return {}
    return {
        v.id: VersionOut.model_validate(v)
        for v in db.scalars(select(ContentVersion).where(ContentVersion.id.in_(ids)))
    }


def _labels(
    db: Session, rows: Sequence[Content]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, tuple[str, int]], dict[uuid.UUID, str]]:
    courses = {r.course_id for r in rows if r.course_id}
    units = {r.unit_id for r in rows if r.unit_id}
    subjects = {r.subject_id for r in rows if r.subject_id}
    c = (
        dict(db.execute(select(Course.id, Course.title).where(Course.id.in_(courses))).all())
        if courses
        else {}
    )
    u = (
        {
            i: (t, p)
            for i, t, p in db.execute(
                select(CurriculumUnit.id, CurriculumUnit.title, CurriculumUnit.position).where(
                    CurriculumUnit.id.in_(units)
                )
            )
        }
        if units
        else {}
    )
    s = (
        dict(db.execute(select(Subject.id, Subject.name).where(Subject.id.in_(subjects))).all())
        if subjects
        else {}
    )
    return c, u, s


def content_out(db: Session, act: Actor, rows: Sequence[Content]) -> list[ContentOut]:
    audience = _audience(db, (r.id for r in rows))
    versions = _versions(db, (r.current_version_id for r in rows))
    courses, units, subjects = _labels(db, rows)
    return [
        ContentOut(
            id=r.id,
            school_id=r.school_id,
            kind=r.kind,
            title=r.title,
            description=r.description,
            body=r.body,
            course_id=r.course_id,
            course_title=courses.get(r.course_id) if r.course_id else None,
            unit_id=r.unit_id,
            unit_title=units[r.unit_id][0] if r.unit_id in units else None,
            subject_id=r.subject_id,
            subject_name=subjects.get(r.subject_id) if r.subject_id else None,
            grade_level_id=r.grade_level_id,
            status=r.status,
            required=r.required,
            downloadable=r.downloadable,
            available_from=r.available_from,
            available_until=r.available_until,
            current_version=versions.get(r.current_version_id) if r.current_version_id else None,
            classroom_ids=sorted(audience.get(r.id, []), key=str),
            created_by_user_id=r.created_by_user_id,
            editable=act.can_edit(r.created_by_user_id),
            created_at=r.created_at,
            updated_at=r.updated_at,
            row_version=r.row_version,
        )
        for r in rows
    ]


def list_contents(
    db: Session,
    act: Actor,
    *,
    course_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    kind: str | None = None,
    status: str | None = None,
) -> list[Content]:
    query = select(Content).where(
        Content.tenant_id == act.school.tenant_id,
        Content.school_id == act.school.id,
        _readable(act),
    )
    if course_id is not None:
        query = query.where(Content.course_id == course_id)
    if unit_id is not None:
        query = query.where(Content.unit_id == unit_id)
    if kind is not None:
        query = query.where(Content.kind == kind)
    if status is not None:
        query = query.where(Content.status == status)
    return list(db.scalars(query.order_by(Content.created_at.desc())).all())


def get_content(db: Session, act: Actor, content_id: uuid.UUID, *, lock: bool = False) -> Content:
    query = select(Content).where(
        Content.tenant_id == act.school.tenant_id,
        Content.school_id == act.school.id,
        Content.id == content_id,
        _readable(act),
    )
    if lock:
        query = query.with_for_update(of=Content).execution_options(populate_existing=True)
    row = db.scalar(query)
    if row is None:
        raise not_found("content")
    return row


def _editable(db: Session, act: Actor, content_id: uuid.UUID) -> Content:
    row = get_content(db, act, content_id, lock=True)
    if not act.can_edit(row.created_by_user_id):
        raise forbidden()
    return row


def _placement(
    db: Session,
    school: School,
    course_id: uuid.UUID | None,
    unit_id: uuid.UUID | None,
    subject_id: uuid.UUID | None,
    grade_level_id: uuid.UUID | None,
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """Check where an item is filed; returns (subject_id, grade_level_id) to store."""
    if course_id is not None:
        course = _get(db, Course, school, course_id, "course")
        if subject_id is not None and subject_id != course.subject_id:
            raise _invalid("subject_id differs from the course's subject", "subject_id")
        if grade_level_id is not None and grade_level_id != course.grade_level_id:
            raise _invalid("grade_level_id differs from the course's grade", "grade_level_id")
        if unit_id is not None:
            unit = db.scalar(
                select(CurriculumUnit).where(
                    CurriculumUnit.tenant_id == school.tenant_id,
                    CurriculumUnit.course_id == course.id,
                    CurriculumUnit.id == unit_id,
                )
            )
            if unit is None:
                raise not_found("unit")
        return course.subject_id, course.grade_level_id
    if subject_id is not None:
        _get(db, Subject, school, subject_id, "subject")
    if grade_level_id is not None:
        _get(db, GradeLevel, school, grade_level_id, "grade level")
    return subject_id, grade_level_id


def _set_audience(db: Session, act: Actor, row: Content, classroom_ids: list[uuid.UUID]) -> None:
    wanted = set(classroom_ids)
    if wanted:
        found = set(
            db.scalars(
                select(Classroom.id).where(
                    Classroom.tenant_id == act.school.tenant_id,
                    Classroom.school_id == act.school.id,
                    Classroom.id.in_(wanted),
                )
            ).all()
        )
        if found != wanted:
            raise not_found("classroom")
    if not act.manager and not wanted <= act.classroom_ids:
        # A teacher publishes only to the classes they teach.
        raise forbidden()
    db.execute(delete(ContentAudience).where(ContentAudience.content_id == row.id))
    for room in sorted(wanted, key=str):
        db.add(
            ContentAudience(
                tenant_id=row.tenant_id,
                school_id=row.school_id,
                content_id=row.id,
                classroom_id=room,
            )
        )
    db.flush()


def _check_publishable(db: Session, row: Content) -> None:
    if row.kind == "lesson":
        if not (row.body or "").strip():
            raise _invalid("A lesson needs its text before it is published", "body")
    elif row.current_version_id is None:
        raise _invalid("Upload the file before publishing", "current_version_id")
    has_audience = db.scalar(select(exists().where(ContentAudience.content_id == row.id)))
    if not has_audience:
        raise _invalid("Choose at least one class before publishing", "classroom_ids")


def create_content(db: Session, act: Actor, body: ContentCreate) -> Content:
    if not act.manager and not body.classroom_ids:
        # A teacher's item always belongs to one of their classes.
        raise _invalid("Choose at least one of your classes", "classroom_ids")
    subject_id, grade_level_id = _placement(
        db, act.school, body.course_id, body.unit_id, body.subject_id, body.grade_level_id
    )
    row = Content(
        tenant_id=act.school.tenant_id,
        school_id=act.school.id,
        kind=body.kind,
        title=body.title,
        description=body.description,
        body=body.body,
        course_id=body.course_id,
        unit_id=body.unit_id,
        subject_id=subject_id,
        grade_level_id=grade_level_id,
        required=body.required,
        downloadable=body.downloadable,
        available_from=body.available_from,
        available_until=body.available_until,
        created_by_user_id=act.user_id,
    )
    db.add(row)
    db.flush()
    _set_audience(db, act, row, body.classroom_ids)
    return row


def update_content(db: Session, act: Actor, content_id: uuid.UUID, body: ContentUpdate) -> Content:
    row = _editable(db, act, content_id)
    fields = body.model_dump(exclude_unset=True)
    for key in ("title", "required", "downloadable", "status"):
        if key in fields and fields[key] is None:
            raise _invalid(f"{key} cannot be empty", key)
    if "body" in fields and fields["body"] and row.kind != "lesson":
        raise _invalid("only a lesson has a body; other kinds carry a file", "body")
    if "course_id" in fields or "unit_id" in fields:
        course_id = fields.get("course_id", row.course_id)
        unit_id = fields.get("unit_id", None if "course_id" in fields else row.unit_id)
        if unit_id is not None and course_id is None:
            raise _invalid("unit_id needs course_id", "unit_id")
        subject_id, grade_id = _placement(db, act.school, course_id, unit_id, None, None)
        row.course_id, row.unit_id = course_id, unit_id
        if course_id is not None:
            row.subject_id, row.grade_level_id = subject_id, grade_id
    if "current_version_id" in fields:
        vid = fields["current_version_id"]
        if vid is None:
            raise _invalid("current_version_id cannot be empty", "current_version_id")
        if (
            db.scalar(
                select(ContentVersion.id).where(
                    ContentVersion.content_id == row.id, ContentVersion.id == vid
                )
            )
            is None
        ):
            raise not_found("version")
        row.current_version_id = vid
    for key in ("title", "description", "body", "required", "downloadable"):
        if key in fields:
            setattr(row, key, fields[key])
    start = fields.get("available_from", row.available_from)
    end = fields.get("available_until", row.available_until)
    if start is not None and end is not None and end <= start:
        raise _invalid("available_until must be after available_from", "available_until")
    row.available_from, row.available_until = start, end
    if "classroom_ids" in fields:
        _set_audience(db, act, row, fields["classroom_ids"] or [])
    if "status" in fields:
        row.status = fields["status"]
    if row.status == "published":
        _check_publishable(db, row)
    _touch(row)
    db.flush()
    _reindex(db, row)
    return row


def _reindex(db: Session, row: Content) -> None:
    """Keep the AI knowledge index in step with the item (phase 9): it indexes a published
    text item and drops one that was unpublished. Imported here because the AI engine itself
    reads content through this module."""
    from school_api.modules.ai import rag

    if row.kind in rag.TEXT_KINDS:
        rag.schedule(db, row)


def _touch(row: Content | LearningPath) -> None:
    row.updated_at = _now()
    row.row_version += 1


def delete_content(db: Session, act: Actor, content_id: uuid.UUID) -> Content:
    row = _editable(db, act, content_id)
    if db.scalar(select(exists().where(ContentProgress.content_id == row.id))):
        raise AppError(
            409,
            "content_in_use",
            "Learners have progress on this item; archive it instead of deleting it",
        )
    keys = list(
        db.scalars(select(ContentVersion.storage_key).where(ContentVersion.content_id == row.id))
    )
    db.delete(row)
    db.flush()
    if keys:
        # Files go once this transaction has committed (the worker runs after it).
        jobs.enqueue(db, row.tenant_id, "lms.delete_objects", {"keys": keys})
    return row


def course_in_use(db: Session, course_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(select(exists().where(Content.course_id == course_id)))
        or db.scalar(select(exists().where(LearningPath.course_id == course_id)))
    )


def unit_in_use(db: Session, unit_id: uuid.UUID) -> bool:
    return bool(db.scalar(select(exists().where(Content.unit_id == unit_id))))


# --- Files ----------------------------------------------------------------------------------


def _hash_and_size(f: IO[bytes], limit: int) -> tuple[str, int]:
    f.seek(0)
    digest, size = hashlib.sha256(), 0
    while chunk := f.read(1024 * 1024):
        size += len(chunk)
        if size > limit:
            raise AppError(413, "content_too_large", f"The file is larger than {limit // 2**20} MB")
        digest.update(chunk)
    f.seek(0)
    return digest.hexdigest(), size


def _safe_name(name: str | None) -> str:
    base = (name or "file").replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in base if ch.isprintable() and ch not in '"<>|:*?')
    return (cleaned.strip() or "file")[:255]


def upload_version(
    db: Session,
    act: Actor,
    content_id: uuid.UUID,
    f: IO[bytes],
    file_name: str | None,
    settings: Settings,
) -> ContentVersion:
    row = _editable(db, act, content_id)
    if row.kind == "lesson":
        raise _invalid("A lesson has no file; write its text instead", "kind")
    store = get_store(settings)  # 503 before reading anything if storage is not configured
    sha, size = _hash_and_size(f, settings.content_max_upload_mb * 2**20)
    if size == 0:
        raise _invalid("The file is empty", "file")
    mime = files.sniff(f)
    if mime is not None:
        mime = files.audio_or_video(row.kind, mime)
    if not files.accepted(row.kind, mime):
        raise AppError(
            415,
            "unsupported_file_type",
            "This file type is not accepted for this kind of content",
            {"kind": row.kind, "allowed": sorted(files.KIND_TYPES[row.kind])},
        )
    assert mime is not None  # noqa: S101 - accepted() is False for None
    from school_api.modules.billing import entitlements

    entitlements.check_storage(db, row.tenant_id, size, settings)
    version_no = (
        db.scalar(
            select(func.max(ContentVersion.version)).where(ContentVersion.content_id == row.id)
        )
        or 0
    ) + 1
    version = ContentVersion(
        id=uuid.uuid4(),
        tenant_id=row.tenant_id,
        school_id=row.school_id,
        content_id=row.id,
        version=version_no,
        file_name=_safe_name(file_name),
        mime_type=mime,
        size_bytes=size,
        sha256=sha,
        created_by_user_id=act.user_id,
    )
    # Keys are scoped by tenant and school, and never reused.
    version.storage_key = f"{row.tenant_id}/{row.school_id}/contents/{row.id}/{version.id}"
    store.put(version.storage_key, f, mime)
    db.add(version)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        _drop_unrecorded(settings, [version.storage_key])
        raise AppError(409, "conflict", "Another upload of this item finished first") from None
    row.current_version_id = version.id
    _touch(row)
    db.flush()
    _reindex(db, row)
    return version


def _drop_unrecorded(settings: Settings, keys: list[str]) -> None:
    """Drop objects whose rows were never written (best effort)."""
    with contextlib.suppress(StorageUnavailableError):
        get_store(settings).delete(keys)


def list_versions(db: Session, act: Actor, content_id: uuid.UUID) -> list[ContentVersion]:
    row = get_content(db, act, content_id)
    return list(
        db.scalars(
            select(ContentVersion)
            .where(ContentVersion.content_id == row.id)
            .order_by(ContentVersion.version.desc())
        ).all()
    )


def _delete_objects(db: Session, payload: dict[str, Any]) -> None:
    keys = [str(k) for k in payload.get("keys", [])]
    if keys:
        get_store(get_settings()).delete(keys)


jobs.register("lms.delete_objects", jobs.JobHandler(_delete_objects))


# --- Progress report ------------------------------------------------------------------------


def progress_report(db: Session, act: Actor, content_id: uuid.UUID) -> list[ProgressReportRow]:
    row = get_content(db, act, content_id)
    rooms = list(
        db.scalars(select(ContentAudience.classroom_id).where(ContentAudience.content_id == row.id))
    )
    if not act.manager and row.created_by_user_id != act.user_id:
        rooms = [r for r in rooms if r in act.classroom_ids]  # only the teacher's own classes
    if not rooms:
        return []
    rows = db.execute(
        select(
            Enrollment.student_user_id, User.display_name, Enrollment.classroom_id, ContentProgress
        )
        .join(User, User.id == Enrollment.student_user_id)
        .outerjoin(
            ContentProgress,
            and_(
                ContentProgress.content_id == row.id,
                ContentProgress.user_id == Enrollment.student_user_id,
            ),
        )
        .where(
            Enrollment.tenant_id == row.tenant_id,
            Enrollment.classroom_id.in_(rooms),
            Enrollment.status == "active",
        )
        .order_by(User.display_name)
    ).all()
    return [
        ProgressReportRow(
            student_user_id=uid,
            student_name=name,
            classroom_id=room,
            percent=p.percent if p else 0,
            completed_at=p.completed_at if p else None,
            view_count=p.view_count if p else 0,
            time_spent_seconds=p.time_spent_seconds if p else 0,
            last_viewed_at=p.last_viewed_at if p else None,
        )
        for uid, name, room, p in rows
    ]


# --- Learning paths (management) ------------------------------------------------------------


def _path_items(db: Session, path_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[PathItemOut]]:
    ids = list(path_ids)
    out: dict[uuid.UUID, list[PathItemOut]] = {}
    if not ids:
        return out
    for item, title, kind in db.execute(
        select(LearningPathItem, Content.title, Content.kind)
        .join(Content, Content.id == LearningPathItem.content_id)
        .where(LearningPathItem.path_id.in_(ids))
        .order_by(LearningPathItem.position)
    ):
        out.setdefault(item.path_id, []).append(
            PathItemOut(
                content_id=item.content_id,
                title=title,
                kind=kind,
                position=item.position,
                required=item.required,
            )
        )
    return out


def path_out(db: Session, act: Actor, rows: Sequence[LearningPath]) -> list[PathOut]:
    items = _path_items(db, (r.id for r in rows))
    return [
        PathOut(
            id=r.id,
            school_id=r.school_id,
            title=r.title,
            description=r.description,
            course_id=r.course_id,
            status=r.status,
            items=items.get(r.id, []),
            editable=act.can_edit(r.created_by_user_id),
            created_at=r.created_at,
            updated_at=r.updated_at,
            row_version=r.row_version,
        )
        for r in rows
    ]


def list_paths(db: Session, act: Actor) -> list[LearningPath]:
    query = select(LearningPath).where(
        LearningPath.tenant_id == act.school.tenant_id, LearningPath.school_id == act.school.id
    )
    if not act.manager:
        query = query.where(LearningPath.created_by_user_id == act.user_id)
    return list(db.scalars(query.order_by(LearningPath.title)).all())


def _path(db: Session, act: Actor, path_id: uuid.UUID, *, edit: bool = False) -> LearningPath:
    row = db.scalar(
        select(LearningPath)
        .where(
            LearningPath.tenant_id == act.school.tenant_id,
            LearningPath.school_id == act.school.id,
            LearningPath.id == path_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None or not (act.manager or row.created_by_user_id == act.user_id):
        raise not_found("learning path")
    if edit and not act.can_edit(row.created_by_user_id):
        raise forbidden()
    return row


def get_path(db: Session, act: Actor, path_id: uuid.UUID) -> LearningPath:
    return _path(db, act, path_id)


def _set_items(db: Session, act: Actor, path: LearningPath, items: list[PathItemIn]) -> None:
    ids = [i.content_id for i in items]
    if len(ids) != len(set(ids)):
        raise _invalid("An item appears twice in the path", "items")
    if ids:
        found = set(
            db.scalars(
                select(Content.id).where(
                    Content.tenant_id == act.school.tenant_id,
                    Content.school_id == act.school.id,
                    Content.id.in_(ids),
                    _readable(act),
                )
            ).all()
        )
        if found != set(ids):
            raise not_found("content")
    db.execute(delete(LearningPathItem).where(LearningPathItem.path_id == path.id))
    for position, item in enumerate(items, start=1):
        db.add(
            LearningPathItem(
                tenant_id=path.tenant_id,
                school_id=path.school_id,
                path_id=path.id,
                content_id=item.content_id,
                position=position,
                required=item.required,
            )
        )
    db.flush()


def create_path(db: Session, act: Actor, body: PathCreate) -> LearningPath:
    if body.course_id is not None:
        _get(db, Course, act.school, body.course_id, "course")
    row = LearningPath(
        tenant_id=act.school.tenant_id,
        school_id=act.school.id,
        title=body.title,
        description=body.description,
        course_id=body.course_id,
        created_by_user_id=act.user_id,
    )
    db.add(row)
    db.flush()
    _set_items(db, act, row, body.items)
    return row


def update_path(db: Session, act: Actor, path_id: uuid.UUID, body: PathUpdate) -> LearningPath:
    row = _path(db, act, path_id, edit=True)
    fields = body.model_dump(exclude_unset=True)
    for key in ("title", "status"):
        if key in fields and fields[key] is None:
            raise _invalid(f"{key} cannot be empty", key)
    if fields.get("course_id") is not None:
        _get(db, Course, act.school, fields["course_id"], "course")
    for key in ("title", "description", "course_id", "status"):
        if key in fields:
            setattr(row, key, fields[key])
    if body.items is not None:
        _set_items(db, act, row, body.items)
    if row.status == "published" and not db.scalar(
        select(exists().where(LearningPathItem.path_id == row.id))
    ):
        raise _invalid("A path needs at least one item before it is published", "items")
    _touch(row)
    db.flush()
    return row


def delete_path(db: Session, act: Actor, path_id: uuid.UUID) -> LearningPath:
    row = _path(db, act, path_id, edit=True)
    db.delete(row)
    db.flush()
    return row


# --- Learning: what a learner sees ----------------------------------------------------------


def _my_classrooms(
    access: TenantAccess,
) -> tuple[Select[uuid.UUID], Select[uuid.UUID]]:
    uid, tid = access.principal.user.id, access.tenant.id
    enrolled = select(Enrollment.classroom_id).where(
        Enrollment.tenant_id == tid,
        Enrollment.student_user_id == uid,
        Enrollment.status == "active",
    )
    taught = select(TeacherAssignment.classroom_id).where(
        TeacherAssignment.tenant_id == tid, TeacherAssignment.teacher_user_id == uid
    )
    return enrolled, taught


def _in_my_audience(access: TenantAccess) -> ColumnElement[bool]:
    enrolled, taught = _my_classrooms(access)
    return exists().where(
        ContentAudience.content_id == Content.id,
        or_(ContentAudience.classroom_id.in_(enrolled), ContentAudience.classroom_id.in_(taught)),
    )


def _visible(access: TenantAccess, now: datetime) -> ColumnElement[bool]:
    return and_(
        Content.tenant_id == access.tenant.id,
        Content.status == "published",
        or_(Content.available_from.is_(None), Content.available_from <= now),
        or_(Content.available_until.is_(None), Content.available_until > now),
        or_(Content.kind == "lesson", Content.current_version_id.is_not(None)),
        _in_my_audience(access),
    )


def learner_out(db: Session, rows: Sequence[Content]) -> list[LearnerContent]:
    versions = _versions(db, (r.current_version_id for r in rows))
    courses, units, subjects = _labels(db, rows)
    return [
        LearnerContent(
            id=r.id,
            school_id=r.school_id,
            kind=r.kind,
            title=r.title,
            description=r.description,
            body=r.body,
            course_id=r.course_id,
            course_title=courses.get(r.course_id) if r.course_id else None,
            unit_id=r.unit_id,
            unit_title=units[r.unit_id][0] if r.unit_id in units else None,
            unit_position=units[r.unit_id][1] if r.unit_id in units else None,
            subject_name=subjects.get(r.subject_id) if r.subject_id else None,
            required=r.required,
            downloadable=r.downloadable,
            available_until=r.available_until,
            version=versions.get(r.current_version_id) if r.current_version_id else None,
            updated_at=r.updated_at,
            row_version=r.row_version,
        )
        for r in rows
    ]


def visible_contents(db: Session, access: TenantAccess) -> list[Content]:
    return list(
        db.scalars(
            select(Content).where(_visible(access, _now())).order_by(Content.created_at.desc())
        ).all()
    )


def visible_content(db: Session, access: TenantAccess, content_id: uuid.UUID) -> Content:
    row = db.scalar(select(Content).where(Content.id == content_id, _visible(access, _now())))
    if row is None:
        raise not_found("content")
    return row


def _learner_paths(
    db: Session, access: TenantAccess, visible_ids: set[uuid.UUID], since: int | None
) -> tuple[list[LearnerPath], list[uuid.UUID]]:
    """Published paths that contain at least one item the learner can see, with only those
    items."""
    if not visible_ids:
        return [], []
    rows = db.execute(
        select(LearningPath, LearningPathItem)
        .join(LearningPathItem, LearningPathItem.path_id == LearningPath.id)
        .where(
            LearningPath.tenant_id == access.tenant.id,
            LearningPath.status == "published",
            LearningPathItem.content_id.in_(visible_ids),
        )
        .order_by(LearningPath.title, LearningPathItem.position)
    )
    paths: dict[uuid.UUID, LearningPath] = {}
    items: dict[uuid.UUID, list[LearnerPathItem]] = {}
    for path, item in rows:
        paths[path.id] = path
        items.setdefault(path.id, []).append(
            LearnerPathItem(
                content_id=item.content_id, position=item.position, required=item.required
            )
        )
    changed = set(paths)
    if since is not None:
        changed = set(
            db.scalars(
                select(LearningPath.id).where(
                    LearningPath.id.in_(list(paths)), _changed_since(LearningPath, since)
                )
            ).all()
        )
    course_titles = {}
    course_ids = {p.course_id for p in paths.values() if p.course_id}
    if course_ids:
        course_titles = dict(
            db.execute(select(Course.id, Course.title).where(Course.id.in_(course_ids))).all()
        )
    out = [
        LearnerPath(
            id=p.id,
            school_id=p.school_id,
            title=p.title,
            description=p.description,
            course_title=course_titles.get(p.course_id) if p.course_id else None,
            items=items[p.id],
            row_version=p.row_version,
        )
        for p in paths.values()
        if p.id in changed
    ]
    return out, list(paths)


def learner_paths(db: Session, access: TenantAccess) -> list[LearnerPath]:
    ids = {c.id for c in visible_contents(db, access)}
    return _learner_paths(db, access, ids, None)[0]


def my_progress(db: Session, access: TenantAccess) -> list[ContentProgress]:
    return list(
        db.scalars(
            select(ContentProgress).where(
                ContentProgress.tenant_id == access.tenant.id,
                ContentProgress.user_id == access.principal.user.id,
            )
        ).all()
    )


def issue_download(
    db: Session,
    access: TenantAccess,
    content_id: uuid.UUID,
    purpose: str,
    settings: Settings,
) -> DownloadOut:
    row = visible_content(db, access, content_id)
    if row.current_version_id is None:
        raise _invalid("This item has no file", "kind")
    if purpose == "offline" and not row.downloadable:
        raise AppError(403, "download_not_allowed", "This item cannot be kept for offline use")
    version = db.scalar(select(ContentVersion).where(ContentVersion.id == row.current_version_id))
    if version is None:
        raise not_found("version")
    token, expires = file_token(
        settings,
        user_id=access.principal.user.id,
        tenant_id=row.tenant_id,
        kind="cv",
        file_id=version.id,
    )
    now = _now()
    db.add(
        ContentDownload(
            tenant_id=row.tenant_id,
            school_id=row.school_id,
            content_id=row.id,
            version_id=version.id,
            user_id=access.principal.user.id,
            purpose=purpose,
        )
    )
    db.flush()
    offline_until = None
    if purpose == "offline":
        offline_until = now + timedelta(days=settings.offline_ttl_days)
        if row.available_until is not None:
            offline_until = min(offline_until, row.available_until)
    return DownloadOut(
        url=f"/api/v1/files/{token}",
        expires_at=expires,
        version=VersionOut.model_validate(version),
        offline_expires_at=offline_until,
    )


# Files served by /files/{token}, by the token's "k" claim: any row with storage_key,
# file_name, mime_type, size_bytes and sha256. Other modules register their own kinds.
FILE_KINDS: dict[str, Any] = {"cv": ContentVersion}


def register_file_kind(kind: str, model: Any) -> None:
    FILE_KINDS[kind] = model


def file_token(
    settings: Settings, *, user_id: uuid.UUID, tenant_id: uuid.UUID, kind: str, file_id: uuid.UUID
) -> tuple[str, datetime]:
    """A short-lived signed URL token for one stored file. Callers check access first."""
    if kind not in FILE_KINDS:
        raise ValueError(f"unknown file kind {kind}")
    now = _now()
    expires = now + timedelta(seconds=settings.file_url_ttl_seconds)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "tid": str(tenant_id),
            "vid": str(file_id),
            "k": kind,
            "iss": settings.jwt_issuer,
            "aud": FILE_AUDIENCE,
            "iat": now,
            "exp": expires,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    return token, expires


@dataclass(frozen=True)
class FileClaims:
    tenant_id: uuid.UUID
    file_id: uuid.UUID
    kind: str


def decode_file_token(settings: Settings, token: str) -> FileClaims | None:
    try:
        data = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience=FILE_AUDIENCE,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
        kind = str(data.get("k", "cv"))
        if kind not in FILE_KINDS:
            return None
        return FileClaims(uuid.UUID(data["tid"]), uuid.UUID(data["vid"]), kind)
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


# --- Offline sync ---------------------------------------------------------------------------


def _can_record(db: Session, access: TenantAccess, content_id: uuid.UUID) -> Content | None:
    """Progress and notes may arrive after an item's window closed (made offline while it
    was open), so this checks the relationship and that the item was published, not the
    window."""
    return db.scalar(
        select(Content).where(
            Content.id == content_id,
            Content.tenant_id == access.tenant.id,
            Content.status.in_(("published", "archived")),
            _in_my_audience(access),
        )
    )


def _device_time(value: datetime, now: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return min(value, now + CLOCK_SKEW)


def _apply_progress(
    db: Session, access: TenantAccess, content: Content, op: ProgressOp, now: datetime
) -> SyncResult:
    uid = access.principal.user.id
    at = _device_time(op.occurred_at, now)
    query = (
        select(ContentProgress)
        .where(ContentProgress.content_id == content.id, ContentProgress.user_id == uid)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    row = db.scalar(query)
    if row is None:
        row = ContentProgress(
            tenant_id=content.tenant_id,
            school_id=content.school_id,
            content_id=content.id,
            user_id=uid,
            percent=0,
            position_seconds=0,
            time_spent_seconds=0,
            view_count=0,
            row_version=0,
        )
        db.add(row)
    if op.percent is not None:
        row.percent = max(row.percent, op.percent)
    if op.completed:
        row.percent = 100
        row.completed_at = at if row.completed_at is None else min(row.completed_at, at)
    if op.position_seconds is not None and (row.position_at is None or at >= row.position_at):
        row.position_seconds, row.position_at = op.position_seconds, at
    row.time_spent_seconds += op.time_spent_seconds
    if op.viewed:
        row.view_count += 1
        row.first_viewed_at = at if row.first_viewed_at is None else min(row.first_viewed_at, at)
        row.last_viewed_at = at if row.last_viewed_at is None else max(row.last_viewed_at, at)
    row.updated_at = now
    row.row_version += 1
    db.flush()
    return SyncResult(op_id=op.op_id, status="applied", progress=ProgressOut.model_validate(row))


def _apply_note(
    db: Session, access: TenantAccess, content: Content, op: NoteOp, now: datetime
) -> SyncResult:
    uid = access.principal.user.id
    row = db.scalar(
        select(ContentNote)
        .where(ContentNote.content_id == content.id, ContentNote.user_id == uid)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    current = 0 if row is None else row.row_version
    if op.base_version != current:
        # Edited elsewhere since this device last saw it: keep the server's text, hand it back
        # so the learner can choose (never last-write-wins).
        return SyncResult(
            op_id=op.op_id,
            status="conflict",
            error="version_conflict",
            note=NoteOut.model_validate(row) if row is not None else None,
        )
    if row is None:
        row = ContentNote(
            tenant_id=content.tenant_id,
            school_id=content.school_id,
            content_id=content.id,
            user_id=uid,
            body=op.body,
            row_version=1,
            updated_at=now,
        )
        db.add(row)
    else:
        row.body, row.updated_at, row.row_version = op.body, now, row.row_version + 1
    db.flush()
    return SyncResult(op_id=op.op_id, status="applied", note=NoteOut.model_validate(row))


def _stored(row: SyncOperation) -> SyncResult:
    result = SyncResult.model_validate(row.result)
    result.duplicate = True
    return result


def _apply_one(
    db: Session, access: TenantAccess, client_id: str, op: SyncOp, now: datetime
) -> SyncResult:
    uid, tid = access.principal.user.id, access.tenant.id
    content = _can_record(db, access, op.content_id)
    if content is None:
        result = SyncResult(op_id=op.op_id, status="rejected", error="not_found")
    elif isinstance(op, ProgressOp):
        result = _apply_progress(db, access, content, op, now)
    else:
        result = _apply_note(db, access, content, op, now)
    record = db.get(SyncOperation, (tid, uid, op.op_id))
    assert record is not None  # noqa: S101 - inserted by the caller in this savepoint
    record.status = result.status
    record.result = result.model_dump(mode="json")
    db.flush()
    return result


def apply_operations(
    db: Session, access: TenantAccess, client_id: str, ops: Sequence[SyncOp]
) -> list[SyncResult]:
    uid, tid = access.principal.user.id, access.tenant.id
    now = _now()
    results: list[SyncResult] = []
    for op in ops:
        for attempt in range(2):
            existing = db.get(SyncOperation, (tid, uid, op.op_id), populate_existing=True)
            if existing is not None:
                results.append(_stored(existing))
                break
            savepoint = db.begin_nested()
            try:
                # Claim the operation id first: a concurrent copy of it waits here, then
                # fails on the primary key and is answered from this one's outcome.
                db.add(
                    SyncOperation(
                        tenant_id=tid,
                        user_id=uid,
                        op_id=op.op_id,
                        client_id=client_id,
                        kind=op.kind,
                        status="rejected",
                        result={},
                    )
                )
                db.flush()
                result = _apply_one(db, access, client_id, op, now)
                savepoint.commit()
                results.append(result)
                break
            except IntegrityError:
                # Lost a race on the operation id, or on the first progress/note row of this
                # item: look again (the other writer has committed by now).
                savepoint.rollback()
                if attempt == 1:
                    results.append(
                        SyncResult(op_id=op.op_id, status="rejected", error="retry_later")
                    )
    return results


Mirrored = type[Content] | type[LearningPath] | type[ContentProgress] | type[ContentNote]


def _changed_since(model: Mirrored, since: int) -> ColumnElement[bool]:
    return model.change_xid >= text("CAST(:since AS xid8)").bindparams(since=str(since))


def parse_cursor(cursor: str | None) -> int | None:
    if cursor is None or cursor == "":
        return None
    if not cursor.isdigit() or len(cursor) > 20:
        raise _invalid("cursor is not valid", "cursor")
    return int(cursor)


def changes(db: Session, access: TenantAccess, cursor: str | None) -> ChangesOut:
    since = parse_cursor(cursor)
    # Taken first: every transaction not yet committed has an id at or above it, so what it
    # writes is listed by the next call that passes this cursor (ADR-0016).
    xmin = db.scalar(text("SELECT pg_snapshot_xmin(pg_current_snapshot())::text"))
    now = _now()
    uid, tid = access.principal.user.id, access.tenant.id
    visible = visible_contents(db, access)
    ids = {c.id for c in visible}
    if since is None:
        changed_contents = visible
    else:
        changed_ids = (
            set(
                db.scalars(
                    select(Content.id).where(
                        Content.id.in_(list(ids)), _changed_since(Content, since)
                    )
                ).all()
            )
            if ids
            else set()
        )
        changed_contents = [c for c in visible if c.id in changed_ids]
    paths, path_ids = _learner_paths(db, access, ids, since)
    progress_q = select(ContentProgress).where(
        ContentProgress.tenant_id == tid, ContentProgress.user_id == uid
    )
    notes_q = select(ContentNote).where(ContentNote.tenant_id == tid, ContentNote.user_id == uid)
    if since is not None:
        progress_q = progress_q.where(_changed_since(ContentProgress, since))
        notes_q = notes_q.where(_changed_since(ContentNote, since))
    return ChangesOut(
        cursor=str(xmin),
        full=since is None,
        server_time=now,
        contents=learner_out(db, changed_contents),
        content_ids=sorted(ids, key=str),
        paths=paths,
        path_ids=sorted(path_ids, key=str),
        progress=[ProgressOut.model_validate(p) for p in db.scalars(progress_q)],
        notes=[NoteOut.model_validate(n) for n in db.scalars(notes_q)],
    )
