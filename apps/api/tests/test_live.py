"""Phase 7: live classroom control plane on PostgreSQL.

The provider is the real LiveKit adapter with its network calls recorded instead of sent: tokens
and webhook signatures are produced and checked by the LiveKit library itself, with keys made
fresh for this test run. tests/test_live_livekit.py covers the same flows against a real server.
"""

import json
import secrets
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from livekit import api as lk
from livekit.api.access_token import Claims
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from school_api.core.config import Settings, get_settings
from school_api.modules.live.provider import (
    LiveKitProvider,
    ProviderError,
    RecordingState,
    sha256_b64,
)
from school_api.modules.live.router import get_provider
from tests.conftest import World, auth, grant, login, make_tenant, make_user
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - used through the fixture below

KEY = f"test{secrets.token_hex(4)}"
SECRET = secrets.token_urlsafe(40)


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


class FakeProvider(LiveKitProvider):
    """The LiveKit adapter with the server API recorded instead of called."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.calls: list[tuple[str, ...]] = []
        self.lock = threading.Lock()
        self.down = False
        self.states: dict[str, RecordingState] = {}

    def _log(self, *call: str) -> None:
        with self.lock:
            self.calls.append(call)

    def ensure_room(self, room: str, *, max_participants: int) -> None:
        if self.down:
            raise ProviderError("create_room", retryable=True)
        self._log("ensure_room", room)

    def close_room(self, room: str) -> None:
        self._log("close_room", room)

    def remove_participant(self, room: str, identity: str) -> None:
        self._log("remove", room, identity)

    def set_sources(self, room: str, identity: str, sources: list[str]) -> None:
        self._log("sources", room, identity, ",".join(sorted(sources)))

    def mute(self, room: str, identity: str, source: str) -> bool:
        self._log("mute", room, identity, source)
        return True

    def signal(self, room: str, payload: dict[str, Any]) -> None:
        self._log("signal", room, str(payload["t"]))

    def start_recording(self, room: str, *, storage_key: str) -> str:
        if self.down:
            raise ProviderError("start_egress", retryable=True)
        self._log("record", room, storage_key)
        return f"EG_{uuid.uuid4().hex[:12]}"

    def stop_recording(self, egress_id: str) -> None:
        if self.down:
            raise ProviderError("stop_egress", retryable=True)
        self._log("stop_record", egress_id)

    def recording_state(self, egress_id: str) -> RecordingState | None:
        return self.states.get(egress_id)

    def health(self) -> bool:
        return not self.down

    def named(self, op: str) -> list[tuple[str, ...]]:
        with self.lock:
            return [c for c in self.calls if c[0] == op]


def live_settings(**extra: Any) -> Settings:
    return get_settings().model_copy(
        update={
            "livekit_url": "ws://livekit.invalid:7880",
            "livekit_api_key": SecretStr(KEY),
            "livekit_api_secret": SecretStr(SECRET),
            **extra,
        }
    )


@pytest.fixture
def lkp(client: TestClient) -> Iterator[FakeProvider]:
    p = FakeProvider(live_settings())
    app: Any = client.app
    app.dependency_overrides[get_provider] = lambda: p
    yield p
    app.dependency_overrides.pop(get_provider, None)


def _at(minutes: float) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def create(client: TestClient, hw: Hw, headers: dict[str, str] | None = None, **extra: Any) -> Any:
    body = {
        "teacher_assignment_id": hw.ta,
        "title": "کلاس زنده ریاضی",
        "scheduled_start_at": _at(5),
        "scheduled_end_at": _at(65),
        **extra,
    }
    return client.post(hw.s("/live-sessions"), json=body, headers=headers or hw.teacher)


def live(client: TestClient, hw: Hw, **extra: Any) -> dict[str, Any]:
    r = create(client, hw, **extra)
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    r = client.post(hw.s(f"/live-sessions/{sid}/start"), headers=hw.teacher)
    assert r.status_code == 200, r.text
    return dict(r.json())


def join(client: TestClient, hw: Hw, sid: str, headers: dict[str, str]) -> Any:
    return client.post(hw.t(f"/live-sessions/{sid}/join"), headers=headers)


def grants(token: str) -> Claims:
    return lk.TokenVerifier(KEY, SECRET).verify(token)


def sources(token: str) -> list[str]:
    video = grants(token).video
    assert video is not None
    return list(video.can_publish_sources or [])


def webhook_body(
    event: str, room: str, identity: str | None = None, *, recorder: bool = False, **kw: Any
) -> bytes:
    e = lk.WebhookEvent(
        event=event,
        id=kw.pop("event_id", f"EV_{uuid.uuid4().hex}"),
        created_at=kw.pop("at", int(time.time())),
        room=lk.Room(name=room),
        **kw,
    )
    if identity:
        kind = lk.ParticipantInfo.Kind.EGRESS if recorder else lk.ParticipantInfo.Kind.STANDARD
        e.participant.CopyFrom(lk.ParticipantInfo(identity=identity, kind=kind))
    from google.protobuf.json_format import MessageToJson

    return MessageToJson(e).encode()


def signed(body: bytes, secret: str = SECRET, key: str = KEY) -> dict[str, str]:
    token = lk.AccessToken(key, secret).with_sha256(sha256_b64(body)).to_jwt()
    return {"Authorization": token, "Content-Type": "application/webhook+json"}


def post_hook(client: TestClient, body: bytes, headers: dict[str, str] | None = None) -> Any:
    return client.post(
        "/api/v1/live/webhooks/livekit", content=body, headers=headers or signed(body)
    )


# --- Scheduling and permissions -------------------------------------------------------------


def test_teacher_schedules_for_own_class_only(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    r = create(client, hw)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "scheduled" and s["can_moderate"] and not s["recording_allowed"]
    assert s["participant_count"] >= 1  # the host
    # Another teacher of the same school cannot use this class's assignment.
    assert create(client, hw, headers=hw.other_teacher).status_code in (403, 404, 422)
    # Students cannot schedule.
    assert create(client, hw, headers=hw.student).status_code == 403
    # The other teacher does not see it either.
    r = client.get(hw.s(f"/live-sessions/{s['id']}"), headers=hw.other_teacher)
    assert r.status_code == 404
    # The owner (school admin) sees and manages it.
    r = client.get(hw.s("/live-sessions"), headers=hw.owner)
    assert [x["id"] for x in r.json()] == [s["id"]]


def test_schedule_validation(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    assert create(client, hw, scheduled_end_at=_at(1)).status_code == 422
    assert create(client, hw, scheduled_end_at=_at(60 * 13)).status_code == 422
    # A student roster outside the class is refused.
    r = create(client, hw, student_user_ids=[str(uuid.uuid4())])
    assert r.status_code == 422, r.text


def test_update_uses_row_version(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = create(client, hw).json()
    url = hw.s(f"/live-sessions/{s['id']}")
    r = client.patch(
        url, json={"row_version": s["row_version"], "title": "جدید"}, headers=hw.teacher
    )
    assert r.status_code == 200 and r.json()["title"] == "جدید"
    r = client.patch(url, json={"row_version": s["row_version"], "title": "x"}, headers=hw.teacher)
    assert r.status_code == 409


def test_start_without_media_server_is_503(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = create(client, hw).json()
    lkp.down = True
    r = client.post(hw.s(f"/live-sessions/{s['id']}/start"), headers=hw.teacher)
    assert r.status_code == 503 and r.json()["error"]["code"] == "live_unavailable"
    lkp.down = False
    r = client.post(hw.s(f"/live-sessions/{s['id']}/start"), headers=hw.teacher)
    assert r.status_code == 200 and r.json()["status"] == "live"
    assert len(lkp.named("ensure_room")) == 1


def test_not_configured_is_503(client: TestClient, hw: Hw) -> None:
    app: Any = client.app
    app.dependency_overrides[get_provider] = lambda: None  # no LIVEKIT_* settings
    try:
        s = create(client, hw).json()  # scheduling works without a media server
        r = client.post(hw.s(f"/live-sessions/{s['id']}/start"), headers=hw.teacher)
        assert r.status_code == 503 and r.json()["error"]["code"] == "live_unavailable"
        body = webhook_body("participant_joined", "x")
        assert post_hook(client, body).status_code == 503
    finally:
        app.dependency_overrides.pop(get_provider, None)


# --- Joining and tokens ---------------------------------------------------------------------


def test_join_tokens_carry_role_limited_grants(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    s = live(client, hw, students_can_video=False)
    t = join(client, hw, s["id"], hw.teacher)
    assert t.status_code == 200, t.text
    st = join(client, hw, s["id"], hw.student)
    assert st.status_code == 200, st.text
    teacher, student = t.json(), st.json()
    assert teacher["role"] == "host" and student["role"] == "student"
    assert teacher["room_name"] == student["room_name"]
    assert teacher["identity"] != student["identity"]

    tg, sg = grants(teacher["token"]), grants(student["token"])
    assert tg.identity == teacher["identity"] and sg.identity == student["identity"]
    for g, room in ((tg.video, teacher["room_name"]), (sg.video, student["room_name"])):
        assert g is not None and g.room_join and g.room == room
        assert not g.room_admin and not g.room_create and not g.room_list and not g.room_record
        assert not g.can_publish_data and not g.can_update_own_metadata
    assert set(sources(teacher["token"])) >= {"camera", "microphone", "screen_share"}
    assert "camera" not in sources(student["token"])  # students_can_video=False
    assert "screen_share" not in sources(student["token"])
    # No name, email or other personal data goes to the media server.
    assert not sg.name and not sg.metadata
    assert "student" not in student["token"] and "@" not in json.dumps(
        jwt.decode(student["token"], options={"verify_signature": False})
    )
    # Short-lived.
    exp = datetime.fromisoformat(student["expires_at"])
    assert exp - datetime.now(UTC) <= timedelta(
        seconds=get_settings().livekit_token_ttl_seconds + 5
    )


def test_a_live_class_can_be_rejoined_after_everyone_left(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    # The media server drops a room a minute after the last person leaves; while the class is
    # still running, whoever comes back first needs it again.
    s = live(client, hw)
    before = len(lkp.named("ensure_room"))
    r = join(client, hw, s["id"], hw.teacher)
    assert r.status_code == 200, r.text
    assert lkp.named("ensure_room")[before:] == [("ensure_room", r.json()["room_name"])]


def test_join_refusals(client: TestClient, hw: Hw, lkp: FakeProvider, db: Session) -> None:
    s = create(client, hw, scheduled_start_at=_at(60), scheduled_end_at=_at(120)).json()
    # Not started: students wait; the teacher is too early for the 15-minute window.
    r = join(client, hw, s["id"], hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "live_not_started"
    r = join(client, hw, s["id"], hw.teacher)
    assert r.status_code == 409 and r.json()["error"]["code"] == "live_too_early"
    client.post(hw.s(f"/live-sessions/{s['id']}/start"), headers=hw.teacher)
    # A student of another class, another teacher and an outsider: not found, not a hint.
    assert join(client, hw, s["id"], hw.outsider).status_code == 404
    assert join(client, hw, s["id"], hw.other_teacher).status_code == 404
    out = make_user(db, "stranger@x.example.com")
    db.commit()
    tok = auth(login(client, out.email))
    assert join(client, hw, s["id"], tok).status_code in (403, 404)
    # Ended: closed.
    client.post(hw.s(f"/live-sessions/{s['id']}/end"), headers=hw.teacher)
    r = join(client, hw, s["id"], hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "live_session_closed"


def test_roster_limits_who_may_join(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw, student_user_ids=[hw.student_id])
    assert join(client, hw, s["id"], hw.student).status_code == 200
    assert join(client, hw, s["id"], hw.student2).status_code == 404
    r = client.post(
        hw.s(f"/live-sessions/{s['id']}/participants"),
        json={"student_user_ids": [hw.student2_id]},
        headers=hw.teacher,
    )
    assert r.status_code in (200, 201), r.text
    assert join(client, hw, s["id"], hw.student2).status_code == 200


def test_removed_student_loses_access_and_is_kicked(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    s = live(client, hw)
    me = join(client, hw, s["id"], hw.student).json()
    r = client.post(
        hw.s(f"/live-sessions/{s['id']}/participants/{me['identity']}/remove"), headers=hw.teacher
    )
    assert r.status_code == 200, r.text
    assert ("remove", me["room_name"], me["identity"]) in lkp.named("remove")
    r = join(client, hw, s["id"], hw.student)
    assert r.status_code == 403 and r.json()["error"]["code"] == "live_removed"
    # A token issued before removal cannot be used to stay: a join webhook for the identity
    # gets the participant kicked again.
    lkp.calls.clear()
    body = webhook_body("participant_joined", me["room_name"], me["identity"])
    assert post_hook(client, body).json()["status"] == "processed"
    assert ("remove", me["room_name"], me["identity"]) in lkp.named("remove")
    # Restored: may join again.
    r = client.post(
        hw.s(f"/live-sessions/{s['id']}/participants/{me['identity']}/restore"), headers=hw.teacher
    )
    assert r.status_code == 200, r.text
    assert join(client, hw, s["id"], hw.student).status_code == 200


def test_student_cannot_moderate(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    me = join(client, hw, s["id"], hw.student).json()
    base = hw.s(f"/live-sessions/{s['id']}")
    assert client.post(base + "/end", headers=hw.student).status_code == 403
    assert (
        client.post(
            base + f"/participants/{me['identity']}/mute", json={}, headers=hw.student
        ).status_code
        == 403
    )
    assert client.get(base + "/attendance", headers=hw.student).status_code == 403
    r = client.post(
        hw.t(f"/live-sessions/{s['id']}/breakouts"),
        json={"rooms": [{"name": "گروه ۱"}]},
        headers=hw.student,
    )
    assert r.status_code == 403


def test_moderation_reaches_the_media_server(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    me = join(client, hw, s["id"], hw.student).json()
    base = hw.s(f"/live-sessions/{s['id']}/participants/{me['identity']}")
    # Muting someone who is not connected is a no-op; the media server reports the join.
    client.post(base + "/mute", json={"source": "microphone"}, headers=hw.teacher)
    assert lkp.named("mute") == []
    post_hook(client, webhook_body("participant_joined", me["room_name"], me["identity"]))
    r = client.post(base + "/mute", json={"source": "microphone"}, headers=hw.teacher)
    assert r.status_code in (200, 204), r.text
    assert ("mute", me["room_name"], me["identity"], "microphone") in lkp.named("mute")
    r = client.patch(base, json={"can_unmute": False, "can_share_screen": True}, headers=hw.teacher)
    assert r.status_code == 200, r.text
    assert r.json()["can_share_screen"] and not r.json()["can_unmute"]
    srcs = lkp.named("sources")[-1][3].split(",")
    assert "microphone" not in srcs and "screen_share" in srcs
    # The next token carries the same limits.
    again = grants(join(client, hw, s["id"], hw.student).json()["token"])
    assert again.video is not None
    assert "microphone" not in (again.video.can_publish_sources or [])


# --- Interaction -----------------------------------------------------------------------------


def _msg(client: TestClient, hw: Hw, sid: str, headers: dict[str, str], **kw: Any) -> Any:
    body = {"kind": "chat", "body": "سلام", "client_msg_id": uuid.uuid4().hex, **kw}
    return client.post(hw.t(f"/live-sessions/{sid}/messages"), json=body, headers=headers)


def test_chat_questions_and_moderation(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    sid = s["id"]
    join(client, hw, sid, hw.student)
    cid = uuid.uuid4().hex
    r1 = _msg(client, hw, sid, hw.student, client_msg_id=cid)
    r2 = _msg(client, hw, sid, hw.student, client_msg_id=cid)  # a retry
    assert r1.status_code == 201 and r2.status_code in (200, 201)
    assert r1.json()["id"] == r2.json()["id"]
    q = _msg(client, hw, sid, hw.student, kind="question", body="این را توضیح دهید؟").json()
    assert _msg(client, hw, sid, hw.student, kind="announcement").status_code == 403
    a = _msg(client, hw, sid, hw.teacher, kind="announcement", body="شروع می‌کنیم")
    assert a.status_code == 201
    r = client.post(hw.t(f"/live-sessions/{sid}/messages/{q['id']}/answered"), headers=hw.student)
    assert r.status_code == 403
    r = client.post(hw.t(f"/live-sessions/{sid}/messages/{q['id']}/answered"), headers=hw.teacher)
    assert r.status_code == 200 and r.json()["answered_at"]
    r = client.post(
        hw.t(f"/live-sessions/{sid}/messages/{r1.json()['id']}/hide"), headers=hw.teacher
    )
    assert r.status_code == 200
    seen = client.get(hw.t(f"/live-sessions/{sid}/messages"), headers=hw.student2).json()
    hidden = next(m for m in seen if m["id"] == r1.json()["id"])
    assert hidden["hidden"] and hidden["body"] is None
    mod = client.get(hw.t(f"/live-sessions/{sid}/messages"), headers=hw.teacher).json()
    assert next(m for m in mod if m["id"] == r1.json()["id"])["body"] == "سلام"
    # Clients are told to re-read, with ids only.
    time.sleep(0.3)
    assert any(c[2] == "chat" for c in lkp.named("signal"))
    # Chat can be switched off for students.
    r = client.patch(
        hw.s(f"/live-sessions/{sid}"),
        json={
            "row_version": client.get(hw.s(f"/live-sessions/{sid}"), headers=hw.teacher).json()[
                "row_version"
            ],
            "chat_enabled": False,
        },
        headers=hw.teacher,
    )
    assert r.status_code == 200, r.text
    assert _msg(client, hw, sid, hw.student).status_code in (403, 409)


def test_chat_is_rate_limited(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    codes = [_msg(client, hw, s["id"], hw.student).status_code for _ in range(25)]
    assert codes.count(201) == get_settings().live_chat_max_per_minute
    assert 429 in codes


def test_polls_vote_once_and_respect_visibility(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    s = live(client, hw)
    sid = s["id"]
    body = {
        "question": "کدام درست است؟",
        "options": ["۱", "۲", "۳"],
        "results_visibility": "after_close",
    }
    assert (
        client.post(hw.t(f"/live-sessions/{sid}/polls"), json=body, headers=hw.student).status_code
        == 403
    )
    p = client.post(hw.t(f"/live-sessions/{sid}/polls"), json=body, headers=hw.teacher)
    assert p.status_code == 201, p.text
    poll = p.json()
    o1, o2 = poll["options"][0]["id"], poll["options"][1]["id"]
    vote = hw.t(f"/live-sessions/{sid}/polls/{poll['id']}/vote")
    assert client.post(vote, json={"option_ids": [o1]}, headers=hw.student).status_code == 200
    r = client.post(vote, json={"option_ids": [o2]}, headers=hw.student)  # changes the vote
    assert r.status_code == 200 and r.json()["my_option_ids"] == [o2]
    assert client.post(vote, json={"option_ids": [o1, o2]}, headers=hw.student2).status_code == 422
    assert client.post(vote, json={"option_ids": [o1]}, headers=hw.student2).status_code == 200
    mine = r.json()
    assert all(o["votes"] is None for o in mine["options"])  # hidden until closed
    teacher_view = client.get(hw.t(f"/live-sessions/{sid}/polls"), headers=hw.teacher).json()[0]
    assert {o["id"]: o["votes"] for o in teacher_view["options"]}[o2] == 1
    r = client.post(hw.t(f"/live-sessions/{sid}/polls/{poll['id']}/close"), headers=hw.teacher)
    assert r.status_code == 200
    assert client.post(vote, json={"option_ids": [o1]}, headers=hw.student).status_code == 409
    after = client.get(hw.t(f"/live-sessions/{sid}/polls"), headers=hw.student).json()[0]
    assert {o["id"]: o["votes"] for o in after["options"]} == {
        o1: 1,
        o2: 1,
        poll["options"][2]["id"]: 0,
    }


def test_hands_and_whiteboard(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    sid = s["id"]
    hands = hw.t(f"/live-sessions/{sid}/hands")
    assert client.post(hands, headers=hw.student).status_code in (200, 201)
    assert client.post(hands, headers=hw.student).status_code in (200, 201)  # idempotent
    listed = client.get(hands, headers=hw.teacher).json()
    assert len(listed) == 1
    me = join(client, hw, sid, hw.student).json()
    # The teacher lowers it.
    r = client.delete(hands + f"?participant_id={me['identity']}", headers=hw.teacher)
    assert r.status_code in (200, 204), r.text
    assert client.get(hands, headers=hw.teacher).json() == []

    board = hw.t(f"/live-sessions/{sid}/whiteboard")
    stroke = {
        "kind": "stroke",
        "data": {"points": [[0.1, 0.1], [0.5, 0.5]], "color": "#112233", "width": 4},
    }
    # Students cannot draw unless allowed.
    assert client.post(board, json=stroke, headers=hw.student).status_code == 403
    r = client.post(board, json=stroke, headers=hw.teacher)
    assert r.status_code in (200, 201), r.text
    bad = {"kind": "stroke", "data": {"points": [[2, 0]], "color": "red", "width": 4}}
    assert client.post(board, json=bad, headers=hw.teacher).status_code == 422
    client.patch(
        hw.s(f"/live-sessions/{sid}/participants/{me['identity']}"),
        json={"can_draw": True},
        headers=hw.teacher,
    )
    assert client.post(board, json=stroke, headers=hw.student).status_code in (200, 201)
    assert client.post(board, json={"kind": "clear"}, headers=hw.student).status_code == 403
    got = client.get(board, headers=hw.student2).json()
    assert got["seq"] == 2 and [o["seq"] for o in got["ops"]] == [1, 2]
    assert client.post(board, json={"kind": "clear"}, headers=hw.teacher).status_code in (200, 201)
    got = client.get(board, headers=hw.student2).json()
    assert got["reset"] and got["seq"] == 3 and got["ops"] == []
    delta = client.get(board + "?after_seq=3", headers=hw.student2).json()
    assert delta["ops"] == []


def test_breakout_rooms_move_students(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    sid = s["id"]
    a = join(client, hw, sid, hw.student).json()
    b = join(client, hw, sid, hw.student2).json()
    r = client.post(
        hw.t(f"/live-sessions/{sid}/breakouts"),
        json={
            "rooms": [
                {"name": "گروه ۱", "participant_ids": [a["identity"]]},
                {"name": "گروه ۲", "participant_ids": [b["identity"]]},
            ]
        },
        headers=hw.teacher,
    )
    assert r.status_code in (200, 201), r.text
    rooms = {x["name"]: x for x in r.json() if x["kind"] == "breakout"}
    assert set(rooms) == {"گروه ۱", "گروه ۲"}
    ja = join(client, hw, sid, hw.student).json()
    assert ja["room_kind"] == "breakout" and ja["room_id"] == rooms["گروه ۱"]["id"]
    assert ja["room_name"] != a["room_name"]
    assert grants(ja["token"]).video.room == ja["room_name"]  # type: ignore[union-attr]
    # The teacher can enter any room; the main room is the default.
    assert join(client, hw, sid, hw.teacher).json()["room_kind"] == "main"
    # Rooms are created on the media server when first used: main at start, one breakout.
    assert {c[1] for c in lkp.named("ensure_room")} == {a["room_name"], ja["room_name"]}
    r = client.delete(hw.t(f"/live-sessions/{sid}/breakouts"), headers=hw.teacher)
    assert r.status_code == 200, r.text
    back = join(client, hw, sid, hw.student).json()
    assert back["room_kind"] == "main" and back["room_name"] == a["room_name"]


# --- Webhooks and attendance -----------------------------------------------------------------


def test_webhook_signature_and_body_hash(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    me = join(client, hw, s["id"], hw.student).json()
    body = webhook_body("participant_joined", me["room_name"], me["identity"])
    # Wrong secret.
    assert (
        post_hook(client, body, signed(body, secret=secrets.token_urlsafe(40))).status_code == 401
    )
    # Valid signature for another body (the hash check).
    other = webhook_body("participant_left", me["room_name"], me["identity"])
    assert post_hook(client, body, signed(other)).status_code == 401
    # Missing header, wrong media type, oversized body.
    assert (
        client.post(
            "/api/v1/live/webhooks/livekit",
            content=body,
            headers={"Content-Type": "application/webhook+json"},
        ).status_code
        == 401
    )
    h = signed(body) | {"Content-Type": "text/plain"}
    assert post_hook(client, body, h).status_code == 415
    big = b"{" + b" " * (get_settings().livekit_webhook_max_body_bytes + 10) + b"}"
    assert post_hook(client, big, signed(big)).status_code == 413
    # Expired signature (a replay of an old, captured request).
    old = lk.AccessToken(KEY, SECRET).with_sha256(sha256_b64(body)).with_ttl(timedelta(seconds=-60))
    h = {"Authorization": old.to_jwt(), "Content-Type": "application/webhook+json"}
    assert post_hook(client, body, h).status_code == 401
    assert post_hook(client, body).status_code == 200


def test_webhook_is_idempotent_and_tracks_attendance(
    client: TestClient, hw: Hw, lkp: FakeProvider, db: Session
) -> None:
    s = live(client, hw)
    sid = s["id"]
    me = join(client, hw, sid, hw.student).json()
    # The class started 15 minutes ago, so these events fall inside it.
    db.execute(
        text("UPDATE live_sessions SET started_at = now() - interval '15 minutes' WHERE id = :s"),
        {"s": sid},
    )
    db.commit()
    t0 = int(time.time()) - 600
    room, ident = me["room_name"], me["identity"]
    join1 = webhook_body("participant_joined", room, ident, event_id="EV_join1", at=t0)
    assert post_hook(client, join1).json()["status"] == "processed"
    assert post_hook(client, join1).json()["status"] == "duplicate"
    # Connection drops, then the client reconnects.
    for ev, eid, at in (
        ("participant_connection_aborted", "EV_drop", t0 + 120),
        ("participant_joined", "EV_join2", t0 + 180),
        ("participant_left", "EV_left", t0 + 480),
    ):
        assert (
            post_hook(client, webhook_body(ev, room, ident, event_id=eid, at=at)).status_code == 200
        )
    # An event for an unknown room or another provider's room name is ignored, not an error.
    unknown = webhook_body(
        "participant_joined", f"{uuid.uuid4().hex}-{secrets.token_hex(8)}", ident
    )
    assert post_hook(client, unknown).json()["status"] == "ignored"
    junk = webhook_body("participant_joined", "not-ours", ident)
    assert post_hook(client, junk).json()["status"] == "ignored"

    rep = client.get(hw.s(f"/live-sessions/{sid}/attendance"), headers=hw.teacher)
    assert rep.status_code == 200, rep.text
    row = next(r for r in rep.json()["rows"] if r["participant_id"] == ident)
    assert row["status"] == "present"
    assert row["attended_seconds"] == 120 + 300
    assert row["join_count"] == 2
    absent = next(r for r in rep.json()["rows"] if r["user_id"] == hw.student2_id)
    assert absent["status"] == "absent" and absent["attended_seconds"] == 0
    n = db.execute(
        text("SELECT count(*) FROM live_session_events WHERE session_id = :s"), {"s": sid}
    ).scalar()
    assert n == 4
    acts = (
        db.execute(text("SELECT action FROM audit_events WHERE action LIKE 'live.participant_%'"))
        .scalars()
        .all()
    )
    assert "live.participant_joined" in acts and "live.participant_left" in acts


def test_events_are_append_only(client: TestClient, hw: Hw, lkp: FakeProvider, db: Session) -> None:
    s = live(client, hw)
    me = join(client, hw, s["id"], hw.student).json()
    post_hook(client, webhook_body("participant_joined", me["room_name"], me["identity"]))
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE live_session_events SET event_type = 'x'"))
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM live_session_events"))
    db.rollback()


def test_ending_closes_everything(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw)
    sid = s["id"]
    me = join(client, hw, sid, hw.student).json()
    client.post(hw.t(f"/live-sessions/{sid}/hands"), headers=hw.student)
    client.post(
        hw.t(f"/live-sessions/{sid}/polls"),
        json={"question": "؟", "options": ["آ", "ب"]},
        headers=hw.teacher,
    )
    r = client.post(hw.s(f"/live-sessions/{sid}/end"), headers=hw.teacher)
    assert r.status_code == 200 and r.json()["status"] == "ended"
    assert ("close_room", me["room_name"]) in lkp.named("close_room")
    assert client.get(hw.t(f"/live-sessions/{sid}/hands"), headers=hw.teacher).json() == []
    assert (
        client.get(hw.t(f"/live-sessions/{sid}/polls"), headers=hw.teacher).json()[0]["status"]
        == "closed"
    )
    assert _msg(client, hw, sid, hw.student).status_code == 409
    # Cancelling an ended class is refused; cancelling a scheduled one works.
    assert (
        client.post(hw.s(f"/live-sessions/{sid}/cancel"), json={}, headers=hw.teacher).status_code
        == 409
    )
    other = create(client, hw).json()
    r = client.post(
        hw.s(f"/live-sessions/{other['id']}/cancel"), json={"reason": "تعطیلی"}, headers=hw.teacher
    )
    assert r.status_code == 200 and r.json()["status"] == "cancelled"


def test_student_schedule_lists_only_own_classes(
    client: TestClient, hw: Hw, lkp: FakeProvider
) -> None:
    s = create(client, hw).json()
    mine = client.get(hw.t("/my-live-sessions"), headers=hw.student).json()
    assert [x["id"] for x in mine] == [s["id"]] and mine[0]["role"] == "student"
    assert client.get(hw.t("/my-live-sessions"), headers=hw.outsider).json() == []


# --- Tenant isolation ------------------------------------------------------------------------


def test_tenant_isolation(
    client: TestClient, hw: Hw, lkp: FakeProvider, world: World, db: Session
) -> None:
    s = live(client, hw)
    owner_b = auth(login(client, "owner@b.example.com"))
    # Tenant B's owner cannot read tenant A's sessions through either tenant's URLs.
    assert client.get(hw.s(f"/live-sessions/{s['id']}"), headers=owner_b).status_code in (403, 404)
    tb = world.tenant_b.id
    r = client.post(f"/api/v1/tenants/{tb}/live-sessions/{s['id']}/join", headers=owner_b)
    assert r.status_code == 404
    # A student of tenant B with the same role cannot join.
    sb = make_user(db, "student@b.example.com")
    grant(db, sb, world.tenant_b, "student")
    db.commit()
    tok = auth(login(client, sb.email))
    assert (
        client.post(f"/api/v1/tenants/{tb}/live-sessions/{s['id']}/join", headers=tok).status_code
        == 404
    )
    # RLS: as the runtime role with tenant B's context, tenant A's rows are invisible.
    from school_api.db.session import get_engine

    with get_engine().connect() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', :t, false)"), {"t": str(tb)})
        for table in ("live_sessions", "live_participants", "live_rooms"):
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0  # noqa: S608
    # A webhook naming tenant A's room cannot be pointed at tenant B: the room name decides.
    other = make_tenant(db, "school-c")
    db.commit()
    forged = webhook_body("participant_joined", f"{other.id.hex}-{secrets.token_hex(8)}", "x")
    assert post_hook(client, forged).json()["status"] == "ignored"


# --- Recording and consent -------------------------------------------------------------------


def guardian_grants_recording(db: Session, hw: Hw) -> None:
    """A verified guardian of the student grants class_recording (tenancy's consent model)."""
    from school_api.modules.tenancy.models import ConsentRecord, GuardianStudentRelation
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION

    parent = make_user(db, f"parent-{uuid.uuid4().hex[:6]}@a.example.com")
    rel = GuardianStudentRelation(
        tenant_id=hw.tid,
        guardian_user_id=parent.id,
        student_user_id=uuid.UUID(hw.student_id),
        relationship="mother",
        status="active",
        verified_at=datetime.now(UTC),
        verification_method="school_records",
    )
    db.add(rel)
    db.flush()
    db.add(
        ConsentRecord(
            tenant_id=hw.tid,
            student_user_id=uuid.UUID(hw.student_id),
            guardian_user_id=parent.id,
            relation_id=rel.id,
            consent_type="class_recording",
            decision="granted",
            policy_version=CONSENT_POLICY_VERSION,
        )
    )
    db.commit()


@pytest.fixture
def recording_on(client: TestClient, lkp: FakeProvider) -> Iterator[None]:
    from school_api.core.config import get_settings as gs

    settings = live_settings(live_recording_enabled=True)
    app: Any = client.app
    app.dependency_overrides[gs] = lambda: settings
    yield
    app.dependency_overrides.pop(gs, None)


def test_recording_is_off_by_default(client: TestClient, hw: Hw, lkp: FakeProvider) -> None:
    s = live(client, hw, recording_allowed=True)
    r = client.get(hw.s(f"/live-sessions/{s['id']}/recording-readiness"), headers=hw.teacher)
    assert r.status_code == 200 and not r.json()["can_start"]
    assert "disabled" in r.json()["reasons"]
    r = client.post(hw.s(f"/live-sessions/{s['id']}/recordings"), headers=hw.teacher)
    assert r.status_code == 409 and r.json()["error"]["code"] == "recording_not_allowed"
    assert lkp.named("record") == []


def test_recording_needs_consent_from_everyone(
    client: TestClient, hw: Hw, lkp: FakeProvider, recording_on: None, db: Session
) -> None:
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION

    s = live(client, hw, recording_allowed=True, student_user_ids=[hw.student_id])
    sid = s["id"]
    ready = client.get(hw.s(f"/live-sessions/{sid}/recording-readiness"), headers=hw.teacher).json()
    if "storage" in ready["reasons"]:
        pytest.skip("object storage not configured")
    assert not ready["can_start"]
    assert "host_consent" in ready["reasons"] and "student_consent" in ready["reasons"]
    assert ready["students_without_consent"] == 1
    # Students cannot record or consent for the class.
    assert (
        client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.student).status_code == 403
    )
    consent = {"decision": "granted", "policy_version": CONSENT_POLICY_VERSION}
    r = client.post(
        hw.t(f"/live-sessions/{sid}/recording-consent"), json=consent, headers=hw.teacher
    )
    assert r.status_code == 201, r.text
    bad = consent | {"policy_version": "1999-1-1"}
    assert (
        client.post(hw.t(f"/live-sessions/{sid}/recording-consent"), json=bad, headers=hw.teacher)
    ).status_code == 422
    still = client.get(hw.s(f"/live-sessions/{sid}/recording-readiness"), headers=hw.teacher).json()
    assert still["reasons"] == ["student_consent"]
    # Guardian consent for the student (tenancy's class_recording consent) unlocks it.
    guardian_grants_recording(db, hw)
    r = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher)
    assert r.status_code == 201, r.text
    rec = r.json()
    assert rec["status"] == "starting" and len(lkp.named("record")) == 1
    key = lkp.named("record")[0][2]
    assert key.startswith("live/") and key.endswith(".mp4") and hw.student_id not in key
    # The host withdrawing consent stops the recording.
    r = client.post(
        hw.t(f"/live-sessions/{sid}/recording-consent"),
        json=consent | {"decision": "withdrawn"},
        headers=hw.teacher,
    )
    assert r.status_code == 201
    assert len(lkp.named("stop_record")) == 1
    # Recordings are visible to staff only, and only in their own tenant.
    assert (
        client.get(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.student).status_code == 403
    )
    owner_b = auth(login(client, "owner@b.example.com"))
    assert client.get(hw.s(f"/live-sessions/{sid}/recordings"), headers=owner_b).status_code in (
        403,
        404,
    )


def test_egress_webhook_completes_recording(
    client: TestClient, hw: Hw, lkp: FakeProvider, recording_on: None, db: Session
) -> None:
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION

    s = live(client, hw, recording_allowed=True, student_user_ids=[hw.student_id])
    sid = s["id"]
    ready = client.get(hw.s(f"/live-sessions/{sid}/recording-readiness"), headers=hw.teacher).json()
    if "storage" in ready["reasons"]:
        pytest.skip("object storage not configured")
    consent = {"decision": "granted", "policy_version": CONSENT_POLICY_VERSION}
    client.post(hw.t(f"/live-sessions/{sid}/recording-consent"), json=consent, headers=hw.teacher)
    guardian_grants_recording(db, hw)
    rec = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher).json()
    egress_id = db.execute(
        text("SELECT egress_id FROM live_recordings WHERE id = :r"), {"r": rec["id"]}
    ).scalar()
    room = db.execute(
        text("SELECT room_name FROM live_rooms WHERE session_id = :s AND kind = 'main'"),
        {"s": sid},
    ).scalar()
    info = lk.EgressInfo(
        egress_id=egress_id,
        room_name=room,
        status=lk.EgressStatus.EGRESS_COMPLETE,
        file_results=[lk.FileInfo(size=12345, duration=90 * 1_000_000_000)],
    )
    body = webhook_body("egress_ended", str(room), egress_info=info)
    assert post_hook(client, body).json()["status"] == "processed"
    got = client.get(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher).json()[0]
    assert got["status"] == "complete" and got["size_bytes"] == 12345
    assert got["duration_seconds"] == 90


def test_the_worker_purges_recordings_past_their_retention_date(
    client: TestClient, hw: Hw, lkp: FakeProvider, recording_on: None, db: Session
) -> None:
    """Retention is enforced by the worker on a timer, not by a cron someone has to add."""
    import io

    from school_api.core.storage import get_store
    from school_api.db.session import get_sessionmaker
    from school_api.modules.live import service as live_service
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION

    settings = live_settings(live_recording_enabled=True)
    s = live(client, hw, recording_allowed=True, student_user_ids=[hw.student_id])
    sid = s["id"]
    ready = client.get(hw.s(f"/live-sessions/{sid}/recording-readiness"), headers=hw.teacher).json()
    if "storage" in ready["reasons"]:
        pytest.skip("object storage not configured")
    consent = {"decision": "granted", "policy_version": CONSENT_POLICY_VERSION}
    client.post(hw.t(f"/live-sessions/{sid}/recording-consent"), json=consent, headers=hw.teacher)
    guardian_grants_recording(db, hw)
    rec = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher).json()
    row = db.execute(
        text("SELECT egress_id, storage_key FROM live_recordings WHERE id = :r"), {"r": rec["id"]}
    ).one()
    room = db.execute(
        text("SELECT room_name FROM live_rooms WHERE session_id = :s AND kind = 'main'"),
        {"s": sid},
    ).scalar()
    info = lk.EgressInfo(
        egress_id=row.egress_id,
        room_name=room,
        status=lk.EgressStatus.EGRESS_COMPLETE,
        file_results=[lk.FileInfo(size=4, duration=1_000_000_000)],
    )
    assert (
        post_hook(client, webhook_body("egress_ended", str(room), egress_info=info)).json()[
            "status"
        ]
        == "processed"
    )
    store = get_store(settings)
    store.put(row.storage_key, io.BytesIO(b"mp4!"), "video/mp4")

    # Not yet due: nothing is touched.
    make_session = get_sessionmaker()
    live_service.purge_all(make_session, settings)
    db.expire_all()
    status = text("SELECT status FROM live_recordings WHERE id = :r")
    assert db.execute(status, {"r": rec["id"]}).scalar() == "complete"

    db.execute(
        text("UPDATE live_recordings SET retain_until = now() - interval '1 day' WHERE id = :r"),
        {"r": rec["id"]},
    )
    db.commit()
    # While another worker holds the purge, this one skips the pass.
    key = live_service._PURGE_LOCK_KEY
    db.execute(text("SELECT pg_advisory_lock(:k)"), {"k": key})
    try:
        assert live_service.purge_all(make_session, settings) is None
    finally:
        db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
        db.commit()
    assert db.execute(status, {"r": rec["id"]}).scalar() == "complete"

    assert (live_service.purge_all(make_session, settings) or 0) >= 1
    db.expire_all()
    assert db.execute(status, {"r": rec["id"]}).scalar() == "deleted"
    assert store.head(row.storage_key) is None
    purged = db.execute(
        text(
            "SELECT count(*) FROM audit_events WHERE action = 'live.recording_purged' "
            "AND target_id = :r"
        ),
        {"r": rec["id"]},
    ).scalar()
    assert purged == 1


def test_the_class_recorder_is_let_in_and_other_recorders_are_not(
    client: TestClient, hw: Hw, lkp: FakeProvider, recording_on: None, db: Session
) -> None:
    """Egress joins the room as a participant of kind EGRESS whose identity is the egress id.

    Found against a real Egress: the intruder rule removed the recorder within a second, so
    no recording could ever start. Only the recorder of this class's running recording stays.
    """
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION

    s = live(client, hw, recording_allowed=True, student_user_ids=[hw.student_id])
    sid = s["id"]
    ready = client.get(hw.s(f"/live-sessions/{sid}/recording-readiness"), headers=hw.teacher).json()
    if "storage" in ready["reasons"]:
        pytest.skip("object storage not configured")
    consent = {"decision": "granted", "policy_version": CONSENT_POLICY_VERSION}
    client.post(hw.t(f"/live-sessions/{sid}/recording-consent"), json=consent, headers=hw.teacher)
    guardian_grants_recording(db, hw)
    rec = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher).json()
    egress_id = str(
        db.execute(
            text("SELECT egress_id FROM live_recordings WHERE id = :r"), {"r": rec["id"]}
        ).scalar()
    )
    room = str(
        db.execute(
            text("SELECT room_name FROM live_rooms WHERE session_id = :s AND kind = 'main'"),
            {"s": sid},
        ).scalar()
    )
    body = webhook_body("participant_joined", room, egress_id, recorder=True)
    assert post_hook(client, body).json()["status"] == "processed"
    assert ("remove", room, egress_id) not in lkp.named("remove")
    rows = client.get(hw.s(f"/live-sessions/{sid}/participants"), headers=hw.teacher).json()
    assert egress_id not in {p["id"] for p in rows}
    # A recorder no recording of this class asked for, and a person claiming the egress id
    # without the recorder kind, are both put out.
    for identity, recorder in (("EG_somebodyElse", True), (egress_id, False)):
        body = webhook_body("participant_joined", room, identity, recorder=recorder)
        assert post_hook(client, body).json()["status"] == "processed"
        assert ("remove", room, identity) in lkp.named("remove")


@dataclass
class Recorded:
    """A class being recorded with everyone's consent, and the recorder's webhooks."""

    client: TestClient
    hw: Hw
    db: Session
    sid: str
    room: str
    rec_id: str

    def row(self) -> Any:
        self.db.rollback()
        return self.db.execute(
            text("SELECT * FROM live_recordings WHERE id = :r"), {"r": self.rec_id}
        ).one()

    def hook(self, status: Any, egress_id: str | None = None, **kw: Any) -> None:
        info = lk.EgressInfo(
            egress_id=egress_id or self.row().egress_id, room_name=self.room, status=status, **kw
        )
        r = post_hook(self.client, webhook_body("egress_updated", self.room, egress_info=info))
        assert r.json()["status"] == "processed", r.text

    def path(self, tail: str = "") -> str:
        return self.hw.s(f"/live-sessions/{self.sid}/recordings{tail}")

    def status(self) -> str:
        rows = self.client.get(self.path(), headers=self.hw.teacher).json()
        return str(next(x for x in rows if x["id"] == self.rec_id)["status"])


def _ready_to_record(client: TestClient, hw: Hw, db: Session) -> str:
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION

    s = live(client, hw, recording_allowed=True, student_user_ids=[hw.student_id])
    sid = str(s["id"])
    ready = client.get(hw.s(f"/live-sessions/{sid}/recording-readiness"), headers=hw.teacher).json()
    if "storage" in ready["reasons"]:
        pytest.skip("object storage not configured")
    consent = {"decision": "granted", "policy_version": CONSENT_POLICY_VERSION}
    client.post(hw.t(f"/live-sessions/{sid}/recording-consent"), json=consent, headers=hw.teacher)
    guardian_grants_recording(db, hw)
    return sid


@pytest.fixture
def recorded(
    client: TestClient, hw: Hw, lkp: FakeProvider, recording_on: None, db: Session
) -> Recorded:
    sid = _ready_to_record(client, hw, db)
    r = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher)
    assert r.status_code == 201, r.text
    room = db.execute(
        text("SELECT room_name FROM live_rooms WHERE session_id = :s AND kind = 'main'"), {"s": sid}
    ).scalar()
    return Recorded(client, hw, db, sid, str(room), r.json()["id"])


def _sync(lkp: FakeProvider) -> int | None:
    from school_api.db.session import get_sessionmaker
    from school_api.modules.live import service as live_service

    return live_service.sync_recordings(
        get_sessionmaker(), live_settings(live_recording_enabled=True), lkp
    )


def test_a_recorder_that_fails_to_start_is_started_again(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    """The failure seen against a real Egress: its browser was slow on a cold server."""
    first = recorded.row().egress_id
    slow = "page load error: websocket url timeout reached"
    recorded.hook(lk.EgressStatus.EGRESS_FAILED, error=slow)
    row = recorded.row()
    assert row.status == "starting" and row.egress_id != first and row.error == slow
    starts = lkp.named("record")
    assert len(starts) == 2 and starts[0] == starts[1], "same room, same file"
    # A late webhook of the first recorder changes nothing.
    recorded.hook(lk.EgressStatus.EGRESS_ABORTED, egress_id=first)
    assert recorded.row().status == "starting" and len(lkp.named("record")) == 2
    # The second recorder works: an ordinary recording, with no error left on it.
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    recorded.hook(lk.EgressStatus.EGRESS_COMPLETE, file_results=[lk.FileInfo(size=9)])
    row = recorded.row()
    assert (row.status, row.size_bytes, row.error) == ("complete", 9, None)


def test_a_recorder_that_keeps_failing_ends_as_failed_and_frees_the_class(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    recorded.hook(lk.EgressStatus.EGRESS_FAILED, error="one")
    recorded.hook(lk.EgressStatus.EGRESS_FAILED, error="two")
    assert recorded.row().status == "starting"
    recorded.hook(lk.EgressStatus.EGRESS_FAILED, error="three")
    row = recorded.row()
    assert (row.status, row.error) == ("failed", "three") and row.ended_at is not None
    assert len(lkp.named("record")) == 3
    # The teacher can start a new one.
    r = recorded.client.post(recorded.path(), headers=recorded.hw.teacher)
    assert r.status_code == 201, r.text


def test_a_recording_that_already_ran_is_not_restarted(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    """A second recorder would write over what the first one stored."""
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    recorded.hook(lk.EgressStatus.EGRESS_FAILED, error="upload failed")
    assert recorded.row().status == "failed" and len(lkp.named("record")) == 1


def test_webhooks_out_of_order_never_move_a_recording_back(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    stop = recorded.path(f"/{recorded.rec_id}/stop")
    assert recorded.client.post(stop, headers=recorded.hw.teacher).json()["status"] == "ending"
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    assert recorded.status() == "ending"
    recorded.hook(lk.EgressStatus.EGRESS_COMPLETE, file_results=[lk.FileInfo(size=7)])
    recorded.hook(lk.EgressStatus.EGRESS_ENDING)
    assert recorded.status() == "complete"
    # Stopped before it began: no second try against the teacher's own decision.
    assert len(lkp.named("record")) == 1


def test_two_start_requests_at_once_make_one_recording(
    client: TestClient, hw: Hw, lkp: FakeProvider, recording_on: None, db: Session
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    sid = _ready_to_record(client, hw, db)
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(
            pool.map(
                lambda _: (
                    client.post(
                        hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher
                    ).status_code
                ),
                range(4),
            )
        )
    assert codes == [201, 409, 409, 409]
    assert len(lkp.named("record")) == 1


def test_stop_and_end_of_class_at_once_leave_one_ending_recording(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    c, hw = recorded.client, recorded.hw
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    urls = [recorded.path(f"/{recorded.rec_id}/stop"), hw.s(f"/live-sessions/{recorded.sid}/end")]
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda u: c.post(u, headers=hw.teacher).status_code, urls))
    assert codes == [200, 200]
    assert recorded.row().status == "ending" and lkp.named("stop_record")
    # Its last webhook arrives after the class is over and still completes the file.
    recorded.hook(lk.EgressStatus.EGRESS_COMPLETE, file_results=[lk.FileInfo(size=5)])
    assert recorded.status() == "complete"


def test_a_stop_the_media_server_missed_is_sent_again(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    lkp.down = True
    stop = recorded.path(f"/{recorded.rec_id}/stop")
    assert recorded.client.post(stop, headers=recorded.hw.teacher).status_code == 200
    assert recorded.row().status == "ending" and lkp.named("stop_record") == []
    lkp.down = False
    # Pressing stop again sends it; so does the worker, with nobody watching.
    recorded.client.post(stop, headers=recorded.hw.teacher)
    assert len(lkp.named("stop_record")) == 1
    lkp.states[recorded.row().egress_id] = RecordingState("active", None, None, None)
    assert _sync(lkp) == 1
    assert len(lkp.named("stop_record")) == 2 and recorded.row().status == "ending"


def test_the_worker_finishes_a_recording_whose_webhook_never_came(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    egress_id = recorded.row().egress_id
    lkp.states[egress_id] = RecordingState("complete", 4321, 60, None)
    assert _sync(lkp) == 1
    row = recorded.row()
    assert (row.status, row.size_bytes, row.duration_seconds) == ("complete", 4321, 60)
    assert _sync(lkp) == 0, "nothing open any more"


@pytest.mark.parametrize("stored", [True, False])
def test_a_recording_the_media_server_forgot_is_settled_by_its_file(
    recorded: Recorded, lkp: FakeProvider, stored: bool
) -> None:
    import io

    from school_api.core.storage import get_store

    # Too early to call it lost: the media server may simply not list it yet.
    assert _sync(lkp) == 1 and recorded.row().status == "starting"
    if stored:
        get_store(live_settings()).put(recorded.row().storage_key, io.BytesIO(b"mp4!"), "video/mp4")
    # "last start": both restarts were used, so only the file can settle it.
    recorded.db.execute(
        text(
            "UPDATE live_recordings SET started_at = now() - interval '1 hour', "
            "error = 'last start: x'"
        )
    )
    recorded.db.commit()
    assert _sync(lkp) == 1
    row = recorded.row()
    assert (row.status, row.size_bytes) == (("complete", 4) if stored else ("failed", None))
    # Either way retention applies again: only settled recordings are purged.
    assert row.ended_at is not None


def test_a_recorder_that_died_does_not_keep_the_recording_open(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    """The media server goes on saying "active" for a recorder that is gone."""
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    lkp.states[recorded.row().egress_id] = RecordingState("active", None, None, None)
    end = recorded.hw.s(f"/live-sessions/{recorded.sid}/end")
    assert recorded.client.post(end, headers=recorded.hw.teacher).status_code == 200
    # Right after the class the recorder may still be saving a long file.
    assert _sync(lkp) == 1 and recorded.row().status == "ending"
    recorded.db.execute(
        text(
            "UPDATE live_sessions SET started_at = now() - interval '4 hours', "
            "ended_at = now() - interval '3 hours' WHERE id = :s"
        ),
        {"s": recorded.sid},
    )
    recorded.db.execute(text("UPDATE live_recordings SET started_at = now() - interval '4 hours'"))
    recorded.db.commit()
    assert _sync(lkp) == 1
    row = recorded.row()
    assert row.status == "failed" and "lost" in row.error
    assert _sync(lkp) == 0


def test_recording_stops_when_a_guardian_withdraws_consent(
    recorded: Recorded, lkp: FakeProvider
) -> None:
    recorded.hook(lk.EgressStatus.EGRESS_ACTIVE)
    lkp.states[recorded.row().egress_id] = RecordingState("active", None, None, None)
    assert _sync(lkp) == 1 and recorded.row().status == "active"
    recorded.db.execute(
        text(
            "INSERT INTO consent_records (id, tenant_id, student_user_id, guardian_user_id, "
            "relation_id, consent_type, decision, policy_version, created_at) "
            "SELECT gen_random_uuid(), tenant_id, student_user_id, guardian_user_id, relation_id, "
            "consent_type, 'withdrawn', policy_version, now() FROM consent_records "
            "WHERE consent_type = 'class_recording'"
        )
    )
    recorded.db.commit()
    # At the latest on the worker's next pass; at once when the student joins.
    assert join(recorded.client, recorded.hw, recorded.sid, recorded.hw.student).status_code == 200
    assert recorded.row().status == "ending" and len(lkp.named("stop_record")) == 1
    again = recorded.client.post(recorded.path(), headers=recorded.hw.teacher)
    assert again.status_code == 409


def test_only_one_worker_syncs_recordings_at_a_time(recorded: Recorded, lkp: FakeProvider) -> None:
    from school_api.modules.live import service as live_service

    recorded.db.execute(text("SELECT pg_advisory_lock(:k)"), {"k": live_service._SYNC_LOCK_KEY})
    try:
        assert _sync(lkp) is None
    finally:
        recorded.db.execute(
            text("SELECT pg_advisory_unlock(:k)"), {"k": live_service._SYNC_LOCK_KEY}
        )
        recorded.db.commit()
