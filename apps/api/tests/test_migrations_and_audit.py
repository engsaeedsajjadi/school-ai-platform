import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from school_api.db.models import Base
from school_api.db.session import get_engine
from school_api.modules.audit import service as audit
from tests.conftest import _ensure_app_role, alembic_config


def test_models_match_migrations() -> None:
    from tests.conftest import admin_engine

    with admin_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_downgrade_and_upgrade_roundtrip() -> None:
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    _ensure_app_role()  # tables were re-created: grant the app role again
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0002"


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
