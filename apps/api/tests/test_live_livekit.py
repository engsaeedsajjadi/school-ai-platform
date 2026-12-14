"""Phase 7 against a real LiveKit server: the acceptance test of the live classroom.

A teacher and a student, each with a token from this API, connect to a real LiveKit server
with the LiveKit client SDK, exchange real media, and the server's own signed webhooks come
back to this API (served on a local port) to drive attendance and moderation.

Runs when LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET point at a server whose webhooks
post to http://127.0.0.1:8765/api/v1/live/webhooks/livekit (scripts/ci-start-livekit.sh).
Set SCHOOL_TEST_REQUIRE_LIVEKIT=1 (CI does) to fail instead of skipping when it is missing.
"""

import asyncio
import contextlib
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Coroutine, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import uvicorn
from fastapi.testclient import TestClient

from school_api.core.config import get_settings
from school_api.main import create_app
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - used through the fixture below

WEBHOOK_PORT = 8765


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


@pytest.fixture(scope="module")
def livekit() -> Iterator[str]:
    settings = get_settings()
    reason = None
    if not settings.livekit_configured or not settings.livekit_url:
        reason = "LiveKit is not configured (LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET)"
    else:
        http = settings.livekit_url.replace("ws://", "http://").replace("wss://", "https://")
        try:
            with urllib.request.urlopen(http, timeout=3):  # noqa: S310 - a configured URL
                pass
        except (urllib.error.URLError, OSError):
            reason = f"LiveKit server not reachable at {settings.livekit_url}"
    if reason:
        if os.environ.get("SCHOOL_TEST_REQUIRE_LIVEKIT"):
            pytest.fail(reason)
        pytest.skip(reason)
    # Serve the API on a local port so the LiveKit server can deliver its webhooks.
    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=WEBHOOK_PORT, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield str(settings.livekit_url)
    server.should_exit = True
    thread.join(timeout=10)


class Rtc:
    """LiveKit client SDK participants on one event loop in a background thread."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()

    def run[T](self, coro: Coroutine[Any, Any, T], timeout: float = 20) -> T:
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    def close(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=5)


@pytest.fixture
def rtc() -> Iterator[Rtc]:
    r = Rtc()
    yield r
    r.close()


class Peer:
    """Create it with `rtc.run(new_peer())`: a Room binds to the event loop it is made on."""

    def __init__(self) -> None:
        from livekit import rtc

        self.room = rtc.Room()
        self.events: list[str] = []
        self.data: list[bytes] = []
        self.subscribed: list[str] = []
        self.muted: list[str] = []
        self.room.on("disconnected", lambda *a: self.events.append("disconnected"))
        self.room.on("track_subscribed", lambda track, pub, p: self.subscribed.append(p.identity))
        self.room.on("track_muted", lambda p, pub: self.muted.append(p.identity))
        self.room.on("data_received", lambda pkt: self.data.append(bytes(pkt.data)))

    async def connect(self, url: str, token: str) -> None:
        await self.room.connect(url, token)

    async def publish_mic(self) -> None:
        from livekit import rtc

        source = rtc.AudioSource(48000, 1)
        track = rtc.LocalAudioTrack.create_audio_track("mic", source)
        opts = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        await self.room.local_participant.publish_track(track, opts)
        self._source = source

        async def feed() -> None:
            frame = rtc.AudioFrame.create(48000, 1, 480)
            while self.room.isconnected():
                await source.capture_frame(frame)
                await asyncio.sleep(0.01)

        self._feed = asyncio.ensure_future(feed())

    async def publish_screen(self) -> None:
        from livekit import rtc

        source = rtc.VideoSource(64, 64)
        track = rtc.LocalVideoTrack.create_video_track("screen", source)
        opts = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_SCREENSHARE)
        await self.room.local_participant.publish_track(track, opts)


async def new_peer() -> Peer:
    return Peer()


def wait_for(check: Callable[[], bool], timeout: float = 20, what: str = "condition") -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.2)
    pytest.fail(f"timed out waiting for {what}")


def test_teacher_and_student_meet_in_a_real_livekit_room(
    livekit: str, client: TestClient, hw: Hw, rtc: Rtc
) -> None:
    from livekit import api as lk

    settings = get_settings()
    # 1. The teacher schedules and starts the class: the room exists on the media server.
    now = datetime.now(UTC)
    r = client.post(
        hw.s("/live-sessions"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "کلاس زنده واقعی",
            "scheduled_start_at": (now + timedelta(minutes=1)).isoformat(),
            "scheduled_end_at": (now + timedelta(minutes=61)).isoformat(),
        },
        headers=hw.teacher,
    )
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    r = client.post(hw.s(f"/live-sessions/{sid}/start"), headers=hw.teacher)
    assert r.status_code == 200, r.text

    async def rooms() -> list[str]:
        assert settings.livekit_api_key and settings.livekit_api_secret
        async with lk.LiveKitAPI(
            livekit,
            settings.livekit_api_key.get_secret_value(),
            settings.livekit_api_secret.get_secret_value(),
        ) as api:
            res = await api.room.list_rooms(lk.ListRoomsRequest())
            return [x.name for x in res.rooms]

    t = client.post(hw.t(f"/live-sessions/{sid}/join"), headers=hw.teacher).json()
    s = client.post(hw.t(f"/live-sessions/{sid}/join"), headers=hw.student).json()
    assert t["room_name"] in rtc.run(rooms())

    # 2. Both connect with real WebRTC, with the tokens this API issued.
    teacher, student = rtc.run(new_peer()), rtc.run(new_peer())
    rtc.run(teacher.connect(t["url"], t["token"]))
    rtc.run(student.connect(s["url"], s["token"]))
    rtc.run(teacher.publish_mic())
    rtc.run(student.publish_mic())
    wait_for(lambda: s["identity"] in teacher.subscribed, what="teacher hears student")
    wait_for(lambda: t["identity"] in student.subscribed, what="student hears teacher")

    # 3. The server's signed webhooks reach the API: both show as connected.
    def connected() -> set[str]:
        rows = client.get(hw.s(f"/live-sessions/{sid}/participants"), headers=hw.teacher).json()
        return {p["id"] for p in rows if p["connected"]}

    wait_for(lambda: {t["identity"], s["identity"]} <= connected(), what="join webhooks")

    # 4. A student may not share the screen (not in the token's sources).
    # The server refuses the publish (the client SDK just never gets an answer), so check what
    # the server holds: the student's tracks include the microphone and no screen share.
    with contextlib.suppress(Exception):
        rtc.run(student.publish_screen(), timeout=5)

    async def track_sources(identity: str) -> list[int]:
        assert settings.livekit_api_key and settings.livekit_api_secret
        async with lk.LiveKitAPI(
            livekit,
            settings.livekit_api_key.get_secret_value(),
            settings.livekit_api_secret.get_secret_value(),
        ) as api:
            p = await api.room.get_participant(
                lk.RoomParticipantIdentity(room=t["room_name"], identity=identity)
            )
            return [tr.source for tr in p.tracks]

    published = rtc.run(track_sources(s["identity"]))
    assert lk.TrackSource.MICROPHONE in published
    assert lk.TrackSource.SCREEN_SHARE not in published

    # 5. Data from clients is not allowed: chat goes through the API.
    with contextlib.suppress(Exception):  # refusing is the expected outcome too
        rtc.run(student.room.local_participant.publish_data(b"spoof"), timeout=5)
    time.sleep(1)
    assert b"spoof" not in teacher.data

    # 6. The teacher mutes the student's microphone on the media server.
    r = client.post(
        hw.s(f"/live-sessions/{sid}/participants/{s['identity']}/mute"),
        json={"source": "microphone"},
        headers=hw.teacher,
    )
    assert r.status_code in (200, 204), r.text
    wait_for(lambda: s["identity"] in teacher.muted, what="student muted")

    # 7. API messages reach clients as a signal on the reliable channel.
    r = client.post(
        hw.t(f"/live-sessions/{sid}/messages"),
        json={"kind": "chat", "body": "سلام", "client_msg_id": "msg-00000001"},
        headers=hw.student,
    )
    assert r.status_code == 201, r.text
    wait_for(lambda: any(b'"chat"' in d for d in teacher.data), what="chat signal")

    # 8. Removing the student disconnects them, and their old token cannot bring them back.
    r = client.post(
        hw.s(f"/live-sessions/{sid}/participants/{s['identity']}/remove"), headers=hw.teacher
    )
    assert r.status_code == 200, r.text
    wait_for(lambda: "disconnected" in student.events, what="student removed")
    again = rtc.run(new_peer())
    with contextlib.suppress(Exception):  # being refused at connect is fine as well
        rtc.run(again.connect(s["url"], s["token"]))
    wait_for(
        lambda: "disconnected" in again.events or not again.room.isconnected(),
        what="removed student kicked again",
    )

    # 9. The teacher ends the class: everyone is disconnected and the room is gone.
    time.sleep(1)
    r = client.post(hw.s(f"/live-sessions/{sid}/end"), headers=hw.teacher)
    assert r.status_code == 200, r.text
    wait_for(lambda: "disconnected" in teacher.events, what="teacher disconnected at end")
    wait_for(lambda: t["room_name"] not in rtc.run(rooms()), what="room deleted")

    # 10. Attendance comes from the server's events.
    rep = client.get(hw.s(f"/live-sessions/{sid}/attendance"), headers=hw.teacher).json()
    rows = {row["participant_id"]: row for row in rep["rows"]}
    assert rows[t["identity"]]["status"] == "present"
    assert rows[t["identity"]]["attended_seconds"] >= 1
    assert rows[s["identity"]]["status"] == "removed"


def test_a_forged_token_cannot_join(livekit: str, rtc: Rtc) -> None:
    import secrets

    from livekit import api as lk

    settings = get_settings()
    assert settings.livekit_api_key
    forged = (
        lk.AccessToken(settings.livekit_api_key.get_secret_value(), secrets.token_urlsafe(40))
        .with_identity("intruder")
        .with_grants(lk.VideoGrants(room_join=True, room="anything"))
        .to_jwt()
    )
    peer = rtc.run(new_peer())
    with pytest.raises(Exception) as refused:
        rtc.run(peer.connect(livekit, forged), timeout=15)
    assert not isinstance(refused.value, TimeoutError), "refused, not just slow"


EGRESS_HEALTH = "http://127.0.0.1:9091/"


@pytest.fixture
def egress(livekit: str) -> str:
    """A LiveKit Egress beside the server (scripts/ci-start-livekit-egress.sh)."""
    try:
        with urllib.request.urlopen(EGRESS_HEALTH, timeout=3):
            pass
    except (urllib.error.URLError, OSError):
        reason = "LiveKit Egress not reachable (scripts/ci-start-livekit-egress.sh)"
        if os.environ.get("SCHOOL_TEST_REQUIRE_EGRESS"):
            pytest.fail(reason)
        pytest.skip(reason)
    return livekit


def test_a_consented_class_is_recorded_to_object_storage_by_real_egress(
    egress: str, client: TestClient, hw: Hw, rtc: Rtc, db: Any
) -> None:
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION
    from tests.test_live import guardian_grants_recording

    settings = get_settings()
    if not (settings.storage_bucket and settings.storage_access_key):
        pytest.skip("object storage not configured")
    app: Any = client.app
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"live_recording_enabled": True}
    )
    try:
        now = datetime.now(UTC)
        r = client.post(
            hw.s("/live-sessions"),
            json={
                "teacher_assignment_id": hw.ta,
                "title": "کلاس ضبط‌شده",
                "scheduled_start_at": (now + timedelta(minutes=1)).isoformat(),
                "scheduled_end_at": (now + timedelta(minutes=61)).isoformat(),
                "recording_allowed": True,
                "student_user_ids": [hw.student_id],
            },
            headers=hw.teacher,
        )
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        assert client.post(hw.s(f"/live-sessions/{sid}/start"), headers=hw.teacher).is_success
        t = client.post(hw.t(f"/live-sessions/{sid}/join"), headers=hw.teacher).json()
        teacher = rtc.run(new_peer())
        rtc.run(teacher.connect(t["url"], t["token"]))
        rtc.run(teacher.publish_mic())

        # 1. Without everyone's consent nothing is recorded.
        r = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher)
        assert r.status_code == 409, r.text
        consent = {"decision": "granted", "policy_version": CONSENT_POLICY_VERSION}
        r = client.post(
            hw.t(f"/live-sessions/{sid}/recording-consent"), json=consent, headers=hw.teacher
        )
        assert r.status_code == 201, r.text
        guardian_grants_recording(db, hw)

        # 2. With it, Egress records the room; its signed webhooks drive the status.
        r = client.post(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher)
        assert r.status_code == 201, r.text
        rec_id = r.json()["id"]

        def status() -> dict[str, Any]:
            rows = client.get(hw.s(f"/live-sessions/{sid}/recordings"), headers=hw.teacher).json()
            return next(x for x in rows if x["id"] == rec_id)

        wait_for(lambda: status()["status"] == "active", timeout=90, what="egress active")
        time.sleep(6)
        r = client.post(hw.s(f"/live-sessions/{sid}/recordings/{rec_id}/stop"), headers=hw.teacher)
        assert r.status_code == 200, r.text
        wait_for(lambda: status()["status"] == "complete", timeout=120, what="egress complete")
        done = status()
        assert done["size_bytes"] > 0 and done["duration_seconds"] >= 1
        assert done["retain_until"] is not None

        # 3. The file is in object storage and only reachable by a short-lived link.
        link = client.get(
            hw.s(f"/live-sessions/{sid}/recordings/{rec_id}/link"), headers=hw.teacher
        )
        assert link.status_code == 200, link.text
        assert (
            client.get(
                hw.s(f"/live-sessions/{sid}/recordings/{rec_id}/link"), headers=hw.student
            ).status_code
            == 403
        )
        got = client.get(link.json()["url"], headers={"Range": "bytes=0-63"})
        assert got.status_code in (200, 206), got.status_code
        assert got.content[4:8] == b"ftyp", "an MP4 file"

        assert client.post(hw.s(f"/live-sessions/{sid}/end"), headers=hw.teacher).is_success
        wait_for(lambda: "disconnected" in teacher.events, what="teacher disconnected")

        # Let the server's last webhooks (leave, room finished) land before the tables are
        # emptied for the next test.
        def anyone_connected() -> bool:
            rows = client.get(hw.s(f"/live-sessions/{sid}/participants"), headers=hw.teacher)
            return any(p["connected"] for p in rows.json())

        wait_for(lambda: not anyone_connected(), what="leave webhooks")
        time.sleep(2)
    finally:
        app.dependency_overrides.pop(get_settings, None)


def _mp4_seconds(data: bytes) -> float:
    """The playing time an MP4 declares; fails on a file cut short (no moov box)."""
    at = 0
    while at + 8 <= len(data):
        size, kind = int.from_bytes(data[at : at + 4], "big"), data[at + 4 : at + 8]
        if size == 1:
            size = int.from_bytes(data[at + 8 : at + 16], "big")
        if kind == b"moov":
            h = data.index(b"mvhd", at) + 4
            wide = data[h] == 1
            h += 20 if wide else 12
            scale = int.from_bytes(data[h : h + 4], "big")
            length = int.from_bytes(data[h + 4 : h + (12 if wide else 8)], "big")
            return length / scale
        assert size >= 8, "a broken MP4 box"
        at += size
    pytest.fail("the MP4 has no index: it was not finished")


def test_a_recording_survives_a_reconnect_ends_with_the_class_and_plays_back(
    egress: str, client: TestClient, hw: Hw, rtc: Rtc, db: Any
) -> None:
    """The teacher's connection drops during the recording, they come back, and the class is
    ended without pressing "stop recording" first."""
    from sqlalchemy import text

    from school_api.modules.live.provider import LiveKitProvider
    from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION
    from tests.test_live import guardian_grants_recording

    settings = get_settings()
    if not (settings.storage_bucket and settings.storage_access_key):
        pytest.skip("object storage not configured")
    app: Any = client.app
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"live_recording_enabled": True}
    )
    try:
        now = datetime.now(UTC)
        r = client.post(
            hw.s("/live-sessions"),
            json={
                "teacher_assignment_id": hw.ta,
                "title": "کلاس با قطع اتصال",
                "scheduled_start_at": (now + timedelta(minutes=1)).isoformat(),
                "scheduled_end_at": (now + timedelta(minutes=61)).isoformat(),
                "recording_allowed": True,
                "student_user_ids": [hw.student_id],
            },
            headers=hw.teacher,
        )
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        recordings = hw.s(f"/live-sessions/{sid}/recordings")
        assert client.post(hw.s(f"/live-sessions/{sid}/start"), headers=hw.teacher).is_success
        client.post(
            hw.t(f"/live-sessions/{sid}/recording-consent"),
            json={"decision": "granted", "policy_version": CONSENT_POLICY_VERSION},
            headers=hw.teacher,
        )
        guardian_grants_recording(db, hw)

        def enter() -> Peer:
            t = client.post(hw.t(f"/live-sessions/{sid}/join"), headers=hw.teacher).json()
            peer = rtc.run(new_peer())
            rtc.run(peer.connect(t["url"], t["token"]))
            rtc.run(peer.publish_mic())
            return peer

        teacher = enter()
        rec_id = client.post(recordings, headers=hw.teacher).json()["id"]

        def rec() -> dict[str, Any]:
            rows = client.get(recordings, headers=hw.teacher).json()
            return next(x for x in rows if x["id"] == rec_id)

        wait_for(lambda: rec()["status"] == "active", timeout=120, what="egress active")
        began = time.monotonic()
        time.sleep(4)
        rtc.run(teacher.room.disconnect())
        time.sleep(3)
        assert rec()["status"] == "active", "a dropped connection does not end the recording"
        teacher = enter()
        time.sleep(4)
        assert rec()["status"] == "active"
        lasted = time.monotonic() - began

        # Ending the class finishes the file; nobody pressed stop.
        assert client.post(hw.s(f"/live-sessions/{sid}/end"), headers=hw.teacher).is_success
        wait_for(lambda: rec()["status"] == "complete", timeout=120, what="egress complete")

        # The whole file plays: it covers the time before and after the reconnect.
        url = client.get(f"{recordings}/{rec_id}/link", headers=hw.teacher).json()["url"]
        data = client.get(url).content
        assert len(data) == rec()["size_bytes"]
        assert _mp4_seconds(data) >= lasted - 3
        # "Watch" opens it in its own tab, where the player must be allowed to load it.
        csp = client.get(url, headers={"Range": "bytes=0-9"}).headers["content-security-policy"]
        assert "media-src 'self'" in csp and "allow-scripts" not in csp
        # A player seeks with ranges.
        part = client.get(url, headers={"Range": f"bytes={len(data) - 100}-"})
        assert part.status_code == 206 and part.content == data[-100:]

        # What the worker would learn had the webhook been lost: the same answer.
        provider = LiveKitProvider(settings)
        egress_id = db.execute(
            text("SELECT egress_id FROM live_recordings WHERE id = :r"), {"r": rec_id}
        ).scalar()
        state = provider.recording_state(str(egress_id))
        assert state is not None
        assert (state.status, state.size_bytes) == ("complete", len(data))
        assert provider.recording_state("EG_unknownToServer") is None

        # Deleting removes the file, not just the row.
        assert client.delete(f"{recordings}/{rec_id}", headers=hw.teacher).status_code == 204
        assert client.get(url).status_code == 404
        wait_for(lambda: "disconnected" in teacher.events, what="teacher disconnected")
        time.sleep(2)
    finally:
        app.dependency_overrides.pop(get_settings, None)
