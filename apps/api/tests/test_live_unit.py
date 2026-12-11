"""Phase 7 units with no database: the attendance reducer, whiteboard validation, settings."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from school_api.core.config import Settings
from school_api.core.errors import AppError
from school_api.modules.live.attendance import Ev, reduce
from school_api.modules.live.provider import ProviderEvent, WebhookRejectedError, _event_of
from school_api.modules.live.service import _clean_op, tenant_of_room

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def ev(
    kind: str,
    minute: float,
    who: str | None = "u1",
    room: str = "main",
    seq: int = 0,
    conn: str | None = None,
) -> Ev:
    return Ev(kind=kind, room=room, occurred_at=at(minute), identity=who, seq=seq, conn=conn)


def test_simple_join_leave() -> None:
    p = reduce(
        [ev("participant_joined", 5), ev("participant_left", 25)], window_start=T0, until=at(60)
    )["u1"]
    assert p.attended_seconds == 20 * 60 and not p.connected and p.join_count == 1
    assert p.first_joined_at == at(5) and p.last_left_at == at(25)


def test_duplicates_and_order_do_not_matter() -> None:
    events = [
        ev("participant_left", 25, seq=3),
        ev("participant_joined", 5, seq=1),
        ev("participant_joined", 5, seq=2),  # duplicate delivery
    ]
    p = reduce(events, window_start=T0, until=at(60))["u1"]
    assert p.attended_seconds == 20 * 60


def test_reconnect_overlap_counts_once() -> None:
    # A new connection joins before the old one's abort arrives.
    events = [
        ev("participant_joined", 0, seq=1, conn="PA_old"),
        ev("participant_joined", 10, seq=2, conn="PA_new"),
        ev("participant_connection_aborted", 12, seq=3, conn="PA_old"),
        ev("participant_left", 30, seq=4, conn="PA_new"),
    ]
    p = reduce(events, window_start=T0, until=at(60))["u1"]
    assert p.attended_seconds == 30 * 60 and p.join_count == 2 and not p.connected


def test_old_connection_leaving_late_keeps_the_new_one_connected() -> None:
    events = [
        ev("participant_joined", 0, conn="PA_old"),
        ev("participant_joined", 10, conn="PA_new"),
        ev("participant_left", 11, conn="PA_old"),
    ]
    p = reduce(events, window_start=T0, until=at(20))["u1"]
    assert p.connected and p.current_room == "main" and p.attended_seconds == 20 * 60


def test_gap_while_disconnected_is_not_counted() -> None:
    events = [
        ev("participant_joined", 0),
        ev("participant_connection_aborted", 10),
        ev("participant_joined", 15),
        ev("participant_left", 20),
    ]
    p = reduce(events, window_start=T0, until=at(60))["u1"]
    assert p.attended_seconds == 15 * 60 and p.join_count == 2


def test_open_interval_counts_until_now_and_room_finished_closes_it() -> None:
    p = reduce([ev("participant_joined", 50)], window_start=T0, until=at(60))["u1"]
    assert p.connected and p.attended_seconds == 10 * 60 and p.current_room == "main"
    closed = reduce(
        [ev("participant_joined", 50), ev("room_finished", 55, who=None)],
        window_start=T0,
        until=at(60),
    )["u1"]
    assert not closed.connected and closed.attended_seconds == 5 * 60


def test_time_before_start_and_after_end_is_clipped() -> None:
    events = [ev("participant_joined", -20), ev("participant_left", 90)]
    p = reduce(events, window_start=T0, until=at(60))["u1"]
    assert p.attended_seconds == 60 * 60


def test_moving_between_rooms_is_continuous() -> None:
    events = [
        ev("participant_joined", 0, room="main"),
        ev("participant_joined", 10, room="b1"),
        ev("participant_left", 10, room="main"),
        ev("participant_left", 20, room="b1"),
    ]
    p = reduce(events, window_start=T0, until=at(60))["u1"]
    assert p.attended_seconds == 20 * 60


def test_several_people_are_independent() -> None:
    events = [
        ev("participant_joined", 0, who="a"),
        ev("participant_joined", 5, who="b"),
        ev("participant_left", 10, who="a"),
    ]
    out = reduce(events, window_start=T0, until=at(30))
    assert out["a"].attended_seconds == 600 and out["b"].attended_seconds == 25 * 60


# --- Whiteboard -------------------------------------------------------------------------------


def test_whiteboard_ops_are_validated() -> None:
    good = {"points": [[0, 0], [0.5, 1]], "color": "#AABBCC", "width": 3}
    cleaned = _clean_op("stroke", good)
    assert cleaned["points"] == [[0, 0], [0.5, 1]] and cleaned["color"] == "#aabbcc"
    assert _clean_op("clear", {"anything": 1}) == {}
    assert _clean_op("erase", {"seq": 3}) == {"seq": 3}
    for bad in (
        {"points": [[1.5, 0]], "color": "#000000", "width": 3},
        {"points": [[0, 0]], "color": "red", "width": 3},
        {"points": [[0, 0]], "color": "#000000", "width": 99},
        {"points": [[0, 0]] * 2001, "color": "#000000", "width": 3},
        {"points": "x", "color": "#000000", "width": 3},
        {"points": [[0, 0]], "color": "#000000", "width": 3, "tool": "<script>"},
    ):
        with pytest.raises(AppError):
            _clean_op("stroke", bad)
    for bad_erase in ({"seq": 0}, {"seq": True}, {"seq": "3"}, {}):
        with pytest.raises(AppError):
            _clean_op("erase", bad_erase)


# --- Rooms, webhooks, settings ---------------------------------------------------------------


def test_room_names_carry_the_tenant_only() -> None:
    tid = "0123456789abcdef0123456789abcdef"
    assert str(tenant_of_room(f"{tid}-aaaabbbbccccdddd")).replace("-", "") == tid
    assert tenant_of_room("main") is None
    assert tenant_of_room("../etc-x") is None


def test_event_without_id_is_rejected() -> None:
    from livekit import api as lk

    with pytest.raises(WebhookRejectedError):
        _event_of(lk.WebhookEvent(event="participant_joined", room=lk.Room(name="r")))
    got = _event_of(
        lk.WebhookEvent(
            id="EV_1",
            event="participant_joined",
            room=lk.Room(name="r"),
            participant=lk.ParticipantInfo(identity="p", name="Real Name", metadata="secret"),
            created_at=1_700_000_000,
        )
    )
    assert isinstance(got, ProviderEvent)
    assert got.identity == "p" and got.room == "r"
    assert "Real Name" not in repr(got) and "secret" not in repr(got)


@pytest.fixture(autouse=False)
def no_livekit_env(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    for name in list(os.environ):
        if name.startswith(("LIVEKIT_", "SCHOOL_LIVEKIT_")):
            monkeypatch.delenv(name)


def _settings(**kw: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@localhost/db",
        "jwt_secret": "x" * 40,
    }
    return Settings(**(base | kw))  # type: ignore[arg-type]


def test_livekit_settings_need_both_keys(no_livekit_env: None) -> None:
    with pytest.raises(ValidationError):
        _settings(livekit_url="wss://lk.example.com", livekit_api_key="k")
    assert not _settings().livekit_configured
    s = _settings(
        livekit_url="wss://lk.example.com", livekit_api_key="k", livekit_api_secret="s" * 40
    )
    assert s.livekit_configured
    assert "s" * 40 not in repr(s)  # secrets never print


def test_token_ttl_is_bounded(no_livekit_env: None) -> None:
    with pytest.raises(ValidationError):
        _settings(livekit_token_ttl_seconds=86400)
    with pytest.raises(ValidationError):
        _settings(livekit_token_ttl_seconds=5)
