"""Question banks, exams, attempts and answers (phase 6b).

- A question bank belongs to one school; every teacher of the school (assessment.author) may
  use it, and its author or staff (assessment.manage) edit it. Questions carry a category,
  topic tags and a difficulty. The answer key lives in `data` (JSONB), validated by kind in
  `exams.questions`; it never leaves the API towards a learner before results are released.
- An exam hangs off a teacher assignment (class + subject + teacher), like an assignment.
  Questions are copied into exam_questions when added, so editing the bank later does not
  change an exam that was already taken.
- An attempt has a status, a start and a hard deadline (the earlier of start + duration and
  the exam's close time). Answers are saved with a client revision, so a resend or a late
  arriving old save never overwrites a newer answer. After the deadline the attempt is
  finished, graded automatically where the kind allows it, and its answers are locked.
- Every score change by a person is appended to exam_score_events (append-only by trigger).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk
from school_api.modules.assignments.models import StoredFileColumns
from school_api.modules.grading.models import Score
from school_api.modules.planning.models import unit_fk

QUESTION_KINDS = (
    "single_choice",
    "multi_choice",
    "essay",
    "fill_blank",
    "true_false",
    "matching",
    "short_answer",
    "image",
)
DIFFICULTIES = ("easy", "medium", "hard")
EXAM_STATUSES = ("draft", "published", "closed")
RESULTS_POLICIES = ("after_submit", "after_close", "manual")
ATTEMPT_POLICIES = ("best", "last")
ATTEMPT_STATUSES = ("in_progress", "submitted", "graded")


class QuestionBank(SchoolOwned, Base):
    __tablename__ = "question_banks"
    __table_args__ = (
        _school_fk(),
        _parent_fk("subject_id", "subjects"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_question_banks_scope_id"),
        UniqueConstraint("school_id", "title"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class QuestionCategory(SchoolOwned, Base):
    __tablename__ = "question_categories"
    __table_args__ = (
        _parent_fk("bank_id", "question_banks"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_question_categories_scope_id"),
        UniqueConstraint("bank_id", "name"),
    )

    bank_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


class QuestionImage(StoredFileColumns, SchoolOwned, Base):
    """An image shown with a question. Never changed: a new image is a new row, so exams
    that copied a question keep showing the picture they were taken with."""

    __tablename__ = "question_images"
    __table_args__ = (
        _parent_fk("bank_id", "question_banks"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_question_images_scope_id"),
    )

    bank_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Question(SchoolOwned, Base):
    __tablename__ = "questions"
    __table_args__ = (
        _parent_fk("bank_id", "question_banks"),
        # Deleting a category or a question clears the reference first (service).
        _parent_fk("category_id", "question_categories"),
        _parent_fk("image_id", "question_images"),
        unit_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_questions_scope_id"),
        CheckConstraint(_in("kind", QUESTION_KINDS), name="kind_valid"),
        CheckConstraint(_in("difficulty", DIFFICULTIES), name="difficulty_valid"),
        CheckConstraint("points > 0", name="points_positive"),
        CheckConstraint("kind <> 'image' OR image_id IS NOT NULL", name="image_has_image"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_questions_bank", "bank_id", "kind", "difficulty"),
        Index("ix_questions_tags", "tags", postgresql_using="gin"),
    )

    bank_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    points: Mapped[Decimal] = mapped_column(Score, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(8), nullable=False)
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), nullable=False, default=list, server_default="{}"
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # The curriculum unit (سرفصل) this question assesses: what adaptive learning counts it for.
    unit_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class Exam(SchoolOwned, Base):
    __tablename__ = "exams"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "teacher_assignment_id", "classroom_id", "teacher_user_id"],
            [
                "teacher_assignments.tenant_id",
                "teacher_assignments.school_id",
                "teacher_assignments.id",
                "teacher_assignments.classroom_id",
                "teacher_assignments.teacher_user_id",
            ],
            ondelete="RESTRICT",
            name="fk_exams_teacher_assignment",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_exams_scope_id"),
        CheckConstraint(_in("status", EXAM_STATUSES), name="status_valid"),
        CheckConstraint(_in("results_policy", RESULTS_POLICIES), name="results_policy_valid"),
        CheckConstraint(_in("attempt_policy", ATTEMPT_POLICIES), name="attempt_policy_valid"),
        CheckConstraint("closes_at > opens_at", name="window_ordered"),
        CheckConstraint("duration_minutes BETWEEN 1 AND 600", name="duration_range"),
        CheckConstraint("max_attempts BETWEEN 1 AND 10", name="attempts_range"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_exams_classroom", "classroom_id", "status"),
        Index("ix_exams_teacher", "teacher_user_id"),
    )

    teacher_assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    attempt_policy: Mapped[str] = mapped_column(
        String(8), nullable=False, default="best", server_default="best"
    )
    shuffle_questions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shuffle_options: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    results_policy: Mapped[str] = mapped_column(
        String(16), nullable=False, default="after_close", server_default="after_close"
    )
    results_released: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # An important exam: no score reaches the learner before a teacher finished grading.
    high_stakes: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class ExamQuestion(SchoolOwned, Base):
    """A copy of a bank question inside one exam, with its own points and place."""

    __tablename__ = "exam_questions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "exam_id"],
            ["exams.tenant_id", "exams.school_id", "exams.id"],
            ondelete="CASCADE",
        ),
        _parent_fk("question_id", "questions"),
        _parent_fk("image_id", "question_images"),
        unit_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_exam_questions_scope_id"),
        UniqueConstraint("exam_id", "id", name="uq_exam_questions_exam_id"),
        UniqueConstraint("exam_id", "position", deferrable=True, initially="DEFERRED"),
        UniqueConstraint("exam_id", "question_id"),
        CheckConstraint(_in("kind", QUESTION_KINDS), name="kind_valid"),
        CheckConstraint("points > 0", name="points_positive"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    exam_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    question_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    points: Mapped[Decimal] = mapped_column(Score, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(8), nullable=False)
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), nullable=False, default=list, server_default="{}"
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # Copied from the bank question; the teacher may change it for this exam.
    unit_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class ExamAttempt(SchoolOwned, Base):
    __tablename__ = "exam_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "exam_id"],
            ["exams.tenant_id", "exams.school_id", "exams.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_exam_attempts_scope_id"),
        UniqueConstraint("exam_id", "student_user_id", "number"),
        # At most one open attempt per learner and exam.
        Index(
            "uq_exam_attempts_one_open",
            "exam_id",
            "student_user_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        CheckConstraint(_in("status", ATTEMPT_STATUSES), name="status_valid"),
        CheckConstraint("number >= 1", name="number_positive"),
        CheckConstraint("deadline_at > started_at", name="deadline_after_start"),
        CheckConstraint(
            "(status = 'in_progress') = (submitted_at IS NULL)", name="submitted_when_done"
        ),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= max_score)", name="score_range"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_exam_attempts_student", "tenant_id", "student_user_id"),
    )

    exam_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # True when the deadline ended the attempt rather than the learner.
    auto_submitted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # The order this learner sees: exam question ids, and option (or match) ids per question.
    question_order: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    option_order: Mapped[dict[str, list[str]]] = mapped_column(JSONB, nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Score, nullable=True)
    max_score: Mapped[Decimal] = mapped_column(Score, nullable=False)
    pending_review: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class ExamAnswer(SchoolOwned, Base):
    __tablename__ = "exam_answers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "attempt_id"],
            ["exam_attempts.tenant_id", "exam_attempts.school_id", "exam_attempts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "exam_question_id"],
            ["exam_questions.tenant_id", "exam_questions.school_id", "exam_questions.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_exam_answers_scope_id"),
        UniqueConstraint("attempt_id", "exam_question_id"),
        CheckConstraint("revision >= 0", name="revision_nonnegative"),
        CheckConstraint("auto_points IS NULL OR auto_points >= 0", name="auto_nonnegative"),
        CheckConstraint("manual_points IS NULL OR manual_points >= 0", name="manual_nonnegative"),
        CheckConstraint(
            "manual_points IS NULL OR graded_by_user_id IS NOT NULL", name="manual_by_person"
        ),
    )

    attempt_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    exam_question_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    response: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set by the rules for kinds that have an answer key; NULL means a person must grade it.
    auto_points: Mapped[Decimal | None] = mapped_column(Score, nullable=True)
    manual_points: Mapped[Decimal | None] = mapped_column(Score, nullable=True)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    graded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExamScoreEvent(SchoolOwned, Base):
    """Append-only: a person set or changed the points of one answer."""

    __tablename__ = "exam_score_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "attempt_id"],
            ["exam_attempts.tenant_id", "exam_attempts.school_id", "exam_attempts.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_exam_score_events_attempt", "attempt_id", "created_at"),
    )

    attempt_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    exam_question_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    old_points: Mapped[Decimal | None] = mapped_column(Score, nullable=True)
    new_points: Mapped[Decimal] = mapped_column(Score, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
