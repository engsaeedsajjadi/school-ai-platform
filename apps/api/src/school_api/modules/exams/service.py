"""Exams, attempts, grading and analytics (phase 6b).

Teacher side (inside one school, grading.Actor): a teacher builds exams only on their own
teacher assignments and sees only those; staff with assessment.manage see all of the school.

Learner side (across the tenant): a student sees a published (or closed) exam of a class they
are actively enrolled in. An attempt starts inside the exam window, gets a hard deadline (the
earlier of start + duration and the close time), saves answers with a client revision, and is
finished by the learner or, lazily on the next request that touches it, by the deadline.
Finishing scores every answer that has a key; essays wait for a teacher. A high-stakes exam
stays "submitted" until a teacher has reviewed it, so no automatic score is final there.
"""

import random
import statistics
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, exists, func, select, text
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError, not_found
from school_api.modules.academics.models import Classroom, Enrollment, Subject, TeacherAssignment
from school_api.modules.assignments.schemas import FileLink, FileOut
from school_api.modules.exams import bank as banks
from school_api.modules.exams import questions as q
from school_api.modules.exams.models import (
    Exam,
    ExamAnswer,
    ExamAttempt,
    ExamQuestion,
    ExamScoreEvent,
    Question,
    QuestionBank,
    QuestionImage,
)
from school_api.modules.exams.schemas import (
    AddQuestionsIn,
    AnswerOut,
    AttemptDetail,
    AttemptRow,
    Bucket,
    ExamAnalytics,
    ExamCounts,
    ExamCreate,
    ExamOut,
    ExamQuestionOut,
    ExamQuestionUpdate,
    ExamUpdate,
    GradeAttemptIn,
    MyAttemptOut,
    MyAttemptSummary,
    MyExamOut,
    MyExamRow,
    OptionCount,
    PaperQuestion,
    QuestionStats,
    RandomQuestionsIn,
    SaveAnswersIn,
    SaveAnswersOut,
    SavedAnswer,
    ScoreEventOut,
)
from school_api.modules.grading import service as grading
from school_api.modules.identity.models import User
from school_api.modules.lms import service as lms
from school_api.modules.notifications import events
from school_api.modules.tenancy.deps import TenantAccess

Actor = grading.Actor
invalid = grading.invalid
now = grading.now
ZERO = Decimal("0.00")


def _names(db: Session, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return {
        u.id: u.display_name for u in db.scalars(select(User).where(User.id.in_(set(ids)))).all()
    }


def exam_over(e: Exam, at: datetime) -> bool:
    return e.status == "closed" or at >= e.closes_at


# --- Exams (staff) --------------------------------------------------------------------------


def _scope(act: Actor) -> list[Any]:
    conds: list[Any] = [Exam.tenant_id == act.tenant_id, Exam.school_id == act.school.id]
    if not act.manager:
        conds.append(Exam.teacher_user_id == act.user_id)
    return conds


def get_exam(db: Session, act: Actor, exam_id: uuid.UUID, *, lock: bool = False) -> Exam:
    stmt = select(Exam).where(Exam.id == exam_id, *_scope(act))
    if lock:
        stmt = stmt.with_for_update()
    row = db.scalar(stmt)
    if row is None:
        raise not_found("exam")
    return row


def list_exams(db: Session, act: Actor, classroom_id: uuid.UUID | None = None) -> list[Exam]:
    stmt = select(Exam).where(*_scope(act))
    if classroom_id is not None:
        stmt = stmt.where(Exam.classroom_id == classroom_id)
    return list(db.scalars(stmt.order_by(Exam.opens_at.desc(), Exam.title)).all())


def _exam_questions(db: Session, exam_id: uuid.UUID) -> list[ExamQuestion]:
    return list(
        db.scalars(
            select(ExamQuestion)
            .where(ExamQuestion.exam_id == exam_id)
            .order_by(ExamQuestion.position)
        ).all()
    )


def _max_score(eqs: Sequence[ExamQuestion]) -> Decimal:
    return sum((x.points for x in eqs), ZERO)


def _labels(
    db: Session, exams: Sequence[Exam]
) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    classes = {
        c.id: c.name
        for c in db.scalars(
            select(Classroom).where(Classroom.id.in_({e.classroom_id for e in exams}))
        ).all()
    }
    subjects = {
        ta: name
        for ta, name in db.execute(
            select(TeacherAssignment.id, Subject.name)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .where(TeacherAssignment.id.in_({e.teacher_assignment_id for e in exams}))
        ).all()
    }
    teachers = _names(db, [e.teacher_user_id for e in exams])
    return classes, subjects, teachers


def _students(db: Session, e: Exam) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(Enrollment.student_user_id).where(
                Enrollment.tenant_id == e.tenant_id,
                Enrollment.classroom_id == e.classroom_id,
                Enrollment.status == "active",
            )
        ).all()
    )


def exam_out(db: Session, e: Exam) -> ExamOut:
    classes, subjects, teachers = _labels(db, [e])
    eqs = _exam_questions(db, e.id)
    attempts = list(db.scalars(select(ExamAttempt).where(ExamAttempt.exam_id == e.id)).all())
    students = _students(db, e)
    return ExamOut(
        id=e.id,
        school_id=e.school_id,
        teacher_assignment_id=e.teacher_assignment_id,
        classroom_id=e.classroom_id,
        classroom_name=classes.get(e.classroom_id, ""),
        subject_name=subjects.get(e.teacher_assignment_id, ""),
        teacher_user_id=e.teacher_user_id,
        teacher_name=teachers.get(e.teacher_user_id, ""),
        title=e.title,
        instructions=e.instructions,
        status=e.status,
        opens_at=e.opens_at,
        closes_at=e.closes_at,
        duration_minutes=e.duration_minutes,
        max_attempts=e.max_attempts,
        attempt_policy=e.attempt_policy,
        shuffle_questions=e.shuffle_questions,
        shuffle_options=e.shuffle_options,
        results_policy=e.results_policy,
        results_released=e.results_released,
        high_stakes=e.high_stakes,
        published_at=e.published_at,
        question_count=len(eqs),
        max_score=_max_score(eqs),
        counts=ExamCounts(
            students=len(students | {a.student_user_id for a in attempts}),
            started=len({a.student_user_id for a in attempts}),
            submitted=len({a.student_user_id for a in attempts if a.status != "in_progress"}),
            pending_review=sum(1 for a in attempts if a.status == "submitted"),
        ),
        row_version=e.row_version,
    )


def _touch(e: Exam) -> None:
    e.updated_at = now()
    e.row_version += 1


def create_exam(db: Session, act: Actor, body: ExamCreate) -> Exam:
    from school_api.modules.billing import entitlements

    entitlements.check(db, act.tenant_id, "exams")
    ta = db.scalar(
        select(TeacherAssignment).where(
            TeacherAssignment.tenant_id == act.tenant_id,
            TeacherAssignment.school_id == act.school.id,
            TeacherAssignment.id == body.teacher_assignment_id,
        )
    )
    if ta is None or (not act.manager and ta.id not in act.teacher_assignment_ids):
        raise invalid("Choose one of your classes and subjects", "teacher_assignment_id")
    e = Exam(
        tenant_id=act.tenant_id,
        school_id=act.school.id,
        teacher_assignment_id=ta.id,
        classroom_id=ta.classroom_id,
        teacher_user_id=ta.teacher_user_id,
        title=body.title.strip(),
        instructions=body.instructions,
        opens_at=body.opens_at,
        closes_at=body.closes_at,
        duration_minutes=body.duration_minutes,
        max_attempts=body.max_attempts,
        attempt_policy=body.attempt_policy,
        shuffle_questions=body.shuffle_questions,
        shuffle_options=body.shuffle_options,
        results_policy=body.results_policy,
        high_stakes=body.high_stakes,
        created_by_user_id=act.user_id,
    )
    db.add(e)
    db.flush()
    act.audit(db, "exam.created", "exam", e.id)
    return e


_AFTER_PUBLISH = {"title", "instructions", "closes_at", "results_policy", "results_released"}


def update_exam(db: Session, act: Actor, exam_id: uuid.UUID, body: ExamUpdate) -> Exam:
    e = get_exam(db, act, exam_id, lock=True)
    if body.row_version is not None and body.row_version != e.row_version:
        raise grading.stale()
    fields = body.model_dump(exclude_unset=True, exclude={"row_version"})
    if e.status != "draft":
        blocked = sorted(k for k in fields if k not in _AFTER_PUBLISH)
        if blocked:
            raise AppError(
                409,
                "exam_published",
                "After publishing only the wording, a later close time and results change",
                {"fields": blocked},
            )
        new_close = fields.get("closes_at")
        if new_close is not None and new_close < e.closes_at:
            raise invalid("A published exam can only close later", "closes_at")
    for name, value in fields.items():
        if value is None and name != "instructions":
            continue
        setattr(e, name, value.strip() if name == "title" else value)
    if e.closes_at <= e.opens_at:
        raise invalid("The exam must close after it opens", "closes_at")
    _touch(e)
    db.flush()
    if fields.get("results_released") and e.status != "draft":
        events.exam_results_visible(
            db,
            e,
            db.scalars(
                select(ExamAttempt).where(
                    ExamAttempt.exam_id == e.id, ExamAttempt.status == "graded"
                )
            ).all(),
        )
    return e


def publish(db: Session, act: Actor, exam_id: uuid.UUID) -> Exam:
    e = get_exam(db, act, exam_id, lock=True)
    if e.status != "draft":
        raise AppError(409, "conflict", "Only a draft can be published")
    if not _exam_questions(db, e.id):
        raise invalid("Add at least one question first", "questions")
    if e.closes_at <= now():
        raise invalid("The close time has passed", "closes_at")
    e.status = "published"
    e.published_at = now()
    _touch(e)
    act.audit(db, "exam.published", "exam", e.id)
    db.flush()
    events.exam_published(db, e)
    return e


def close(db: Session, act: Actor, exam_id: uuid.UUID) -> Exam:
    e = get_exam(db, act, exam_id, lock=True)
    if e.status != "published":
        raise AppError(409, "conflict", "Only a published exam can be closed")
    e.status = "closed"
    _touch(e)
    finish_due_attempts(db, e, force=True)
    act.audit(db, "exam.closed", "exam", e.id)
    db.flush()
    return e


def delete_exam(db: Session, act: Actor, exam_id: uuid.UUID) -> None:
    e = get_exam(db, act, exam_id, lock=True)
    if db.scalar(select(exists().where(ExamAttempt.exam_id == e.id))):
        raise AppError(409, "exam_in_progress", "Learners took this exam; close it instead")
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == e.id).delete()
    db.delete(e)
    act.audit(db, "exam.deleted", "exam", e.id)
    db.flush()


# --- Exam questions -------------------------------------------------------------------------


def _draft(db: Session, act: Actor, exam_id: uuid.UUID) -> Exam:
    e = get_exam(db, act, exam_id, lock=True)
    if e.status != "draft":
        raise AppError(409, "exam_published", "Questions change only while the exam is a draft")
    return e


def exam_questions_out(db: Session, e: Exam) -> list[ExamQuestionOut]:
    eqs = _exam_questions(db, e.id)
    images = banks.images_by_id(db, {x.image_id for x in eqs})
    return [
        ExamQuestionOut(
            id=x.id,
            question_id=x.question_id,
            unit_id=x.unit_id,
            position=x.position,
            kind=x.kind,
            prompt=x.prompt,
            data=x.data,
            points=x.points,
            difficulty=x.difficulty,
            tags=list(x.tags),
            explanation=x.explanation,
            image=images.get(x.image_id) if x.image_id else None,
        )
        for x in eqs
    ]


def _copy(db: Session, e: Exam, rows: Sequence[Question], points: Decimal | None) -> int:
    taken = set(
        db.scalars(select(ExamQuestion.question_id).where(ExamQuestion.exam_id == e.id)).all()
    )
    position = db.scalar(
        select(func.coalesce(func.max(ExamQuestion.position), 0)).where(
            ExamQuestion.exam_id == e.id
        )
    )
    added = 0
    for row in rows:
        if row.id in taken:
            continue
        position = (position or 0) + 1
        db.add(
            ExamQuestion(
                tenant_id=e.tenant_id,
                school_id=e.school_id,
                exam_id=e.id,
                question_id=row.id,
                unit_id=row.unit_id,
                position=position,
                kind=row.kind,
                prompt=row.prompt,
                data=row.data,
                points=points if points is not None else row.points,
                difficulty=row.difficulty,
                tags=list(row.tags),
                explanation=row.explanation,
                image_id=row.image_id,
            )
        )
        taken.add(row.id)
        added += 1
    _touch(e)
    db.flush()
    return added


def _usable_bank_ids(db: Session, act: Actor) -> Select[uuid.UUID]:
    return select(QuestionBank.id).where(
        QuestionBank.tenant_id == act.tenant_id,
        QuestionBank.school_id == act.school.id,
        QuestionBank.archived.is_(False),
    )


def add_questions(db: Session, act: Actor, exam_id: uuid.UUID, body: AddQuestionsIn) -> int:
    e = _draft(db, act, exam_id)
    rows = list(
        db.scalars(
            select(Question).where(
                Question.id.in_(body.question_ids),
                Question.archived.is_(False),
                Question.bank_id.in_(_usable_bank_ids(db, act)),
            )
        ).all()
    )
    if len(rows) != len(set(body.question_ids)):
        raise invalid("Choose questions from this school's open banks", "question_ids")
    order = {qid: i for i, qid in enumerate(body.question_ids)}
    rows.sort(key=lambda r: order[r.id])
    return _copy(db, e, rows, body.points)


def add_random(db: Session, act: Actor, exam_id: uuid.UUID, body: RandomQuestionsIn) -> int:
    """Pick `count` questions at random from a bank (with filters), skipping ones already in."""
    e = _draft(db, act, exam_id)
    bank = banks.get_bank(db, act, body.bank_id)
    if bank.archived:
        raise AppError(409, "conflict", "The bank is archived")
    conds = banks.questions_filter(
        bank.id,
        category_id=body.category_id,
        difficulty=body.difficulty,
        kind=body.kind,
        tag=body.tag,
        unit_id=body.unit_id,
    )
    in_exam = select(ExamQuestion.question_id).where(
        ExamQuestion.exam_id == e.id, ExamQuestion.question_id.is_not(None)
    )
    pool = list(db.scalars(select(Question).where(*conds, Question.id.not_in(in_exam))).all())
    if len(pool) < body.count:
        raise AppError(
            409,
            "not_enough_questions",
            "The bank has fewer matching questions than asked",
            {"available": len(pool)},
        )
    picked = random.SystemRandom().sample(pool, body.count)
    return _copy(db, e, picked, body.points)


def _get_eq(db: Session, e: Exam, eq_id: uuid.UUID) -> ExamQuestion:
    row = db.scalar(
        select(ExamQuestion).where(ExamQuestion.exam_id == e.id, ExamQuestion.id == eq_id)
    )
    if row is None:
        raise not_found("exam question")
    return row


def _renumber(db: Session, e: Exam, first: ExamQuestion | None = None, at: int = 0) -> None:
    rest = [x for x in _exam_questions(db, e.id) if first is None or x.id != first.id]
    if first is not None:
        rest.insert(max(0, min(at - 1, len(rest))), first)
    for i, x in enumerate(rest, start=1):
        x.position = i
    db.flush()


def update_exam_question(
    db: Session, act: Actor, exam_id: uuid.UUID, eq_id: uuid.UUID, body: ExamQuestionUpdate
) -> None:
    e = _draft(db, act, exam_id)
    row = _get_eq(db, e, eq_id)
    if body.points is not None:
        row.points = body.points
    if body.position is not None:
        _renumber(db, e, row, body.position)
    if "unit_id" in body.model_fields_set:
        ta = db.get(TeacherAssignment, e.teacher_assignment_id)
        banks.check_unit(db, e.school_id, ta.subject_id if ta else None, body.unit_id)
        row.unit_id = body.unit_id
    _touch(e)
    db.flush()


def remove_exam_question(db: Session, act: Actor, exam_id: uuid.UUID, eq_id: uuid.UUID) -> None:
    e = _draft(db, act, exam_id)
    row = _get_eq(db, e, eq_id)
    db.delete(row)
    db.flush()
    _renumber(db, e)
    _touch(e)


# --- Attempts: shared -----------------------------------------------------------------------


def _answers(db: Session, attempt_id: uuid.UUID) -> dict[uuid.UUID, ExamAnswer]:
    return {
        a.exam_question_id: a
        for a in db.scalars(select(ExamAnswer).where(ExamAnswer.attempt_id == attempt_id)).all()
    }


def final_points(a: ExamAnswer | None) -> Decimal | None:
    if a is None:
        return None
    return a.manual_points if a.manual_points is not None else a.auto_points


def _rescore(
    att: ExamAttempt, eqs: Sequence[ExamQuestion], answers: dict[uuid.UUID, ExamAnswer]
) -> None:
    pts = [final_points(answers.get(x.id)) for x in eqs]
    att.pending_review = sum(1 for p in pts if p is None)
    att.score = min(sum((p for p in pts if p is not None), ZERO), att.max_score)


def _finalize(db: Session, e: Exam, att: ExamAttempt, at: datetime, *, auto: bool) -> None:
    """End an attempt: lock its answers and score what has a key."""
    eqs = _exam_questions(db, e.id)
    answers = _answers(db, att.id)
    for x in eqs:
        ans = answers.get(x.id)
        if ans is None:
            ans = ExamAnswer(
                tenant_id=att.tenant_id,
                school_id=att.school_id,
                attempt_id=att.id,
                exam_question_id=x.id,
                response=None,
                revision=0,
            )
            db.add(ans)
            answers[x.id] = ans
        pts = q.score(x.kind, x.data, ans.response, x.points)
        if pts is None and not (ans.response or {}).get("text", "").strip():
            pts = ZERO  # nothing written: nothing to read
        ans.auto_points = pts
    att.status = "submitted"
    att.submitted_at = min(at, att.deadline_at) if auto else at
    att.auto_submitted = auto
    att.max_score = _max_score(eqs)
    _rescore(att, eqs, answers)
    if att.pending_review == 0 and not e.high_stakes:
        att.status = "graded"
    att.row_version += 1
    db.flush()


def _grace(settings: Settings | None) -> timedelta:
    return timedelta(seconds=settings.exam_grace_seconds if settings else 30)


def _finish_if_due(
    db: Session, e: Exam, att: ExamAttempt, at: datetime, settings: Settings | None = None
) -> bool:
    if att.status == "in_progress" and at > att.deadline_at + _grace(settings):
        _finalize(db, e, att, at, auto=True)
        return True
    return False


def finish_due_attempts(db: Session, e: Exam, *, force: bool = False) -> None:
    at = now()
    for att in db.scalars(
        select(ExamAttempt)
        .where(ExamAttempt.exam_id == e.id, ExamAttempt.status == "in_progress")
        .with_for_update()
    ).all():
        if force:
            _finalize(db, e, att, at, auto=True)
        else:
            _finish_if_due(db, e, att, at)


# --- Results and grading (staff) ------------------------------------------------------------


def _row(att: ExamAttempt, names: dict[uuid.UUID, str]) -> AttemptRow:
    return AttemptRow(
        id=att.id,
        student_user_id=att.student_user_id,
        student_name=names.get(att.student_user_id, ""),
        number=att.number,
        status=att.status,
        started_at=att.started_at,
        deadline_at=att.deadline_at,
        submitted_at=att.submitted_at,
        auto_submitted=att.auto_submitted,
        score=att.score,
        max_score=att.max_score,
        pending_review=att.pending_review,
    )


def results(db: Session, act: Actor, exam_id: uuid.UUID) -> list[AttemptRow]:
    e = get_exam(db, act, exam_id)
    finish_due_attempts(db, e)
    attempts = list(db.scalars(select(ExamAttempt).where(ExamAttempt.exam_id == e.id)).all())
    names = _names(db, [a.student_user_id for a in attempts])
    rows = [_row(a, names) for a in attempts]
    return sorted(rows, key=lambda r: (r.student_name, r.number))


def _staff_attempt(
    db: Session, act: Actor, exam_id: uuid.UUID, attempt_id: uuid.UUID, *, lock: bool = False
) -> tuple[Exam, ExamAttempt]:
    e = get_exam(db, act, exam_id)
    stmt = select(ExamAttempt).where(ExamAttempt.exam_id == e.id, ExamAttempt.id == attempt_id)
    if lock:
        stmt = stmt.with_for_update()
    att = db.scalar(stmt)
    if att is None:
        raise not_found("attempt")
    _finish_if_due(db, e, att, now())
    return e, att


def attempt_detail(
    db: Session, act: Actor, exam_id: uuid.UUID, attempt_id: uuid.UUID
) -> AttemptDetail:
    e, att = _staff_attempt(db, act, exam_id, attempt_id)
    eqs = _exam_questions(db, e.id)
    answers = _answers(db, att.id)
    names = _names(db, [att.student_user_id])
    out = []
    for x in eqs:
        a = answers.get(x.id)
        out.append(
            AnswerOut(
                exam_question_id=x.id,
                position=x.position,
                kind=x.kind,
                prompt=x.prompt,
                points=x.points,
                response=a.response if a else None,
                auto_points=a.auto_points if a else None,
                manual_points=a.manual_points if a else None,
                final_points=final_points(a),
                feedback=a.feedback if a else None,
                graded_by_user_id=a.graded_by_user_id if a else None,
                graded_at=a.graded_at if a else None,
                key=q.answer_key(x.kind, x.data),
                data=x.data,
            )
        )
    return AttemptDetail(**_row(att, names).model_dump(), answers=out)


def grade_attempt(
    db: Session, act: Actor, exam_id: uuid.UUID, attempt_id: uuid.UUID, body: GradeAttemptIn
) -> AttemptDetail:
    """A person sets points (and feedback) for answers. Changing a score that already stood
    needs a reason; every change is kept in exam_score_events and the audit log. Saving,
    even with no change, marks the attempt reviewed (graded) when nothing waits."""
    e, att = _staff_attempt(db, act, exam_id, attempt_id, lock=True)
    if att.status == "in_progress":
        raise AppError(409, "attempt_in_progress", "The learner is still taking this attempt")
    eqs = {x.id: x for x in _exam_questions(db, e.id)}
    answers = _answers(db, att.id)
    reason = (body.reason or "").strip() or None
    at = now()
    for item in body.answers:
        x = eqs.get(item.exam_question_id)
        ans = answers.get(item.exam_question_id)
        if x is None or ans is None:
            raise invalid("Grade questions of this exam", "answers")
        if item.points > x.points:
            raise invalid(f"At most {x.points} points for question {x.position}", "answers")
        old = final_points(ans)
        feedback = (item.feedback or "").strip() or None
        if old == item.points and ans.manual_points is not None and feedback == ans.feedback:
            continue
        if old is not None and old != item.points and reason is None:
            raise invalid("Say why a score changes; it stays in the history", "reason")
        ans.manual_points = item.points
        ans.feedback = feedback
        ans.graded_by_user_id = act.user_id
        ans.graded_at = at
        if old != item.points:
            db.add(
                ExamScoreEvent(
                    tenant_id=att.tenant_id,
                    school_id=att.school_id,
                    attempt_id=att.id,
                    exam_question_id=x.id,
                    changed_by_user_id=act.user_id,
                    old_points=old,
                    new_points=item.points,
                    reason=reason if old is not None else None,
                )
            )
            act.audit(
                db,
                "exam.score.changed" if old is not None else "exam.score.set",
                "exam_attempt",
                att.id,
                question=x.id,
                old=old,
                new=item.points,
            )
    ordered = sorted(eqs.values(), key=lambda x: x.position)
    _rescore(att, ordered, answers)
    if att.pending_review == 0:
        att.status = "graded"
    att.row_version += 1
    db.flush()
    return attempt_detail(db, act, exam_id, attempt_id)


def score_history(
    db: Session, act: Actor, exam_id: uuid.UUID, attempt_id: uuid.UUID
) -> list[ScoreEventOut]:
    _, att = _staff_attempt(db, act, exam_id, attempt_id)
    return [
        ScoreEventOut(
            id=ev.id,
            exam_question_id=ev.exam_question_id,
            changed_by_user_id=ev.changed_by_user_id,
            created_at=ev.created_at,
            old_points=ev.old_points,
            new_points=ev.new_points,
            reason=ev.reason,
        )
        for ev in db.scalars(
            select(ExamScoreEvent)
            .where(ExamScoreEvent.attempt_id == att.id)
            .order_by(ExamScoreEvent.created_at, ExamScoreEvent.id)
        ).all()
    ]


def _counted(attempts: Sequence[ExamAttempt], policy: str) -> dict[uuid.UUID, ExamAttempt]:
    """Per learner, the graded attempt that counts: the best, or the last."""
    out: dict[uuid.UUID, ExamAttempt] = {}
    for a in attempts:
        if a.status != "graded" or a.score is None:
            continue
        cur = out.get(a.student_user_id)
        if (
            cur is None
            or (policy == "best" and (a.score, a.number) > (cur.score or ZERO, cur.number))
            or (policy == "last" and a.number > cur.number)
        ):
            out[a.student_user_id] = a
    return out


def analytics(db: Session, act: Actor, exam_id: uuid.UUID) -> ExamAnalytics:
    e = get_exam(db, act, exam_id)
    finish_due_attempts(db, e)
    eqs = _exam_questions(db, e.id)
    attempts = list(db.scalars(select(ExamAttempt).where(ExamAttempt.exam_id == e.id)).all())
    counted = _counted(attempts, e.attempt_policy)
    scores = [a.score for a in counted.values() if a.score is not None]
    max_score = _max_score(eqs)
    buckets: list[Bucket] = []
    if max_score > 0:
        step = max_score / 5
        for i in range(5):
            low, high = (
                (step * i).quantize(Decimal("0.01")),
                (step * (i + 1)).quantize(Decimal("0.01")),
            )
            n = sum(1 for s in scores if (low <= s < high) or (i == 4 and s == max_score))
            buckets.append(Bucket(low=low, high=high, count=n))
    answers: dict[uuid.UUID, list[ExamAnswer]] = {x.id: [] for x in eqs}
    if counted:
        for a in db.scalars(
            select(ExamAnswer).where(ExamAnswer.attempt_id.in_([c.id for c in counted.values()]))
        ).all():
            answers.setdefault(a.exam_question_id, []).append(a)
    stats = []
    for x in eqs:
        given = answers.get(x.id, [])
        answered = [a for a in given if a.response is not None]
        finals = [p for p in (final_points(a) for a in given) if p is not None]
        correct = [q.is_correct(x.kind, x.data, a.response) for a in given]
        options = None
        if x.kind in (*q.CHOICE_KINDS, "multi_choice", "true_false"):
            counts: dict[str, int] = {}
            for a in answered:
                r = a.response or {}
                picked = (
                    r.get("choices", [])
                    if x.kind == "multi_choice"
                    else [str(r.get("value")).lower()]
                    if x.kind == "true_false"
                    else [r.get("choice")]
                )
                for p in picked:
                    counts[str(p)] = counts.get(str(p), 0) + 1
            if x.kind == "true_false":
                key = "true" if x.data["correct"] else "false"
                options = [
                    OptionCount(id=v, text=v, count=counts.get(v, 0), correct=v == key)
                    for v in ("true", "false")
                ]
            else:
                right = set(x.data["correct"]) if x.kind == "multi_choice" else {x.data["correct"]}
                options = [
                    OptionCount(
                        id=o["id"],
                        text=o["text"],
                        count=counts.get(o["id"], 0),
                        correct=o["id"] in right,
                    )
                    for o in x.data["options"]
                ]
        known = [c for c in correct if c is not None]
        stats.append(
            QuestionStats(
                exam_question_id=x.id,
                position=x.position,
                kind=x.kind,
                prompt=x.prompt,
                points=x.points,
                answered=len(answered),
                average_points=(sum(finals, ZERO) / len(finals)).quantize(Decimal("0.01"))
                if finals
                else None,
                correct_rate=round(sum(known) / len(known), 4) if known else None,
                options=options,
            )
        )
    q2 = Decimal("0.01")
    return ExamAnalytics(
        students=len(_students(db, e) | {a.student_user_id for a in attempts}),
        finished=len({a.student_user_id for a in attempts if a.status != "in_progress"}),
        pending_review=sum(1 for a in attempts if a.status == "submitted"),
        max_score=max_score,
        average=(sum(scores, ZERO) / len(scores)).quantize(q2) if scores else None,
        median=Decimal(statistics.median(scores)).quantize(q2) if scores else None,
        lowest=min(scores) if scores else None,
        highest=max(scores) if scores else None,
        distribution=buckets,
        questions=stats,
    )


# --- Learner --------------------------------------------------------------------------------


def _my_exams_stmt(access: TenantAccess, student_user_id: uuid.UUID | None = None) -> Select[Exam]:
    me = student_user_id or access.principal.user.id
    return select(Exam).where(
        Exam.tenant_id == access.tenant.id,
        Exam.status.in_(("published", "closed")),
        exists().where(
            Enrollment.tenant_id == Exam.tenant_id,
            Enrollment.classroom_id == Exam.classroom_id,
            Enrollment.student_user_id == me,
            Enrollment.status == "active",
        ),
    )


def _my_exam(db: Session, access: TenantAccess, exam_id: uuid.UUID) -> Exam:
    e = db.scalar(_my_exams_stmt(access).where(Exam.id == exam_id))
    if e is None:
        raise not_found("exam")
    return e


def _my_attempts(db: Session, e: Exam, me: uuid.UUID) -> list[ExamAttempt]:
    return list(
        db.scalars(
            select(ExamAttempt)
            .where(ExamAttempt.exam_id == e.id, ExamAttempt.student_user_id == me)
            .order_by(ExamAttempt.number)
        ).all()
    )


def state(e: Exam, at: datetime) -> str:
    if exam_over(e, at):
        return "closed"
    return "open" if at >= e.opens_at else "upcoming"


def results_visible(e: Exam, att: ExamAttempt, at: datetime) -> bool:
    """A learner sees their score once the attempt is graded and the exam's policy allows."""
    if att.status != "graded":
        return False
    if e.results_released:
        return True
    if e.results_policy == "after_submit":
        return True
    if e.results_policy == "after_close":
        return exam_over(e, at)
    return False


def _key_visible(e: Exam, att: ExamAttempt, at: datetime) -> bool:
    """Per-question marks and the key only after the exam is over for everyone."""
    return results_visible(e, att, at) and exam_over(e, at)


def _my_row(db: Session, e: Exam, me: uuid.UUID, at: datetime, labels: Any) -> MyExamRow:
    classes, subjects, teachers = labels
    attempts = _my_attempts(db, e, me)
    for a in attempts:
        _finish_if_due(db, e, a, at)
    open_att = next((a for a in attempts if a.status == "in_progress"), None)
    st = state(e, at)
    visible = [a for a in attempts if results_visible(e, a, at)]
    counted = _counted(visible, e.attempt_policy).get(me)
    eqs = _exam_questions(db, e.id)
    return MyExamRow(
        id=e.id,
        title=e.title,
        classroom_name=classes.get(e.classroom_id, ""),
        subject_name=subjects.get(e.teacher_assignment_id, ""),
        teacher_name=teachers.get(e.teacher_user_id, ""),
        opens_at=e.opens_at,
        closes_at=e.closes_at,
        duration_minutes=e.duration_minutes,
        max_attempts=e.max_attempts,
        attempts_used=len(attempts),
        state=st,
        open_attempt_id=open_att.id if open_att else None,
        can_start=st == "open" and (open_att is not None or len(attempts) < e.max_attempts),
        results_visible=counted is not None,
        score=counted.score if counted else None,
        max_score=_max_score(eqs),
    )


def my_exams(
    db: Session, access: TenantAccess, student_user_id: uuid.UUID | None = None
) -> list[MyExamRow]:
    """The caller's exams, or a guardian's checked child's (read-only: no start)."""
    me = student_user_id or access.principal.user.id
    exams = list(db.scalars(_my_exams_stmt(access, me).order_by(Exam.opens_at.desc())).all())
    if not exams:
        return []
    labels = _labels(db, exams)
    at = now()
    rows = [_my_row(db, e, me, at, labels) for e in exams]
    if student_user_id is not None:
        rows = [r.model_copy(update={"can_start": False, "open_attempt_id": None}) for r in rows]
    return rows


def my_exam(db: Session, access: TenantAccess, exam_id: uuid.UUID) -> MyExamOut:
    e = _my_exam(db, access, exam_id)
    me = access.principal.user.id
    at = now()
    row = _my_row(db, e, me, at, _labels(db, [e]))
    attempts = _my_attempts(db, e, me)
    return MyExamOut(
        **row.model_dump(),
        instructions=e.instructions,
        question_count=len(_exam_questions(db, e.id)),
        high_stakes=e.high_stakes,
        attempts=[
            MyAttemptSummary(
                id=a.id,
                number=a.number,
                status=a.status,
                started_at=a.started_at,
                deadline_at=a.deadline_at,
                submitted_at=a.submitted_at,
                score=a.score if results_visible(e, a, at) else None,
            )
            for a in attempts
        ],
    )


def _lock_learner(db: Session, exam_id: uuid.UUID, me: uuid.UUID) -> None:
    """Serialise one learner's start requests for one exam (two tabs, a retried request)."""
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"exam-start:{exam_id}:{me}"},
    )


def start(
    db: Session, access: TenantAccess, exam_id: uuid.UUID, settings: Settings
) -> tuple[MyAttemptOut, bool]:
    """The open attempt if there is one (False), else a new attempt (True)."""
    e = _my_exam(db, access, exam_id)
    me = access.principal.user.id
    _lock_learner(db, e.id, me)
    at = now()
    attempts = _my_attempts(db, e, me)
    for a in attempts:
        _finish_if_due(db, e, a, at, settings)
    open_att = next((a for a in attempts if a.status == "in_progress"), None)
    if open_att is not None:
        return paper(db, e, open_att, at), False
    st = state(e, at)
    if st != "open":
        raise AppError(409, "exam_not_open", "The exam is not open now")
    if len(attempts) >= e.max_attempts:
        raise AppError(409, "attempt_limit", "No attempts left for this exam")
    eqs = _exam_questions(db, e.id)
    rng = random.SystemRandom()
    order = [str(x.id) for x in eqs]
    if e.shuffle_questions:
        rng.shuffle(order)
    options: dict[str, list[str]] = {}
    for x in eqs:
        ids = q.item_ids(x.kind, x.data)
        # Matching rights are always shuffled: in key order they would give the answer away.
        if ids and (e.shuffle_options or x.kind == "matching"):
            options[str(x.id)] = q.shuffled(ids, rng)
    att = ExamAttempt(
        tenant_id=e.tenant_id,
        school_id=e.school_id,
        exam_id=e.id,
        student_user_id=me,
        number=len(attempts) + 1,
        status="in_progress",
        started_at=at,
        deadline_at=min(at + timedelta(minutes=e.duration_minutes), e.closes_at),
        question_order=order,
        option_order=options,
        max_score=_max_score(eqs),
    )
    db.add(att)
    db.flush()
    access_audit(db, access, "exam.attempt.started", att)
    return paper(db, e, att, at), True


def access_audit(db: Session, access: TenantAccess, action: str, att: ExamAttempt) -> None:
    from school_api.modules.audit import service as audit

    audit.record(
        db,
        action,
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=att.tenant_id,
        target_type="exam_attempt",
        target_id=att.id,
        details={"exam_id": str(att.exam_id), "number": att.number},
    )


def paper(db: Session, e: Exam, att: ExamAttempt, at: datetime) -> MyAttemptOut:
    eqs = {str(x.id): x for x in _exam_questions(db, e.id)}
    answers = _answers(db, att.id)
    images = banks.images_by_id(db, {x.image_id for x in eqs.values()})
    visible = results_visible(e, att, at)
    key = _key_visible(e, att, at)
    out = []
    order = [i for i in att.question_order if i in eqs]
    for n, qid in enumerate(order, start=1):
        x = eqs[qid]
        a = answers.get(x.id)
        item_order = att.option_order.get(qid)
        out.append(
            PaperQuestion(
                exam_question_id=x.id,
                number=n,
                kind=x.kind,
                prompt=x.prompt,
                points=x.points,
                image=images.get(x.image_id) if x.image_id else None,
                data=q.public_data(x.kind, x.data, item_order),
                response=q.public_response(x.kind, x.data, a.response if a else None, item_order),
                revision=a.revision if a else 0,
                awarded=final_points(a) if key else None,
                feedback=a.feedback if (a and visible) else None,
                key=_learner_key(x, item_order) if key else None,
                explanation=x.explanation if key else None,
            )
        )
    return MyAttemptOut(
        id=att.id,
        exam_id=e.id,
        exam_title=e.title,
        number=att.number,
        status=att.status,
        started_at=att.started_at,
        deadline_at=att.deadline_at,
        submitted_at=att.submitted_at,
        server_time=at,
        results_visible=visible,
        score=att.score if visible else None,
        max_score=att.max_score,
        questions=out,
    )


def _learner_key(x: ExamQuestion, order: list[str] | None) -> dict[str, Any]:
    """The key in the learner's own terms (matching rights by this attempt's tokens)."""
    if x.kind == "matching":
        tokens = q.right_tokens(x.data, order)
        return {"matches": {pid: tok for tok, pid in tokens.items()}}
    return q.answer_key(x.kind, x.data)


def _mine(
    db: Session,
    access: TenantAccess,
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    *,
    lock: bool = False,
) -> tuple[Exam, ExamAttempt]:
    e = _my_exam(db, access, exam_id)
    stmt = select(ExamAttempt).where(
        ExamAttempt.exam_id == e.id,
        ExamAttempt.id == attempt_id,
        ExamAttempt.student_user_id == access.principal.user.id,
    )
    if lock:
        stmt = stmt.with_for_update()
    att = db.scalar(stmt)
    if att is None:
        raise not_found("attempt")
    return e, att


def my_attempt(
    db: Session, access: TenantAccess, exam_id: uuid.UUID, attempt_id: uuid.UUID, settings: Settings
) -> MyAttemptOut:
    e, att = _mine(db, access, exam_id, attempt_id, lock=True)
    at = now()
    _finish_if_due(db, e, att, at, settings)
    return paper(db, e, att, at)


def save_answers(
    db: Session,
    access: TenantAccess,
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    body: SaveAnswersIn,
    settings: Settings,
) -> SaveAnswersOut:
    e, att = _mine(db, access, exam_id, attempt_id, lock=True)
    at = now()
    if att.status != "in_progress" or at > att.deadline_at + _grace(settings):
        raise AppError(409, "attempt_closed", "This attempt is over; its answers are locked")
    eqs = {x.id: x for x in _exam_questions(db, e.id)}
    answers = _answers(db, att.id)
    saved = []
    for item in body.answers:
        x = eqs.get(item.exam_question_id)
        if x is None:
            raise invalid("Answer questions of this exam", "answers")
        try:
            response = q.clean_response(
                x.kind, x.data, item.response, att.option_order.get(str(x.id))
            )
        except q.QuestionError as err:
            raise invalid(str(err), err.field) from err
        ans = answers.get(x.id)
        if ans is not None and ans.revision >= item.revision:
            saved.append(SavedAnswer(exam_question_id=x.id, revision=ans.revision, accepted=False))
            continue
        if ans is None:
            ans = ExamAnswer(
                tenant_id=att.tenant_id,
                school_id=att.school_id,
                attempt_id=att.id,
                exam_question_id=x.id,
            )
            db.add(ans)
            answers[x.id] = ans
        ans.response = response
        ans.revision = item.revision
        ans.saved_at = at
        saved.append(SavedAnswer(exam_question_id=x.id, revision=item.revision, accepted=True))
    db.flush()
    return SaveAnswersOut(saved=saved, deadline_at=att.deadline_at, server_time=at)


def finish(
    db: Session, access: TenantAccess, exam_id: uuid.UUID, attempt_id: uuid.UUID
) -> MyAttemptOut:
    """Idempotent: finishing a finished attempt returns it as it is."""
    e, att = _mine(db, access, exam_id, attempt_id, lock=True)
    at = now()
    if att.status == "in_progress":
        _finalize(db, e, att, at, auto=at > att.deadline_at)
        access_audit(db, access, "exam.attempt.finished", att)
    return paper(db, e, att, at)


# --- Files ----------------------------------------------------------------------------------


def image_link(
    db: Session, access: TenantAccess, image_id: uuid.UUID, settings: Settings
) -> FileLink:
    """Staff of the school, or a learner with an attempt on an exam that shows the image."""
    img = db.scalar(
        select(QuestionImage).where(
            QuestionImage.tenant_id == access.tenant.id, QuestionImage.id == image_id
        )
    )
    if img is None:
        raise not_found("file")
    me = access.principal.user.id
    allowed = db.scalar(
        select(
            exists().where(
                ExamQuestion.image_id == img.id,
                ExamAttempt.exam_id == ExamQuestion.exam_id,
                ExamAttempt.student_user_id == me,
            )
        )
    )
    if not allowed:
        try:
            grading.actor(db, access, img.school_id)
            allowed = True
        except AppError:
            allowed = False
    if not allowed:
        raise not_found("file")
    token, expires = lms.file_token(
        settings, user_id=me, tenant_id=access.tenant.id, kind="qi", file_id=img.id
    )
    return FileLink(
        url=f"/api/v1/files/{token}", expires_at=expires, file=FileOut.model_validate(img)
    )
