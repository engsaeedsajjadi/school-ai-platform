import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk, utcnow

# "school_setup" is one workbook with a sheet per kind of school data (D-112, setup.py).
IMPORT_KINDS = ("students", "teachers", "school_setup")
IMPORT_ROLE = {"students": "student", "teachers": "teacher"}
BATCH_STATUSES = ("validating", "validated", "invalid", "committing", "committed", "failed")
ROW_STATUSES = ("valid", "invalid", "skipped", "created", "linked")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ImportBatch(UUIDPk, CreatedAt, Base):
    """One uploaded spreadsheet of students or teachers for one school.

    validating -> validated | invalid (worker parses and checks every row)
    validated -> committing -> committed | failed (worker creates accounts and memberships)
    The file is dropped once the batch is committed or invalid.
    """

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(_in("kind", IMPORT_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", BATCH_STATUSES), name="status_valid"),
        ForeignKeyConstraint(
            ["tenant_id", "school_id"],
            ["schools.tenant_id", "schools.id"],
            name="fk_import_batches_tenant_school",
            ondelete="CASCADE",
        ),
        Index("ix_import_batches_tenant_created", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="validating", server_default="validating"
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    invalid_rows: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_accounts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    linked_accounts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Whole-file problem (bad format, too many rows), as an error code.
    error: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Temporary passwords of new accounts (AES-GCM, SCHOOL_DATA_ENCRYPTION_KEY). Readable once
    # by the uploader, then erased; erased anyway when it expires.
    credentials_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    credentials_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # school_setup: the sheets the uploader may write (checked again at commit), and the
    # counts per sheet that validation and commit found.
    options: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class ImportRow(UUIDPk, Base):
    """One data row of a batch with what the validation found."""

    __tablename__ = "import_rows"
    __table_args__ = (
        CheckConstraint(_in("status", ROW_STATUSES), name="status_valid"),
        UniqueConstraint(
            "batch_id",
            "sheet",
            "row_number",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_import_rows_tenant", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    # school_setup: the sheet key (e.g. "classes"); None for a one-sheet person import.
    sheet: Mapped[str | None] = mapped_column(String(32), nullable=True)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # A short description of the row for the preview (e.g. the class name).
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    # Error or note codes, e.g. ["email_invalid"] or ["existing_account"]; "code:column" names
    # the column a problem is in.
    issues: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    # school_setup: the row's cells by field, shown in the preview; erased at commit.
    data: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
