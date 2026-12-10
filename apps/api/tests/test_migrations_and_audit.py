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


def test_audit_events_are_append_only(db: Session) -> None:
    audit.record(db, "test.event", "success")
    db.commit()
    for stmt in ("UPDATE audit_events SET action = 'tampered'", "DELETE FROM audit_events"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(stmt))
        db.rollback()
