"""Adaptive learning (phase 10, ADR-0022).

A topic is a curriculum unit (سرفصل) of a course. Evidence about a learner comes from work
that names a unit: exam answers (exam_questions.unit_id, copied from the bank question) and
graded assignments (assignments.unit_id). Content progress and attendance describe effort and
presence; they never move mastery.

- learner_mastery: per learner and unit, the current estimate with how much evidence is
  behind it. Recomputed from the evidence, never edited by hand.
- learner_profiles: per learner and school, the summary a dashboard reads: recurring mistakes,
  trend, pace, review retention, and whether a teacher should look (with the reasons). A
  teacher may override that last judgement; the override and its note are kept.
- review_items / review_logs: spaced repetition (SM-2) of the units a learner has mastered.
- learning_recommendations: what the engine suggests next, each with a reason code, its
  parameters and a confidence, and what became of it (done, dismissed, overridden).
- unit_prerequisites: which units should come before which.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt
from school_api.modules.academics.models import SchoolOwned, _in, _school_fk

MASTERY_STATUSES = ("not_started", "insufficient_data", "learning", "developing", "mastered")
INTERVENTION_LEVELS = ("insufficient_data", "none", "watch", "support")
OVERRIDE_LEVELS = ("none", "watch", "support")
REVIEW_STATES = ("review", "relearning")
REVIEW_RATINGS = ("again", "hard", "good", "easy")
REC_KINDS = ("prerequisite", "remedial", "next_content", "practice", "review", "teacher")
REC_STATUSES = ("open", "done", "dismissed", "overridden", "expired")

Fraction = Numeric(4, 3)


def _unit_fk(column: str = "unit_id", name: str | None = None) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", column],
        ["curriculum_units.tenant_id", "curriculum_units.school_id", "curriculum_units.id"],
        ondelete="CASCADE",
        name=name,
    )


def _course_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", "course_id"],
        ["courses.tenant_id", "courses.school_id", "courses.id"],
        ondelete="CASCADE",
    )


class UnitPrerequisite(CreatedAt, Base):
    __tablename__ = "unit_prerequisites"
    __table_args__ = (
        _school_fk(),
        _unit_fk("unit_id", "fk_unit_prerequisites_unit"),
        _unit_fk("prerequisite_unit_id", "fk_unit_prerequisites_prerequisite"),
        CheckConstraint("unit_id <> prerequisite_unit_id", name="not_self"),
        Index("ix_unit_prerequisites_prerequisite", "prerequisite_unit_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    prerequisite_unit_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LearnerMastery(SchoolOwned, Base):
    __tablename__ = "learner_mastery"
    __table_args__ = (
        _school_fk(),
        _unit_fk(),
        _course_fk(),
        UniqueConstraint("student_user_id", "unit_id"),
        CheckConstraint(_in("status", MASTERY_STATUSES), name="status_valid"),
        CheckConstraint("mastery BETWEEN 0 AND 1", name="mastery_range"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint("evidence_count >= 0", name="evidence_nonnegative"),
        Index("ix_learner_mastery_unit", "unit_id", "status"),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    mastery: Mapped[Decimal] = mapped_column(Fraction, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Fraction, nullable=False)
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # Decayed weight of the evidence: what "how much do we know" rests on.
    effective_evidence: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    time_spent_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_evidence_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_mastered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LearnerProfile(SchoolOwned, Base):
    __tablename__ = "learner_profiles"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("school_id", "student_user_id"),
        CheckConstraint(_in("intervention", INTERVENTION_LEVELS), name="intervention_valid"),
        CheckConstraint(
            "override_level IS NULL OR " + _in("override_level", OVERRIDE_LEVELS),
            name="override_valid",
        ),
        CheckConstraint(
            "(override_level IS NULL) = (override_by_user_id IS NULL)", name="override_by_person"
        ),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # [{"tag": str, "count": int}]: topics of questions answered wrong more than once.
    recurring_mistakes: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    recent_mean: Mapped[Decimal | None] = mapped_column(Fraction)
    previous_mean: Mapped[Decimal | None] = mapped_column(Fraction)
    declining: Mapped[bool] = mapped_column(nullable=False, default=False)
    units_mastered_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    review_retention: Mapped[Decimal | None] = mapped_column(Fraction)
    reviews_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attendance_rate_30d: Mapped[Decimal | None] = mapped_column(Fraction)
    contents_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    intervention: Mapped[str] = mapped_column(String(20), nullable=False)
    # [{"code": str, ...params}]: why the engine thinks a teacher should look.
    intervention_reasons: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    override_level: Mapped[str | None] = mapped_column(String(10))
    override_note: Mapped[str | None] = mapped_column(Text)
    override_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    override_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ReviewItem(SchoolOwned, Base):
    __tablename__ = "review_items"
    __table_args__ = (
        _school_fk(),
        _unit_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_review_items_scope_id"),
        UniqueConstraint("student_user_id", "unit_id"),
        CheckConstraint(_in("state", REVIEW_STATES), name="state_valid"),
        CheckConstraint("ease BETWEEN 1.3 AND 3.0", name="ease_range"),
        CheckConstraint("interval_days BETWEEN 0 AND 3650", name="interval_range"),
        CheckConstraint("repetitions >= 0 AND lapses >= 0", name="counts_nonnegative"),
        Index("ix_review_items_due", "tenant_id", "student_user_id", "due_at"),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    state: Mapped[str] = mapped_column(String(12), nullable=False, default="review")
    ease: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False, default=Decimal("2.5"))
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lapses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewLog(SchoolOwned, Base):
    """Append-only: one review the learner did, and what it changed."""

    __tablename__ = "review_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "review_item_id"],
            ["review_items.tenant_id", "review_items.school_id", "review_items.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(_in("rating", (*REVIEW_RATINGS, "evidence_lapse")), name="rating_valid"),
        Index("ix_review_logs_item", "review_item_id", "created_at"),
    )

    review_item_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # "evidence_lapse": new work on a mastered unit went badly, so its reviews start over.
    rating: Mapped[str] = mapped_column(String(16), nullable=False)
    interval_before: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_after: Mapped[int] = mapped_column(Integer, nullable=False)
    ease_after: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)


class LearningRecommendation(SchoolOwned, Base):
    __tablename__ = "learning_recommendations"
    __table_args__ = (
        _school_fk(),
        _unit_fk(),
        _course_fk(),
        UniqueConstraint(
            "tenant_id", "school_id", "id", name="uq_learning_recommendations_scope_id"
        ),
        CheckConstraint(_in("kind", REC_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", REC_STATUSES), name="status_valid"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint(
            "status IN ('open', 'expired') OR decided_at IS NOT NULL", name="decided_when_closed"
        ),
        CheckConstraint(
            "kind <> 'teacher' OR created_by_user_id IS NOT NULL", name="teacher_by_person"
        ),
        # One open suggestion of a kind per learner and unit.
        Index(
            "uq_learning_recommendations_open",
            "student_user_id",
            "unit_id",
            "kind",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_learning_recommendations_student", "tenant_id", "student_user_id", "status"),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False)
    # Facts behind the reason (unit titles stay out: they are looked up when shown).
    reason_params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # What to do: {"content_ids": [...], "difficulty": "easy"|..., "prerequisite_unit_id": ...}
    action: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    confidence: Mapped[Decimal] = mapped_column(Fraction, nullable=False)
    mastery_at_creation: Mapped[Decimal | None] = mapped_column(Fraction)
    status: Mapped[str] = mapped_column(
        String(12), nullable=False, default="open", server_default="open"
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
