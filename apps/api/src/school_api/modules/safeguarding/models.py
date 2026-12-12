"""Safeguarding (spec v2 §4.1 Counselor, §21.4 child protection).

- A safety report lets any member of a school (student, guardian, teacher, staff) tell the
  school about bullying, harassment, inappropriate content or contact, or a concern for a
  child's wellbeing. Only the reporter and the school's safeguarding staff (school admin,
  principal, counselor, organization admins) read it; every decision is audited.
- A counseling note is a counselor's private record about one student. Only counselors of the
  student's school read or add notes, and every read is audited. The text is encrypted with
  SCHOOL_DATA_ENCRYPTION_KEY; notes are never edited (a correction is a new note).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _school_fk

REPORT_CATEGORIES = (
    "bullying",
    "harassment",
    "inappropriate_content",
    "unknown_contact",
    "wellbeing_concern",
    "other",
)
REPORT_CONTEXTS = ("live_class", "conversation", "ai_tutor", "content", "school", "other")
REPORT_STATUSES = ("open", "in_review", "resolved", "dismissed")


class SafetyReport(SchoolOwned, Base):
    __tablename__ = "safety_reports"
    __table_args__ = (
        _school_fk(),
        CheckConstraint(_in("category", REPORT_CATEGORIES), name="category_valid"),
        CheckConstraint(_in("context", REPORT_CONTEXTS), name="context_valid"),
        CheckConstraint(_in("status", REPORT_STATUSES), name="status_valid"),
        CheckConstraint("char_length(description) BETWEEN 10 AND 4000", name="description_length"),
        CheckConstraint("(status = 'open') = (handled_at IS NULL)", name="handled_when_not_open"),
        Index("ix_safety_reports_school", "school_id", "status", "created_at"),
        Index("ix_safety_reports_reporter", "reporter_user_id", "created_at"),
    )

    reporter_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    context: Mapped[str] = mapped_column(String(16), nullable=False)
    context_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    handled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(1000), nullable=True)


class CounselingNote(SchoolOwned, Base):
    __tablename__ = "counseling_notes"
    __table_args__ = (
        _school_fk(),
        Index("ix_counseling_notes_student", "tenant_id", "student_user_id", "created_at"),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    body_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    follow_up_on: Mapped[date | None] = mapped_column(Date, nullable=True)
