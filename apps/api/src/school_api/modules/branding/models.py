"""Organization and school branding (REM-010, spec v2 §5.2 and §11.1).

One row for the organization (school_id NULL) and at most one for each school. A school's own
values win over the organization's, field by field. The logo is a raster image in object
storage (PNG, JPEG or WebP; never SVG, which can carry script), served from a public,
immutable URL so that e-mails can show it.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk, utcnow

LOGO_TYPES = ("image/png", "image/jpeg", "image/webp")


class Branding(UUIDPk, CreatedAt, Base):
    __tablename__ = "brandings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id"],
            ["schools.tenant_id", "schools.id"],
            ondelete="CASCADE",
            name="fk_brandings_school",
        ),
        CheckConstraint("primary_color ~ '^#[0-9a-f]{6}$'", name="color_format"),
        CheckConstraint("char_length(display_name) BETWEEN 2 AND 120", name="display_name_length"),
        CheckConstraint(
            "(logo_key IS NULL) = (logo_mime IS NULL)"
            " AND (logo_key IS NULL) = (logo_size IS NULL)"
            " AND (logo_key IS NULL) = (logo_sha256 IS NULL)",
            name="logo_complete",
        ),
        CheckConstraint(
            "logo_mime IS NULL OR logo_mime IN ('image/png', 'image/jpeg', 'image/webp')",
            name="logo_mime_valid",
        ),
        # One organization row and one per school (NULL school_id counts as one value).
        Index(
            "uq_brandings_scope",
            "tenant_id",
            "school_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    primary_color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    logo_key: Mapped[str | None] = mapped_column(String(300), nullable=True, unique=True)
    logo_mime: Mapped[str | None] = mapped_column(String(32), nullable=True)
    logo_size: Mapped[int | None] = mapped_column(nullable=True)
    logo_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
