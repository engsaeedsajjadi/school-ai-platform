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
    "academic_deputy",
    "regional_admin",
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
    "academic_deputy",
    "teacher",
    "student",
    "counselor",
)
TENANT_WIDE_ROLES = ("organization_owner", "organization_admin")
# Roles scoped to a region (province, region or district) and every school below it.
REGION_SCOPED_ROLES = ("regional_admin",)
REGION_KINDS = ("province", "region", "district")
# Which kind of region may be the parent of which (None = top level).
REGION_PARENT_KIND: dict[str, str | None] = {
    "province": None,
    "region": "province",
    "district": "region",
}
SLUG_PATTERN = r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$"
GUARDIAN_RELATIONSHIPS = ("mother", "father", "legal_guardian", "other")
# A relation starts pending; school staff verify it (D-17) before the guardian sees the child.
GUARDIAN_RELATION_STATUSES = ("pending", "active", "revoked")
GUARDIAN_VERIFICATION_METHODS = ("in_person_documents", "school_records", "official_letter")
# What a guardian can consent to on behalf of a child (D-17, D-26). Features that need one
# (class recording in phase 7, AI tutoring in phase 6) check it server-side.
CONSENT_TYPES = ("data_processing", "class_recording", "ai_tutoring", "media_publication")
CONSENT_DECISIONS = ("granted", "withdrawn")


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


class Region(UUIDPk, CreatedAt, Base):
    """Province, region or district inside a tenant. Row-level security: migration 0003."""

    __tablename__ = "regions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        UniqueConstraint("tenant_id", "id", name="uq_regions_tenant_id_id"),
        ForeignKeyConstraint(
            ["tenant_id", "parent_id"],
            ["regions.tenant_id", "regions.id"],
            name="fk_regions_tenant_parent",
            ondelete="RESTRICT",
        ),
        CheckConstraint(_in_list("kind", REGION_KINDS), name="kind_valid"),
        CheckConstraint(f"code ~ '{SLUG_PATTERN}'", name="code_format"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
        Index("ix_regions_tenant_parent", "tenant_id", "parent_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(63), nullable=False)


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
        ForeignKeyConstraint(
            ["tenant_id", "region_id"],
            ["regions.tenant_id", "regions.id"],
            name="fk_schools_tenant_region",
            ondelete="RESTRICT",
        ),
        Index("ix_schools_tenant_region", "tenant_id", "region_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    region_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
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
            "region_id",
            name="uq_memberships_tenant_user_role_scope",
            postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["tenant_id", "school_id"],
            ["schools.tenant_id", "schools.id"],
            name="fk_memberships_tenant_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "region_id"],
            ["regions.tenant_id", "regions.id"],
            name="fk_memberships_tenant_region",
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
        CheckConstraint(
            f"({_in_list('role', REGION_SCOPED_ROLES)}) = "
            "(region_id IS NOT NULL AND school_id IS NULL)",
            name="region_role_has_region",
        ),
        CheckConstraint(
            f"region_id IS NULL OR ({_in_list('role', REGION_SCOPED_ROLES)})",
            name="region_only_for_region_roles",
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
    region_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )


class GuardianStudentRelation(UUIDPk, CreatedAt, Base):
    """Who may see which child. Created by authorised school staff, never by the parent.

    A new relation is pending until staff verify it (documents, school records or an official
    letter); only an active relation gives the guardian access to the child.
    """

    __tablename__ = "guardian_student_relations"
    __table_args__ = (
        # One open (pending or active) relation per pair; revoked rows stay as history.
        Index(
            "uq_guardian_student_relations_active_pair",
            "tenant_id",
            "guardian_user_id",
            "student_user_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'active')"),
        ),
        CheckConstraint("guardian_user_id <> student_user_id", name="not_self"),
        CheckConstraint(_in_list("relationship", GUARDIAN_RELATIONSHIPS), name="relationship"),
        CheckConstraint(_in_list("status", GUARDIAN_RELATION_STATUSES), name="status_valid"),
        CheckConstraint(
            "verification_method IS NULL OR "
            + _in_list("verification_method", GUARDIAN_VERIFICATION_METHODS),
            name="verification_method_valid",
        ),
        # Verified means: who, when and how are all recorded.
        CheckConstraint(
            "(verified_at IS NULL) = (verification_method IS NULL)", name="verification_complete"
        ),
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
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verification_note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ConsentRecord(UUIDPk, CreatedAt, Base):
    """One guardian decision about one kind of processing for one child. Append-only.

    The current state of a consent is the latest decision for (student, consent_type) by any
    guardian with an active relation: a withdrawal by either parent wins until a new grant.
    The runtime role may only SELECT and INSERT here (see migration 0004), so history cannot
    be rewritten from the application.
    """

    __tablename__ = "consent_records"
    __table_args__ = (
        CheckConstraint(_in_list("consent_type", CONSENT_TYPES), name="consent_type_valid"),
        CheckConstraint(_in_list("decision", CONSENT_DECISIONS), name="decision_valid"),
        Index(
            "ix_consent_records_student_type",
            "tenant_id",
            "student_user_id",
            "consent_type",
            "created_at",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    relation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("guardian_student_relations.id", ondelete="RESTRICT"), nullable=False
    )
    consent_type: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    # The version of the policy text the guardian was shown when deciding.
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)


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
