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
from tests.conftest import alembic_config


def test_models_match_migrations() -> None:
    with get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_downgrade_and_upgrade_roundtrip() -> None:
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0001"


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
