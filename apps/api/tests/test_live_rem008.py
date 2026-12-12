# ruff: noqa: F811 - pytest fixtures imported from tests.test_live are used as parameters
"""REM-008: private messages, files shared in class, and guests (D-101, D-102).

Child protection is what these tests pin down: no student-to-student private channel, every
private message visible to the class's staff and to safeguarding staff, students share files
only when allowed, and a guest link admits nobody until a moderator admits them by name.
"""

import time
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from school_api.modules.audit.models import AuditEvent
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - the fixture under test_live's hw
from tests.test_live import (
    FakeProvider,
    _msg,
    grants,
    hw,  # noqa: F401 - fixture
    join,
    live,
    lkp,  # noqa: F401 - fixture
    post_hook,
    sources,
    webhook_body,
)
from tests.test_lms import PDF, PNG, storage  # noqa: F401 - the storage fixture


def _state(client: TestClient, hw: Hw, sid: str, headers: dict[str, str]) -> dict[str, Any]:
    r = client.get(hw.t(f"/live-sessions/{sid}/state"), headers=headers)
    assert r.status_code == 200, r.text
    return dict(r.json())


def _me(client: TestClient, hw: Hw, sid: str, headers: dict[str, str]) -> str:
    join(client, hw, sid, headers)
    return str(_state(client, hw, sid, headers)["me"]["participant_id"])


def _patch(client: TestClient, hw: Hw, sid: str, **fields: Any) -> Any:
    s = client.get(hw.s(f"/live-sessions/{sid}"), headers=hw.teacher).json()
    return client.patch(
        hw.s(f"/live-sessions/{sid}"),
        json={"row_version": s["row_version"], **fields},
        headers=hw.teacher,
    )


def _audit_actions(db: Session) -> list[str]:
    db.execute(text("RESET app.tenant_id"))
    return [a.action for a in db.scalars(select(AuditEvent))]


# --- Private messages -----------------------------------------------------------------------


def test_private_messages_always_have_staff_at_one_end(
    client: TestClient, hw: Hw, lkp: FakeProvider, db: Session
) -> None:
    sid = live(client, hw)["id"]
    teacher = _me(client, hw, sid, hw.teacher)
    student = _me(client, hw, sid, hw.student)
    student2 = _me(client, hw, sid, hw.student2)

    # A student may write privately to the teacher...
    r = _msg(
        client,
        hw,
        sid,
        hw.student,
        kind="private",
        body="سؤال خصوصی",
        recipient_participant_id=teacher,
    )
    assert r.status_code == 201, r.text
    dm = r.json()
    assert dm["kind"] == "private" and dm["recipient_participant_id"] == teacher
    # ...but never to another student.
    r = _msg(client, hw, sid, hw.student, kind="private", recipient_participant_id=student2)
    assert r.status_code == 403 and r.json()["error"]["code"] == "live_private_students"
    # Nor to themselves, nor to someone outside the session.
    assert (
        _msg(
            client, hw, sid, hw.student, kind="private", recipient_participant_id=student
        ).status_code
        == 422
    )
    assert (
        _msg(
            client, hw, sid, hw.student, kind="private", recipient_participant_id=str(uuid.uuid4())
        ).status_code
        == 404
    )
    # A recipient goes with "private" only.
    assert _msg(client, hw, sid, hw.student, kind="private").status_code == 422
    assert _msg(client, hw, sid, hw.student, recipient_participant_id=teacher).status_code == 422
    # The teacher may write to a student.
    r = _msg(
        client, hw, sid, hw.teacher, kind="private", body="پاسخ", recipient_participant_id=student
    )
    assert r.status_code == 201

    def ids(headers: dict[str, str]) -> set[str]:
        msgs = client.get(hw.t(f"/live-sessions/{sid}/messages"), headers=headers).json()
        return {m["id"] for m in msgs if m["kind"] == "private"}

    assert len(ids(hw.student)) == 2  # both ends see the conversation
    assert ids(hw.student2) == set()  # another student sees none of it
    assert len(ids(hw.teacher)) == 2
    assert len(ids(hw.owner)) == 2  # every member of staff in the class sees it (D-101)
    assert {m["id"] for m in _state(client, hw, sid, hw.student2)["messages"]} & ids(
        hw.teacher
    ) == set()
    # The audit log says who wrote to whom, never the text.
    db.execute(text("RESET app.tenant_id"))
    rows = list(db.scalars(select(AuditEvent).where(AuditEvent.action == "live.private_message")))
    assert len(rows) == 2 and all("سؤال" not in str(r.details) for r in rows)


def test_teacher_can_turn_private_messages_off_for_students(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    sid = live(client, hw)["id"]
    teacher = _me(client, hw, sid, hw.teacher)
    student = _me(client, hw, sid, hw.student)
    assert _patch(client, hw, sid, private_chat_enabled=False).status_code == 200
    r = _msg(client, hw, sid, hw.student, kind="private", recipient_participant_id=teacher)
    assert r.status_code == 409 and r.json()["error"]["code"] == "live_private_chat_disabled"
    r = _msg(client, hw, sid, hw.teacher, kind="private", recipient_participant_id=student)
    assert r.status_code == 201


def test_safeguarding_staff_review_private_messages_and_it_is_audited(
    client: TestClient, hw: Hw, lkp: FakeProvider, db: Session
) -> None:
    sid = live(client, hw)["id"]
    teacher = _me(client, hw, sid, hw.teacher)
    _me(client, hw, sid, hw.student)
    _msg(client, hw, sid, hw.student, kind="private", body="کمک", recipient_participant_id=teacher)
    url = hw.s(f"/live-sessions/{sid}/private-messages")
    # A teacher has no safeguarding permission; neither does a student.
    assert client.get(url, headers=hw.teacher).status_code == 404
    assert client.get(url, headers=hw.student).status_code == 404
    r = client.get(url, headers=hw.owner)
    assert r.status_code == 200 and [m["body"] for m in r.json()] == ["کمک"]
    assert "live.private_messages_reviewed" in _audit_actions(db)


# --- Files ----------------------------------------------------------------------------------


@pytest.mark.usefixtures("storage")
def test_files_in_class(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    sid = live(client, hw)["id"]
    base = hw.t(f"/live-sessions/{sid}/files")
    r = client.post(base, files={"file": ("جزوه.pdf", PDF, "application/pdf")}, headers=hw.teacher)
    assert r.status_code == 201, r.text
    f = r.json()
    assert f["mime_type"] == "application/pdf" and f["uploader_role"] == "host"
    # Something that could run in a browser is refused by its bytes, whatever its name says.
    html = b"<html><script>alert(1)</script></html>"
    r = client.post(base, files={"file": ("x.pdf", html, "application/pdf")}, headers=hw.teacher)
    assert r.status_code == 415
    # Students may not share until the teacher allows it.
    join(client, hw, sid, hw.student)
    r = client.post(base, files={"file": ("a.png", PNG, "image/png")}, headers=hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "live_files_disabled"
    assert _patch(client, hw, sid, students_can_share_files=True).status_code == 200
    r = client.post(base, files={"file": ("a.png", PNG, "image/png")}, headers=hw.student)
    assert r.status_code == 201, r.text
    mine = r.json()
    # Everyone in class sees both; someone from another class sees nothing.
    assert {x["id"] for x in client.get(base, headers=hw.student2).json()} == {f["id"], mine["id"]}
    assert client.get(base, headers=hw.outsider).status_code == 404
    assert len(_state(client, hw, sid, hw.student2)["files"]) == 2
    # A link opens the bytes through the shared signed file route.
    link = client.post(f"{base}/{f['id']}/link", headers=hw.student2)
    assert link.status_code == 200
    body = client.get(link.json()["url"])
    assert body.status_code == 200 and body.content == PDF
    assert body.headers["x-content-type-options"] == "nosniff"
    assert client.post(f"{base}/{f['id']}/link", headers=hw.outsider).status_code == 404
    # A student deletes only their own file; the teacher deletes any.
    assert client.delete(f"{base}/{f['id']}", headers=hw.student).status_code == 403
    assert client.delete(f"{base}/{mine['id']}", headers=hw.student).status_code == 204
    assert client.delete(f"{base}/{f['id']}", headers=hw.teacher).status_code == 204
    assert client.get(base, headers=hw.teacher).json() == []
    # The old link no longer opens anything.
    assert client.get(link.json()["url"]).status_code == 404


# --- Guests ---------------------------------------------------------------------------------


def _invite(client: TestClient, hw: Hw, sid: str, **kw: Any) -> Any:
    body = {"label": "سخنران مهمان", **kw}
    return client.post(hw.t(f"/live-sessions/{sid}/guest-invites"), json=body, headers=hw.teacher)


def _request(client: TestClient, token: str, name: str = "دکتر مهمان") -> Any:
    return client.post(
        "/api/v1/live-guest/requests", json={"invite_token": token, "display_name": name}
    )


def _g(token: str) -> dict[str, str]:
    return {"X-Live-Guest-Token": token}


def test_guest_link_admits_nobody_until_a_moderator_does(
    client: TestClient, hw: Hw, lkp: FakeProvider, db: Session
) -> None:
    sid = live(client, hw)["id"]
    # Off by default.
    r = _invite(client, hw, sid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "live_guests_disabled"
    assert _patch(client, hw, sid, guests_allowed=True).status_code == 200
    # Only moderators make links.
    r = client.post(
        hw.t(f"/live-sessions/{sid}/guest-invites"), json={"label": "x"}, headers=hw.student
    )
    assert r.status_code == 403
    inv = _invite(client, hw, sid, max_uses=1).json()
    token = inv["token"]
    assert (
        inv["uses"] == 0
        and "token"
        not in client.get(hw.t(f"/live-sessions/{sid}/guest-invites"), headers=hw.teacher).json()[0]
    )
    # A wrong or tampered link is a plain 404.
    assert _request(client, token[:-2] + "xx").status_code == 404
    assert _request(client, "not-a-token-at-all-000000").status_code == 404
    req = _request(client, token)
    assert req.status_code == 201, req.text
    guest = req.json()
    assert guest["status"] == "waiting"
    # The link had one use.
    assert _request(client, token).status_code == 404
    # Waiting: no media.
    r = client.post("/api/v1/live-guest/join", headers=_g(guest["guest_token"]))
    assert r.status_code == 403 and r.json()["error"]["code"] == "live_guest_not_admitted"
    # A moderator sees the waiting guest; students do not.
    waiting = client.get(hw.t(f"/live-sessions/{sid}/guests"), headers=hw.teacher).json()
    assert [w["display_name"] for w in waiting] == ["دکتر مهمان"]
    join(client, hw, sid, hw.student)
    assert _state(client, hw, sid, hw.student)["guests"] == []
    assert client.get(hw.t(f"/live-sessions/{sid}/guests"), headers=hw.student).status_code == 403
    # Admitted with the microphone only.
    r = client.post(
        hw.t(f"/live-sessions/{sid}/guests/{guest['guest_id']}/decision"),
        json={"decision": "admit", "can_video": False},
        headers=hw.teacher,
    )
    assert r.status_code == 200 and r.json()["status"] == "admitted"
    me = client.get("/api/v1/live-guest/me", headers=_g(guest["guest_token"])).json()
    assert me["status"] == "admitted" and me["session_status"] == "live"
    r = client.post("/api/v1/live-guest/join", headers=_g(guest["guest_token"]))
    assert r.status_code == 200, r.text
    media = r.json()
    assert media["identity"] == f"guest-{guest['guest_id']}"
    assert sources(media["token"]) == ["microphone"]
    claims = grants(media["token"])
    assert claims.video is not None and not claims.video.can_publish_data
    # Students now see that a guest is in class, by the name the guest gave.
    seen = _state(client, hw, sid, hw.student)["guests"]
    assert [g["display_name"] for g in seen] == ["دکتر مهمان"] and seen[0]["invite_label"] == ""
    # The guest credential is not a login anywhere else.
    r = client.get(
        hw.t("/my-live-sessions"), headers={"Authorization": f"Bearer {guest['guest_token']}"}
    )
    assert r.status_code == 401
    assert client.get("/api/v1/live-guest/me").status_code == 401
    assert client.get("/api/v1/live-guest/me", headers=_g("x" * 40)).status_code == 401
    actions = _audit_actions(db)
    for a in (
        "live.guest_invite_created",
        "live.guest_requested",
        "live.guest_admitted",
        "live.guest_token_issued",
    ):
        assert a in actions


def test_guest_presence_and_removal(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    sid = s["id"]
    _patch(client, hw, sid, guests_allowed=True)
    room = join(client, hw, sid, hw.teacher).json()["room_name"]
    a = _request(client, _invite(client, hw, sid, max_uses=3).json()["token"], "مهمان یک").json()
    b = _request(client, _invite(client, hw, sid).json()["token"], "مهمان دو").json()
    decision = hw.t(f"/live-sessions/{sid}/guests/{{}}/decision")
    client.post(decision.format(a["guest_id"]), json={"decision": "admit"}, headers=hw.teacher)
    # An admitted guest's join is presence; a waiting one's is an intrusion and is put out.
    assert (
        post_hook(
            client, webhook_body("participant_joined", room, f"guest-{a['guest_id']}")
        ).status_code
        == 200
    )
    assert (
        post_hook(
            client, webhook_body("participant_joined", room, f"guest-{b['guest_id']}")
        ).status_code
        == 200
    )
    time.sleep(0.2)
    removed = [c[2] for c in lkp.named("remove")]
    assert f"guest-{b['guest_id']}" in removed and f"guest-{a['guest_id']}" not in removed
    guests = {
        g["id"]: g
        for g in client.get(hw.t(f"/live-sessions/{sid}/guests"), headers=hw.teacher).json()
    }
    assert guests[a["guest_id"]]["connected"]
    # Refused, then a moderator removes the admitted one: put out of the room at once.
    r = client.post(decision.format(b["guest_id"]), json={"decision": "deny"}, headers=hw.teacher)
    assert r.json()["status"] == "denied"
    r = client.post(decision.format(b["guest_id"]), json={"decision": "admit"}, headers=hw.teacher)
    assert r.status_code == 409
    r = client.post(decision.format(a["guest_id"]), json={"decision": "remove"}, headers=hw.teacher)
    assert r.json()["status"] == "removed"
    time.sleep(0.2)
    assert ("remove", room, f"guest-{a['guest_id']}") in lkp.named("remove")
    assert client.post("/api/v1/live-guest/join", headers=_g(a["guest_token"])).status_code == 403


def test_turning_guests_off_or_ending_the_class_closes_the_doors(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    sid = live(client, hw)["id"]
    _patch(client, hw, sid, guests_allowed=True)
    inv = _invite(client, hw, sid, max_uses=5).json()
    a = _request(client, inv["token"]).json()
    client.post(
        hw.t(f"/live-sessions/{sid}/guests/{a['guest_id']}/decision"),
        json={"decision": "admit"},
        headers=hw.teacher,
    )
    waiting = _request(client, inv["token"]).json()
    assert _patch(client, hw, sid, guests_allowed=False).status_code == 200
    statuses = {
        g["guest_id"]: client.get("/api/v1/live-guest/me", headers=_g(g["guest_token"])).json()[
            "status"
        ]
        for g in (a, waiting)
    }
    assert statuses == {a["guest_id"]: "removed", waiting["guest_id"]: "denied"}
    # Every link was revoked, so turning guests back on does not reopen old links.
    _patch(client, hw, sid, guests_allowed=True)
    assert _request(client, inv["token"]).status_code == 404
    # Ending the class puts out guests admitted since.
    c = _request(client, _invite(client, hw, sid).json()["token"]).json()
    client.post(
        hw.t(f"/live-sessions/{sid}/guests/{c['guest_id']}/decision"),
        json={"decision": "admit"},
        headers=hw.teacher,
    )
    assert client.post(hw.s(f"/live-sessions/{sid}/end"), headers=hw.teacher).status_code == 200
    me = client.get("/api/v1/live-guest/me", headers=_g(c["guest_token"])).json()
    assert me["status"] == "removed" and me["session_status"] == "ended"


def test_guest_requests_are_rate_limited(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    from school_api.core.config import get_settings

    limit = get_settings().live_guest_requests_per_hour
    codes = [
        _request(client, f"{uuid.uuid4().hex}.nothing-here-at-all").status_code
        for _ in range(limit + 2)
    ]
    assert codes[:limit] == [404] * limit and codes[-1] == 429


def test_a_class_that_runs_late_still_gets_working_invite_links(
    client: TestClient, hw: Hw, lkp: FakeProvider, db: Session
) -> None:
    # Found by the E2E run: a class started hours late made links that had already expired.
    sid = live(client, hw)["id"]
    db.execute(
        text(
            "UPDATE live_sessions SET scheduled_start_at = now() - interval '5 hours',"
            " scheduled_end_at = now() - interval '4 hours' WHERE id = :id"
        ),
        {"id": sid},
    )
    db.commit()
    assert _patch(client, hw, sid, guests_allowed=True).status_code == 200
    inv = _invite(client, hw, sid, expires_in_minutes=30).json()
    assert _request(client, inv["token"]).status_code == 201
