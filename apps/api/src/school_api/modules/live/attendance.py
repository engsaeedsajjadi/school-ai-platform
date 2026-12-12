"""Attendance from provider events (ADR-0019): a pure function, rebuilt from the whole event
log of a session every time, so a duplicate, a late or an out-of-order webhook cannot
double-count or lose time.

- A participant is present in a room from `participant_joined` to `participant_left` or
  `participant_connection_aborted`; `room_finished` and the end of the session close every
  open interval of that room / of the session.
- A reconnect may announce a join before the old connection's leave (or never deliver that
  leave). Intervals are kept per connection (LiveKit's participant sid) when the event carries
  it, and the same identity is one person, so overlapping time in any room counts once.
- Intervals are clipped to the session window; time before the class started (a host opening
  the room early) is not attendance.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

JOIN = "participant_joined"
LEAVES = frozenset({"participant_left", "participant_connection_aborted"})
ROOM_FINISHED = "room_finished"


@dataclass(frozen=True)
class Ev:
    kind: str
    room: str
    occurred_at: datetime
    identity: str | None
    seq: int = 0  # receive order, to break ties between events with the same timestamp
    conn: str | None = None  # the connection (participant sid); None for events without one


@dataclass
class Presence:
    attended_seconds: int = 0
    first_joined_at: datetime | None = None
    last_left_at: datetime | None = None
    connected: bool = False
    current_room: str | None = None
    join_count: int = 0


def _merge(intervals: list[tuple[datetime, datetime]]) -> int:
    total = 0.0
    cur_s: datetime | None = None
    cur_e: datetime | None = None
    for s, e in sorted(intervals):
        if e <= s:
            continue
        if cur_e is None or s > cur_e:
            if cur_s is not None and cur_e is not None:
                total += (cur_e - cur_s).total_seconds()
            cur_s, cur_e = s, e
        elif e > cur_e:
            cur_e = e
    if cur_s is not None and cur_e is not None:
        total += (cur_e - cur_s).total_seconds()
    return int(total)


def reduce(
    events: Iterable[Ev],
    *,
    window_start: datetime | None,
    until: datetime,
) -> dict[str, Presence]:
    """`window_start`: when the class started (None = not yet, nothing counts). `until`: the
    end of the session, or now while it runs; open intervals are counted up to it."""
    ordered = sorted(events, key=lambda e: (e.occurred_at, e.seq))
    open_at: dict[tuple[str, str, str], datetime] = {}
    intervals: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    out: dict[str, Presence] = defaultdict(Presence)

    def close(key: tuple[str, str, str], at: datetime) -> None:
        start = open_at.pop(key)
        intervals[key[0]].append((start, at))
        p = out[key[0]]
        if p.last_left_at is None or at > p.last_left_at:
            p.last_left_at = at

    for ev in ordered:
        if ev.kind == ROOM_FINISHED:
            for key in [k for k in open_at if k[1] == ev.room]:
                close(key, ev.occurred_at)
            continue
        if ev.identity is None:
            continue
        key = (ev.identity, ev.room, ev.conn or "")
        p = out[ev.identity]
        if ev.kind == JOIN:
            if key not in open_at:
                p.join_count += 1
            if p.first_joined_at is None or ev.occurred_at < p.first_joined_at:
                p.first_joined_at = ev.occurred_at
            open_at.setdefault(key, ev.occurred_at)  # a repeated join keeps the first start
            p.current_room = ev.room
        elif ev.kind in LEAVES:
            if ev.conn and key in open_at:
                keys = [key]
            else:  # a leave without a connection id closes this identity's room intervals
                keys = [k for k in open_at if k[0] == ev.identity and k[1] == ev.room]
            for k in keys:
                close(k, ev.occurred_at)
            still_here = any(k[0] == ev.identity and k[1] == ev.room for k in open_at)
            if keys and p.current_room == ev.room and not still_here:
                p.current_room = None

    for key in list(open_at):
        intervals[key[0]].append((open_at.pop(key), until))
        out[key[0]].connected = True
        out[key[0]].current_room = out[key[0]].current_room or key[1]

    for identity, p in out.items():
        if window_start is None:
            p.attended_seconds = 0
            continue
        clipped = [(max(s, window_start), min(e, until)) for s, e in intervals[identity]]
        p.attended_seconds = _merge(clipped)
        if not p.connected:
            p.current_room = None
    return dict(out)


def identity_uuid(identity: str | None) -> uuid.UUID | None:
    if not identity:
        return None
    try:
        return uuid.UUID(identity)
    except ValueError:
        return None
