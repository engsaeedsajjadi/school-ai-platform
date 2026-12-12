"""Student transfers between the schools of one organization (REM-011, spec v2 §5.5).

Two steps: staff of the student's school ask (`requested`), staff of the receiving school
accept or reject; the asking school may cancel while it waits. Accepting ends the student's
classes at the old school, suspends the old school's student role and gives the new one, in
one transaction. Every row stays as history; nothing is deleted.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _school_fk

TRANSFER_STATUSES = ("requested", "accepted", "rejected", "cancelled")


class SchoolTransfer(SchoolOwned, Base):
    """school_id is the school the student leaves; to_school_id the one that receives."""

    __tablename__ = "school_transfers"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "to_school_id"],
            ["schools.tenant_id", "schools.id"],
            ondelete="CASCADE",
            name="fk_school_transfers_to_school",
        ),
        CheckConstraint(_in("status", TRANSFER_STATUSES), name="status_valid"),
        CheckConstraint("to_school_id <> school_id", name="different_schools"),
        CheckConstraint(
            "(status = 'requested') = (decided_at IS NULL)", name="decided_when_not_requested"
        ),
        CheckConstraint("char_length(reason) BETWEEN 3 AND 1000", name="reason_length"),
        # One open request per student at a time.
        Index(
            "uq_school_transfers_one_open",
            "tenant_id",
            "student_user_id",
            unique=True,
            postgresql_where=text("status = 'requested'"),
        ),
        Index("ix_school_transfers_from", "school_id", "status", "created_at"),
        Index("ix_school_transfers_to", "to_school_id", "status", "created_at"),
    )

    to_school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="requested")
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    # Filled when accepted: what changed, for the history view.
    ended_enrollments: Mapped[int | None] = mapped_column(nullable=True)
    target_classroom_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
