"""Phase 3b: guardian relation verification and append-only consent records (D-17, D-26)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10 23:16:53.474694
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
REL = "guardian_student_relations"


def _replace_open_pair_index(where: str) -> None:
    op.drop_index("uq_guardian_student_relations_active_pair", table_name=REL)
    op.create_index(
        "uq_guardian_student_relations_active_pair",
        REL,
        ["tenant_id", "guardian_user_id", "student_user_id"],
        unique=True,
        postgresql_where=sa.text(where),
    )


def upgrade() -> None:
    # --- Guardian relations: pending -> verified (active) -> revoked ---------------------------
    # Relations that exist already were created by staff and stay active (not re-verified).
    op.add_column(REL, sa.Column("verified_by_user_id", sa.Uuid(), nullable=True))
    op.add_column(REL, sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(REL, sa.Column("verification_method", sa.String(length=32), nullable=True))
    op.add_column(REL, sa.Column("verification_note", sa.String(length=500), nullable=True))
    op.create_foreign_key(
        op.f("fk_guardian_student_relations_verified_by_user_id_users"),
        REL,
        "users",
        ["verified_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint(op.f("ck_guardian_student_relations_status_valid"), REL, type_="check")
    op.create_check_constraint(
        op.f("ck_guardian_student_relations_status_valid"),
        REL,
        "status IN ('pending', 'active', 'revoked')",
    )
    op.create_check_constraint(
        op.f("ck_guardian_student_relations_verification_method_valid"),
        REL,
        "verification_method IS NULL OR verification_method IN "
        "('in_person_documents', 'school_records', 'official_letter')",
    )
    op.create_check_constraint(
        op.f("ck_guardian_student_relations_verification_complete"),
        REL,
        "(verified_at IS NULL) = (verification_method IS NULL)",
    )
    op.alter_column(REL, "status", server_default="pending")
    _replace_open_pair_index("status IN ('pending', 'active')")

    # --- Consent records -----------------------------------------------------------------------
    op.create_table(
        "consent_records",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("guardian_user_id", sa.Uuid(), nullable=False),
        sa.Column("relation_id", sa.Uuid(), nullable=False),
        sa.Column("consent_type", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "consent_type IN "
            "('data_processing', 'class_recording', 'ai_tutoring', 'media_publication')",
            name=op.f("ck_consent_records_consent_type_valid"),
        ),
        sa.CheckConstraint(
            "decision IN ('granted', 'withdrawn')", name=op.f("ck_consent_records_decision_valid")
        ),
        sa.ForeignKeyConstraint(
            ["guardian_user_id"],
            ["users.id"],
            name=op.f("fk_consent_records_guardian_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["relation_id"],
            ["guardian_student_relations.id"],
            name=op.f("fk_consent_records_relation_id_guardian_student_relations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_user_id"],
            ["users.id"],
            name=op.f("fk_consent_records_student_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_consent_records_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent_records")),
    )
    op.create_index(
        "ix_consent_records_student_type",
        "consent_records",
        ["tenant_id", "student_user_id", "consent_type", "created_at"],
        unique=False,
    )
    op.execute("ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE consent_records FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY consent_records_tenant ON consent_records FOR ALL "
        f"USING ({TENANT}) WITH CHECK ({TENANT})"
    )
    # A consent decision is evidence: like audit_events it is append-only for every role.
    # Foreign keys are RESTRICT, so deleting a tenant or user with consent history fails
    # loudly; erasure under a retention policy (phase 12) has to lift the trigger on purpose.
    op.execute(
        """
        CREATE FUNCTION consent_records_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'consent_records is append-only'
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER consent_records_no_update_delete BEFORE UPDATE OR DELETE "
        "ON consent_records FOR EACH ROW EXECUTE FUNCTION consent_records_append_only()"
    )
    op.execute(
        "CREATE TRIGGER consent_records_no_truncate BEFORE TRUNCATE ON consent_records "
        "FOR EACH STATEMENT EXECUTE FUNCTION consent_records_append_only()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS consent_records_no_truncate ON consent_records")
    op.execute("DROP TRIGGER IF EXISTS consent_records_no_update_delete ON consent_records")
    op.execute("DROP FUNCTION IF EXISTS consent_records_append_only()")
    op.drop_index("ix_consent_records_student_type", table_name="consent_records")
    op.drop_table("consent_records")

    # Before this revision there was no pending state: an unverified relation must not
    # become an active one, so it is closed instead.
    op.execute(
        "UPDATE guardian_student_relations SET status = 'revoked', revoked_at = now() "
        "WHERE status = 'pending'"
    )
    _replace_open_pair_index("status = 'active'")
    op.alter_column(REL, "status", server_default="active")
    op.drop_constraint(
        op.f("ck_guardian_student_relations_verification_complete"), REL, type_="check"
    )
    op.drop_constraint(
        op.f("ck_guardian_student_relations_verification_method_valid"), REL, type_="check"
    )
    op.drop_constraint(op.f("ck_guardian_student_relations_status_valid"), REL, type_="check")
    op.create_check_constraint(
        op.f("ck_guardian_student_relations_status_valid"),
        REL,
        "status IN ('active', 'revoked')",
    )
    op.drop_constraint(
        op.f("fk_guardian_student_relations_verified_by_user_id_users"), REL, type_="foreignkey"
    )
    op.drop_column(REL, "verification_note")
    op.drop_column(REL, "verification_method")
    op.drop_column(REL, "verified_at")
    op.drop_column(REL, "verified_by_user_id")
