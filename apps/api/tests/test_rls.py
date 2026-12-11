"""PostgreSQL row-level security, exercised directly as the application's database role."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from school_api.db.context import set_tenant, set_user
from school_api.db.session import get_sessionmaker
from school_api.modules.tenancy.models import (
    GuardianStudentRelation,
    Membership,
    School,
    SupportAccessGrant,
)
from tests.conftest import TABLES, World


def _count(s: Session, model: type) -> int:
    return s.scalar(select(func.count()).select_from(model)) or 0


def test_no_context_sees_nothing(world: World) -> None:
    with get_sessionmaker()() as s:
        for model in (Membership, School, GuardianStudentRelation, SupportAccessGrant):
            assert _count(s, model) == 0, model


def test_tenant_context_sees_only_that_tenant(world: World, db: Session) -> None:
    assert _count(db, Membership) == 4  # the admin session sees everything
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        rows = s.scalars(select(Membership)).all()
        assert len(rows) == 3 and {m.tenant_id for m in rows} == {world.tenant_a.id}
        assert {sc.tenant_id for sc in s.scalars(select(School)).all()} == {world.tenant_a.id}


def test_user_context_sees_only_own_memberships(world: World) -> None:
    with get_sessionmaker()() as s:
        set_user(s, world.teacher_a.id)
        rows = s.scalars(select(Membership)).all()
        assert [m.user_id for m in rows] == [world.teacher_a.id]
        assert _count(s, School) == 0  # schools need a tenant context


def test_cannot_write_into_another_tenant(world: World) -> None:
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        s.add(Membership(tenant_id=world.tenant_b.id, user_id=world.outsider.id, role="auditor"))
        with pytest.raises(ProgrammingError, match="row-level security"):
            s.flush()


def test_cannot_move_a_row_to_another_tenant(world: World) -> None:
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        m = s.scalars(select(Membership).where(Membership.user_id == world.owner_a.id)).one()
        m.tenant_id = world.tenant_b.id
        with pytest.raises(ProgrammingError, match="row-level security"):
            s.flush()


# audit_events also records failed sign-ins and platform actions that have no tenant; it is
# append-only by trigger and read only through permission-checked endpoints.
RLS_EXEMPT_TENANT_TABLES = {"audit_events"}


def test_every_tenant_owned_table_forces_row_level_security(db: Session) -> None:
    """A new table with a tenant_id column must enable and force RLS in its migration."""
    rows = db.execute(
        text(
            "SELECT c.relname, c.relrowsecurity AND c.relforcerowsecurity "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "JOIN information_schema.columns k "
            "  ON k.table_schema = n.nspname AND k.table_name = c.relname "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' AND k.column_name = 'tenant_id'"
        )
    ).all()
    assert rows, "no tenant-owned tables found"
    missing = sorted(name for name, forced in rows if not forced)
    assert missing == sorted(RLS_EXEMPT_TENANT_TABLES), missing


def test_test_cleanup_truncates_every_table(db: Session) -> None:
    """conftest.TABLES must list every table, or one test's rows leak into the next."""
    names = set(
        db.scalars(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename <> 'alembic_version'"
            )
        )
    )
    listed = {t.strip() for t in TABLES.split(",")}
    assert names - listed == set(), names - listed
