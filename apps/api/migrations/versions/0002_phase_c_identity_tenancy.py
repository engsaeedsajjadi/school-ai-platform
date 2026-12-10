"""Phase C: schools, school-scoped memberships, guardians, support access, MFA, RLS

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10 18:23:38.605195
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHOOL_ROLES = "('school_admin', 'principal', 'vice_principal', 'teacher', 'student', 'counselor')"
TENANT_ROLES = "('organization_owner', 'organization_admin')"

# Row-level security: a row is visible only inside its tenant context, or to the user it is
# about. The app sets these per transaction (school_api.db.context). Nothing set = no rows.
TENANT = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
RLS_POLICIES = {
    "schools": TENANT,
    "memberships": f"{TENANT} OR user_id = NULLIF(current_setting('app.user_id', true), '')::uuid",
    "guardian_student_relations": (
        f"{TENANT} OR guardian_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid"
    ),
    "support_access_grants": (
        f"{TENANT} OR support_user_id = NULLIF(current_setting('app.user_id', true), '')::uuid"
    ),
}


def upgrade() -> None:
    op.create_table(
        "guardian_student_relations",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("guardian_user_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("relationship", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "relationship IN ('mother', 'father', 'legal_guardian', 'other')",
            name=op.f("ck_guardian_student_relations_relationship"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')",
            name=op.f("ck_guardian_student_relations_status_valid"),
        ),
        sa.CheckConstraint(
            "guardian_user_id <> student_user_id",
            name=op.f("ck_guardian_student_relations_not_self"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_guardian_student_relations_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["guardian_user_id"],
            ["users.id"],
            name=op.f("fk_guardian_student_relations_guardian_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_user_id"],
            ["users.id"],
            name=op.f("fk_guardian_student_relations_student_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_guardian_student_relations_tenant_id_tenants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guardian_student_relations")),
    )
    # One active relation per pair; revoked ones stay as history and do not block a new link.
    op.create_index(
        "uq_guardian_student_relations_active_pair",
        "guardian_student_relations",
        ["tenant_id", "guardian_user_id", "student_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_guardian_student_relations_guardian",
        "guardian_student_relations",
        ["guardian_user_id"],
        unique=False,
    )
    op.create_table(
        "schools",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=63), nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="Asia/Tehran", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "code ~ '^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$'", name=op.f("ck_schools_code_format")
        ),
        sa.CheckConstraint(
            "status IN ('active', 'archived')", name=op.f("ck_schools_status_valid")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_schools_tenant_id_tenants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schools")),
        sa.UniqueConstraint("tenant_id", "code", name=op.f("uq_schools_tenant_id_code")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_schools_tenant_id_id"),
    )
    op.create_table(
        "support_access_grants",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("support_user_id", sa.Uuid(), nullable=False),
        sa.Column("granted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_support_access_grants_expires_after_created")
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_support_access_grants_granted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["support_user_id"],
            ["users.id"],
            name=op.f("fk_support_access_grants_support_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_support_access_grants_tenant_id_tenants"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_support_access_grants")),
    )
    op.create_index(
        "ix_support_access_grants_support_user",
        "support_access_grants",
        ["support_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_support_access_grants_tenant", "support_access_grants", ["tenant_id"], unique=False
    )
    op.add_column(
        "auth_sessions",
        sa.Column("amr", sa.String(length=32), server_default="pwd", nullable=False),
    )
    op.add_column("memberships", sa.Column("school_id", sa.Uuid(), nullable=True))
    op.drop_index(op.f("ix_memberships_tenant_id"), table_name="memberships")
    op.drop_constraint(op.f("uq_memberships_tenant_id_user_id_role"), "memberships", type_="unique")
    op.create_unique_constraint(
        "uq_memberships_tenant_user_role_school",
        "memberships",
        ["tenant_id", "user_id", "role", "school_id"],
        postgresql_nulls_not_distinct=True,
    )
    op.create_foreign_key(
        "fk_memberships_tenant_school",
        "memberships",
        "schools",
        ["tenant_id", "school_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )
    op.add_column("users", sa.Column("mfa_totp_secret_enc", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("mfa_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("mfa_last_timestep", sa.BigInteger(), nullable=True))
    op.drop_constraint(op.f("ck_users_platform_role_valid"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_platform_role_valid"),
        "users",
        "platform_role IS NULL OR platform_role IN ('platform_super_admin', 'support_agent')",
    )
    # v1 allowed school-level roles without a school. Give each such tenant a default school
    # ("main", named after the tenant) and move those memberships into it, so existing
    # installations upgrade instead of failing on the check below. RLS is not on yet here.
    op.execute(
        f"""
        INSERT INTO schools (id, tenant_id, name, code)
        SELECT gen_random_uuid(), t.id, t.name, 'main' FROM tenants t
        WHERE EXISTS (
            SELECT 1 FROM memberships m
            WHERE m.tenant_id = t.id AND m.role IN {SCHOOL_ROLES} AND m.school_id IS NULL
        )
        """  # noqa: S608  # SCHOOL_ROLES is a module constant
    )
    op.execute(
        f"""
        UPDATE memberships m SET school_id = s.id FROM schools s
        WHERE s.tenant_id = m.tenant_id AND s.code = 'main'
          AND m.role IN {SCHOOL_ROLES} AND m.school_id IS NULL
        """  # noqa: S608  # SCHOOL_ROLES is a module constant
    )
    op.create_check_constraint(
        op.f("ck_memberships_school_role_has_school"),
        "memberships",
        f"NOT (role IN {SCHOOL_ROLES}) OR school_id IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_memberships_tenant_role_has_no_school"),
        "memberships",
        f"NOT (role IN {TENANT_ROLES}) OR school_id IS NULL",
    )
    for table, using in RLS_POLICIES.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        # Reads: tenant context or the row's own user. Writes: tenant context only.
        op.execute(f"CREATE POLICY {table}_read ON {table} FOR SELECT USING ({using})")
        op.execute(
            f"CREATE POLICY {table}_write ON {table} FOR ALL USING ({TENANT}) WITH CHECK ({TENANT})"
        )


def downgrade() -> None:
    for table in RLS_POLICIES:
        op.execute(f"DROP POLICY IF EXISTS {table}_read ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_write ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_constraint(
        op.f("ck_memberships_tenant_role_has_no_school"), "memberships", type_="check"
    )
    op.drop_constraint(op.f("ck_memberships_school_role_has_school"), "memberships", type_="check")
    op.drop_constraint(op.f("ck_users_platform_role_valid"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_platform_role_valid"),
        "users",
        "platform_role IS NULL OR platform_role IN ('platform_super_admin')",
    )
    op.drop_column("users", "mfa_last_timestep")
    op.drop_column("users", "mfa_enabled_at")
    op.drop_column("users", "mfa_totp_secret_enc")
    op.drop_constraint("fk_memberships_tenant_school", "memberships", type_="foreignkey")
    op.drop_constraint("uq_memberships_tenant_user_role_school", "memberships", type_="unique")
    op.create_unique_constraint(
        op.f("uq_memberships_tenant_id_user_id_role"),
        "memberships",
        ["tenant_id", "user_id", "role"],
        postgresql_nulls_not_distinct=False,
    )
    op.create_index(op.f("ix_memberships_tenant_id"), "memberships", ["tenant_id"], unique=False)
    op.drop_column("memberships", "school_id")
    op.drop_column("auth_sessions", "amr")
    op.drop_index("ix_support_access_grants_tenant", table_name="support_access_grants")
    op.drop_index("ix_support_access_grants_support_user", table_name="support_access_grants")
    op.drop_table("support_access_grants")
    op.drop_table("schools")
    op.drop_index("ix_guardian_student_relations_guardian", table_name="guardian_student_relations")
    op.drop_index(
        "uq_guardian_student_relations_active_pair", table_name="guardian_student_relations"
    )
    op.drop_table("guardian_student_relations")
