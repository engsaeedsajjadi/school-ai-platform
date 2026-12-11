"""Rubrics and grades (phase 6).

Who: inside one school, staff with assessment.manage handle everything; a teacher with
assessment.author works only on their own teacher assignments, may use any rubric of the
school and edits only the rubrics they wrote.

Grades are only written by `write_grades`, called from the grading endpoints with the
person doing it. Every change is appended to grade_events with the reason, and audited.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics.models import TeacherAssignment
from school_api.modules.audit import service as audit
from school_api.modules.grading.models import (
    Grade,
    GradeCriterionScore,
    GradeEvent,
    Rubric,
    RubricCriterion,
)
from school_api.modules.grading.schemas import (
    CriterionIn,
    CriterionOut,
    CriterionScoreIn,
    CriterionScoreOut,
    GradeOut,
    RubricCreate,
    RubricOut,
    RubricUpdate,
)
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School


def invalid(message: str, field: str | None = None) -> AppError:
    return AppError(422, "validation_error", message, {"field": field} if field else None)


def now() -> datetime:
    return datetime.now(UTC)


def stale() -> AppError:
    return AppError(409, "conflict", "Someone else changed this; reload and try again")


@dataclass(frozen=True)
class Actor:
    """The caller inside one school's assessment work."""

    access: TenantAccess
    school: School
    manager: bool  # assessment.manage covers this school
    teacher_assignment_ids: frozenset[uuid.UUID]  # own teacher assignments here (authors)

    @property
    def user_id(self) -> uuid.UUID:
        return self.access.principal.user.id

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.school.tenant_id

    def audit(
        self, db: Session, action: str, target_type: str, target_id: uuid.UUID, **kw: object
    ) -> None:
        audit.record(
            db,
            action,
            "success",
            actor_user_id=self.user_id,
            tenant_id=self.tenant_id,
            target_type=target_type,
            target_id=target_id,
            details={"school_id": str(self.school.id), **{k: str(v) for k, v in kw.items()}},
        )


def actor(db: Session, access: TenantAccess, school_id: uuid.UUID) -> Actor:
    """403 without either assessment permission; 404 when the school is out of scope."""
    perms = access.permissions
    if Permission.ASSESSMENT_MANAGE not in perms and Permission.ASSESSMENT_AUTHOR not in perms:
        raise forbidden()
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None:
        raise not_found("school")
    manager = access.has_in_school(Permission.ASSESSMENT_MANAGE, school.id)
    if not manager and not access.has_in_school(Permission.ASSESSMENT_AUTHOR, school.id):
        raise not_found("school")
    own: frozenset[uuid.UUID] = frozenset()
    if not manager:
        own = frozenset(
            db.scalars(
                select(TeacherAssignment.id).where(
                    TeacherAssignment.tenant_id == school.tenant_id,
                    TeacherAssignment.school_id == school.id,
                    TeacherAssignment.teacher_user_id == access.principal.user.id,
                )
            ).all()
        )
    return Actor(access, school, manager, own)


# --- Rubrics --------------------------------------------------------------------------------


def _criteria(
    db: Session, rubric_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[RubricCriterion]]:
    out: dict[uuid.UUID, list[RubricCriterion]] = {r: [] for r in rubric_ids}
    if not rubric_ids:
        return out
    for c in db.scalars(
        select(RubricCriterion)
        .where(RubricCriterion.rubric_id.in_(rubric_ids))
        .order_by(RubricCriterion.rubric_id, RubricCriterion.position)
    ):
        out[c.rubric_id].append(c)
    return out


def criteria_of(db: Session, rubric_id: uuid.UUID) -> list[RubricCriterion]:
    return _criteria(db, [rubric_id])[rubric_id]


def rubric_in_use(db: Session, rubric_id: uuid.UUID) -> bool:
    # Imported here: assignments import this module.
    from school_api.modules.assignments.models import Assignment

    return bool(
        db.scalar(select(exists().where(Assignment.rubric_id == rubric_id)))
        or db.scalar(select(exists().where(Grade.rubric_id == rubric_id)))
    )


def rubric_out(
    db: Session, row: Rubric, criteria: list[RubricCriterion] | None = None
) -> RubricOut:
    crit = criteria if criteria is not None else _criteria(db, [row.id])[row.id]
    return RubricOut(
        id=row.id,
        school_id=row.school_id,
        title=row.title,
        description=row.description,
        archived=row.archived,
        created_by_user_id=row.created_by_user_id,
        in_use=rubric_in_use(db, row.id),
        max_points=sum((c.max_points for c in crit), Decimal(0)),
        criteria=[CriterionOut.model_validate(c) for c in crit],
        row_version=row.row_version,
    )


def list_rubrics(db: Session, act: Actor) -> list[RubricOut]:
    rows = list(
        db.scalars(
            select(Rubric)
            .where(Rubric.tenant_id == act.tenant_id, Rubric.school_id == act.school.id)
            .order_by(Rubric.archived, Rubric.title)
        ).all()
    )
    crit = _criteria(db, [r.id for r in rows])
    return [rubric_out(db, r, crit[r.id]) for r in rows]


def get_rubric(db: Session, act: Actor, rubric_id: uuid.UUID) -> Rubric:
    row = db.scalar(
        select(Rubric).where(
            Rubric.tenant_id == act.tenant_id,
            Rubric.school_id == act.school.id,
            Rubric.id == rubric_id,
        )
    )
    if row is None:
        raise not_found("rubric")
    return row


def _editable_rubric(db: Session, act: Actor, rubric_id: uuid.UUID) -> Rubric:
    row = get_rubric(db, act, rubric_id)
    if not act.manager and row.created_by_user_id != act.user_id:
        raise not_found("rubric")
    return row


def _set_criteria(db: Session, row: Rubric, items: list[CriterionIn]) -> None:
    db.execute(delete(RubricCriterion).where(RubricCriterion.rubric_id == row.id))
    db.flush()
    for pos, item in enumerate(items, start=1):
        db.add(
            RubricCriterion(
                tenant_id=row.tenant_id,
                school_id=row.school_id,
                rubric_id=row.id,
                position=pos,
                title=item.title,
                description=item.description,
                max_points=item.max_points,
            )
        )
    db.flush()


def create_rubric(db: Session, act: Actor, body: RubricCreate) -> Rubric:
    row = Rubric(
        tenant_id=act.tenant_id,
        school_id=act.school.id,
        title=body.title,
        description=body.description,
        created_by_user_id=act.user_id,
    )
    db.add(row)
    db.flush()
    _set_criteria(db, row, body.criteria)
    return row


def update_rubric(db: Session, act: Actor, rubric_id: uuid.UUID, body: RubricUpdate) -> Rubric:
    row = _editable_rubric(db, act, rubric_id)
    if body.row_version is not None and body.row_version != row.row_version:
        raise stale()
    fields = body.model_dump(exclude_unset=True, exclude={"row_version", "criteria"})
    if "title" in fields and fields["title"] is None:
        raise invalid("A rubric needs a title", "title")
    for key, value in fields.items():
        setattr(row, key, value)
    if body.criteria is not None:
        if rubric_in_use(db, row.id):
            raise AppError(
                409,
                "rubric_in_use",
                "Work already uses this rubric; copy it to change its criteria",
            )
        _set_criteria(db, row, body.criteria)
    row.updated_at = now()
    row.row_version += 1
    db.flush()
    return row


def delete_rubric(db: Session, act: Actor, rubric_id: uuid.UUID) -> Rubric:
    row = _editable_rubric(db, act, rubric_id)
    if rubric_in_use(db, row.id):
        raise AppError(409, "rubric_in_use", "Work uses this rubric; archive it instead")
    db.delete(row)
    db.flush()
    return row


def usable_rubric(
    db: Session, act: Actor, rubric_id: uuid.UUID
) -> tuple[Rubric, list[RubricCriterion]]:
    row = get_rubric(db, act, rubric_id)
    if row.archived:
        raise invalid("This rubric is archived", "rubric_id")
    return row, _criteria(db, [row.id])[row.id]


# --- Grades ---------------------------------------------------------------------------------


def grade_outs(db: Session, grades: Sequence[Grade]) -> list[GradeOut]:
    ids = [g.id for g in grades]
    scores: dict[uuid.UUID, list[GradeCriterionScore]] = {i: [] for i in ids}
    if ids:
        for s in db.scalars(
            select(GradeCriterionScore).where(GradeCriterionScore.grade_id.in_(ids))
        ):
            scores[s.grade_id].append(s)
    return [
        GradeOut(
            id=g.id,
            student_user_id=g.student_user_id,
            score=g.score,
            max_score=g.max_score,
            feedback=g.feedback,
            graded_by_user_id=g.graded_by_user_id,
            graded_at=g.graded_at,
            criteria=[CriterionScoreOut.model_validate(s) for s in scores[g.id]],
            row_version=g.row_version,
        )
        for g in grades
    ]


def score_from(
    max_score: Decimal,
    criteria: list[RubricCriterion] | None,
    score: Decimal | None,
    points: list[CriterionScoreIn],
) -> Decimal:
    """The score of a piece of work: a plain score, or the sum of a rubric's points."""
    if criteria is None:
        if points:
            raise invalid("This work has no rubric", "criteria")
        if score is None:
            raise invalid("Give a score", "score")
        if score > max_score:
            raise invalid(f"The score cannot be more than {max_score}", "score")
        return score
    by_id = {c.id: c for c in criteria}
    given = {p.criterion_id: p for p in points}
    if len(given) != len(points) or set(given) != set(by_id):
        raise invalid("Score every criterion of the rubric once", "criteria")
    for cid, p in given.items():
        if p.points > by_id[cid].max_points:
            raise invalid(
                f"«{by_id[cid].title}» allows at most {by_id[cid].max_points}", "criteria"
            )
    total = sum((p.points for p in points), Decimal(0))
    if score is not None and score != total:
        raise invalid("With a rubric the score is the sum of its criteria", "score")
    return total


def write_grades(
    db: Session,
    act: Actor,
    *,
    students: Sequence[uuid.UUID],
    assignment_id: uuid.UUID,
    submission_id: uuid.UUID | None,
    rubric_id: uuid.UUID | None,
    max_score: Decimal,
    score: Decimal,
    points: list[CriterionScoreIn],
    feedback: str | None,
    reason: str | None,
) -> list[Grade]:
    """Create or change each student's grade for one piece of work, with its history."""
    existing = {
        g.student_user_id: g
        for g in db.scalars(
            select(Grade)
            .where(Grade.assignment_id == assignment_id, Grade.student_user_id.in_(students))
            .with_for_update()
        )
    }
    changing = [
        g
        for g in existing.values()
        if g.score != score or (g.feedback or None) != (feedback or None)
    ]
    if changing and not reason:
        raise invalid("Say why the grade changes; it is kept in the grade's history", "reason")
    at = now()
    out: list[Grade] = []
    for student in students:
        g = existing.get(student)
        old_score, old_feedback = (g.score, g.feedback) if g is not None else (None, None)
        if g is None:
            g = Grade(
                tenant_id=act.tenant_id,
                school_id=act.school.id,
                student_user_id=student,
                source="assignment",
                assignment_id=assignment_id,
                submission_id=submission_id,
                rubric_id=rubric_id,
                score=score,
                max_score=max_score,
                feedback=feedback,
                graded_by_user_id=act.user_id,
                graded_at=at,
            )
            db.add(g)
            db.flush()
        else:
            same = g.score == score and (g.feedback or None) == (feedback or None)
            same_points = {
                s.criterion_id: s.points
                for s in db.scalars(
                    select(GradeCriterionScore).where(GradeCriterionScore.grade_id == g.id)
                )
            } == {p.criterion_id: p.points for p in points}
            if same and same_points:
                out.append(g)
                continue
            g.score, g.feedback, g.max_score = score, feedback, max_score
            g.submission_id = submission_id
            g.graded_by_user_id, g.graded_at = act.user_id, at
            g.row_version += 1
            db.execute(delete(GradeCriterionScore).where(GradeCriterionScore.grade_id == g.id))
        for p in points:
            db.add(
                GradeCriterionScore(
                    tenant_id=act.tenant_id,
                    school_id=act.school.id,
                    grade_id=g.id,
                    criterion_id=p.criterion_id,
                    points=p.points,
                    comment=p.comment,
                )
            )
        db.add(
            GradeEvent(
                tenant_id=act.tenant_id,
                school_id=act.school.id,
                grade_id=g.id,
                changed_by_user_id=act.user_id,
                old_score=old_score,
                new_score=score,
                old_feedback=old_feedback,
                new_feedback=feedback,
                reason=reason,
            )
        )
        act.audit(
            db,
            "grade.set" if old_score is None else "grade.changed",
            "grade",
            g.id,
            assignment_id=assignment_id,
            student_user_id=student,
            old_score=old_score if old_score is not None else "",
            new_score=score,
        )
        out.append(g)
    db.flush()
    return out


def grade_history(db: Session, grade_ids: Sequence[uuid.UUID]) -> list[GradeEvent]:
    if not grade_ids:
        return []
    return list(
        db.scalars(
            select(GradeEvent)
            .where(GradeEvent.grade_id.in_(grade_ids))
            .order_by(GradeEvent.created_at, GradeEvent.id)
        ).all()
    )


def assignment_grades(db: Session, assignment_id: uuid.UUID) -> list[Grade]:
    return list(db.scalars(select(Grade).where(Grade.assignment_id == assignment_id)).all())


def has_grades(db: Session, assignment_id: uuid.UUID) -> bool:
    return bool(db.scalar(select(exists().where(Grade.assignment_id == assignment_id))))
