"""Student transfers between schools (REM-011, spec v2 §5.5): ask, accept or reject, history."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.academics.models import Enrollment
from school_api.modules.tenancy.models import Membership
from school_api.modules.transfers.models import SchoolTransfer
from tests.conftest import World, auth, grant, login, main_school, make_school, make_user
from tests.test_phase_3 import build_academics

T = "/api/v1/tenants/{}"


def _roles(db: Session, user_id: object) -> dict[str, str]:
    db.expire_all()
    rows = db.scalars(
        select(Membership).where(Membership.user_id == user_id, Membership.role == "student")
    ).all()
    return {str(m.school_id): m.status for m in rows}


def test_a_student_moves_after_both_schools_agree(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    base = T.format(tid)
    old = main_school(db, world.tenant_a)
    new = make_school(db, world.tenant_a, "north")
    old_admin = make_user(db, "old-admin@a.example.com")
    new_admin = make_user(db, "new-admin@a.example.com")
    grant(db, old_admin, world.tenant_a, "school_admin", old)
    grant(db, new_admin, world.tenant_a, "principal", new)
    db.commit()
    owner_token = login(client, world.owner_a.email)
    ac_old = build_academics(client, owner_token, tid, old)
    ac_new = build_academics(client, owner_token, tid, new)
    owner = auth(owner_token)
    sid = str(world.student_a.id)
    r = client.post(
        f"{base}/schools/{old.id}/classrooms/{ac_old.class_b}/enrollments",
        json={"student_user_id": sid},
        headers=owner,
    )
    assert r.status_code == 201, r.text
    oa, na = auth(login(client, old_admin.email)), auth(login(client, new_admin.email))

    # The new school cannot ask for someone else's student; the old school asks.
    body = {"student_user_id": sid, "to_school_id": str(new.id), "reason": "Family moved north"}
    assert (
        client.post(f"{base}/schools/{old.id}/transfers", json=body, headers=na).status_code == 403
    )
    r = client.post(f"{base}/schools/{old.id}/transfers", json=body, headers=oa)
    assert r.status_code == 201, r.text
    tr = r.json()
    assert tr["status"] == "requested" and tr["can_cancel"] and not tr["can_decide"]
    assert tr["from_school_name"] == old.name and tr["to_school_name"] == new.name
    # One open request per student.
    r = client.post(f"{base}/schools/{old.id}/transfers", json=body, headers=oa)
    assert r.status_code == 409 and r.json()["error"]["code"] == "transfer_pending"

    # Both sides see it; the receiving side may decide, the asking side may not accept.
    incoming = client.get(f"{base}/transfers?status=requested", headers=na).json()
    assert [t["id"] for t in incoming] == [tr["id"]] and incoming[0]["can_decide"]
    accept = f"{base}/transfers/{tr['id']}/accept"
    assert client.post(accept, json={}, headers=oa).status_code == 403
    for who in (world.teacher_a, world.student_a):
        h = auth(login(client, who.email))
        assert client.get(f"{base}/transfers", headers=h).status_code == 403
        assert client.post(accept, json={}, headers=h).status_code == 403

    r = client.post(accept, json={"classroom_id": ac_new.class_b, "note": "Welcome"}, headers=na)
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "accepted" and done["ended_enrollments"] == 1
    assert done["decided_by_name"] == new_admin.display_name
    assert client.post(accept, json={}, headers=na).status_code == 409

    # The old class is history, the old role suspended, the new role and class active.
    assert _roles(db, world.student_a.id) == {str(old.id): "suspended", str(new.id): "active"}
    rows = db.scalars(
        select(Enrollment).where(Enrollment.student_user_id == world.student_a.id)
    ).all()
    assert sorted((str(e.school_id), e.status) for e in rows) == sorted(
        [(str(old.id), "transferred"), (str(new.id), "active")]
    )
    # The old school no longer lists them as an active student; the new one does.
    r = client.get(f"{base}/schools/{new.id}/classrooms/{ac_new.class_b}/enrollments", headers=na)
    assert [e["student_user_id"] for e in r.json()] == [sid]

    actions = db.execute(
        text("SELECT action FROM audit_events WHERE action LIKE 'transfer.%' ORDER BY created_at")
    ).scalars()
    assert list(actions) == ["transfer.requested", "transfer.accepted"]

    # Moving back later reactivates the earlier role instead of adding a second one.
    back = {"student_user_id": sid, "to_school_id": str(old.id), "reason": "Back home again"}
    r = client.post(f"{base}/schools/{new.id}/transfers", json=back, headers=na)
    assert r.status_code == 201
    assert (
        client.post(f"{base}/transfers/{r.json()['id']}/accept", json={}, headers=oa).status_code
        == 200
    )
    assert _roles(db, world.student_a.id) == {str(old.id): "active", str(new.id): "suspended"}


def test_rejecting_and_cancelling_change_nothing_but_the_request(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    base = T.format(tid)
    old = main_school(db, world.tenant_a)
    new = make_school(db, world.tenant_a, "east")
    db.commit()
    owner = auth(login(client, world.owner_a.email))
    sid = str(world.student_a.id)
    body = {"student_user_id": sid, "to_school_id": str(new.id), "reason": "Closer to home"}

    first = client.post(f"{base}/schools/{old.id}/transfers", json=body, headers=owner).json()
    reject = f"{base}/transfers/{first['id']}/reject"
    assert client.post(reject, json={}, headers=owner).status_code == 422  # a reason is needed
    r = client.post(reject, json={"note": "No seats this year"}, headers=owner)
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert r.json()["decision_note"] == "No seats this year"

    second = client.post(f"{base}/schools/{old.id}/transfers", json=body, headers=owner).json()
    r = client.post(f"{base}/transfers/{second['id']}/cancel", headers=owner)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.post(f"{base}/transfers/{second['id']}/cancel", headers=owner).status_code == 409

    assert _roles(db, world.student_a.id) == {str(old.id): "active"}
    history = client.get(f"{base}/transfers?school_id={new.id}", headers=owner).json()
    assert [t["status"] for t in history] == ["cancelled", "rejected"]


def test_transfers_are_validated_scoped_and_isolated(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    base = T.format(tid)
    old = main_school(db, world.tenant_a)
    new = make_school(db, world.tenant_a, "west")
    third = make_school(db, world.tenant_a, "south")
    bystander = make_user(db, "third-admin@a.example.com")
    grant(db, bystander, world.tenant_a, "school_admin", third)
    deputy = make_user(db, "deputy@a.example.com")
    grant(db, deputy, world.tenant_a, "academic_deputy", old)
    db.commit()
    owner = auth(login(client, world.owner_a.email))
    sid = str(world.student_a.id)
    url = f"{base}/schools/{old.id}/transfers"

    def ask(**over: object) -> int:
        body = {"student_user_id": sid, "to_school_id": str(new.id), "reason": "Moving", **over}
        return client.post(url, json=body, headers=owner).status_code

    assert ask(to_school_id=str(old.id)) == 422  # the same school
    assert ask(student_user_id=str(world.teacher_a.id)) == 422  # not a student there
    assert ask(to_school_id=str(main_school(db, world.tenant_b).id)) == 404  # another tenant
    assert ask(reason="x") == 422
    assert ask(extra=True) == 422
    # An academic deputy runs classes but does not move students between schools.
    h = auth(login(client, deputy.email))
    body = {"student_user_id": sid, "to_school_id": str(new.id), "reason": "Moving"}
    assert client.post(url, json=body, headers=h).status_code == 403
    assert ask() == 201
    transfer_id = client.get(f"{base}/transfers", headers=owner).json()[0]["id"]

    # Staff of an unrelated school do not see it; another tenant's owner gets nothing.
    other = auth(login(client, bystander.email))
    assert client.get(f"{base}/transfers", headers=other).json() == []
    r = client.post(f"{base}/transfers/{transfer_id}/accept", json={}, headers=other)
    assert r.status_code == 404
    b_owner = auth(login(client, world.owner_b.email))
    assert client.get(f"{base}/transfers", headers=b_owner).status_code in (403, 404)
    b_base = T.format(world.tenant_b.id)
    r = client.post(f"{b_base}/transfers/{transfer_id}/accept", json={}, headers=b_owner)
    assert r.status_code == 404

    # Row-level security on the table itself.
    with get_sessionmaker()() as s:
        assert s.execute(text("SELECT count(*) FROM school_transfers")).scalar() == 0
        set_tenant(s, world.tenant_b.id)
        assert s.execute(text("SELECT count(*) FROM school_transfers")).scalar() == 0
        s.add(
            SchoolTransfer(
                tenant_id=tid,
                school_id=old.id,
                to_school_id=new.id,
                student_user_id=world.student_a.id,
                reason="Planted",
            )
        )
        with pytest.raises(ProgrammingError, match="row-level security"):
            s.flush()


def test_a_full_class_at_the_new_school_stops_the_whole_move(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    base = T.format(tid)
    old = main_school(db, world.tenant_a)
    new = make_school(db, world.tenant_a, "full")
    others = [make_user(db, f"kid{i}@a.example.com") for i in range(2)]
    for kid in others:
        grant(db, kid, world.tenant_a, "student", new)
    db.commit()
    token = login(client, world.owner_a.email)
    owner = auth(token)
    ac_new = build_academics(client, token, tid, new)
    for kid in others:  # class_a holds 2
        r = client.post(
            f"{base}/schools/{new.id}/classrooms/{ac_new.class_a}/enrollments",
            json={"student_user_id": str(kid.id)},
            headers=owner,
        )
        assert r.status_code == 201
    body = {
        "student_user_id": str(world.student_a.id),
        "to_school_id": str(new.id),
        "reason": "Move",
    }
    t = client.post(f"{base}/schools/{old.id}/transfers", json=body, headers=owner).json()
    r = client.post(
        f"{base}/transfers/{t['id']}/accept", json={"classroom_id": ac_new.class_a}, headers=owner
    )
    assert r.status_code == 409
    # Nothing moved: the request is still open and the student still at the old school.
    assert _roles(db, world.student_a.id) == {str(old.id): "active"}
    assert client.get(f"{base}/transfers", headers=owner).json()[0]["status"] == "requested"
