"""Erasure of a person's data on request (REM-014 part 2, D-109).

An organization admin asks; the erasure runs after a grace period (SCHOOL_DATA_ERASURE_GRACE_DAYS)
in which it can be cancelled. The row stays as the record that it happened, with counts only.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk
from school_api.modules.academics.models import _in

ERASURE_STATUSES = ("scheduled", "completed", "cancelled", "failed")


class DataErasureRequest(UUIDPk, CreatedAt, Base):
    __tablename__ = "data_erasure_requests"
    __table_args__ = (
        CheckConstraint(_in("status", ERASURE_STATUSES), name="status_valid"),
        CheckConstraint("char_length(reason) BETWEEN 3 AND 1000", name="reason_length"),
        # One waiting erasure per person and organization.
        Index(
            "uq_data_erasure_requests_one_open",
            "tenant_id",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'scheduled'"),
        ),
        Index("ix_data_erasure_requests_tenant_created", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    # No foreign key: the person's account may be anonymised, but never deleted, by the run.
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="scheduled")
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # What the run removed or rewrote, as counts per table; never any of the data itself.
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
