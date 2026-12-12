from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from school_api.db.fk_indexes import covers
from school_api.db.models import Base
from school_api.db.session import get_engine
from school_api.modules.audit import service as audit
from school_api.modules.tenancy.models import GuardianStudentRelation
from tests.conftest import World, _ensure_app_role, alembic_config, grant, make_user


def test_models_match_migrations() -> None:
    from tests.conftest import admin_engine

    with admin_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


FOREIGN_KEYS = text("""
SELECT c.conrelid::regclass::text AS tbl, c.conname,
       array(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(n, o)
             JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.n ORDER BY k.o) AS cols
FROM pg_constraint c
WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace
""")
# Valid, whole-table indexes only: a partial or half-built index does not serve every lookup.
INDEXES = text("""
SELECT i.indrelid::regclass::text AS tbl,
       array(SELECT a.attname FROM unnest(i.indkey) WITH ORDINALITY k(n, o)
             JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.n ORDER BY k.o) AS cols
FROM pg_index i JOIN pg_class t ON t.oid = i.indrelid
WHERE t.relnamespace = 'public'::regnamespace AND i.indpred IS NULL AND i.indisvalid
""")


def test_every_foreign_key_has_an_index_in_the_database() -> None:
    from tests.conftest import admin_engine

    with admin_engine.connect() as conn:
        fks = conn.execute(FOREIGN_KEYS).all()
        indexes = conn.execute(INDEXES).all()
    by_table: dict[str, list[list[str]]] = {}
    for row in indexes:
        by_table.setdefault(row.tbl, []).append(list(row.cols))
    assert len(fks) > 300
    missing = [
        f"{fk.tbl}.{fk.conname} {list(fk.cols)}"
        for fk in fks
        if not any(covers(ix, list(fk.cols)) for ix in by_table.get(fk.tbl, []))
    ]
    assert missing == []


def test_downgrade_and_upgrade_roundtrip() -> None:
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    _ensure_app_role()  # tables were re-created: grant the app role again
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0020"


def test_the_index_migration_can_be_run_again_after_an_interruption() -> None:
    """0018 builds and drops indexes outside a transaction, so an interrupted run leaves some
    done and the revision unchanged. Running the step again must finish the job."""
    from tests.conftest import admin_engine

    cfg = alembic_config()
    m0018 = ScriptDirectory.from_config(cfg).get_revision("0018").module
    (done, done_table, done_cols), (bad, bad_table, bad_cols) = m0018.INDEXES[:2]
    try:
        # A downgrade that stopped half-way: one index is already gone, the revision is 0019.
        with admin_engine.begin() as conn:
            conn.execute(text(f'DROP INDEX "{done}"'))
        command.downgrade(cfg, "0017")
        # An upgrade that stopped half-way: one index built, one left INVALID by a failed build.
        with admin_engine.begin() as conn:
            conn.execute(text(f'CREATE INDEX "{done}" ON {done_table} ({", ".join(done_cols)})'))
            conn.execute(text(f'CREATE INDEX "{bad}" ON {bad_table} ({", ".join(bad_cols)})'))
            conn.execute(
                text(
                    "UPDATE pg_index SET indisvalid = false WHERE indexrelid = CAST(:n AS regclass)"
                ),
                {"n": bad},
            )
    finally:
        command.upgrade(cfg, "head")
    with admin_engine.connect() as conn:
        valid = conn.execute(
            text(
                "SELECT count(*) FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
                "WHERE i.indisvalid AND c.relname = ANY(:names)"
            ),
            {"names": [name for name, _, _ in m0018.INDEXES]},
        ).scalar()
    assert valid == len(m0018.INDEXES)


def test_upgrade_backfills_school_for_v1_school_roles() -> None:
    """A v1 database could hold school-level roles with no school; 0002 must not abort."""
    from tests.conftest import admin_engine

    cfg = alembic_config()
    command.downgrade(cfg, "0001")
    try:
        with admin_engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO organizations (id, name) VALUES (gen_random_uuid(), 'Org');"
                    "INSERT INTO tenants (id, organization_id, name, slug) "
                    "SELECT gen_random_uuid(), id, 'Legacy School', 'legacy' FROM organizations;"
                    "INSERT INTO users (id, email, display_name, password_hash) VALUES "
                    "(gen_random_uuid(), 't@legacy.example.com', 'T', 'x'),"
                    "(gen_random_uuid(), 'o@legacy.example.com', 'O', 'x');"
                    "INSERT INTO memberships (id, tenant_id, user_id, role) "
                    "SELECT gen_random_uuid(), t.id, u.id, "
                    "CASE WHEN u.email LIKE 't@%' THEN 'teacher' ELSE 'organization_owner' END "
                    "FROM tenants t, users u"
                )
            )
        command.upgrade(cfg, "head")
    except Exception:
        # Leave a usable database for the other tests, then report the real failure.
        with admin_engine.begin() as conn:
            for table in ("memberships", "tenants", "organizations", "users"):
                conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608  # fixed names
        command.upgrade(cfg, "head")
        raise
    finally:
        _ensure_app_role()
    with admin_engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT m.role, s.code, s.name FROM memberships m "
                "LEFT JOIN schools s ON s.id = m.school_id ORDER BY m.role"
            )
        ).all()
    # The school-level role moved into a default school; the tenant-wide role stayed wide.
    assert [tuple(r) for r in rows] == [
        ("organization_owner", None, None),
        ("teacher", "main", "Legacy School"),
    ]


def test_downgrade_closes_unverified_guardian_relations(world: World, db: Session) -> None:
    """Before 0004 there was no pending state: a pending link must not come back as active."""
    parent = make_user(db, "parent@a.example.com")
    grant(db, parent, world.tenant_a, "parent_guardian")
    for status in ("pending", "active"):
        student = make_user(db, f"{status}-kid@a.example.com")
        grant(db, student, world.tenant_a, "student")
        db.add(
            GuardianStudentRelation(
                tenant_id=world.tenant_a.id,
                guardian_user_id=parent.id,
                student_user_id=student.id,
                relationship="father",
                status=status,
                verified_at=datetime.now(UTC) if status == "active" else None,
                verification_method="school_records" if status == "active" else None,
            )
        )
    db.commit()
    cfg = alembic_config()
    try:
        command.downgrade(cfg, "0003")
        from tests.conftest import admin_engine

        with admin_engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT u.email, r.status, r.revoked_at IS NOT NULL "
                    "FROM guardian_student_relations r JOIN users u ON u.id = r.student_user_id "
                    "ORDER BY u.email"
                )
            ).all()
    finally:
        command.upgrade(cfg, "head")
        _ensure_app_role()
    assert [tuple(r) for r in rows] == [
        ("active-kid@a.example.com", "active", False),
        ("pending-kid@a.example.com", "revoked", True),
    ]


def test_audit_events_are_append_only(db: Session) -> None:
    audit.record(db, "test.event", "success")
    db.commit()
    for stmt in ("UPDATE audit_events SET action = 'tampered'", "DELETE FROM audit_events"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(stmt))
        db.rollback()


def test_user_with_audit_history_cannot_be_hard_deleted(db: Session) -> None:
    """The FK is RESTRICT: deleting the actor is refused by the FK itself, instead of the
    append-only trigger failing on the update that ON DELETE SET NULL would need."""
    from sqlalchemy.exc import IntegrityError

    from tests.conftest import make_user

    user = make_user(db, "audited@a.example.com")
    audit.record(db, "test.event", "success", actor_user_id=user.id)
    db.commit()
    with pytest.raises(IntegrityError, match="fk_audit_events_actor_user_id_users"):
        db.execute(text("DELETE FROM users WHERE id = :u"), {"u": user.id})
    db.rollback()


def test_downgrade_disables_accounts_still_on_a_temporary_password(db: Session) -> None:
    """Before 0005 nothing forces a temporary password to be changed."""
    temp = make_user(db, "temp@a.example.com")
    temp.must_change_password = True
    make_user(db, "normal@a.example.com")
    db.commit()
    cfg = alembic_config()
    from tests.conftest import admin_engine

    try:
        command.downgrade(cfg, "0004")
        with admin_engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT email, is_active FROM users WHERE email LIKE '%@a.example.com' "
                    "ORDER BY email"
                )
            ).all()
    finally:
        command.upgrade(cfg, "head")
        _ensure_app_role()
    assert [tuple(r) for r in rows] == [
        ("normal@a.example.com", True),
        ("temp@a.example.com", False),
    ]
