import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base, CreatedAt, UUIDPk

# Tenant-scoped roles. Platform roles live on users.platform_role.
TENANT_ROLES = (
    "organization_owner",
    "organization_admin",
    "school_admin",
    "principal",
    "vice_principal",
    "teacher",
    "student",
    "parent_guardian",
    "counselor",
    "content_manager",
    "auditor",
)
# Roles that only make sense inside one school, and roles that span the whole tenant.
SCHOOL_SCOPED_ROLES = (
    "school_admin",
    "principal",
    "vice_principal",
    "teacher",
    "student",
    "counselor",
)
TENANT_WIDE_ROLES = ("organization_owner", "organization_admin")
SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$"
GUARDIAN_RELATIONSHIPS = ("mother", "father", "legal_guardian", "other")


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Organization(UUIDPk, CreatedAt, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)


class Tenant(UUIDPk, CreatedAt, Base):
    """The security and data-isolation boundary."""

    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint(_in_list("status", ("active", "suspended")), name="status_valid"),
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_format"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(63), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )


class School(UUIDPk, CreatedAt, Base):
    """A school (campus) inside a tenant. Row-level security: see migration 0002."""

    __tablename__ = "schools"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        # Lets child tables reference (tenant_id, school_id) so a row can never point at a
        # school of another tenant.
        UniqueConstraint("tenant_id", "id", name="uq_schools_tenant_id_id"),
        CheckConstraint(_in_list("status", ("active", "archived")), name="status_valid"),
        CheckConstraint(f"code ~ '{SLUG_PATTERN}'", name="code_format"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(63), nullable=False)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Asia/Tehran", server_default="Asia/Tehran"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )


class Membership(UUIDPk, CreatedAt, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "role",
            "school_id",
            name="uq_memberships_tenant_user_role_school",
            postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["tenant_id", "school_id"],
            ["schools.tenant_id", "schools.id"],
            name="fk_memberships_tenant_school",
            ondelete="CASCADE",
        ),
        CheckConstraint(_in_list("role", TENANT_ROLES), name="role_valid"),
        CheckConstraint(_in_list("status", ("active", "suspended")), name="status_valid"),
        CheckConstraint(
            f"NOT ({_in_list('role', SCHOOL_SCOPED_ROLES)}) OR school_id IS NOT NULL",
            name="school_role_has_school",
        ),
        CheckConstraint(
            f"NOT ({_in_list('role', TENANT_WIDE_ROLES)}) OR school_id IS NULL",
            name="tenant_role_has_no_school",
        ),
        Index("ix_memberships_user_id", "user_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )


class GuardianStudentRelation(UUIDPk, CreatedAt, Base):
    """Who may see which child. Created only by authorised school staff, never by the parent."""

    __tablename__ = "guardian_student_relations"
    __table_args__ = (
        # One active relation per pair; revoked rows stay as history (re-linking is allowed).
        Index(
            "uq_guardian_student_relations_active_pair",
            "tenant_id",
            "guardian_user_id",
            "student_user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        CheckConstraint("guardian_user_id <> student_user_id", name="not_self"),
        CheckConstraint(_in_list("relationship", GUARDIAN_RELATIONSHIPS), name="relationship"),
        CheckConstraint(_in_list("status", ("active", "revoked")), name="status_valid"),
        Index("ix_guardian_student_relations_guardian", "guardian_user_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    relationship: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupportAccessGrant(UUIDPk, CreatedAt, Base):
    """Time-bound, read-only access for a platform support agent, granted by the tenant."""

    __tablename__ = "support_access_grants"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        Index("ix_support_access_grants_support_user", "support_user_id"),
        Index("ix_support_access_grants_tenant", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    support_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
