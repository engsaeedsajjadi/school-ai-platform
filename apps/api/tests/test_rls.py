"""PostgreSQL row-level security, exercised directly as the application's database role."""

import pytest
from sqlalchemy import func, select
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
from tests.conftest import World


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
