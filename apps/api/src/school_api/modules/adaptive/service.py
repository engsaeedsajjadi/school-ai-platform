"""Adaptive learning (phase 10, ADR-0022).

`recompute()` rebuilds one learner's picture in one school from the evidence the school
already holds: exam answers whose results the learner can see and assignment grades, each
naming a curriculum unit; content time and completions; attendance. It writes the per-unit
mastery, the profile, the spaced-repetition items and the open recommendations, and is safe to
run again at any time (it takes a per-learner advisory lock and converges).

Who reads what (D-77):
- the learner: their own units, recommendations and reviews, never an intervention level;
- a teacher: learners of the classrooms they teach, limited to the subjects they teach there;
- staff with learning.insights.read: every learner of the school, and the quality report;
- a guardian: a plain-language summary without scores, through the parent portal's check.
"""

import logging
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

from sqlalchemy import and_, delete, exists, func, or_, select, text
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import AppError, not_found
from school_api.db.context import set_tenant
from school_api.modules.academics.models import Classroom, Enrollment, Subject, TeacherAssignment
from school_api.modules.adaptive import engine
from school_api.modules.adaptive.models import (
    LearnerMastery,
    LearnerProfile,
    LearningRecommendation,
    ReviewItem,
    ReviewLog,
    UnitPrerequisite,
)
from school_api.modules.adaptive.schemas import (
    ChildLearningOut,
    ClassInsightOut,
    ClassStudent,
    ClassSuggestion,
    ContentRef,
    CourseState,
    GroupRate,
    HardUnit,
    LearningOut,
    OutcomeRow,
    OverrideIn,
    OverrideOut,
    PrerequisitesOut,
    ProfileOut,
    QualityOut,
    RecommendationOut,
    ReviewOut,
    TeacherRecommendationIn,
    UnitState,
)
from school_api.modules.assignments.models import Assignment
from school_api.modules.attendance.models import AttendanceRecord
from school_api.modules.audit import service as audit
from school_api.modules.exams.models import Exam, ExamAnswer, ExamAttempt, ExamQuestion
from school_api.modules.grading.models import Grade
from school_api.modules.identity.models import User
from school_api.modules.jobs import service as jobs
from school_api.modules.jobs.models import BackgroundJob
from school_api.modules.lms.models import Content, ContentAudience, ContentProgress
from school_api.modules.notifications.service import Recipient, notify
from school_api.modules.planning.models import Course, CurriculumUnit
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School

logger = logging.getLogger(__name__)

RECOMPUTE = "adaptive.recompute"
STALE_AFTER = timedelta(hours=24)
MAX_RECS_PER_COURSE = 5
DISMISS_COOLDOWN = timedelta(days=30)
RETENTION_WINDOW = timedelta(days=90)
ATTENDANCE_WINDOW_DAYS = 30
CONTENTS_PER_REC = 3
MIN_GROUP = 5  # smaller groups are not reported in the quality report (privacy, noise)
SYNC_RECOMPUTE_LIMIT = 40  # a class view recomputes at most this many learners in the request
STALE_SWEEP_LIMIT = 500
OK = ("mastered", "developing")
LEVEL_RANK = {"insufficient_data": 0, "none": 0, "watch": 1, "support": 2}
KIND_PRIORITY = {
    "teacher": 0,
    "prerequisite": 1,
    "remedial": 2,
    "review": 3,
    "practice": 4,
    "next_content": 5,
}


def now() -> datetime:
    return datetime.now(UTC)


def _f(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _names(db: Session, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    clean = {i for i in ids if i is not None}
    if not clean:
        return {}
    return {
        k: v for k, v in db.execute(select(User.id, User.display_name).where(User.id.in_(clean)))
    }


# --- Scope: where a learner learns now ------------------------------------------------------


@dataclass(frozen=True)
class Scope:
    tenant_id: uuid.UUID
    school_id: uuid.UUID
    student_user_id: uuid.UUID
    classroom_id: uuid.UUID
    academic_year_id: uuid.UUID
    grade_level_id: uuid.UUID


def _scope_stmt(tenant_id: uuid.UUID, student: uuid.UUID):  # type: ignore[no-untyped-def]
    return (
        select(
            Enrollment.school_id, Classroom.id, Classroom.academic_year_id, Classroom.grade_level_id
        )
        .join(Classroom, Classroom.id == Enrollment.classroom_id)
        .where(
            Enrollment.tenant_id == tenant_id,
            Enrollment.student_user_id == student,
            Enrollment.status == "active",
        )
    )


def scopes(db: Session, tenant_id: uuid.UUID, student: uuid.UUID) -> list[Scope]:
    return [
        Scope(tenant_id, s, student, c, y, g)
        for s, c, y, g in db.execute(_scope_stmt(tenant_id, student)).all()
    ]


def scope_in(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID, student: uuid.UUID
) -> Scope | None:
    row = db.execute(
        _scope_stmt(tenant_id, student).where(Enrollment.school_id == school_id)
    ).first()
    return None if row is None else Scope(tenant_id, row[0], student, row[1], row[2], row[3])


@dataclass
class Syllabus:
    courses: list[Course]
    units: dict[uuid.UUID, CurriculumUnit]
    by_course: dict[uuid.UUID, list[CurriculumUnit]]
    subjects: dict[uuid.UUID, str]
    prerequisites: dict[uuid.UUID, list[uuid.UUID]]


def syllabus(db: Session, scope: Scope, subject_ids: set[uuid.UUID] | None = None) -> Syllabus:
    """The courses of the learner's year and grade (optionally only some subjects)."""
    stmt = select(Course).where(
        Course.tenant_id == scope.tenant_id,
        Course.school_id == scope.school_id,
        Course.academic_year_id == scope.academic_year_id,
        Course.grade_level_id == scope.grade_level_id,
    )
    if subject_ids is not None:
        stmt = stmt.where(Course.subject_id.in_(subject_ids or [uuid.UUID(int=0)]))
    courses = list(db.scalars(stmt.order_by(Course.title)).all())
    ids = [c.id for c in courses]
    units = (
        list(
            db.scalars(
                select(CurriculumUnit)
                .where(CurriculumUnit.course_id.in_(ids))
                .order_by(CurriculumUnit.course_id, CurriculumUnit.position)
            ).all()
        )
        if ids
        else []
    )
    by_course: dict[uuid.UUID, list[CurriculumUnit]] = defaultdict(list)
    for u in units:
        by_course[u.course_id].append(u)
    subjects = (
        dict(
            db.execute(
                select(Subject.id, Subject.name).where(
                    Subject.id.in_({c.subject_id for c in courses})
                )
            ).all()
        )
        if courses
        else {}
    )
    return Syllabus(
        courses,
        {u.id: u for u in units},
        dict(by_course),
        {k: v for k, v in subjects.items()},
        prerequisites_of(db, [u.id for u in units]),
    )


def prerequisites_of(
    db: Session, unit_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    out: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    if not unit_ids:
        return {}
    for u, p in db.execute(
        select(UnitPrerequisite.unit_id, UnitPrerequisite.prerequisite_unit_id).where(
            UnitPrerequisite.unit_id.in_(unit_ids)
        )
    ):
        out[u].append(p)
    return dict(out)


# --- Evidence -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Sourced:
    evidence: engine.Evidence
    source: tuple[str, uuid.UUID]  # ("exam", attempt id) or ("assignment", grade id)


def exam_evidence(
    db: Session, scope: Scope, unit_ids: Sequence[uuid.UUID], at: datetime
) -> list[Sourced]:
    """Answers of graded attempts whose results the learner may see (a hidden score must not
    leak through a mastery estimate), on questions that name a unit."""
    from school_api.modules.exams.service import final_points, results_visible

    if not unit_ids:
        return []
    rows = db.execute(
        select(ExamAnswer, ExamQuestion, ExamAttempt, Exam)
        .join(ExamQuestion, ExamQuestion.id == ExamAnswer.exam_question_id)
        .join(ExamAttempt, ExamAttempt.id == ExamAnswer.attempt_id)
        .join(Exam, Exam.id == ExamAttempt.exam_id)
        .where(
            ExamAttempt.tenant_id == scope.tenant_id,
            ExamAttempt.school_id == scope.school_id,
            ExamAttempt.student_user_id == scope.student_user_id,
            ExamAttempt.status == "graded",
            ExamQuestion.unit_id.in_(unit_ids),
        )
    ).all()
    out: list[Sourced] = []
    for ans, q, att, e in rows:
        if not results_visible(e, att, at) or q.unit_id is None or q.points <= 0:
            continue
        pts = final_points(ans)
        if pts is None:
            continue
        out.append(
            Sourced(
                engine.Evidence(
                    q.unit_id,
                    float(pts / q.points),
                    engine.DIFFICULTY_WEIGHT.get(q.difficulty, 1.0),
                    att.submitted_at or att.started_at,
                    tuple(q.tags or ()),
                    "exam",
                ),
                ("exam", att.id),
            )
        )
    return out


def assignment_evidence(db: Session, scope: Scope, unit_ids: Sequence[uuid.UUID]) -> list[Sourced]:
    if not unit_ids:
        return []
    rows = db.execute(
        select(Grade, Assignment.unit_id)
        .join(Assignment, Assignment.id == Grade.assignment_id)
        .where(
            Grade.tenant_id == scope.tenant_id,
            Grade.school_id == scope.school_id,
            Grade.student_user_id == scope.student_user_id,
            Assignment.unit_id.in_(unit_ids),
        )
    ).all()
    out: list[Sourced] = []
    for g, unit_id in rows:
        if unit_id is None or g.max_score <= 0:
            continue
        out.append(
            Sourced(
                engine.Evidence(
                    unit_id,
                    float(g.score / g.max_score),
                    engine.ASSIGNMENT_WEIGHT,
                    g.graded_at,
                    (),
                    "assignment",
                ),
                ("assignment", g.id),
            )
        )
    return out


def _content_time(db: Session, scope: Scope, unit_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not unit_ids:
        return {}
    rows = db.execute(
        select(Content.unit_id, func.coalesce(func.sum(ContentProgress.time_spent_seconds), 0))
        .join(ContentProgress, ContentProgress.content_id == Content.id)
        .where(
            ContentProgress.user_id == scope.student_user_id,
            Content.school_id == scope.school_id,
            Content.unit_id.in_(unit_ids),
        )
        .group_by(Content.unit_id)
    ).all()
    return {u: int(t) for u, t in rows if u is not None}


def _contents_completed(db: Session, scope: Scope) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(ContentProgress)
            .join(Content, Content.id == ContentProgress.content_id)
            .where(
                ContentProgress.user_id == scope.student_user_id,
                Content.school_id == scope.school_id,
                ContentProgress.completed_at.is_not(None),
            )
        )
        or 0
    )


def attendance_rate(db: Session, scope: Scope, today: date) -> float | None:
    """(present + late) / (present + late + absent) over the last 30 days; excused days do
    not count either way. None without records."""
    since = today - timedelta(days=ATTENDANCE_WINDOW_DAYS)
    counts = dict(
        db.execute(
            select(AttendanceRecord.status, func.count())
            .where(
                AttendanceRecord.tenant_id == scope.tenant_id,
                AttendanceRecord.school_id == scope.school_id,
                AttendanceRecord.student_user_id == scope.student_user_id,
                AttendanceRecord.on_date >= since,
            )
            .group_by(AttendanceRecord.status)
        ).all()
    )
    came = int(counts.get("present", 0)) + int(counts.get("late", 0))
    total = came + int(counts.get("absent", 0))
    return None if total == 0 else came / total


def _unit_contents(
    db: Session, scope: Scope, unit_ids: Iterable[uuid.UUID], at: datetime
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """Published content of each unit that the learner's classroom may open, required first."""
    ids = list(unit_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(Content.id, Content.unit_id)
        .where(
            Content.tenant_id == scope.tenant_id,
            Content.school_id == scope.school_id,
            Content.unit_id.in_(ids),
            Content.status == "published",
            or_(Content.available_from.is_(None), Content.available_from <= at),
            or_(Content.available_until.is_(None), Content.available_until > at),
            or_(Content.kind == "lesson", Content.current_version_id.is_not(None)),
            exists().where(
                ContentAudience.content_id == Content.id,
                ContentAudience.classroom_id == scope.classroom_id,
            ),
        )
        .order_by(Content.required.desc(), Content.title)
    ).all()
    out: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for cid, uid in rows:
        if uid is not None and len(out[uid]) < CONTENTS_PER_REC:
            out[uid].append(cid)
    return dict(out)


# --- Recompute ------------------------------------------------------------------------------


def _lock(db: Session, school_id: uuid.UUID, student: uuid.UUID) -> None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"adaptive:{school_id}:{student}"},
    )


def recompute(db: Session, school: School, student: uuid.UUID) -> LearnerProfile | None:
    """Rebuild one learner's mastery, profile, reviews and recommendations in one school.
    None when the learner has no active enrollment there (nothing is written)."""
    scope = scope_in(db, school.tenant_id, school.id, student)
    if scope is None:
        return None
    _lock(db, school.id, student)
    at = now()
    syl = syllabus(db, scope)
    unit_ids = list(syl.units)
    sourced = exam_evidence(db, scope, unit_ids, at) + assignment_evidence(db, scope, unit_ids)
    by_unit: dict[uuid.UUID, list[engine.Evidence]] = defaultdict(list)
    sources: dict[uuid.UUID, set[tuple[str, uuid.UUID]]] = defaultdict(set)
    for s in sourced:
        uid = cast(uuid.UUID, s.evidence.unit_id)
        by_unit[uid].append(s.evidence)
        sources[uid].add(s.source)
    estimates = {u: engine.estimate(by_unit.get(u, []), at) for u in unit_ids}
    times = _content_time(db, scope, unit_ids)

    # Per-unit mastery.
    rows = {
        m.unit_id: m
        for m in db.scalars(
            select(LearnerMastery).where(
                LearnerMastery.school_id == school.id, LearnerMastery.student_user_id == student
            )
        )
    }
    for u in unit_ids:
        e = estimates[u]
        m = rows.get(u)
        if m is None:
            m = LearnerMastery(
                tenant_id=school.tenant_id,
                school_id=school.id,
                student_user_id=student,
                unit_id=u,
                course_id=syl.units[u].course_id,
            )
            db.add(m)
            rows[u] = m
        m.course_id = syl.units[u].course_id
        m.status = e.status
        m.mastery = engine.fraction(e.mastery)
        m.confidence = engine.fraction(e.confidence)
        m.evidence_count = e.count
        m.effective_evidence = Decimal(str(round(e.effective, 2)))
        m.attempts = len(sources.get(u, ()))
        m.time_spent_seconds = times.get(u, 0)
        m.last_evidence_at = e.last_at
        if e.status == "mastered" and m.first_mastered_at is None:
            m.first_mastered_at = at
        m.computed_at = at
    db.flush()

    items = _sync_reviews(db, scope, estimates, by_unit, rows, at)
    profile = _profile(db, scope, estimates, [s.evidence for s in sourced], rows, at)
    _recommend(db, scope, syl, estimates, items, at)
    db.flush()
    return profile


def _sync_reviews(
    db: Session,
    scope: Scope,
    estimates: dict[uuid.UUID, engine.Estimate],
    by_unit: dict[uuid.UUID, list[engine.Evidence]],
    mastery: dict[uuid.UUID, LearnerMastery],
    at: datetime,
) -> dict[uuid.UUID, ReviewItem]:
    """A unit enters spaced repetition the first time it is mastered. Graded work on it that
    went badly after the last review (or after it entered) counts as forgetting."""
    items = {
        r.unit_id: r
        for r in db.scalars(
            select(ReviewItem).where(
                ReviewItem.school_id == scope.school_id,
                ReviewItem.student_user_id == scope.student_user_id,
            )
        )
    }
    for u, m in mastery.items():
        if u not in estimates:
            continue
        item = items.get(u)
        if item is None:
            if m.first_mastered_at is None:
                continue
            s = engine.first_schedule()
            item = ReviewItem(
                tenant_id=scope.tenant_id,
                school_id=scope.school_id,
                student_user_id=scope.student_user_id,
                unit_id=u,
                state=s.state,
                ease=Decimal(str(s.ease)),
                interval_days=s.interval_days,
                repetitions=s.repetitions,
                lapses=s.lapses,
                due_at=at + timedelta(days=s.interval_days),
                updated_at=at,
            )
            db.add(item)
            items[u] = item
            continue
        since = item.updated_at or item.created_at
        forgot = [
            e
            for e in by_unit.get(u, [])
            if since is not None and e.at > since and e.fraction < engine.MISTAKE_FRACTION
        ]
        if forgot:
            before = item.interval_days
            s = engine.lapse(_schedule(item))
            _apply(item, s, at)
            item.due_at = at + timedelta(days=s.interval_days)
            db.add(
                ReviewLog(
                    tenant_id=scope.tenant_id,
                    school_id=scope.school_id,
                    review_item_id=item.id,
                    student_user_id=scope.student_user_id,
                    rating="evidence_lapse",
                    interval_before=before,
                    interval_after=s.interval_days,
                    ease_after=item.ease,
                )
            )
    db.flush()
    return items


def _schedule(item: ReviewItem) -> engine.Schedule:
    return engine.Schedule(
        float(item.ease), item.interval_days, item.repetitions, item.lapses, item.state
    )


def _apply(item: ReviewItem, s: engine.Schedule, at: datetime) -> None:
    item.ease = Decimal(str(round(s.ease, 2)))
    item.interval_days = s.interval_days
    item.repetitions = s.repetitions
    item.lapses = s.lapses
    item.state = s.state
    item.updated_at = at


def _retention(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID, student: uuid.UUID | None, at: datetime
) -> tuple[float | None, int]:
    """Share of reviews in the last 90 days that were remembered, and the reviews of the last
    30 days. Forgetting shown by graded work counts as not remembered."""
    stmt = select(ReviewLog.rating, ReviewLog.created_at).where(
        ReviewLog.tenant_id == tenant_id,
        ReviewLog.school_id == school_id,
        ReviewLog.created_at >= at - RETENTION_WINDOW,
    )
    if student is not None:
        stmt = stmt.where(ReviewLog.student_user_id == student)
    rows = db.execute(stmt).all()
    if not rows:
        return None, 0
    kept = sum(1 for r, _ in rows if r in ("hard", "good", "easy"))
    recent = sum(1 for r, c in rows if c >= at - timedelta(days=30) and r != "evidence_lapse")
    return kept / len(rows), recent


def _profile(
    db: Session,
    scope: Scope,
    estimates: dict[uuid.UUID, engine.Estimate],
    evidence: list[engine.Evidence],
    mastery: dict[uuid.UUID, LearnerMastery],
    at: datetime,
) -> LearnerProfile:
    p = db.scalar(
        select(LearnerProfile).where(
            LearnerProfile.school_id == scope.school_id,
            LearnerProfile.student_user_id == scope.student_user_id,
        )
    )
    if p is None:
        p = LearnerProfile(
            tenant_id=scope.tenant_id,
            school_id=scope.school_id,
            student_user_id=scope.student_user_id,
        )
    t = engine.trend(evidence, at)
    rate = attendance_rate(db, scope, at.date())
    total = sum(e.effective for e in estimates.values())
    level = engine.intervention(cast(dict[object, engine.Estimate], estimates), t, rate, total)
    retention, reviews = _retention(db, scope.tenant_id, scope.school_id, scope.student_user_id, at)
    p.recurring_mistakes = engine.recurring_mistakes([e for e in evidence if e.kind == "exam"])
    p.recent_mean = None if t.recent is None else engine.fraction(t.recent)
    p.previous_mean = None if t.previous is None else engine.fraction(t.previous)
    p.declining = t.declining
    p.units_mastered_30d = sum(
        1
        for u, m in mastery.items()
        if u in estimates
        and m.first_mastered_at is not None
        and m.first_mastered_at >= at - timedelta(days=30)
    )
    p.review_retention = None if retention is None else engine.fraction(retention)
    p.reviews_30d = reviews
    p.attendance_rate_30d = None if rate is None else engine.fraction(rate)
    p.contents_completed = _contents_completed(db, scope)
    p.evidence_count = len(evidence)
    p.intervention = level.level
    p.intervention_reasons = level.reasons
    p.computed_at = at
    db.add(p)  # only now: the queries above autoflush, and the row must be whole
    db.flush()
    return p


@dataclass
class Want:
    kind: str
    unit_id: uuid.UUID
    course_id: uuid.UUID
    reason_code: str
    params: dict[str, Any]
    confidence: float
    mastery: float | None
    difficulty: str | None = None
    prerequisite_unit_id: uuid.UUID | None = None


def plan(
    syl: Syllabus,
    estimates: dict[uuid.UUID, engine.Estimate],
    due_units: set[uuid.UUID],
) -> list[Want]:
    """What to suggest, per course, most pressing first and at most five. Only confident
    judgements become suggestions; a unit with little evidence gets none (no guessing)."""
    out: list[Want] = []
    for course in syl.courses:
        cu = syl.by_course.get(course.id, [])
        wants: dict[tuple[uuid.UUID, str], Want] = {}

        def add(w: Want, wants: dict[tuple[uuid.UUID, str], Want] = wants) -> None:
            key = (w.unit_id, w.kind)
            if key in wants:
                prev = wants[key]
                for_units = list(prev.params.get("for_unit_ids", []))
                for x in w.params.get("for_unit_ids", []):
                    if x not in for_units:
                        for_units.append(x)
                if for_units:
                    prev.params["for_unit_ids"] = for_units
                prev.confidence = max(prev.confidence, w.confidence)
                return
            wants[key] = w

        for u in cu:
            e = estimates.get(u.id)
            if e is None:
                continue
            if e.status == "learning" and e.confidence >= engine.MIN_CONFIDENT:
                gaps = [
                    p
                    for p in syl.prerequisites.get(u.id, [])
                    if p in estimates and estimates[p].status not in OK
                ]
                for p in gaps:
                    pe = estimates[p]
                    add(
                        Want(
                            "prerequisite",
                            p,
                            syl.units[p].course_id,
                            "prerequisite_gap",
                            {"for_unit_ids": [str(u.id)]},
                            e.confidence,
                            pe.mastery if pe.count else None,
                            "easy",
                            None,
                        )
                    )
                if not gaps:
                    add(
                        Want(
                            "remedial",
                            u.id,
                            course.id,
                            "low_mastery",
                            {"mastery": round(e.mastery, 3)},
                            e.confidence,
                            e.mastery,
                            engine.practice_difficulty(e.mastery),
                        )
                    )
            elif e.status == "developing" and e.confidence >= engine.MIN_CONFIDENT:
                add(
                    Want(
                        "practice",
                        u.id,
                        course.id,
                        "almost_mastered",
                        {"mastery": round(e.mastery, 3)},
                        e.confidence,
                        e.mastery,
                        engine.practice_difficulty(e.mastery),
                    )
                )
            if u.id in due_units:
                add(
                    Want(
                        "review",
                        u.id,
                        course.id,
                        "review_due",
                        {},
                        e.confidence,
                        e.mastery if e.count else None,
                    )
                )
        nxt = _next_unit(syl, cu, estimates)
        if nxt is not None:
            add(nxt)
        ranked = sorted(wants.values(), key=lambda w: (KIND_PRIORITY[w.kind], -w.confidence))
        out.extend(ranked[:MAX_RECS_PER_COURSE])
    return out


def _next_unit(
    syl: Syllabus, cu: list[CurriculumUnit], estimates: dict[uuid.UUID, engine.Estimate]
) -> Want | None:
    """Where to go next in a course. With no work yet, its first unit whose prerequisites are
    met (the starting point); otherwise the first unit not started after the last unit with
    evidence, once that unit is at least developing and the new unit's prerequisites are."""
    if not cu:
        return None

    def ready(u: CurriculumUnit) -> bool:
        return all(
            p not in estimates or estimates[p].status in OK for p in syl.prerequisites.get(u.id, [])
        )

    started = [u for u in cu if estimates[u.id].count > 0]
    if not started:
        first = next((u for u in cu if ready(u)), None)
        if first is None:
            return None
        return Want("next_content", first.id, first.course_id, "start_course", {}, 0.0, None)
    last = started[-1]
    le = estimates[last.id]
    if le.status not in OK or le.confidence < engine.MIN_CONFIDENT:
        return None
    for u in cu:
        if u.position > last.position and estimates[u.id].count == 0 and ready(u):
            return Want(
                "next_content",
                u.id,
                u.course_id,
                "next_in_course",
                {"after_unit_id": str(last.id)},
                le.confidence,
                None,
            )
    return None


def _recommend(
    db: Session,
    scope: Scope,
    syl: Syllabus,
    estimates: dict[uuid.UUID, engine.Estimate],
    items: dict[uuid.UUID, ReviewItem],
    at: datetime,
) -> None:
    due = {u for u, i in items.items() if i.due_at <= at}
    wants = plan(syl, estimates, due)
    contents = _unit_contents(db, scope, {w.unit_id for w in wants}, at)
    mine = list(
        db.scalars(
            select(LearningRecommendation).where(
                LearningRecommendation.school_id == scope.school_id,
                LearningRecommendation.student_user_id == scope.student_user_id,
                or_(
                    LearningRecommendation.status == "open",
                    and_(
                        LearningRecommendation.status.in_(("dismissed", "overridden")),
                        LearningRecommendation.decided_at >= at - DISMISS_COOLDOWN,
                    ),
                ),
            )
        ).all()
    )
    open_ = {(r.unit_id, r.kind): r for r in mine if r.status == "open" and r.kind != "teacher"}
    cooling = {(r.unit_id, r.kind) for r in mine if r.status != "open"}
    wanted: set[tuple[uuid.UUID, str]] = set()
    for w in wants:
        key = (w.unit_id, w.kind)
        action: dict[str, Any] = {"contents": [str(c) for c in contents.get(w.unit_id, [])]}
        if w.difficulty:
            action["difficulty"] = w.difficulty
        r = open_.get(key)
        if r is None:
            if key in cooling:
                continue
            r = LearningRecommendation(
                tenant_id=scope.tenant_id,
                school_id=scope.school_id,
                student_user_id=scope.student_user_id,
                unit_id=w.unit_id,
                course_id=w.course_id,
                kind=w.kind,
                status="open",
                mastery_at_creation=None if w.mastery is None else engine.fraction(w.mastery),
            )
            db.add(r)
        r.reason_code = w.reason_code
        r.reason_params = w.params
        r.action = action
        r.confidence = engine.fraction(min(max(w.confidence, 0.0), 1.0))
        r.updated_at = at
        wanted.add(key)
    for key, r in open_.items():
        if key in wanted:
            continue
        e = estimates.get(r.unit_id)
        reached = e is not None and (
            (r.kind in ("remedial", "prerequisite") and e.status in OK)
            or (r.kind == "practice" and e.status == "mastered")
            or (r.kind == "next_content" and e.count > 0)
            or (r.kind == "review" and r.unit_id in items and items[r.unit_id].due_at > at)
        )
        r.status = "done" if reached else "expired"
        r.decided_at = at if reached else None
        r.updated_at = at
    db.flush()


# --- Jobs: recompute later ------------------------------------------------------------------


def queue(
    db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID, students: Iterable[uuid.UUID]
) -> int:
    """Ask the worker to recompute these learners; one waiting job per learner is enough."""
    n = 0
    for student in dict.fromkeys(students):
        payload = {"school_id": str(school_id), "student_user_id": str(student)}
        waiting = db.scalar(
            select(BackgroundJob.id).where(
                BackgroundJob.tenant_id == tenant_id,
                BackgroundJob.kind == RECOMPUTE,
                BackgroundJob.status == "queued",
                BackgroundJob.payload == payload,
            )
        )
        if waiting is None:
            jobs.enqueue(db, tenant_id, RECOMPUTE, payload)
            n += 1
    return n


def _run(db: Session, payload: dict[str, Any]) -> None:
    school = db.get(School, uuid.UUID(payload["school_id"]))
    if school is None:
        return
    recompute(db, school, uuid.UUID(payload["student_user_id"]))


jobs.register(RECOMPUTE, jobs.JobHandler(_run))


def fresh_profile(
    db: Session, school: School, student: uuid.UUID, *, sync: bool = True
) -> LearnerProfile | None:
    """The learner's profile, rebuilt in this request when missing or stale (sync) or queued
    for the worker (not sync)."""
    p = db.scalar(
        select(LearnerProfile).where(
            LearnerProfile.school_id == school.id, LearnerProfile.student_user_id == student
        )
    )
    if p is not None and p.computed_at >= now() - STALE_AFTER:
        return p
    if sync or p is None:
        return recompute(db, school, student) or p
    queue(db, school.tenant_id, school.id, [student])
    return p


# --- Sweep: stale learners and review reminders ---------------------------------------------


def sweep_school(db: Session, school: School) -> int:
    """Called from the notification sweep. Queues stale learners and reminds learners of the
    units due for review today (once a day)."""
    at = now()
    stale = list(
        db.scalars(
            select(LearnerProfile.student_user_id)
            .where(
                LearnerProfile.school_id == school.id,
                LearnerProfile.computed_at < at - STALE_AFTER,
            )
            .limit(STALE_SWEEP_LIMIT)
        ).all()
    )
    queue(db, school.tenant_id, school.id, stale)
    return review_reminders(db, school, at)


def review_reminders(db: Session, school: School, at: datetime) -> int:
    rows = db.execute(
        select(ReviewItem.student_user_id, CurriculumUnit.title)
        .join(CurriculumUnit, CurriculumUnit.id == ReviewItem.unit_id)
        .where(
            ReviewItem.tenant_id == school.tenant_id,
            ReviewItem.school_id == school.id,
            ReviewItem.due_at <= at,
            exists().where(
                Enrollment.student_user_id == ReviewItem.student_user_id,
                Enrollment.school_id == school.id,
                Enrollment.status == "active",
            ),
        )
        .order_by(ReviewItem.student_user_id, ReviewItem.due_at)
    ).all()
    due: dict[uuid.UUID, list[str]] = defaultdict(list)
    for student, title in rows:
        due[student].append(title)
    day = at.astimezone(ZoneInfo(school.timezone)).date().isoformat()
    sent = 0
    for student, titles in due.items():
        shown = titles[:3]
        sent += len(
            notify(
                db,
                tenant_id=school.tenant_id,
                school_id=school.id,
                category="review_due",
                recipients=[Recipient(student)],
                params=lambda loc, n=len(titles), t=shown: {
                    "count": str(n),
                    "units": ("، " if loc == "fa" else ", ").join(t),
                },
                link=f"/t/{school.tenant_id}#my-learning",
                dedup_key=f"review_due:{student}:{day}",
            )
        )
    return sent


# --- Who may look ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Viewer:
    """Staff looking at learners of one school. `subjects_by_classroom` is None for staff with
    learning.insights.read; for a teacher, the subjects they teach in each classroom."""

    school: School
    user_id: uuid.UUID
    subjects_by_classroom: dict[uuid.UUID, set[uuid.UUID]] | None

    def subjects_for(self, classroom_id: uuid.UUID) -> set[uuid.UUID] | None:
        if self.subjects_by_classroom is None:
            return None
        return self.subjects_by_classroom.get(classroom_id, set())

    def sees_classroom(self, classroom_id: uuid.UUID) -> bool:
        return self.subjects_by_classroom is None or bool(
            self.subjects_by_classroom.get(classroom_id)
        )


def viewer(db: Session, access: TenantAccess, school_id: uuid.UUID) -> Viewer:
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None:
        raise not_found("school")
    uid = access.principal.user.id
    if access.has_in_school(Permission.LEARNING_INSIGHTS_READ, school_id):
        return Viewer(school, uid, None)
    taught: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for c, s in db.execute(
        select(TeacherAssignment.classroom_id, TeacherAssignment.subject_id).where(
            TeacherAssignment.tenant_id == access.tenant.id,
            TeacherAssignment.school_id == school_id,
            TeacherAssignment.teacher_user_id == uid,
        )
    ):
        taught[c].add(s)
    if not taught:
        raise not_found("school")
    return Viewer(school, uid, dict(taught))


def _learner_scope(db: Session, v: Viewer, student: uuid.UUID) -> Scope:
    scope = scope_in(db, v.school.tenant_id, v.school.id, student)
    if scope is None or not v.sees_classroom(scope.classroom_id):
        raise not_found("learner")
    return scope


# --- Building the views ---------------------------------------------------------------------


def _mastery_rows(
    db: Session, school_id: uuid.UUID, students: Sequence[uuid.UUID], unit_ids: Sequence[uuid.UUID]
) -> dict[tuple[uuid.UUID, uuid.UUID], LearnerMastery]:
    if not students or not unit_ids:
        return {}
    return {
        (m.student_user_id, m.unit_id): m
        for m in db.scalars(
            select(LearnerMastery).where(
                LearnerMastery.school_id == school_id,
                LearnerMastery.student_user_id.in_(students),
                LearnerMastery.unit_id.in_(unit_ids),
            )
        )
    }


def _unit_state(
    u: CurriculumUnit,
    m: LearnerMastery | None,
    prereqs: list[uuid.UUID],
    review: ReviewItem | None = None,
) -> UnitState:
    status = m.status if m is not None else "not_started"
    shown = status not in ("not_started", "insufficient_data")
    return UnitState(
        unit_id=u.id,
        title=u.title,
        position=u.position,
        status=status,
        mastery=_f(m.mastery) if (m is not None and shown) else None,
        confidence=float(m.confidence) if m is not None else 0.0,
        evidence_count=m.evidence_count if m is not None else 0,
        attempts=m.attempts if m is not None else 0,
        last_evidence_at=m.last_evidence_at if m is not None else None,
        review_due_at=review.due_at if review is not None else None,
        prerequisite_unit_ids=prereqs,
    )


def _contents(
    db: Session, ids: Iterable[uuid.UUID], student: uuid.UUID
) -> dict[uuid.UUID, ContentRef]:
    clean = list(dict.fromkeys(ids))
    if not clean:
        return {}
    done = set(
        db.scalars(
            select(ContentProgress.content_id).where(
                ContentProgress.user_id == student,
                ContentProgress.content_id.in_(clean),
                ContentProgress.completed_at.is_not(None),
            )
        )
    )
    return {
        c.id: ContentRef(id=c.id, title=c.title, kind=c.kind, completed=c.id in done)
        for c in db.scalars(
            select(Content).where(Content.id.in_(clean), Content.status == "published")
        )
    }


def _rec_out(
    db: Session,
    recs: Sequence[LearningRecommendation],
    units: dict[uuid.UUID, CurriculumUnit],
    course_titles: dict[uuid.UUID, str],
) -> list[RecommendationOut]:
    ids: list[uuid.UUID] = []
    for r in recs:
        ids.extend(uuid.UUID(c) for c in (r.action or {}).get("contents", []))
    by_student: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for r in recs:
        by_student[r.student_user_id].extend(
            uuid.UUID(c) for c in (r.action or {}).get("contents", [])
        )
    refs: dict[tuple[uuid.UUID, uuid.UUID], ContentRef] = {}
    for student, cids in by_student.items():
        for cid, ref in _contents(db, cids, student).items():
            refs[(student, cid)] = ref
    out: list[RecommendationOut] = []
    for r in sorted(recs, key=lambda x: (KIND_PRIORITY.get(x.kind, 9), -float(x.confidence))):
        u = units.get(r.unit_id)
        if u is None:
            continue
        params = r.reason_params or {}
        pre: str | None = None
        if r.kind == "prerequisite":
            fors = [
                units[uuid.UUID(x)].title
                for x in params.get("for_unit_ids", [])
                if uuid.UUID(x) in units
            ]
            pre = "، ".join(fors) or None
        out.append(
            RecommendationOut(
                id=r.id,
                student_user_id=r.student_user_id,
                kind=r.kind,
                unit_id=r.unit_id,
                unit_title=u.title,
                course_title=course_titles.get(r.course_id, ""),
                reason_code=r.reason_code,
                reason_params=params,
                difficulty=(r.action or {}).get("difficulty"),
                contents=[
                    refs[(r.student_user_id, uuid.UUID(c))]
                    for c in (r.action or {}).get("contents", [])
                    if (r.student_user_id, uuid.UUID(c)) in refs
                ],
                prerequisite_unit_title=pre,
                confidence=float(r.confidence),
                status=r.status,
                note=r.note,
                by_teacher=r.kind == "teacher",
                created_at=r.created_at,
                decided_at=r.decided_at,
            )
        )
    return out


def _override_out(p: LearnerProfile, names: dict[uuid.UUID, str]) -> OverrideOut | None:
    if p.override_level is None or p.override_by_user_id is None or p.override_at is None:
        return None
    return OverrideOut(
        level=p.override_level,
        note=p.override_note,
        by_name=names.get(p.override_by_user_id, ""),
        at=p.override_at,
    )


def effective_level(p: LearnerProfile) -> str:
    return p.override_level or p.intervention


def _profile_out(db: Session, p: LearnerProfile, staff: bool) -> ProfileOut:
    names = _names(db, [p.override_by_user_id]) if staff else {}
    return ProfileOut(
        intervention=effective_level(p) if staff else None,
        engine_intervention=p.intervention if staff else None,
        reasons=list(p.intervention_reasons or []) if staff else None,
        override=_override_out(p, names) if staff else None,
        recurring_mistakes=list(p.recurring_mistakes or []),
        recent_mean=_f(p.recent_mean),
        previous_mean=_f(p.previous_mean),
        declining=p.declining,
        units_mastered_30d=p.units_mastered_30d,
        review_retention=_f(p.review_retention),
        reviews_30d=p.reviews_30d,
        attendance_rate_30d=_f(p.attendance_rate_30d),
        contents_completed=p.contents_completed,
        evidence_count=p.evidence_count,
        computed_at=p.computed_at,
    )


def _review_out(
    items: Iterable[ReviewItem],
    units: dict[uuid.UUID, CurriculumUnit],
    titles: dict[uuid.UUID, str],
) -> list[ReviewOut]:
    return [
        ReviewOut(
            id=i.id,
            unit_id=i.unit_id,
            unit_title=units[i.unit_id].title,
            course_title=titles.get(units[i.unit_id].course_id, ""),
            due_at=i.due_at,
            interval_days=i.interval_days,
            repetitions=i.repetitions,
            lapses=i.lapses,
            state=i.state,
        )
        for i in sorted(items, key=lambda x: x.due_at)
        if i.unit_id in units
    ]


def learning_out(
    db: Session,
    scope: Scope,
    p: LearnerProfile,
    *,
    staff: bool,
    subject_ids: set[uuid.UUID] | None = None,
) -> LearningOut:
    syl = syllabus(db, scope, subject_ids)
    unit_ids = list(syl.units)
    rows = _mastery_rows(db, scope.school_id, [scope.student_user_id], unit_ids)
    items = [
        i
        for i in db.scalars(
            select(ReviewItem).where(
                ReviewItem.school_id == scope.school_id,
                ReviewItem.student_user_id == scope.student_user_id,
            )
        )
        if i.unit_id in syl.units
    ]
    by_unit_item = {i.unit_id: i for i in items}
    titles = {c.id: c.title for c in syl.courses}
    courses = [
        CourseState(
            course_id=c.id,
            title=c.title,
            subject_name=syl.subjects.get(c.subject_id, ""),
            units=[
                _unit_state(
                    u,
                    rows.get((scope.student_user_id, u.id)),
                    syl.prerequisites.get(u.id, []),
                    by_unit_item.get(u.id),
                )
                for u in syl.by_course.get(c.id, [])
            ],
        )
        for c in syl.courses
    ]
    recs = list(
        db.scalars(
            select(LearningRecommendation).where(
                LearningRecommendation.school_id == scope.school_id,
                LearningRecommendation.student_user_id == scope.student_user_id,
                LearningRecommendation.status == "open",
                LearningRecommendation.course_id.in_(
                    [c.id for c in syl.courses] or [uuid.UUID(int=0)]
                ),
            )
        ).all()
    )
    at = now()
    name = _names(db, [scope.student_user_id]).get(scope.student_user_id, "")
    return LearningOut(
        school_id=scope.school_id,
        student_user_id=scope.student_user_id,
        student_name=name,
        courses=courses,
        recommendations=_rec_out(db, recs, syl.units, titles),
        reviews_due=_review_out([i for i in items if i.due_at <= at], syl.units, titles),
        reviews_upcoming=_review_out(
            [i for i in items if at < i.due_at <= at + timedelta(days=14)], syl.units, titles
        ),
        profile=_profile_out(db, p, staff),
    )


# --- Learner --------------------------------------------------------------------------------


def my_learning(db: Session, access: TenantAccess) -> list[LearningOut]:
    """The caller's own learning picture in each school where they are enrolled."""
    me = access.principal.user.id
    out: list[LearningOut] = []
    for scope in scopes(db, access.tenant.id, me):
        school = db.get(School, scope.school_id)
        if school is None:
            continue
        p = fresh_profile(db, school, me)
        if p is not None:
            out.append(learning_out(db, scope, p, staff=False))
    return out


def review(db: Session, access: TenantAccess, item_id: uuid.UUID, rating: str) -> ReviewOut:
    """The learner says how well they remembered a unit; SM-2 sets the next review."""
    me = access.principal.user.id
    item = db.scalar(
        select(ReviewItem)
        .where(
            ReviewItem.tenant_id == access.tenant.id,
            ReviewItem.id == item_id,
            ReviewItem.student_user_id == me,
        )
        .with_for_update()
    )
    if item is None:
        raise not_found("review")
    at = now()
    if item.due_at > at:
        raise AppError(409, "review_not_due", "This unit is not due for review yet")
    before = item.interval_days
    s = engine.review(_schedule(item), rating)
    _apply(item, s, at)
    item.last_reviewed_at = at
    item.due_at = at + timedelta(days=s.interval_days)
    db.add(
        ReviewLog(
            tenant_id=item.tenant_id,
            school_id=item.school_id,
            review_item_id=item.id,
            student_user_id=me,
            rating=rating,
            interval_before=before,
            interval_after=s.interval_days,
            ease_after=item.ease,
        )
    )
    for r in db.scalars(
        select(LearningRecommendation).where(
            LearningRecommendation.school_id == item.school_id,
            LearningRecommendation.student_user_id == me,
            LearningRecommendation.unit_id == item.unit_id,
            LearningRecommendation.kind == "review",
            LearningRecommendation.status == "open",
        )
    ):
        r.status, r.decided_at, r.decided_by_user_id, r.updated_at = "done", at, me, at
    db.flush()
    unit = db.get(CurriculumUnit, item.unit_id)
    if unit is None:
        raise not_found("unit")
    course = db.get(Course, unit.course_id)
    return _review_out([item], {unit.id: unit}, {unit.course_id: course.title if course else ""})[0]


# --- Staff ----------------------------------------------------------------------------------


def learner_learning(
    db: Session, access: TenantAccess, school_id: uuid.UUID, student: uuid.UUID
) -> LearningOut:
    v = viewer(db, access, school_id)
    scope = _learner_scope(db, v, student)
    p = fresh_profile(db, v.school, student)
    if p is None:
        raise not_found("learner")
    audit.record(
        db,
        "learning.learner_viewed",
        "success",
        actor_user_id=v.user_id,
        tenant_id=v.school.tenant_id,
        target_type="user",
        target_id=student,
    )
    return learning_out(db, scope, p, staff=True, subject_ids=v.subjects_for(scope.classroom_id))


def class_insight(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID,
    classroom_id: uuid.UUID,
    subject_id: uuid.UUID,
) -> ClassInsightOut:
    v = viewer(db, access, school_id)
    room = db.scalar(
        select(Classroom).where(Classroom.school_id == school_id, Classroom.id == classroom_id)
    )
    subjects = v.subjects_for(classroom_id)
    if room is None or (subjects is not None and subject_id not in subjects):
        raise not_found("classroom")
    subject = db.scalar(
        select(Subject).where(Subject.school_id == school_id, Subject.id == subject_id)
    )
    if subject is None:
        raise not_found("subject")
    course = db.scalar(
        select(Course).where(
            Course.school_id == school_id,
            Course.academic_year_id == room.academic_year_id,
            Course.grade_level_id == room.grade_level_id,
            Course.subject_id == subject_id,
        )
    )
    students = list(
        db.scalars(
            select(Enrollment.student_user_id).where(
                Enrollment.school_id == school_id,
                Enrollment.classroom_id == classroom_id,
                Enrollment.status == "active",
            )
        ).all()
    )
    profiles = {
        p.student_user_id: p
        for p in db.scalars(
            select(LearnerProfile).where(
                LearnerProfile.school_id == school_id,
                LearnerProfile.student_user_id.in_(students or [uuid.UUID(int=0)]),
            )
        )
    }
    budget = SYNC_RECOMPUTE_LIMIT
    for s in students:
        p = profiles.get(s)
        if p is None and budget > 0:
            budget -= 1
            made = recompute(db, v.school, s)
            if made is not None:
                profiles[s] = made
        elif p is None or p.computed_at < now() - STALE_AFTER:
            queue(db, v.school.tenant_id, school_id, [s])
    units = (
        list(
            db.scalars(
                select(CurriculumUnit)
                .where(CurriculumUnit.course_id == course.id)
                .order_by(CurriculumUnit.position)
            ).all()
        )
        if course is not None
        else []
    )
    prereqs = prerequisites_of(db, [u.id for u in units])
    rows = _mastery_rows(db, school_id, students, [u.id for u in units])
    names = _names(db, [*students, *(p.override_by_user_id for p in profiles.values())])
    open_counts: dict[uuid.UUID, int] = defaultdict(int)
    if course is not None and students:
        for s, n in db.execute(
            select(LearningRecommendation.student_user_id, func.count())
            .where(
                LearningRecommendation.school_id == school_id,
                LearningRecommendation.course_id == course.id,
                LearningRecommendation.student_user_id.in_(students),
                LearningRecommendation.status == "open",
            )
            .group_by(LearningRecommendation.student_user_id)
        ):
            open_counts[s] = int(n)
    out_students: list[ClassStudent] = []
    for s in sorted(students, key=lambda x: names.get(x, "")):
        p = profiles.get(s)
        out_students.append(
            ClassStudent(
                student_user_id=s,
                name=names.get(s, ""),
                units={
                    str(u.id): _unit_state(u, rows.get((s, u.id)), prereqs.get(u.id, []))
                    for u in units
                },
                intervention=effective_level(p) if p else "insufficient_data",
                engine_intervention=p.intervention if p else "insufficient_data",
                reasons=list(p.intervention_reasons or []) if p else [],
                override=_override_out(p, names) if p else None,
                declining=p.declining if p else False,
                open_recommendations=open_counts.get(s, 0),
            )
        )
    hard: list[HardUnit] = []
    suggestions: list[ClassSuggestion] = []
    contents_by_unit: dict[uuid.UUID, list[ContentRef]] = {}
    if units:
        scope = Scope(
            v.school.tenant_id,
            school_id,
            uuid.UUID(int=0),
            classroom_id,
            room.academic_year_id,
            room.grade_level_id,
        )
        ids = _unit_contents(db, scope, [u.id for u in units], now())
        refs = _contents(db, [c for cs in ids.values() for c in cs], uuid.UUID(int=0))
        contents_by_unit = {u: [refs[c] for c in cs if c in refs] for u, cs in ids.items()}
    for u in units:
        ms = [rows[(s, u.id)] for s in students if (s, u.id) in rows]
        judged = [m for m in ms if m.status not in ("not_started", "insufficient_data")]
        weak = [m.student_user_id for m in judged if m.status == "learning"]
        mean = round(sum(float(m.mastery) for m in judged) / len(judged), 3) if judged else None
        if judged:
            hard.append(
                HardUnit(
                    unit_id=u.id,
                    title=u.title,
                    learners_with_evidence=len(judged),
                    learning=len(weak),
                    mean_mastery=mean,
                )
            )
        if len(judged) >= 3 and len(weak) * 2 >= len(judged):
            kind: Literal["reteach", "group_practice"] = "reteach"
        elif len(weak) >= 2:
            kind = "group_practice"
        else:
            continue
        suggestions.append(
            ClassSuggestion(
                kind=kind,
                unit_id=u.id,
                unit_title=u.title,
                student_user_ids=weak,
                contents=contents_by_unit.get(u.id, []),
            )
        )
    hard.sort(key=lambda h: (-(h.learning / h.learners_with_evidence), h.mean_mastery or 0))
    audit.record(
        db,
        "learning.class_viewed",
        "success",
        actor_user_id=v.user_id,
        tenant_id=v.school.tenant_id,
        target_type="classroom",
        target_id=classroom_id,
        details={"subject_id": str(subject_id)},
    )
    computed = [p.computed_at for p in profiles.values()]
    return ClassInsightOut(
        classroom_id=classroom_id,
        classroom_name=room.name,
        subject_id=subject_id,
        subject_name=subject.name,
        course_id=course.id if course else None,
        course_title=course.title if course else None,
        units=[_unit_state(u, None, prereqs.get(u.id, [])) for u in units],
        students=out_students,
        hard_units=[h for h in hard if h.learning > 0],
        suggestions=suggestions,
        computed_at=min(computed) if computed else None,
    )


def _staff_rec(db: Session, v: Viewer, rec_id: uuid.UUID) -> tuple[LearningRecommendation, Scope]:
    r = db.scalar(
        select(LearningRecommendation)
        .where(LearningRecommendation.school_id == v.school.id, LearningRecommendation.id == rec_id)
        .with_for_update()
    )
    if r is None:
        raise not_found("recommendation")
    scope = scope_in(db, v.school.tenant_id, v.school.id, r.student_user_id)
    course = db.get(Course, r.course_id)
    subjects = v.subjects_for(scope.classroom_id) if scope is not None else set()
    if (
        scope is None
        or course is None
        or (subjects is not None and course.subject_id not in subjects)
    ):
        raise not_found("recommendation")
    return r, scope


def _rec_one(db: Session, r: LearningRecommendation) -> RecommendationOut:
    unit = db.get(CurriculumUnit, r.unit_id)
    course = db.get(Course, r.course_id)
    units = {unit.id: unit} if unit else {}
    if r.kind == "prerequisite":
        for x in (r.reason_params or {}).get("for_unit_ids", []):
            other = db.get(CurriculumUnit, uuid.UUID(x))
            if other is not None:
                units[other.id] = other
    return _rec_out(db, [r], units, {r.course_id: course.title if course else ""})[0]


def dismiss(
    db: Session, access: TenantAccess, school_id: uuid.UUID, rec_id: uuid.UUID, note: str | None
) -> RecommendationOut:
    """A teacher sets a suggestion aside; the engine does not suggest it again for 30 days."""
    v = viewer(db, access, school_id)
    r, _ = _staff_rec(db, v, rec_id)
    if r.status != "open":
        raise AppError(409, "conflict", "Only an open suggestion can be set aside")
    at = now()
    r.status, r.decided_at, r.decided_by_user_id, r.updated_at = "dismissed", at, v.user_id, at
    r.note = (note or "").strip() or None
    audit.record(
        db,
        "learning.recommendation_dismissed",
        "success",
        actor_user_id=v.user_id,
        tenant_id=v.school.tenant_id,
        target_type="learning_recommendation",
        target_id=r.id,
        details={
            "kind": r.kind,
            "reason_code": r.reason_code,
            "student_user_id": str(r.student_user_id),
        },
    )
    db.flush()
    return _rec_one(db, r)


def _teacher_rec(
    db: Session, v: Viewer, scope: Scope, body: TeacherRecommendationIn, at: datetime
) -> LearningRecommendation:
    unit = db.get(CurriculumUnit, body.unit_id)
    syl_courses = {c.id: c for c in syllabus(db, scope, v.subjects_for(scope.classroom_id)).courses}
    if unit is None or unit.school_id != v.school.id or unit.course_id not in syl_courses:
        raise AppError(
            422, "validation_error", "Choose a unit of this learner's courses", {"field": "unit_id"}
        )
    allowed = set(_unit_contents(db, scope, [unit.id], at).get(unit.id, []))
    if body.content_ids:
        # Any published content of the unit the class can open, not only the first three.
        allowed |= set(
            db.scalars(
                select(Content.id).where(
                    Content.id.in_(body.content_ids),
                    Content.unit_id == unit.id,
                    Content.status == "published",
                    exists().where(
                        ContentAudience.content_id == Content.id,
                        ContentAudience.classroom_id == scope.classroom_id,
                    ),
                )
            )
        )
        bad = [c for c in body.content_ids if c not in allowed]
        if bad:
            raise AppError(
                422,
                "validation_error",
                "Content must be of this unit and open to the class",
                {"field": "content_ids"},
            )
    existing = db.scalar(
        select(LearningRecommendation).where(
            LearningRecommendation.school_id == v.school.id,
            LearningRecommendation.student_user_id == scope.student_user_id,
            LearningRecommendation.unit_id == unit.id,
            LearningRecommendation.kind == "teacher",
            LearningRecommendation.status == "open",
        )
    )
    if existing is not None:
        raise AppError(
            409, "conflict", "This learner already has your open suggestion for this unit"
        )
    m = db.scalar(
        select(LearnerMastery).where(
            LearnerMastery.school_id == v.school.id,
            LearnerMastery.student_user_id == scope.student_user_id,
            LearnerMastery.unit_id == unit.id,
        )
    )
    r = LearningRecommendation(
        tenant_id=v.school.tenant_id,
        school_id=v.school.id,
        student_user_id=scope.student_user_id,
        unit_id=unit.id,
        course_id=unit.course_id,
        kind="teacher",
        reason_code="teacher",
        reason_params={},
        action={"contents": [str(c) for c in body.content_ids]},
        confidence=Decimal("1.000"),
        mastery_at_creation=m.mastery if m is not None and m.evidence_count else None,
        status="open",
        note=body.note.strip(),
        created_by_user_id=v.user_id,
        updated_at=at,
    )
    db.add(r)
    db.flush()
    return r


def suggest(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID,
    student: uuid.UUID,
    body: TeacherRecommendationIn,
) -> RecommendationOut:
    v = viewer(db, access, school_id)
    scope = _learner_scope(db, v, student)
    r = _teacher_rec(db, v, scope, body, now())
    audit.record(
        db,
        "learning.recommendation_added",
        "success",
        actor_user_id=v.user_id,
        tenant_id=v.school.tenant_id,
        target_type="learning_recommendation",
        target_id=r.id,
        details={"student_user_id": str(student), "unit_id": str(r.unit_id)},
    )
    return _rec_one(db, r)


def override(
    db: Session,
    access: TenantAccess,
    school_id: uuid.UUID,
    rec_id: uuid.UUID,
    body: TeacherRecommendationIn,
) -> RecommendationOut:
    """A teacher replaces a suggestion with their own: the old one is kept as overridden."""
    v = viewer(db, access, school_id)
    old, scope = _staff_rec(db, v, rec_id)
    if old.status != "open" or old.kind == "teacher":
        raise AppError(409, "conflict", "Only an open suggestion of the engine can be replaced")
    at = now()
    old.status, old.decided_at, old.decided_by_user_id, old.updated_at = (
        "overridden",
        at,
        v.user_id,
        at,
    )
    old.note = body.note.strip()
    db.flush()
    r = _teacher_rec(db, v, scope, body, at)
    audit.record(
        db,
        "learning.recommendation_overridden",
        "success",
        actor_user_id=v.user_id,
        tenant_id=v.school.tenant_id,
        target_type="learning_recommendation",
        target_id=old.id,
        details={"replaced_by": str(r.id), "kind": old.kind, "reason_code": old.reason_code},
    )
    return _rec_one(db, r)


def set_override(
    db: Session, access: TenantAccess, school_id: uuid.UUID, student: uuid.UUID, body: OverrideIn
) -> ProfileOut:
    """A teacher's own judgement of the learner's need, which outranks the engine's."""
    v = viewer(db, access, school_id)
    _learner_scope(db, v, student)
    p = fresh_profile(db, v.school, student)
    if p is None:
        raise not_found("learner")
    note = (body.note or "").strip() or None
    before = p.override_level
    if body.level is None:
        p.override_level = p.override_note = p.override_by_user_id = p.override_at = None
    else:
        if note is None:
            raise AppError(422, "validation_error", "Say why in a note", {"field": "note"})
        p.override_level, p.override_note = body.level, note
        p.override_by_user_id, p.override_at = v.user_id, now()
    audit.record(
        db,
        "learning.intervention_overridden",
        "success",
        actor_user_id=v.user_id,
        tenant_id=v.school.tenant_id,
        target_type="user",
        target_id=student,
        details={"engine": p.intervention, "before": before, "after": body.level},
    )
    db.flush()
    return _profile_out(db, p, True)


def recompute_classroom(
    db: Session, access: TenantAccess, school_id: uuid.UUID, classroom_id: uuid.UUID
) -> int:
    v = viewer(db, access, school_id)
    if not v.sees_classroom(classroom_id):
        raise not_found("classroom")
    students = list(
        db.scalars(
            select(Enrollment.student_user_id).where(
                Enrollment.school_id == school_id,
                Enrollment.classroom_id == classroom_id,
                Enrollment.status == "active",
            )
        )
    )
    # Learners already waiting for the worker count as covered: the answer is how many will be
    # recomputed, not how many new jobs this call made.
    queue(db, v.school.tenant_id, school_id, students)
    return len(set(students))


# --- Prerequisites --------------------------------------------------------------------------


def get_prerequisites(db: Session, school: School, unit_id: uuid.UUID) -> PrerequisitesOut:
    unit = db.scalar(
        select(CurriculumUnit).where(
            CurriculumUnit.school_id == school.id, CurriculumUnit.id == unit_id
        )
    )
    if unit is None:
        raise not_found("unit")
    return PrerequisitesOut(
        unit_id=unit.id, prerequisite_unit_ids=prerequisites_of(db, [unit.id]).get(unit.id, [])
    )


def set_prerequisites(
    db: Session, access: TenantAccess, school: School, unit_id: uuid.UUID, wanted: list[uuid.UUID]
) -> PrerequisitesOut:
    unit = db.scalar(
        select(CurriculumUnit)
        .where(CurriculumUnit.school_id == school.id, CurriculumUnit.id == unit_id)
        .with_for_update()
    )
    if unit is None:
        raise not_found("unit")
    wanted = list(dict.fromkeys(wanted))
    if unit.id in wanted:
        raise AppError(
            422, "validation_error", "A unit cannot need itself", {"field": "prerequisite_unit_ids"}
        )
    found = set(
        db.scalars(
            select(CurriculumUnit.id).where(
                CurriculumUnit.school_id == school.id,
                CurriculumUnit.id.in_(wanted or [uuid.UUID(int=0)]),
            )
        )
    )
    if len(found) != len(wanted):
        raise AppError(
            422,
            "validation_error",
            "Every prerequisite must be a unit of this school",
            {"field": "prerequisite_unit_ids"},
        )
    # Lock the school's graph so two editors cannot make a cycle between them.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"prerequisites:{school.id}"},
    )
    graph: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for u, p in db.execute(
        select(UnitPrerequisite.unit_id, UnitPrerequisite.prerequisite_unit_id).where(
            UnitPrerequisite.school_id == school.id, UnitPrerequisite.unit_id != unit.id
        )
    ):
        graph[u].add(p)
    graph[unit.id] = set(wanted)
    # A cycle exists if the unit can be reached from one of its prerequisites.
    stack, seen = list(wanted), set()
    while stack:
        x = stack.pop()
        if x == unit.id:
            raise AppError(409, "prerequisite_cycle", "These prerequisites would make a loop")
        if x in seen:
            continue
        seen.add(x)
        stack.extend(graph.get(x, ()))
    before = sorted(str(p) for p in prerequisites_of(db, [unit.id]).get(unit.id, []))
    db.execute(delete(UnitPrerequisite).where(UnitPrerequisite.unit_id == unit.id))
    for p in wanted:
        db.add(
            UnitPrerequisite(
                tenant_id=school.tenant_id,
                school_id=school.id,
                unit_id=unit.id,
                prerequisite_unit_id=p,
                created_by_user_id=access.principal.user.id,
            )
        )
    audit.record(
        db,
        "learning.prerequisites_set",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=school.tenant_id,
        target_type="curriculum_unit",
        target_id=unit.id,
        details={"before": before, "after": sorted(str(p) for p in wanted)},
    )
    db.flush()
    return PrerequisitesOut(unit_id=unit.id, prerequisite_unit_ids=wanted)


# --- Guardian -------------------------------------------------------------------------------


def child_learning(db: Session, tenant_id: uuid.UUID, student: uuid.UUID) -> list[ChildLearningOut]:
    """For a guardian (the caller's link to the child is checked by the portal first): what
    is going well, what to work on and how to help, in words and without scores (D-77). A
    need for support is shown only when a teacher has said so, never on the engine's word."""
    out: list[ChildLearningOut] = []
    for scope in scopes(db, tenant_id, student):
        school = db.get(School, scope.school_id)
        if school is None:
            continue
        p = fresh_profile(db, school, student)
        if p is None:
            continue
        syl = syllabus(db, scope)
        rows = _mastery_rows(db, scope.school_id, [student], list(syl.units))
        confident = [
            m
            for m in rows.values()
            if m.status not in ("not_started", "insufficient_data")
            and float(m.confidence) >= engine.MIN_CONFIDENT
        ]
        order = {u: i for i, u in enumerate(syl.units)}  # ties read in syllabus order
        strengths = [
            syl.units[m.unit_id].title
            for m in sorted(confident, key=lambda m: (-float(m.mastery), order[m.unit_id]))
            if m.status == "mastered"
        ][:3]
        focus = [
            syl.units[m.unit_id].title
            for m in sorted(confident, key=lambda m: (float(m.mastery), order[m.unit_id]))
            if m.status == "learning"
        ][:3]
        at = now()
        due = int(
            db.scalar(
                select(func.count())
                .select_from(ReviewItem)
                .where(
                    ReviewItem.school_id == scope.school_id,
                    ReviewItem.student_user_id == student,
                    ReviewItem.due_at <= at,
                )
            )
            or 0
        )
        kinds = set(
            db.scalars(
                select(LearningRecommendation.kind).where(
                    LearningRecommendation.school_id == scope.school_id,
                    LearningRecommendation.student_user_id == student,
                    LearningRecommendation.status == "open",
                )
            )
        )
        tips: list[str] = []
        if due:
            tips.append("review_due")
        if kinds & {"remedial", "prerequisite", "practice"}:
            tips.append("practice")
        if "teacher" in kinds:
            tips.append("teacher_suggestion")
        if p.attendance_rate_30d is not None and p.attendance_rate_30d < Decimal(
            str(engine.LOW_ATTENDANCE)
        ):
            tips.append("attendance")
        watching = p.override_level in ("watch", "support")
        if watching:
            tips.append("talk_to_teacher")
        trend: Literal["improving", "steady", "declining", "unknown"]
        if p.recent_mean is None:
            trend = "unknown"
        elif p.declining:
            trend = "declining"
        elif p.previous_mean is not None and p.recent_mean - p.previous_mean >= Decimal("0.1"):
            trend = "improving"
        else:
            trend = "steady"
        out.append(
            ChildLearningOut(
                student_user_id=student,
                trend=trend,
                strengths=strengths,
                focus=focus,
                suggestions=tips,
                reviews_due=due,
                teacher_watching=watching,
                computed_at=p.computed_at,
            )
        )
    return out


# --- Quality report -------------------------------------------------------------------------


def quality(db: Session, access: TenantAccess, school_id: uuid.UUID) -> QualityOut:
    """How well the suggestions and flags work in a school: what happened to suggestions,
    whether the unit improved when one was followed, how often teachers disagreed with a
    flag, and whether flags fall unevenly across classrooms (groups under five are hidden)."""
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None or not access.has_in_school(Permission.LEARNING_INSIGHTS_READ, school_id):
        raise not_found("school")
    at = now()
    recs = list(
        db.scalars(
            select(LearningRecommendation).where(LearningRecommendation.school_id == school_id)
        ).all()
    )
    mastery = {
        (m.student_user_id, m.unit_id): m.mastery
        for m in db.scalars(select(LearnerMastery).where(LearnerMastery.school_id == school_id))
    }
    outcomes: list[OutcomeRow] = []
    for kind in KIND_PRIORITY:
        rows = [r for r in recs if r.kind == kind]
        if not rows:
            continue

        def change(sel: list[LearningRecommendation]) -> float | None:
            deltas = [
                float(mastery[(r.student_user_id, r.unit_id)] - r.mastery_at_creation)
                for r in sel
                if r.mastery_at_creation is not None and (r.student_user_id, r.unit_id) in mastery
            ]
            return round(sum(deltas) / len(deltas), 3) if deltas else None

        count = {
            s: sum(1 for r in rows if r.status == s)
            for s in ("done", "dismissed", "overridden", "expired", "open")
        }
        outcomes.append(
            OutcomeRow(
                kind=kind,
                total=len(rows),
                done=count["done"],
                dismissed=count["dismissed"],
                overridden=count["overridden"],
                expired=count["expired"],
                open=count["open"],
                mastery_change_done=change([r for r in rows if r.status == "done"]),
                mastery_change_not_done=change(
                    [r for r in rows if r.status in ("dismissed", "overridden", "expired")]
                ),
            )
        )
    closed = [r for r in recs if r.kind != "teacher" and r.status != "open"]
    acceptance = (
        round(sum(1 for r in closed if r.status == "done") / len(closed), 3) if closed else None
    )
    profiles = list(
        db.scalars(select(LearnerProfile).where(LearnerProfile.school_id == school_id)).all()
    )
    overridden = [p for p in profiles if p.override_level is not None]
    lowering = sum(
        1 for p in overridden if LEVEL_RANK[p.override_level or "none"] < LEVEL_RANK[p.intervention]
    )
    raising = sum(
        1 for p in overridden if LEVEL_RANK[p.override_level or "none"] > LEVEL_RANK[p.intervention]
    )
    reviewed = [p for p in overridden if p.intervention in ("watch", "support")]
    confirmed = sum(
        1 for p in reviewed if LEVEL_RANK[p.override_level or "none"] >= LEVEL_RANK[p.intervention]
    )
    room_of = dict(
        db.execute(
            select(Enrollment.student_user_id, Classroom.name)
            .join(Classroom, Classroom.id == Enrollment.classroom_id)
            .where(Enrollment.school_id == school_id, Enrollment.status == "active")
        ).all()
    )
    groups: dict[str, list[LearnerProfile]] = defaultdict(list)
    for p in profiles:
        if p.student_user_id in room_of:
            groups[room_of[p.student_user_id]].append(p)
    by_room: list[GroupRate] = []
    for name in sorted(groups):
        members = groups[name]
        flagged = sum(1 for p in members if p.intervention in ("watch", "support"))
        small = len(members) < MIN_GROUP
        by_room.append(
            GroupRate(
                group=name,
                learners=len(members),
                flagged=0 if small else flagged,
                rate=None if small else round(flagged / len(members), 3),
            )
        )
    rates = [g.rate for g in by_room if g.rate is not None]
    ratio = round(max(rates) / min(rates), 3) if len(rates) >= 2 and min(rates) > 0 else None
    retention, _ = _retention(db, school.tenant_id, school_id, None, at)
    audit.record(
        db,
        "learning.quality_viewed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=school.tenant_id,
        target_type="school",
        target_id=school_id,
    )
    return QualityOut(
        school_id=school_id,
        learners=len(profiles),
        outcomes=outcomes,
        acceptance_rate=acceptance,
        teacher_overrides=len(overridden),
        overrides_lowering=lowering,
        overrides_raising=raising,
        flags_reviewed=len(reviewed),
        flags_confirmed=confirmed,
        flag_precision=round(confirmed / len(reviewed), 3) if reviewed else None,
        insufficient_data_share=(
            round(
                sum(1 for p in profiles if p.intervention == "insufficient_data") / len(profiles), 3
            )
            if profiles
            else None
        ),
        by_classroom=by_room,
        max_rate_ratio=ratio,
        min_group_size=MIN_GROUP,
        review_retention=None if retention is None else round(retention, 3),
    )


def as_tenant(db: Session, tenant_id: uuid.UUID) -> None:
    set_tenant(db, tenant_id)
