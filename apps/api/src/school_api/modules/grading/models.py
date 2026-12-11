"""Rubrics and grades (phase 6).

- A rubric belongs to a school and lists criteria with their points. Once a grade used it,
  its criteria are frozen (a copy is the way to change it), so old grades keep their meaning.
- A grade is one learner's score for one piece of work. It is always written by a person:
  `graded_by_user_id` is required and only the grading endpoints (teachers and staff) write
  it. An AI suggestion (phase 9) can only become a grade through a teacher (D-41).
- Every change of a grade appends a row to `grade_events` (append-only, by trigger), with
  who changed it, from what to what, and why. The audit log records the same change.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk

GRADE_SOURCES = ("assignment",)
Score = Numeric(7, 2)


class Rubric(SchoolOwned, Base):
    __tablename__ = "rubrics"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_rubrics_scope_id"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class RubricCriterion(SchoolOwned, Base):
    __tablename__ = "rubric_criteria"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "rubric_id"],
            ["rubrics.tenant_id", "rubrics.school_id", "rubrics.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_rubric_criteria_scope_id"),
        UniqueConstraint("rubric_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
        CheckConstraint("max_points > 0", name="points_positive"),
    )

    rubric_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    max_points: Mapped[Decimal] = mapped_column(Score, nullable=False)


class Grade(SchoolOwned, Base):
    __tablename__ = "grades"
    __table_args__ = (
        _school_fk(),
        _parent_fk("assignment_id", "assignments"),
        _parent_fk("rubric_id", "rubrics"),
        _parent_fk("submission_id", "submissions"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_grades_scope_id"),
        # One grade per learner per piece of work.
        UniqueConstraint("assignment_id", "student_user_id"),
        CheckConstraint(_in("source", GRADE_SOURCES), name="source_valid"),
        CheckConstraint(
            "(source = 'assignment') = (assignment_id IS NOT NULL)", name="source_matches"
        ),
        CheckConstraint("max_score > 0", name="max_positive"),
        CheckConstraint("score >= 0 AND score <= max_score", name="score_in_range"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_grades_student", "tenant_id", "student_user_id"),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    submission_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    rubric_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    score: Mapped[Decimal] = mapped_column(Score, nullable=False)
    max_score: Mapped[Decimal] = mapped_column(Score, nullable=False)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Always a person (D-41).
    graded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    graded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class GradeCriterionScore(Base):
    __tablename__ = "grade_criterion_scores"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "grade_id"],
            ["grades.tenant_id", "grades.school_id", "grades.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "criterion_id"],
            ["rubric_criteria.tenant_id", "rubric_criteria.school_id", "rubric_criteria.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("points >= 0", name="points_non_negative"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    grade_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    criterion_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    points: Mapped[Decimal] = mapped_column(Score, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class GradeEvent(UUIDPk, CreatedAt, Base):
    """Append-only history of a grade (trigger in migration 0010)."""

    __tablename__ = "grade_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "grade_id"],
            ["grades.tenant_id", "grades.school_id", "grades.id"],
            ondelete="RESTRICT",
        ),
        Index("ix_grade_events_grade", "grade_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    grade_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    old_score: Mapped[Decimal | None] = mapped_column(Score, nullable=True)
    new_score: Mapped[Decimal] = mapped_column(Score, nullable=False)
    old_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
