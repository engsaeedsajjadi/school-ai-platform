"""Live classes (phase 7, ADR-0019): the control plane.

Staff side, inside one school (`Staff`): `live.manage` covers every session of the school;
`live.host` covers the sessions on one's own teacher assignments. The teacher of the
assignment is the session's host.

Member side, across the tenant (`Member`): the people on a session's roster (host, moderators,
students) and staff with live.manage in its school (who join as moderators). A student must
also still be actively enrolled in the class when they join, whatever the roster says.

The API is the only source of truth. LiveKit gets an opaque room name and the participant
row's id as identity, nothing else. Interactive state (chat, Q&A, polls, hands, whiteboard,
breakouts) is written here and LiveKit's data channel only carries "something changed"
signals, sent after the transaction commits, so a reconnecting client loses nothing: it reads
/state again. Attendance comes from verified webhooks only (attendance.py).
"""

import logging
import re
import secrets
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from redis.exceptions import RedisError
from sqlalchemy import event, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from school_api.core.authz import Permission
from school_api.core.config import Settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.redis import get_redis
from school_api.db.context import set_tenant
from school_api.modules.academics.models import Classroom, Enrollment, Subject, TeacherAssignment
from school_api.modules.audit import service as audit
from school_api.modules.identity.models import User
from school_api.modules.live import attendance as att
from school_api.modules.live.models import (
    LiveHandRaise,
    LiveMessage,
    LiveParticipant,
    LivePoll,
    LivePollOption,
    LivePollVote,
    LiveRecording,
    LiveRoom,
    LiveSession,
    LiveSessionConsent,
    LiveSessionEvent,
    LiveWhiteboardOp,
)
from school_api.modules.live.provider import (
    CAMERA,
    MICROPHONE,
    SCREEN,
    SCREEN_AUDIO,
    LiveProvider,
    ProviderError,
    ProviderEvent,
    RecordingState,
    WebhookRejectedError,
    unavailable,
)
from school_api.modules.live.schemas import (
    AttendanceOut,
    AttendanceRow,
    BreakoutsIn,
    ConsentIn,
    ConsentOut,
    HandOut,
    JoinOut,
    LiveSessionCreate,
    LiveSessionOut,
    LiveSessionUpdate,
    MeOut,
    MessageIn,
    MessageOut,
    MyLiveSessionRow,
    ParticipantOut,
    ParticipantUpdate,
    PollCreate,
    PollOptionOut,
    PollOut,
    RecordingOut,
    RecordingReadiness,
    RoomOut,
    StateOut,
    WebhookAck,
    WhiteboardOp,
    WhiteboardOpIn,
    WhiteboardOut,
)
from school_api.modules.notifications import events
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School, Tenant
from school_api.modules.tenancy.service import CONSENT_POLICY_VERSION, has_consent

logger = logging.getLogger(__name__)
PROVIDER = "livekit"
STAFF_ROLES = ("host", "moderator")
_SIGNALS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="live-signal")


def now() -> datetime:
    return datetime.now(UTC)


def invalid(message: str, field: str | None = None) -> AppError:
    return AppError(422, "validation_error", message, {"field": field} if field else None)


def conflict(code: str, message: str) -> AppError:
    return AppError(409, code, message)


def _names(db: Session, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.display_name).where(User.id.in_(set(ids)))).all()
    return {r[0]: r[1] for r in rows}


def _room_name(tenant_id: uuid.UUID) -> str:
    """Opaque; the tenant prefix lets a signed webhook set the row-level security context."""
    return f"{tenant_id.hex}-{secrets.token_hex(8)}"


def tenant_of_room(room: str) -> uuid.UUID | None:
    head = room.split("-", 1)[0]
    if not re.fullmatch(r"[0-9a-f]{32}", head):
        return None
    return uuid.UUID(hex=head)


# --- After-commit work ----------------------------------------------------------------------


def _after_commit(db: Session, fn: Callable[[], None], *, background: bool = False) -> None:
    """Run provider calls only once the change they announce is committed."""
    pending: list[tuple[Callable[[], None], bool]] = db.info.setdefault("live_after_commit", [])
    if not db.info.get("live_hooked"):
        event.listen(db, "after_commit", _flush)
        event.listen(db, "after_rollback", _drop)
        db.info["live_hooked"] = True
    pending.append((fn, background))


def _flush(db: Session) -> None:
    for fn, background in db.info.pop("live_after_commit", []):
        if background:
            _SIGNALS.submit(_safe, fn)
        else:
            _safe(fn)


def _drop(db: Session) -> None:
    db.info.pop("live_after_commit", None)


def _safe(fn: Callable[[], None]) -> None:
    try:
        fn()
    except ProviderError as exc:
        logger.warning("live_after_commit_failed", extra={"op": exc.op})
    except Exception:
        logger.exception("live_after_commit_error")


def _open_rooms(db: Session, session_id: uuid.UUID) -> list[LiveRoom]:
    return list(
        db.scalars(
            select(LiveRoom)
            .where(LiveRoom.session_id == session_id, LiveRoom.status == "open")
            .order_by(LiveRoom.position)
        ).all()
    )


def signal(db: Session, provider: LiveProvider | None, s: LiveSession, kind: str) -> None:
    """Tell clients in the session's rooms to re-read `kind`. Ids and kinds only."""
    if provider is None or s.status != "live":
        return
    rooms = [r.room_name for r in _open_rooms(db, s.id)]
    payload = {"t": kind, "s": str(s.id), "at": int(now().timestamp() * 1000)}

    def send() -> None:
        for room in rooms:
            provider.signal(room, payload)

    _after_commit(db, send, background=True)


# --- Staff side -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Staff:
    access: TenantAccess
    school: School
    manager: bool
    teacher_assignment_ids: frozenset[uuid.UUID]

    @property
    def user_id(self) -> uuid.UUID:
        return self.access.principal.user.id

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.school.tenant_id

    def audit(
        self, db: Session, action: str, target_type: str, target_id: uuid.UUID, **kw: object
    ) -> None:
        audit.record(
            db,
            action,
            "success",
            actor_user_id=self.user_id,
            tenant_id=self.tenant_id,
            target_type=target_type,
            target_id=target_id,
            details={"school_id": str(self.school.id), **{k: str(v) for k, v in kw.items()}},
        )


def staff(db: Session, access: TenantAccess, school_id: uuid.UUID) -> Staff:
    """403 without a live permission; 404 when the school is out of scope."""
    perms = access.permissions
    if Permission.LIVE_MANAGE not in perms and Permission.LIVE_HOST not in perms:
        raise forbidden()
    school = db.scalar(
        select(School).where(School.tenant_id == access.tenant.id, School.id == school_id)
    )
    if school is None:
        raise not_found("school")
    manager = access.has_in_school(Permission.LIVE_MANAGE, school.id)
    if not manager and not access.has_in_school(Permission.LIVE_HOST, school.id):
        raise not_found("school")
    own: frozenset[uuid.UUID] = frozenset()
    if not manager:
        own = frozenset(
            db.scalars(
                select(TeacherAssignment.id).where(
                    TeacherAssignment.tenant_id == school.tenant_id,
                    TeacherAssignment.school_id == school.id,
                    TeacherAssignment.teacher_user_id == access.principal.user.id,
                )
            ).all()
        )
    return Staff(access, school, manager, own)


def _scope(st: Staff) -> list[Any]:
    conds: list[Any] = [
        LiveSession.tenant_id == st.tenant_id,
        LiveSession.school_id == st.school.id,
    ]
    if not st.manager:
        conds.append(LiveSession.teacher_user_id == st.user_id)
    return conds


def get_session(
    db: Session, st: Staff, session_id: uuid.UUID, *, lock: bool = False
) -> LiveSession:
    stmt = select(LiveSession).where(LiveSession.id == session_id, *_scope(st))
    if lock:
        stmt = stmt.with_for_update()
    s = db.scalar(stmt)
    if s is None:
        raise not_found("live session")
    return s


def list_sessions(
    db: Session,
    st: Staff,
    *,
    classroom_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[LiveSession]:
    stmt = select(LiveSession).where(*_scope(st))
    if classroom_id is not None:
        stmt = stmt.where(LiveSession.classroom_id == classroom_id)
    if status is not None:
        stmt = stmt.where(LiveSession.status == status)
    return list(db.scalars(stmt.order_by(LiveSession.scheduled_start_at.desc())).all())


def _active_students(db: Session, s: LiveSession) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(Enrollment.student_user_id).where(
                Enrollment.tenant_id == s.tenant_id,
                Enrollment.school_id == s.school_id,
                Enrollment.classroom_id == s.classroom_id,
                Enrollment.status == "active",
            )
        ).all()
    )


def _is_enrolled(db: Session, s: LiveSession, user_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(Enrollment.id).where(
                Enrollment.tenant_id == s.tenant_id,
                Enrollment.classroom_id == s.classroom_id,
                Enrollment.student_user_id == user_id,
                Enrollment.status == "active",
            )
        )
        is not None
    )


def _add_participant(db: Session, s: LiveSession, user_id: uuid.UUID, role: str) -> LiveParticipant:
    p = LiveParticipant(
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        user_id=user_id,
        role=role,
        can_share_screen=role != "student",
        can_draw=role != "student",
    )
    db.add(p)
    db.flush()
    return p


def create_session(db: Session, st: Staff, body: LiveSessionCreate) -> LiveSession:
    from school_api.modules.billing import entitlements

    entitlements.require_feature(db, st.tenant_id, "live_classroom")
    entitlements.check(db, st.tenant_id, "live_sessions_monthly")
    ta = db.scalar(
        select(TeacherAssignment).where(
            TeacherAssignment.tenant_id == st.tenant_id,
            TeacherAssignment.school_id == st.school.id,
            TeacherAssignment.id == body.teacher_assignment_id,
        )
    )
    if ta is None or (not st.manager and ta.id not in st.teacher_assignment_ids):
        raise invalid("Choose one of your classes and subjects", "teacher_assignment_id")
    s = LiveSession(
        tenant_id=st.tenant_id,
        school_id=st.school.id,
        teacher_assignment_id=ta.id,
        classroom_id=ta.classroom_id,
        teacher_user_id=ta.teacher_user_id,
        title=body.title,
        description=body.description,
        scheduled_start_at=body.scheduled_start_at,
        scheduled_end_at=body.scheduled_end_at,
        everyone_in_class=body.student_user_ids is None,
        chat_enabled=body.chat_enabled,
        students_can_unmute=body.students_can_unmute,
        students_can_video=body.students_can_video,
        recording_allowed=body.recording_allowed,
        max_participants=body.max_participants,
        created_by_user_id=st.user_id,
    )
    db.add(s)
    db.flush()
    db.add(
        LiveRoom(
            tenant_id=s.tenant_id,
            school_id=s.school_id,
            session_id=s.id,
            kind="main",
            name="main",
            room_name=_room_name(s.tenant_id),
        )
    )
    _add_participant(db, s, ta.teacher_user_id, "host")
    if body.student_user_ids is not None:
        add_students(db, st, s, body.student_user_ids, audit_it=False)
    st.audit(db, "live.session_created", "live_session", s.id, classroom_id=s.classroom_id)
    events.live_created(db, s)
    return s


def add_students(
    db: Session,
    st: Staff,
    s: LiveSession,
    user_ids: Sequence[uuid.UUID],
    *,
    audit_it: bool = True,
) -> int:
    if s.status in ("ended", "cancelled"):
        raise conflict("live_session_closed", "This live class is over")
    enrolled = _active_students(db, s)
    wanted = set(user_ids)
    if not wanted <= enrolled:
        raise invalid("Only students actively enrolled in this class", "student_user_ids")
    existing = {
        p.user_id: p
        for p in db.scalars(select(LiveParticipant).where(LiveParticipant.session_id == s.id))
    }
    added = 0
    for uid in sorted(wanted):
        p = existing.get(uid)
        if p is None:
            _add_participant(db, s, uid, "student")
            added += 1
    if audit_it and added:
        st.audit(db, "live.roster_added", "live_session", s.id, count=added)
        if s.status == "scheduled":
            # Deduplicated per person: only the students just added hear of it.
            events.live_created(db, s)
    return added


def update_session(
    db: Session,
    st: Staff,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    body: LiveSessionUpdate,
) -> LiveSession:
    s = get_session(db, st, session_id, lock=True)
    if s.row_version != body.row_version:
        raise conflict("conflict", "Someone else changed this; reload and try again")
    if s.status in ("ended", "cancelled"):
        raise conflict("live_session_closed", "This live class is over")
    data = body.model_dump(exclude_unset=True, exclude={"row_version"})
    old_start = s.scheduled_start_at
    if s.status == "live" and ("scheduled_start_at" in data):
        raise invalid("The class has started", "scheduled_start_at")
    for k, v in data.items():
        if v is not None or k == "description":
            setattr(s, k, v)
    if s.scheduled_end_at <= s.scheduled_start_at:
        raise invalid("scheduled_end_at must be after scheduled_start_at", "scheduled_end_at")
    s.row_version += 1
    s.updated_at = now()
    st.audit(db, "live.session_updated", "live_session", s.id, fields=",".join(sorted(data)))
    if s.status == "live" and {"students_can_unmute", "students_can_video"} & set(data):
        _resync_sources(db, provider, s)
    if data.get("guests_allowed") is False:
        from school_api.modules.live import guests

        guests.close_doors(db, provider, s, st.user_id)
    signal(db, provider, s, "session")
    if s.status == "scheduled" and s.scheduled_start_at != old_start:
        events.live_rescheduled(db, s)
    return s


def sources_of(s: LiveSession, p: LiveParticipant) -> list[str]:
    if p.role in STAFF_ROLES:
        return [CAMERA, MICROPHONE, SCREEN, SCREEN_AUDIO]
    out: list[str] = []
    if s.students_can_unmute and p.can_unmute:
        out.append(MICROPHONE)
    if s.students_can_video and p.can_video:
        out.append(CAMERA)
    if p.can_share_screen:
        out += [SCREEN, SCREEN_AUDIO]
    return out


def _room_by_id(db: Session, room_id: uuid.UUID | None) -> LiveRoom | None:
    return db.get(LiveRoom, room_id) if room_id else None


def _resync_sources(db: Session, provider: LiveProvider | None, s: LiveSession) -> None:
    if provider is None:
        return
    todo: list[tuple[str, str, list[str]]] = []
    for p in db.scalars(
        select(LiveParticipant).where(
            LiveParticipant.session_id == s.id,
            LiveParticipant.connected.is_(True),
            LiveParticipant.role == "student",
        )
    ):
        room = _room_by_id(db, p.current_room_id)
        if room is not None:
            todo.append((room.room_name, str(p.id), sources_of(s, p)))

    def run() -> None:
        for room_name, identity, sources in todo:
            provider.set_sources(room_name, identity, sources)

    _after_commit(db, run)


def start_session(
    db: Session, st: Staff, provider: LiveProvider | None, session_id: uuid.UUID
) -> LiveSession:
    s = get_session(db, st, session_id, lock=True)
    if s.status == "live":
        return s
    if s.status != "scheduled":
        raise conflict("live_session_closed", "This live class is over")
    if provider is None:
        raise unavailable()
    main = db.scalar(select(LiveRoom).where(LiveRoom.session_id == s.id, LiveRoom.kind == "main"))
    if main is None:
        raise not_found("live room")
    try:
        provider.ensure_room(main.room_name, max_participants=s.max_participants)
    except ProviderError:
        raise unavailable() from None
    s.status = "live"
    s.started_at = now()
    s.row_version += 1
    st.audit(db, "live.session_started", "live_session", s.id)
    signal(db, provider, s, "session")
    return s


def _finish(db: Session, provider: LiveProvider | None, s: LiveSession, at: datetime) -> None:
    rooms = _open_rooms(db, s.id)
    db.execute(
        update(LiveRoom)
        .where(LiveRoom.session_id == s.id, LiveRoom.status == "open")
        .values(status="closed", closed_at=at)
    )
    db.execute(
        update(LiveHandRaise)
        .where(LiveHandRaise.session_id == s.id, LiveHandRaise.lowered_at.is_(None))
        .values(lowered_at=at)
    )
    db.execute(
        update(LivePoll)
        .where(LivePoll.session_id == s.id, LivePoll.status == "open")
        .values(status="closed", closed_at=at)
    )
    running = _running(db, s)
    for r in running:
        r.status = "ending"
    from school_api.modules.live import guests

    # The rooms close below, which puts every guest out with them.
    guests.close_doors(db, None, s, None)
    if provider is not None:
        names = [r.room_name for r in rooms]
        egress = [r.egress_id for r in running if r.egress_id]
        payload = {"t": "session", "s": str(s.id), "at": int(at.timestamp() * 1000)}

        def run() -> None:
            for room in names:
                _safe(lambda room=room: provider.signal(room, payload))  # type: ignore[misc]
            for e in egress:
                _safe(lambda e=e: provider.stop_recording(e))  # type: ignore[misc]
            for room in names:
                provider.close_room(room)

        _after_commit(db, run)


def end_session(
    db: Session, st: Staff, provider: LiveProvider | None, session_id: uuid.UUID
) -> LiveSession:
    s = get_session(db, st, session_id, lock=True)
    if s.status == "ended":
        return s
    if s.status != "live":
        raise conflict("live_not_started", "Only a running class can be ended")
    at = now()
    s.status = "ended"
    s.ended_at = at
    s.row_version += 1
    _finish(db, provider, s, at)
    recompute_attendance(db, s)
    st.audit(db, "live.session_ended", "live_session", s.id)
    return s


def cancel_session(
    db: Session, st: Staff, session_id: uuid.UUID, reason: str | None
) -> LiveSession:
    s = get_session(db, st, session_id, lock=True)
    if s.status != "scheduled":
        raise conflict("live_session_not_cancellable", "Only a scheduled class can be cancelled")
    s.status = "cancelled"
    s.cancelled_at = now()
    s.cancel_reason = reason
    s.row_version += 1
    db.execute(
        update(LiveRoom)
        .where(LiveRoom.session_id == s.id)
        .values(status="closed", closed_at=s.cancelled_at)
    )
    st.audit(db, "live.session_cancelled", "live_session", s.id)
    events.live_cancelled(db, s)
    return s


def session_out(
    db: Session, s: LiveSession, *, can_moderate: bool, labels: dict[str, Any] | None = None
) -> LiveSessionOut:
    lb = labels or _labels(db, [s])
    counts = db.execute(
        select(
            func.count().filter(LiveParticipant.status == "allowed"),
            func.count().filter(LiveParticipant.connected.is_(True)),
        ).where(LiveParticipant.session_id == s.id)
    ).one()
    return LiveSessionOut(
        id=s.id,
        school_id=s.school_id,
        teacher_assignment_id=s.teacher_assignment_id,
        classroom_id=s.classroom_id,
        classroom_name=lb["classes"].get(s.classroom_id, ""),
        subject_name=lb["subjects"].get(s.teacher_assignment_id, ""),
        teacher_user_id=s.teacher_user_id,
        teacher_name=lb["teachers"].get(s.teacher_user_id, ""),
        title=s.title,
        description=s.description,
        status=s.status,
        scheduled_start_at=s.scheduled_start_at,
        scheduled_end_at=s.scheduled_end_at,
        started_at=s.started_at,
        ended_at=s.ended_at,
        cancelled_at=s.cancelled_at,
        cancel_reason=s.cancel_reason,
        everyone_in_class=s.everyone_in_class,
        chat_enabled=s.chat_enabled,
        students_can_unmute=s.students_can_unmute,
        students_can_video=s.students_can_video,
        recording_allowed=s.recording_allowed,
        max_participants=s.max_participants,
        private_chat_enabled=s.private_chat_enabled,
        students_can_share_files=s.students_can_share_files,
        guests_allowed=s.guests_allowed,
        row_version=s.row_version,
        participant_count=counts[0],
        connected_count=counts[1],
        can_moderate=can_moderate,
    )


def _labels(db: Session, sessions: Sequence[LiveSession]) -> dict[str, Any]:
    if not sessions:
        return {"classes": {}, "subjects": {}, "teachers": {}}
    classes = dict(
        db.execute(
            select(Classroom.id, Classroom.name).where(
                Classroom.id.in_({s.classroom_id for s in sessions})
            )
        ).all()
    )
    subjects = dict(
        db.execute(
            select(TeacherAssignment.id, Subject.name)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .where(TeacherAssignment.id.in_({s.teacher_assignment_id for s in sessions}))
        ).all()
    )
    teachers = _names(db, [s.teacher_user_id for s in sessions])
    return {"classes": classes, "subjects": subjects, "teachers": teachers}


def session_outs(db: Session, st: Staff, sessions: Sequence[LiveSession]) -> list[LiveSessionOut]:
    lb = _labels(db, sessions)
    return [session_out(db, s, can_moderate=True, labels=lb) for s in sessions]


# --- Participants and moderation ------------------------------------------------------------


def participants(db: Session, session_id: uuid.UUID) -> list[LiveParticipant]:
    return list(
        db.scalars(
            select(LiveParticipant)
            .where(LiveParticipant.session_id == session_id)
            .order_by(LiveParticipant.role, LiveParticipant.created_at)
        ).all()
    )


def participant_outs(db: Session, rows: Sequence[LiveParticipant]) -> list[ParticipantOut]:
    names = _names(db, [p.user_id for p in rows])
    return [
        ParticipantOut(
            id=p.id,
            user_id=p.user_id,
            display_name=names.get(p.user_id, ""),
            role=p.role,
            status=p.status,
            can_unmute=p.can_unmute,
            can_video=p.can_video,
            can_share_screen=p.can_share_screen,
            can_draw=p.can_draw,
            connected=p.connected,
            assigned_room_id=p.assigned_room_id,
            current_room_id=p.current_room_id,
            first_joined_at=p.first_joined_at,
            last_left_at=p.last_left_at,
            attended_seconds=p.attended_seconds,
            join_count=p.join_count,
            last_quality=p.last_quality,
        )
        for p in rows
    ]


def _participant(db: Session, s: LiveSession, participant_id: uuid.UUID) -> LiveParticipant:
    p = db.scalar(
        select(LiveParticipant)
        .where(LiveParticipant.id == participant_id, LiveParticipant.session_id == s.id)
        .with_for_update()
    )
    if p is None:
        raise not_found("participant")
    return p


def _kick(db: Session, provider: LiveProvider | None, s: LiveSession, p: LiveParticipant) -> None:
    if provider is None:
        return
    rooms = [r.room_name for r in db.scalars(select(LiveRoom).where(LiveRoom.session_id == s.id))]
    identity = str(p.id)

    def run() -> None:
        for room in rooms:
            provider.remove_participant(room, identity)

    _after_commit(db, run)


@dataclass(frozen=True)
class Moderator:
    """Whoever moderates a session: its staff side or a host/moderator participant."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    school_id: uuid.UUID

    def audit(
        self, db: Session, action: str, target_type: str, target_id: uuid.UUID, **kw: object
    ) -> None:
        audit.record(
            db,
            action,
            "success",
            actor_user_id=self.user_id,
            tenant_id=self.tenant_id,
            target_type=target_type,
            target_id=target_id,
            details={"school_id": str(self.school_id), **{k: str(v) for k, v in kw.items()}},
        )


def update_participant(
    db: Session,
    mod: Moderator,
    provider: LiveProvider | None,
    s: LiveSession,
    participant_id: uuid.UUID,
    body: ParticipantUpdate,
) -> LiveParticipant:
    if s.status in ("ended", "cancelled"):
        raise conflict("live_session_closed", "This live class is over")
    p = _participant(db, s, participant_id)
    if p.role != "student":
        raise invalid("Only a student's permissions can be changed", "participant_id")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is not None:
            setattr(p, k, v)
    mod.audit(db, "live.permissions_changed", "live_participant", p.id, **data)
    room = _room_by_id(db, p.current_room_id)
    if provider is not None and p.connected and room is not None:
        sources = sources_of(s, p)
        room_name, identity = room.room_name, str(p.id)
        _after_commit(db, lambda: provider.set_sources(room_name, identity, sources))
    signal(db, provider, s, "participants")
    return p


def mute(
    db: Session,
    mod: Moderator,
    provider: LiveProvider | None,
    s: LiveSession,
    participant_id: uuid.UUID,
    source: str,
) -> bool:
    if s.status != "live":
        raise conflict("live_not_started", "The class is not running")
    if provider is None:
        raise unavailable()
    p = _participant(db, s, participant_id)
    room = _room_by_id(db, p.current_room_id)
    if not p.connected or room is None:
        return False
    try:
        done = provider.mute(room.room_name, str(p.id), source)
    except ProviderError:
        raise unavailable() from None
    mod.audit(db, "live.participant_muted", "live_participant", p.id, source=source)
    return done


def remove_participant(
    db: Session,
    mod: Moderator,
    provider: LiveProvider | None,
    s: LiveSession,
    participant_id: uuid.UUID,
) -> LiveParticipant:
    p = _participant(db, s, participant_id)
    if p.role == "host":
        raise invalid("The host cannot be removed", "participant_id")
    if p.status != "removed":
        p.status = "removed"
        p.removed_at = now()
        p.removed_by_user_id = mod.user_id
        db.execute(
            update(LiveHandRaise)
            .where(LiveHandRaise.participant_id == p.id, LiveHandRaise.lowered_at.is_(None))
            .values(lowered_at=p.removed_at, lowered_by_user_id=mod.user_id)
        )
        mod.audit(db, "live.participant_removed", "live_participant", p.id)
    _kick(db, provider, s, p)
    signal(db, provider, s, "participants")
    return p


def restore_participant(
    db: Session,
    mod: Moderator,
    provider: LiveProvider | None,
    s: LiveSession,
    participant_id: uuid.UUID,
) -> LiveParticipant:
    p = _participant(db, s, participant_id)
    if p.status == "removed":
        p.status = "allowed"
        p.removed_at = None
        p.removed_by_user_id = None
        mod.audit(db, "live.participant_restored", "live_participant", p.id)
    signal(db, provider, s, "participants")
    return p


# --- Member side ----------------------------------------------------------------------------


@dataclass
class Member:
    access: TenantAccess
    session: LiveSession
    participant: LiveParticipant | None
    # live.manage in the session's school: joins and moderates as "moderator".
    manager: bool
    # A student on no roster row yet, of an everyone_in_class session.
    eligible_student: bool

    @property
    def user_id(self) -> uuid.UUID:
        return self.access.principal.user.id

    @property
    def role(self) -> str:
        if self.participant is not None:
            return self.participant.role
        return "moderator" if self.manager else "student"

    @property
    def can_moderate(self) -> bool:
        return self.manager or (
            self.participant is not None
            and self.participant.role in STAFF_ROLES
            and self.participant.status == "allowed"
        )

    def moderator(self) -> Moderator:
        if not self.can_moderate:
            raise forbidden()
        return Moderator(self.user_id, self.session.tenant_id, self.session.school_id)


def member(
    db: Session, access: TenantAccess, session_id: uuid.UUID, *, lock: bool = False
) -> Member:
    """404 unless the caller may take part in (or moderate) the session."""
    stmt = select(LiveSession).where(
        LiveSession.id == session_id, LiveSession.tenant_id == access.tenant.id
    )
    if lock:
        stmt = stmt.with_for_update()
    s = db.scalar(stmt)
    if s is None:
        raise not_found("live session")
    me = access.principal.user.id
    p = db.scalar(
        select(LiveParticipant).where(
            LiveParticipant.session_id == s.id, LiveParticipant.user_id == me
        )
    )
    manager = access.has_in_school(Permission.LIVE_MANAGE, s.school_id)
    eligible = False
    if p is not None and p.role == "student":
        if not _is_enrolled(db, s, me):
            p = None  # left the class: the old roster row no longer admits them
    elif p is None and not manager and s.everyone_in_class:
        eligible = _is_enrolled(db, s, me)
    if p is None and not manager and not eligible:
        raise not_found("live session")
    return Member(access, s, p, manager, eligible)


def _ensure_participant(db: Session, m: Member) -> LiveParticipant:
    if m.participant is not None:
        return m.participant
    role = "moderator" if m.manager else "student"
    stmt = (
        pg_insert(LiveParticipant)
        .values(
            id=uuid.uuid4(),
            tenant_id=m.session.tenant_id,
            school_id=m.session.school_id,
            session_id=m.session.id,
            user_id=m.user_id,
            role=role,
            can_share_screen=role != "student",
            can_draw=role != "student",
        )
        .on_conflict_do_nothing(index_elements=["session_id", "user_id"])
    )
    db.execute(stmt)
    p = db.scalar(
        select(LiveParticipant).where(
            LiveParticipant.session_id == m.session.id, LiveParticipant.user_id == m.user_id
        )
    )
    if p is None:
        raise not_found("participant")
    m.participant = p
    return p


def _require_allowed(m: Member) -> LiveParticipant:
    p = m.participant
    if p is None:
        raise forbidden()
    if p.status == "removed":
        raise AppError(403, "live_removed", "You were removed from this class")
    return p


def my_sessions(
    db: Session, access: TenantAccess, *, include_past: bool = False
) -> list[MyLiveSessionRow]:
    me = access.principal.user.id
    roster = select(LiveParticipant.session_id).where(
        LiveParticipant.user_id == me, LiveParticipant.status == "allowed"
    )
    enrolled_classes = select(Enrollment.classroom_id).where(
        Enrollment.tenant_id == access.tenant.id,
        Enrollment.student_user_id == me,
        Enrollment.status == "active",
    )
    stmt = select(LiveSession).where(
        LiveSession.tenant_id == access.tenant.id,
        (LiveSession.id.in_(roster))
        | (
            LiveSession.everyone_in_class.is_(True) & LiveSession.classroom_id.in_(enrolled_classes)
        ),
    )
    if not include_past:
        stmt = stmt.where(
            LiveSession.status.in_(("scheduled", "live")),
            LiveSession.scheduled_end_at > now() - timedelta(hours=12),
        )
    sessions = list(db.scalars(stmt.order_by(LiveSession.scheduled_start_at)).all())
    lb = _labels(db, sessions)
    rows: list[MyLiveSessionRow] = []
    for s in sessions:
        try:
            m = member(db, access, s.id)
        except AppError:
            continue
        rows.append(
            MyLiveSessionRow(
                id=s.id,
                school_id=s.school_id,
                title=s.title,
                classroom_name=lb["classes"].get(s.classroom_id, ""),
                subject_name=lb["subjects"].get(s.teacher_assignment_id, ""),
                teacher_name=lb["teachers"].get(s.teacher_user_id, ""),
                status=s.status,
                scheduled_start_at=s.scheduled_start_at,
                scheduled_end_at=s.scheduled_end_at,
                started_at=s.started_at,
                role=m.role,
                can_join=_join_refusal(m, s, None) is None,
            )
        )
    return rows


def _join_refusal(m: Member, s: LiveSession, settings: Settings | None) -> AppError | None:
    if s.status in ("ended", "cancelled"):
        return conflict("live_session_closed", "This live class is over")
    if m.participant is not None and m.participant.status == "removed":
        return AppError(403, "live_removed", "You were removed from this class")
    if s.status == "live":
        return None
    if m.can_moderate or m.role in STAFF_ROLES:
        early = timedelta(minutes=settings.live_join_early_minutes if settings else 15)
        if now() >= s.scheduled_start_at - early:
            return None
        return conflict("live_too_early", "The class room is not open yet")
    return conflict("live_not_started", "The teacher has not started the class yet")


def join(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    settings: Settings,
    session_id: uuid.UUID,
) -> JoinOut:
    m = member(db, access, session_id, lock=True)
    s = m.session
    refusal = _join_refusal(m, s, settings)
    if refusal is not None:
        audit.record(
            db,
            "live.join_refused",
            "failure",
            actor_user_id=m.user_id,
            tenant_id=s.tenant_id,
            target_type="live_session",
            target_id=s.id,
            details={"code": refusal.code},
        )
        raise refusal
    if provider is None:
        raise unavailable()
    p = _ensure_participant(db, m)
    if m.role in STAFF_ROLES and p.role == "student":
        raise forbidden()
    room = _room_by_id(db, p.assigned_room_id)
    if room is None or room.status != "open":
        room = db.scalar(
            select(LiveRoom).where(LiveRoom.session_id == s.id, LiveRoom.kind == "main")
        )
    if room is None:
        raise not_found("live room")
    try:
        # Also while live: the server drops a room a minute after the last person leaves, and
        # nobody could come back to a class that is still running. Creating it again is a no-op.
        provider.ensure_room(room.room_name, max_participants=s.max_participants)
        sources = sources_of(s, p)
        token, expires = provider.issue_token(
            room=room.room_name,
            identity=str(p.id),
            # No names in LiveKit: clients label tiles from the roster this API returns.
            name="",
            sources=sources,
            ttl_seconds=settings.livekit_token_ttl_seconds,
        )
    except ProviderError:
        raise unavailable() from None
    p.tokens_issued += 1
    if p.role == "student":
        stop_without_consent(db, provider, s)
    audit.record(
        db,
        "live.join_token_issued",
        "success",
        actor_user_id=m.user_id,
        tenant_id=s.tenant_id,
        target_type="live_participant",
        target_id=p.id,
        details={"session_id": str(s.id), "room": room.kind, "role": p.role},
    )
    return JoinOut(
        url=provider.public_url(),
        token=token,
        expires_at=expires,
        room_name=room.room_name,
        room_id=room.id,
        room_kind=room.kind,
        identity=str(p.id),
        role=p.role,
        sources=sources,
    )


def report_quality(db: Session, access: TenantAccess, session_id: uuid.UUID, q: str) -> None:
    m = member(db, access, session_id)
    p = _require_allowed(m)
    p.last_quality = q
    p.quality_at = now()


# --- Chat and Q&A ---------------------------------------------------------------------------


def _rate_limit(settings: Settings, participant_id: uuid.UUID) -> None:
    minute = int(now().timestamp() // 60)
    key = f"rl:live:msg:{participant_id}:{minute}"
    try:
        r = get_redis()
        count = int(r.incr(key))
        if count == 1:
            r.expire(key, 90)
    except RedisError:
        logger.warning("live_rate_limit_unavailable")
        return  # chat keeps working without Redis; it is not a security boundary
    if count > settings.live_chat_max_per_minute:
        raise AppError(
            429,
            "too_many_messages",
            "Too many messages; wait a moment",
            headers={"Retry-After": "60"},
        )


def post_message(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    settings: Settings,
    session_id: uuid.UUID,
    body: MessageIn,
) -> MessageOut:
    m = member(db, access, session_id)
    s = m.session
    if s.status != "live":
        raise conflict("live_not_started", "The class is not running")
    p = _require_allowed(m) if m.participant else _ensure_participant(db, m)
    if body.kind == "announcement" and not m.can_moderate:
        raise forbidden()
    if body.kind == "chat" and not s.chat_enabled and not m.can_moderate:
        raise conflict("live_chat_disabled", "The teacher has turned chat off")
    recipient = _private_recipient(db, m, p, body) if body.kind == "private" else None
    existing = db.scalar(
        select(LiveMessage).where(
            LiveMessage.session_id == s.id,
            LiveMessage.sender_participant_id == p.id,
            LiveMessage.client_msg_id == body.client_msg_id,
        )
    )
    if existing is None:
        _rate_limit(settings, p.id)
        existing = LiveMessage(
            tenant_id=s.tenant_id,
            school_id=s.school_id,
            session_id=s.id,
            sender_participant_id=p.id,
            recipient_participant_id=recipient.id if recipient else None,
            kind=body.kind,
            body=body.body,
            client_msg_id=body.client_msg_id,
        )
        db.add(existing)
        db.flush()
        if recipient is not None:
            # The text stays out of the audit log; who wrote to whom is in it.
            audit.record(
                db,
                "live.private_message",
                "success",
                actor_user_id=m.user_id,
                tenant_id=s.tenant_id,
                target_type="live_message",
                target_id=existing.id,
                details={
                    "session_id": str(s.id),
                    "sender_role": p.role,
                    "recipient_role": recipient.role,
                },
            )
        signal(db, provider, s, "chat")
    return message_outs(db, [existing], moderator=m.can_moderate)[0]


def _private_recipient(
    db: Session, m: Member, sender: LiveParticipant, body: MessageIn
) -> LiveParticipant:
    """Child protection (D-101): a private message always has a member of staff at one end.

    Students may write privately only to the session's host and moderators, never to another
    student; staff may write to anyone in the class. Guests have no chat at all.
    """
    s = m.session
    if not s.private_chat_enabled and sender.role not in STAFF_ROLES:
        raise conflict("live_private_chat_disabled", "The teacher has turned private messages off")
    recipient = db.scalar(
        select(LiveParticipant).where(
            LiveParticipant.id == body.recipient_participant_id,
            LiveParticipant.session_id == s.id,
        )
    )
    if recipient is None or recipient.status != "allowed":
        raise not_found("participant")
    if recipient.id == sender.id:
        raise invalid("You cannot write to yourself", "recipient_participant_id")
    if sender.role not in STAFF_ROLES and recipient.role not in STAFF_ROLES:
        raise AppError(
            403,
            "live_private_students",
            "Students can write privately only to the teacher",
        )
    return recipient


def message_outs(db: Session, rows: Sequence[LiveMessage], *, moderator: bool) -> list[MessageOut]:
    people = {r.sender_participant_id for r in rows} | {
        r.recipient_participant_id for r in rows if r.recipient_participant_id
    }
    senders = {
        p.id: p for p in db.scalars(select(LiveParticipant).where(LiveParticipant.id.in_(people)))
    }
    names = _names(db, [p.user_id for p in senders.values()])
    out: list[MessageOut] = []
    for r in rows:
        sp = senders.get(r.sender_participant_id)
        hidden = r.hidden_at is not None
        out.append(
            MessageOut(
                id=r.id,
                kind=r.kind,
                body=r.body if (not hidden or moderator) else None,
                hidden=hidden,
                sender_participant_id=r.sender_participant_id,
                sender_name=names.get(sp.user_id, "") if sp else "",
                sender_role=sp.role if sp else "student",
                created_at=r.created_at,
                answered_at=r.answered_at,
                recipient_participant_id=r.recipient_participant_id,
                recipient_name=(
                    names.get(senders[r.recipient_participant_id].user_id, "")
                    if r.recipient_participant_id in senders
                    else None
                ),
            )
        )
    return out


def list_messages(
    db: Session,
    access: TenantAccess,
    session_id: uuid.UUID,
    *,
    kind: str | None = None,
    limit: int = 200,
) -> list[MessageOut]:
    m = member(db, access, session_id)
    return _messages(db, m, kind=kind, limit=limit)


def _messages(db: Session, m: Member, *, kind: str | None, limit: int) -> list[MessageOut]:
    stmt = select(LiveMessage).where(LiveMessage.session_id == m.session.id)
    if kind is not None:
        stmt = stmt.where(LiveMessage.kind == kind)
    if not m.can_moderate:
        # A private message is seen by its two ends and by the class's staff (D-101).
        mine = m.participant.id if m.participant else uuid.UUID(int=0)
        stmt = stmt.where(
            (LiveMessage.kind != "private")
            | (LiveMessage.sender_participant_id == mine)
            | (LiveMessage.recipient_participant_id == mine)
        )
    rows = list(db.scalars(stmt.order_by(LiveMessage.created_at.desc()).limit(limit)).all())
    rows.reverse()
    return message_outs(db, rows, moderator=m.can_moderate)


def _message(db: Session, s: LiveSession, message_id: uuid.UUID) -> LiveMessage:
    msg = db.scalar(
        select(LiveMessage).where(LiveMessage.id == message_id, LiveMessage.session_id == s.id)
    )
    if msg is None:
        raise not_found("message")
    return msg


def hide_message(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
) -> MessageOut:
    m = member(db, access, session_id)
    mod = m.moderator()
    msg = _message(db, m.session, message_id)
    if msg.hidden_at is None:
        msg.hidden_at = now()
        msg.hidden_by_user_id = mod.user_id
        mod.audit(db, "live.message_hidden", "live_message", msg.id)
        signal(db, provider, m.session, "chat")
    return message_outs(db, [msg], moderator=True)[0]


def answer_question(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    message_id: uuid.UUID,
) -> MessageOut:
    m = member(db, access, session_id)
    mod = m.moderator()
    msg = _message(db, m.session, message_id)
    if msg.kind != "question":
        raise invalid("Only a question can be marked answered", "message_id")
    if msg.answered_at is None:
        msg.answered_at = now()
        msg.answered_by_user_id = mod.user_id
        signal(db, provider, m.session, "chat")
    return message_outs(db, [msg], moderator=True)[0]


# --- Polls ----------------------------------------------------------------------------------


def create_poll(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    body: PollCreate,
) -> PollOut:
    m = member(db, access, session_id)
    mod = m.moderator()
    s = m.session
    if s.status in ("ended", "cancelled"):
        raise conflict("live_session_closed", "This live class is over")
    if body.open_now and s.status != "live":
        raise conflict("live_not_started", "The class is not running")
    if len({o.casefold() for o in body.options}) != len(body.options):
        raise invalid("Options must differ", "options")
    poll = LivePoll(
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        question=body.question,
        multiple=body.multiple,
        results_visibility=body.results_visibility,
        status="open" if body.open_now else "draft",
        opened_at=now() if body.open_now else None,
        created_by_user_id=mod.user_id,
    )
    db.add(poll)
    db.flush()
    for i, text_ in enumerate(body.options):
        db.add(
            LivePollOption(
                tenant_id=s.tenant_id,
                school_id=s.school_id,
                poll_id=poll.id,
                position=i,
                text=text_,
            )
        )
    db.flush()
    mod.audit(db, "live.poll_created", "live_poll", poll.id)
    signal(db, provider, s, "polls")
    return poll_outs(db, m, [poll])[0]


def _poll(db: Session, s: LiveSession, poll_id: uuid.UUID, *, lock: bool = False) -> LivePoll:
    stmt = select(LivePoll).where(LivePoll.id == poll_id, LivePoll.session_id == s.id)
    if lock:
        stmt = stmt.with_for_update()
    poll = db.scalar(stmt)
    if poll is None:
        raise not_found("poll")
    return poll


def set_poll_status(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    poll_id: uuid.UUID,
    status: str,
) -> PollOut:
    m = member(db, access, session_id)
    mod = m.moderator()
    poll = _poll(db, m.session, poll_id, lock=True)
    if status == "open":
        if poll.status != "draft":
            raise conflict("poll_not_draft", "Only a draft poll can be opened")
        if m.session.status != "live":
            raise conflict("live_not_started", "The class is not running")
        poll.status, poll.opened_at = "open", now()
    else:
        if poll.status == "closed":
            return poll_outs(db, m, [poll])[0]
        poll.status, poll.closed_at = "closed", now()
    mod.audit(db, f"live.poll_{status}", "live_poll", poll.id)
    signal(db, provider, m.session, "polls")
    return poll_outs(db, m, [poll])[0]


def vote(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    poll_id: uuid.UUID,
    option_ids: list[uuid.UUID],
) -> PollOut:
    m = member(db, access, session_id)
    p = _require_allowed(m) if m.participant else _ensure_participant(db, m)
    poll = _poll(db, m.session, poll_id, lock=True)
    if poll.status != "open":
        raise conflict("poll_closed", "This poll is not open")
    chosen = set(option_ids)
    if not poll.multiple and len(chosen) != 1:
        raise invalid("Choose one option", "option_ids")
    valid = set(
        db.scalars(select(LivePollOption.id).where(LivePollOption.poll_id == poll.id)).all()
    )
    if not chosen <= valid:
        raise invalid("Unknown option", "option_ids")
    # A vote may be changed while the poll is open: replace the previous choice.
    db.query(LivePollVote).filter(
        LivePollVote.poll_id == poll.id, LivePollVote.participant_id == p.id
    ).delete()
    for oid in sorted(chosen):
        db.add(
            LivePollVote(
                tenant_id=poll.tenant_id,
                school_id=poll.school_id,
                poll_id=poll.id,
                option_id=oid,
                participant_id=p.id,
            )
        )
    db.flush()
    if poll.results_visibility == "live" or m.can_moderate:
        signal(db, provider, m.session, "polls")
    return poll_outs(db, m, [poll])[0]


def poll_outs(db: Session, m: Member, polls: Sequence[LivePoll]) -> list[PollOut]:
    if not polls:
        return []
    ids = [p.id for p in polls]
    options: dict[uuid.UUID, list[LivePollOption]] = {}
    for o in db.scalars(
        select(LivePollOption)
        .where(LivePollOption.poll_id.in_(ids))
        .order_by(LivePollOption.position)
    ):
        options.setdefault(o.poll_id, []).append(o)
    counts = dict(
        db.execute(
            select(LivePollVote.option_id, func.count())
            .where(LivePollVote.poll_id.in_(ids))
            .group_by(LivePollVote.option_id)
        ).all()
    )
    voters = dict(
        db.execute(
            select(LivePollVote.poll_id, func.count(func.distinct(LivePollVote.participant_id)))
            .where(LivePollVote.poll_id.in_(ids))
            .group_by(LivePollVote.poll_id)
        ).all()
    )
    mine: dict[uuid.UUID, list[uuid.UUID]] = {}
    if m.participant is not None:
        for v in db.scalars(
            select(LivePollVote).where(
                LivePollVote.poll_id.in_(ids), LivePollVote.participant_id == m.participant.id
            )
        ):
            mine.setdefault(v.poll_id, []).append(v.option_id)
    out: list[PollOut] = []
    for poll in polls:
        show = (
            m.can_moderate
            or poll.results_visibility == "live"
            or (poll.results_visibility == "after_close" and poll.status == "closed")
        )
        out.append(
            PollOut(
                id=poll.id,
                question=poll.question,
                multiple=poll.multiple,
                status=poll.status,
                results_visibility=poll.results_visibility,
                options=[
                    PollOptionOut(id=o.id, text=o.text, votes=counts.get(o.id, 0) if show else None)
                    for o in options.get(poll.id, [])
                ],
                my_option_ids=sorted(mine.get(poll.id, [])),
                voters=voters.get(poll.id, 0) if show else None,
                created_at=poll.created_at,
            )
        )
    return out


def list_polls(db: Session, access: TenantAccess, session_id: uuid.UUID) -> list[PollOut]:
    m = member(db, access, session_id)
    return _polls(db, m)


def _polls(db: Session, m: Member) -> list[PollOut]:
    stmt = select(LivePoll).where(LivePoll.session_id == m.session.id)
    if not m.can_moderate:
        stmt = stmt.where(LivePoll.status != "draft")
    return poll_outs(db, m, list(db.scalars(stmt.order_by(LivePoll.created_at)).all()))


# --- Raised hands ---------------------------------------------------------------------------


def _hands(db: Session, s: LiveSession) -> list[HandOut]:
    rows = db.execute(
        select(LiveHandRaise, LiveParticipant.user_id)
        .join(LiveParticipant, LiveParticipant.id == LiveHandRaise.participant_id)
        .where(LiveHandRaise.session_id == s.id, LiveHandRaise.lowered_at.is_(None))
        .order_by(LiveHandRaise.created_at)
    ).all()
    names = _names(db, [r[1] for r in rows])
    return [
        HandOut(
            participant_id=h.participant_id, display_name=names.get(uid, ""), raised_at=h.created_at
        )
        for h, uid in rows
    ]


def raise_hand(
    db: Session, access: TenantAccess, provider: LiveProvider | None, session_id: uuid.UUID
) -> list[HandOut]:
    m = member(db, access, session_id)
    if m.session.status != "live":
        raise conflict("live_not_started", "The class is not running")
    p = _require_allowed(m) if m.participant else _ensure_participant(db, m)
    db.execute(
        pg_insert(LiveHandRaise)
        .values(
            id=uuid.uuid4(),
            tenant_id=p.tenant_id,
            school_id=p.school_id,
            session_id=p.session_id,
            participant_id=p.id,
        )
        .on_conflict_do_nothing(
            index_elements=["participant_id"], index_where=LiveHandRaise.lowered_at.is_(None)
        )
    )
    signal(db, provider, m.session, "hands")
    return _hands(db, m.session)


def lower_hand(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    participant_id: uuid.UUID | None,
) -> list[HandOut]:
    m = member(db, access, session_id)
    if participant_id is None or (m.participant and participant_id == m.participant.id):
        target = _require_allowed(m).id
    else:
        m.moderator()
        target = participant_id
    db.execute(
        update(LiveHandRaise)
        .where(
            LiveHandRaise.session_id == m.session.id,
            LiveHandRaise.participant_id == target,
            LiveHandRaise.lowered_at.is_(None),
        )
        .values(lowered_at=now(), lowered_by_user_id=m.user_id)
    )
    signal(db, provider, m.session, "hands")
    return _hands(db, m.session)


# --- Whiteboard -----------------------------------------------------------------------------

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _clean_op(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    if kind == "clear":
        return {}
    if kind == "erase":
        seq = data.get("seq")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
            raise invalid("erase needs the seq of a stroke", "data")
        return {"seq": seq}
    points = data.get("points")
    if not isinstance(points, list) or not 1 <= len(points) <= 2000:
        raise invalid("A stroke has 1 to 2000 points", "data")
    clean: list[list[float]] = []
    for pt in points:
        if (
            not isinstance(pt, list | tuple)
            or len(pt) != 2
            or not all(isinstance(c, int | float) and not isinstance(c, bool) for c in pt)
            or not all(0.0 <= float(c) <= 1.0 for c in pt)
        ):
            raise invalid("Points are [x, y] between 0 and 1", "data")
        clean.append([round(float(pt[0]), 4), round(float(pt[1]), 4)])
    color = data.get("color", "#000000")
    width = data.get("width", 3)
    tool = data.get("tool", "pen")
    if not isinstance(color, str) or not _COLOR.match(color):
        raise invalid("color is #rrggbb", "data")
    if not isinstance(width, int | float) or isinstance(width, bool) or not 1 <= width <= 40:
        raise invalid("width is 1 to 40", "data")
    if tool not in ("pen", "highlighter"):
        raise invalid("tool is pen or highlighter", "data")
    return {"points": clean, "color": color.lower(), "width": float(width), "tool": tool}


def _board(db: Session, s: LiveSession, after_seq: int | None) -> WhiteboardOut:
    last_clear = (
        db.scalar(
            select(func.max(LiveWhiteboardOp.seq)).where(
                LiveWhiteboardOp.session_id == s.id, LiveWhiteboardOp.kind == "clear"
            )
        )
        or 0
    )
    reset = after_seq is None or after_seq < last_clear
    since = last_clear if reset else after_seq
    rows = db.scalars(
        select(LiveWhiteboardOp)
        .where(LiveWhiteboardOp.session_id == s.id, LiveWhiteboardOp.seq > (since or 0))
        .order_by(LiveWhiteboardOp.seq)
        .limit(5000)
    ).all()
    return WhiteboardOut(
        seq=s.whiteboard_seq,
        reset=reset,
        ops=[
            WhiteboardOp(
                seq=r.seq,
                kind=r.kind,
                data=r.data,
                author_participant_id=r.author_participant_id,
                created_at=r.created_at,
            )
            for r in rows
        ],
    )


def whiteboard(
    db: Session, access: TenantAccess, session_id: uuid.UUID, after_seq: int | None
) -> WhiteboardOut:
    m = member(db, access, session_id)
    return _board(db, m.session, after_seq)


def draw(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    body: WhiteboardOpIn,
) -> WhiteboardOut:
    m = member(db, access, session_id, lock=True)  # the row lock orders the sequence
    s = m.session
    if s.status != "live":
        raise conflict("live_not_started", "The class is not running")
    p = _require_allowed(m) if m.participant else _ensure_participant(db, m)
    if not (m.can_moderate or p.can_draw):
        raise forbidden()
    if body.kind == "clear" and not m.can_moderate:
        raise forbidden()
    data = _clean_op(body.kind, body.data)
    s.whiteboard_seq += 1
    db.add(
        LiveWhiteboardOp(
            tenant_id=s.tenant_id,
            school_id=s.school_id,
            session_id=s.id,
            seq=s.whiteboard_seq,
            author_participant_id=p.id,
            kind=body.kind,
            data=data,
        )
    )
    db.flush()
    signal(db, provider, s, "whiteboard")
    return _board(db, s, body.after_seq if body.after_seq is not None else s.whiteboard_seq - 1)


# --- Breakout rooms -------------------------------------------------------------------------


def _rooms(db: Session, s: LiveSession) -> list[RoomOut]:
    rooms = list(
        db.scalars(
            select(LiveRoom)
            .where(LiveRoom.session_id == s.id, LiveRoom.status == "open")
            .order_by(LiveRoom.position)
        ).all()
    )
    members: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for p in db.scalars(
        select(LiveParticipant).where(
            LiveParticipant.session_id == s.id, LiveParticipant.assigned_room_id.is_not(None)
        )
    ):
        members.setdefault(p.assigned_room_id, []).append(p.id)
    return [
        RoomOut(
            id=r.id,
            kind=r.kind,
            name=r.name,
            status=r.status,
            participant_ids=sorted(members.get(r.id, [])),
        )
        for r in rooms
    ]


def open_breakouts(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    body: BreakoutsIn,
) -> list[RoomOut]:
    m = member(db, access, session_id, lock=True)
    mod = m.moderator()
    s = m.session
    if s.status != "live":
        raise conflict("live_not_started", "The class is not running")
    if db.scalar(
        select(LiveRoom.id).where(
            LiveRoom.session_id == s.id, LiveRoom.kind == "breakout", LiveRoom.status == "open"
        )
    ):
        raise conflict("breakouts_open", "Close the open breakout rooms first")
    roster = {
        p.id: p
        for p in db.scalars(
            select(LiveParticipant).where(
                LiveParticipant.session_id == s.id, LiveParticipant.status == "allowed"
            )
        )
    }
    seen: set[uuid.UUID] = set()
    for room_in in body.rooms:
        for pid in room_in.participant_ids:
            if pid not in roster or pid in seen:
                raise invalid("Each participant goes to at most one room", "rooms")
            seen.add(pid)
    for i, room_in in enumerate(body.rooms, start=1):
        room = LiveRoom(
            tenant_id=s.tenant_id,
            school_id=s.school_id,
            session_id=s.id,
            kind="breakout",
            name=room_in.name,
            room_name=_room_name(s.tenant_id),
            position=i,
        )
        db.add(room)
        db.flush()
        for pid in room_in.participant_ids:
            roster[pid].assigned_room_id = room.id
    mod.audit(db, "live.breakouts_opened", "live_session", s.id, rooms=len(body.rooms))
    signal(db, provider, s, "rooms")
    return _rooms(db, s)


def close_breakouts(
    db: Session, access: TenantAccess, provider: LiveProvider | None, session_id: uuid.UUID
) -> list[RoomOut]:
    m = member(db, access, session_id, lock=True)
    mod = m.moderator()
    s = m.session
    rooms = list(
        db.scalars(
            select(LiveRoom).where(
                LiveRoom.session_id == s.id, LiveRoom.kind == "breakout", LiveRoom.status == "open"
            )
        )
    )
    if rooms:
        db.execute(
            update(LiveParticipant)
            .where(LiveParticipant.session_id == s.id)
            .values(assigned_room_id=None)
        )
        # Signal first, while the breakout rooms still count as open, so their people hear it.
        signal(db, provider, s, "rooms")
        at = now()
        for r in rooms:
            r.status, r.closed_at = "closed", at
        mod.audit(db, "live.breakouts_closed", "live_session", s.id, rooms=len(rooms))
        if provider is not None:
            names = [r.room_name for r in rooms]

            def run() -> None:
                import time

                time.sleep(2)  # give clients the signal before their room disappears
                for n in names:
                    provider.close_room(n)

            _after_commit(db, run, background=True)
    return _rooms(db, s)


# --- State ----------------------------------------------------------------------------------


def state(
    db: Session, access: TenantAccess, provider: LiveProvider | None, session_id: uuid.UUID
) -> StateOut:
    from school_api.modules.live import files as live_files
    from school_api.modules.live import guests

    m = member(db, access, session_id)
    s = m.session
    p = m.participant
    me = MeOut(
        participant_id=p.id if p else uuid.UUID(int=0),
        role=m.role,
        can_moderate=m.can_moderate,
        can_draw=bool(m.can_moderate or (p and p.can_draw)),
        sources=sources_of(s, p) if p else [],
        assigned_room_id=p.assigned_room_id if p else None,
        hand_raised=bool(
            p
            and db.scalar(
                select(LiveHandRaise.id).where(
                    LiveHandRaise.participant_id == p.id, LiveHandRaise.lowered_at.is_(None)
                )
            )
        ),
    )
    roster = participants(db, s.id)
    if not m.can_moderate:
        roster = [r for r in roster if r.status == "allowed"]
    recording = (
        db.scalar(
            select(LiveRecording.id).where(
                LiveRecording.session_id == s.id,
                LiveRecording.status.in_(("starting", "active")),
            )
        )
        is not None
    )
    return StateOut(
        session=session_out(db, s, can_moderate=m.can_moderate),
        me=me,
        participants=participant_outs(db, roster),
        rooms=_rooms(db, s),
        messages=_messages(db, m, kind=None, limit=100),
        polls=_polls(db, m),
        hands=_hands(db, s),
        whiteboard_seq=s.whiteboard_seq,
        recording=recording,
        files=live_files.state_files(db, m),
        guests=guests.guest_outs(db, s, moderator=m.can_moderate),
    )


# --- Attendance -----------------------------------------------------------------------------

_PRESENCE_KINDS = (att.JOIN, att.ROOM_FINISHED, *att.LEAVES)


def recompute_attendance(db: Session, s: LiveSession, identities: set[str] | None = None) -> None:
    stmt = select(LiveSessionEvent).where(
        LiveSessionEvent.session_id == s.id, LiveSessionEvent.event_type.in_(_PRESENCE_KINDS)
    )
    events = [
        att.Ev(
            e.event_type,
            e.room_name,
            e.occurred_at,
            e.participant_identity,
            i,
            (e.details or {}).get("conn"),
        )
        for i, e in enumerate(db.scalars(stmt.order_by(LiveSessionEvent.created_at)))
    ]
    until = s.ended_at or now()
    result = att.reduce(events, window_start=s.started_at, until=until)
    rooms = {
        r.room_name: r.id for r in db.scalars(select(LiveRoom).where(LiveRoom.session_id == s.id))
    }
    pstmt = select(LiveParticipant).where(LiveParticipant.session_id == s.id)
    if identities is not None:
        ids = [u for u in (att.identity_uuid(i) for i in identities) if u is not None]
        pstmt = pstmt.where(LiveParticipant.id.in_(ids))
    for p in db.scalars(pstmt):
        pr = result.get(str(p.id), att.Presence())
        p.attended_seconds = pr.attended_seconds
        p.first_joined_at = pr.first_joined_at
        p.last_left_at = pr.last_left_at
        p.join_count = pr.join_count
        p.connected = pr.connected and s.status == "live"
        p.current_room_id = rooms.get(pr.current_room) if pr.current_room and p.connected else None


def attendance_report(db: Session, s: LiveSession) -> AttendanceOut:
    if s.status == "live":
        recompute_attendance(db, s)
    rows = participants(db, s.id)
    have = {p.user_id for p in rows}
    missing = sorted(_active_students(db, s) - have) if s.everyone_in_class else []
    names = _names(db, [p.user_id for p in rows] + missing)
    end = s.ended_at or now()
    total = int((end - s.started_at).total_seconds()) if s.started_at else 0
    out: list[AttendanceRow] = []
    for p in rows:
        status = (
            "removed"
            if p.status == "removed"
            else "present"
            if p.attended_seconds > 0
            else "absent"
        )
        out.append(
            AttendanceRow(
                participant_id=p.id,
                user_id=p.user_id,
                display_name=names.get(p.user_id, ""),
                role=p.role,
                status=status,
                attended_seconds=p.attended_seconds,
                attended_percent=min(100, round(100 * p.attended_seconds / total)) if total else 0,
                first_joined_at=p.first_joined_at,
                last_left_at=p.last_left_at,
                join_count=p.join_count,
            )
        )
    for uid in missing:
        out.append(
            AttendanceRow(
                participant_id=None,
                user_id=uid,
                display_name=names.get(uid, ""),
                role="student",
                status="absent",
                attended_seconds=0,
                attended_percent=0,
                first_joined_at=None,
                last_left_at=None,
                join_count=0,
            )
        )
    out.sort(key=lambda r: (r.role != "host", r.role != "moderator", r.display_name))
    return AttendanceOut(
        session_id=s.id,
        status=s.status,
        started_at=s.started_at,
        ended_at=s.ended_at,
        class_seconds=total,
        rows=out,
    )


# --- Webhooks -------------------------------------------------------------------------------


def receive_webhook(
    db: Session, provider: LiveProvider, body: bytes, authorization: str
) -> WebhookAck:
    try:
        ev = provider.verify_webhook(body, authorization)
    except WebhookRejectedError:
        audit.record(db, "live.webhook_rejected", "failure", details={"reason": "signature"})
        raise AppError(401, "invalid_webhook", "Webhook signature is not valid") from None
    tenant_id = tenant_of_room(ev.room) if ev.room else None
    if tenant_id is None:
        return WebhookAck(status="ignored")
    set_tenant(db, tenant_id)
    room = db.scalar(select(LiveRoom).where(LiveRoom.room_name == ev.room))
    if room is None:
        return WebhookAck(status="ignored")
    s = db.scalar(select(LiveSession).where(LiveSession.id == room.session_id).with_for_update())
    if s is None:
        return WebhookAck(status="ignored")
    inserted = db.execute(
        pg_insert(LiveSessionEvent)
        .values(
            id=uuid.uuid4(),
            tenant_id=s.tenant_id,
            school_id=s.school_id,
            session_id=s.id,
            provider=PROVIDER,
            provider_event_id=ev.id[:100],
            event_type=ev.kind[:40],
            room_name=ev.room,
            participant_identity=(ev.identity or None) and ev.identity[:80],
            occurred_at=ev.occurred_at,
            details=_details(ev, room),
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "provider", "provider_event_id"])
        .returning(LiveSessionEvent.id)
    ).scalar()
    if inserted is None:
        return WebhookAck(status="duplicate")
    if ev.kind in (att.JOIN, *att.LEAVES) and ev.identity:
        _on_presence(db, provider, s, room, ev)
    elif ev.kind == att.ROOM_FINISHED:
        recompute_attendance(db, s)
    elif ev.egress_id:
        _on_egress(db, provider, s, ev)
    return WebhookAck(status="processed")


def _details(ev: ProviderEvent, room: LiveRoom) -> dict[str, Any]:
    d: dict[str, Any] = {"room_id": str(room.id), "room_kind": room.kind}
    if ev.connection:
        d["conn"] = ev.connection
    if ev.egress_id:
        d["egress_status"] = ev.egress_status
    return d


def _on_presence(
    db: Session, provider: LiveProvider, s: LiveSession, room: LiveRoom, ev: ProviderEvent
) -> None:
    from school_api.modules.live import guests

    if (ev.identity or "").startswith(guests.IDENTITY_PREFIX):
        guests.on_presence(db, provider, s, room, ev)
        return
    pid = att.identity_uuid(ev.identity)
    p = (
        db.scalar(
            select(LiveParticipant).where(
                LiveParticipant.id == pid, LiveParticipant.session_id == s.id
            )
        )
        if pid
        else None
    )
    if p is None and _is_our_recorder(db, s, ev):
        return  # this class's own recording: not a person, so no attendance either
    # Revocation: a removed (or unknown) identity holding a still-valid token is put out.
    if ev.kind == att.JOIN and (p is None or p.status == "removed"):
        identity = ev.identity or ""
        _after_commit(db, lambda: provider.remove_participant(ev.room, identity))
        audit.record(
            db,
            "live.intruder_removed",
            "failure",
            tenant_id=s.tenant_id,
            target_type="live_session",
            target_id=s.id,
            details={"room_kind": room.kind, "known": p is not None},
        )
        return
    if p is None:
        return
    recompute_attendance(db, s, {str(p.id)})
    audit.record(
        db,
        "live.participant_joined" if ev.kind == att.JOIN else "live.participant_left",
        "success",
        actor_user_id=p.user_id,
        tenant_id=s.tenant_id,
        target_type="live_participant",
        target_id=p.id,
        details={"session_id": str(s.id), "room_kind": room.kind},
    )
    signal(db, provider, s, "participants")


def _is_our_recorder(db: Session, s: LiveSession, ev: ProviderEvent) -> bool:
    """The Egress recorder of a recording this class started (its identity is the egress id)."""
    if ev.participant_kind != "egress" or not ev.identity:
        return False
    return (
        db.scalar(
            select(LiveRecording.id).where(
                LiveRecording.session_id == s.id,
                LiveRecording.egress_id == ev.identity,
                LiveRecording.status.in_(("starting", "active", "ending")),
            )
        )
        is not None
    )


# A recording only moves forward. Webhooks may arrive late or out of order, and "active" for a
# recording someone already stopped must not show it as running again.
_RECORDING_STEP = {"starting": 0, "active": 1, "ending": 2, "complete": 3, "failed": 3}


def _on_egress(db: Session, provider: LiveProvider, s: LiveSession, ev: ProviderEvent) -> None:
    rec = db.scalar(
        select(LiveRecording).where(LiveRecording.egress_id == ev.egress_id).with_for_update()
    )
    if rec is None or rec.session_id != s.id:
        return
    state = RecordingState(
        status=ev.egress_status or rec.status,
        size_bytes=ev.egress_size,
        duration_seconds=ev.egress_duration_seconds,
        error=ev.egress_error,
    )
    _apply_recording_state(db, provider, s, rec, state, ev.occurred_at)


def _apply_recording_state(
    db: Session,
    provider: LiveProvider,
    s: LiveSession,
    rec: LiveRecording,
    state: RecordingState,
    at: datetime,
) -> None:
    """The one place a recorder's report changes a recording. The session is locked."""
    if rec.status in ("complete", "failed", "deleted"):
        return
    if state.status == "failed" and _restart_recording(db, provider, s, rec, state.error):
        return
    if state.size_bytes:
        rec.size_bytes = state.size_bytes
    if state.duration_seconds:
        rec.duration_seconds = state.duration_seconds
    if _RECORDING_STEP[state.status] <= _RECORDING_STEP[rec.status]:
        return
    rec.status = state.status
    if state.status in ("complete", "failed"):
        rec.ended_at = at
        rec.error = state.error
    audit.record(
        db,
        f"live.recording_{state.status}",
        "success" if state.status != "failed" else "failure",
        tenant_id=s.tenant_id,
        target_type="live_recording",
        target_id=rec.id,
        details={"session_id": str(s.id)},
    )
    signal(db, provider, s, "recording")


_LAST_START = "last start: "


def _restart_recording(
    db: Session, provider: LiveProvider, s: LiveSession, rec: LiveRecording, error: str | None
) -> bool:
    """Try again, twice at most, when the recorder failed before it recorded anything.

    Egress starts a browser for each recording and gives up when that is slow, which is what
    happens to the first recording on a cold or busy server. Nothing was written, so the same
    recording goes on under a new egress id. `error` keeps the count."""
    if rec.status != "starting" or s.status != "live":
        return False
    if rec.error is not None and rec.error.startswith(_LAST_START):
        return False
    room = _room_by_id(db, rec.room_id)
    if room is None or room.status != "open" or _students_without_consent(db, s):
        return False
    try:
        rec.egress_id = provider.start_recording(room.room_name, storage_key=rec.storage_key)
    except ProviderError:
        return False
    rec.error = (_LAST_START if rec.error else "") + (error or "failed to start")
    audit.record(
        db,
        "live.recording_restarted",
        "success",
        tenant_id=s.tenant_id,
        target_type="live_recording",
        target_id=rec.id,
        details={"session_id": str(s.id)},
    )
    return True


# --- Recording ------------------------------------------------------------------------------


def _latest_consent(db: Session, s: LiveSession, user_id: uuid.UUID) -> LiveSessionConsent | None:
    return db.scalar(
        select(LiveSessionConsent)
        .where(LiveSessionConsent.session_id == s.id, LiveSessionConsent.user_id == user_id)
        .order_by(LiveSessionConsent.created_at.desc(), LiveSessionConsent.id.desc())
        .limit(1)
    )


def _students_without_consent(db: Session, s: LiveSession) -> int:
    if s.everyone_in_class:
        students = _active_students(db, s)
    else:
        students = set(
            db.scalars(
                select(LiveParticipant.user_id).where(
                    LiveParticipant.session_id == s.id,
                    LiveParticipant.role == "student",
                    LiveParticipant.status == "allowed",
                )
            )
        )
    return sum(1 for uid in students if not has_consent(db, s.tenant_id, uid, "class_recording"))


def recording_readiness(
    db: Session, settings: Settings, provider: LiveProvider | None, s: LiveSession
) -> RecordingReadiness:
    reasons: list[str] = []
    if not settings.live_recording_enabled:
        reasons.append("disabled")
    if not (settings.storage_bucket and settings.storage_access_key):
        reasons.append("storage")
    if provider is None:
        reasons.append("provider")
    if not s.recording_allowed:
        reasons.append("not_allowed")
    if s.status != "live":
        reasons.append("not_live")
    c = _latest_consent(db, s, s.teacher_user_id)
    if c is None or c.decision != "granted":
        reasons.append("host_consent")
    missing = _students_without_consent(db, s)
    if missing:
        reasons.append("student_consent")
    return RecordingReadiness(
        can_start=not reasons, reasons=reasons, students_without_consent=missing
    )


def recording_out(r: LiveRecording) -> RecordingOut:
    return RecordingOut(
        id=r.id,
        status=r.status,
        started_at=r.started_at,
        ended_at=r.ended_at,
        size_bytes=r.size_bytes,
        duration_seconds=r.duration_seconds,
        retain_until=r.retain_until,
        started_by_user_id=r.started_by_user_id,
    )


def start_recording(
    db: Session,
    st: Staff,
    settings: Settings,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
) -> LiveRecording:
    from school_api.modules.billing import entitlements

    s = get_session(db, st, session_id, lock=True)
    entitlements.require_feature(db, st.tenant_id, "live_recording", settings)
    ready = recording_readiness(db, settings, provider, s)
    if not ready.can_start:
        raise AppError(
            409,
            "recording_not_allowed",
            "Recording needs the setting, consent of everyone required, and a running class",
            {"reasons": ready.reasons},
        )
    if provider is None:
        raise unavailable()
    main = db.scalar(select(LiveRoom).where(LiveRoom.session_id == s.id, LiveRoom.kind == "main"))
    if main is None:
        raise not_found("live room")
    if db.scalar(
        select(LiveRecording.id).where(
            LiveRecording.room_id == main.id,
            LiveRecording.status.in_(("starting", "active", "ending")),
        )
    ):
        raise conflict("recording_running", "A recording is already running")
    rec_id = uuid.uuid4()
    at = now()
    # The plan may keep recordings for less time than the server's own setting, never more.
    keep_days = settings.live_recording_retention_days
    plan_days = entitlements.retention_days(db, st.tenant_id, settings)
    if plan_days is not None:
        keep_days = min(keep_days, plan_days)
    rec = LiveRecording(
        id=rec_id,
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        room_id=main.id,
        status="starting",
        started_by_user_id=st.user_id,
        started_at=at,
        storage_key=f"live/{s.tenant_id}/{s.school_id}/{s.id}/{rec_id}.mp4",
        retain_until=at + timedelta(days=keep_days),
    )
    try:
        rec.egress_id = provider.start_recording(main.room_name, storage_key=rec.storage_key)
    except ProviderError:
        raise unavailable() from None
    db.add(rec)
    st.audit(db, "live.recording_started", "live_recording", rec.id, session_id=s.id)
    signal(db, provider, s, "recording")
    return rec


def stop_recording(
    db: Session,
    st: Staff,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    recording_id: uuid.UUID,
) -> LiveRecording:
    s = get_session(db, st, session_id, lock=True)
    rec = db.scalar(
        select(LiveRecording)
        .where(LiveRecording.id == recording_id, LiveRecording.session_id == s.id)
        .with_for_update()
    )
    if rec is None:
        raise not_found("recording")
    if rec.status in ("starting", "active"):
        _stop(db, provider, rec)
        st.audit(db, "live.recording_stopped", "live_recording", rec.id)
        signal(db, provider, s, "recording")
    elif rec.status == "ending":
        _stop(db, provider, rec)  # the first request may not have reached the media server
    return rec


def _stop(db: Session, provider: LiveProvider | None, rec: LiveRecording) -> None:
    rec.status = "ending"
    if provider is not None and rec.egress_id:
        egress = rec.egress_id
        _after_commit(db, lambda: provider.stop_recording(egress))


def _running(db: Session, s: LiveSession) -> list[LiveRecording]:
    return list(
        db.scalars(
            select(LiveRecording)
            .where(
                LiveRecording.session_id == s.id,
                LiveRecording.status.in_(("starting", "active")),
            )
            .with_for_update()
        )
    )


def stop_without_consent(db: Session, provider: LiveProvider | None, s: LiveSession) -> bool:
    """Stop recording when someone in the class has no valid consent (any more): a student
    enrolled after the start, or a guardian who withdrew. The caller holds the session lock."""
    running = _running(db, s)
    if not running or not _students_without_consent(db, s):
        return False
    for rec in running:
        _stop(db, provider, rec)
        audit.record(
            db,
            "live.recording_stopped",
            "success",
            tenant_id=s.tenant_id,
            target_type="live_recording",
            target_id=rec.id,
            details={"session_id": str(s.id), "reason": "student_consent"},
        )
    signal(db, provider, s, "recording")
    return True


def list_recordings(db: Session, st: Staff, session_id: uuid.UUID) -> list[LiveRecording]:
    s = get_session(db, st, session_id)
    return list(
        db.scalars(
            select(LiveRecording)
            .where(LiveRecording.session_id == s.id, LiveRecording.status != "deleted")
            .order_by(LiveRecording.started_at)
        ).all()
    )


def get_recording(
    db: Session, st: Staff, session_id: uuid.UUID, recording_id: uuid.UUID
) -> LiveRecording:
    s = get_session(db, st, session_id)
    rec = db.scalar(
        select(LiveRecording).where(
            LiveRecording.id == recording_id,
            LiveRecording.session_id == s.id,
            LiveRecording.status != "deleted",
        )
    )
    if rec is None:
        raise not_found("recording")
    return rec


def delete_recording_file(db: Session, settings: Settings, rec: LiveRecording) -> None:
    from school_api.core.storage import get_store

    get_store(settings).delete([rec.storage_key])
    rec.status = "deleted"
    rec.deleted_at = now()


def set_consent(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    body: ConsentIn,
) -> ConsentOut:
    """A host's or moderator's own decision to be recorded in this session."""
    m = member(db, access, session_id)
    if not m.can_moderate:
        raise forbidden()
    if body.policy_version != CONSENT_POLICY_VERSION:
        raise invalid("Read the current recording policy first", "policy_version")
    s = m.session
    row = LiveSessionConsent(
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        user_id=m.user_id,
        decision=body.decision,
        policy_version=body.policy_version,
    )
    db.add(row)
    db.flush()
    m.moderator().audit(db, f"live.recording_consent_{body.decision}", "live_session", s.id)
    if body.decision == "withdrawn" and m.user_id == s.teacher_user_id:
        # The host withdrew: stop whatever is being recorded.
        for rec in _running(db, s):
            _stop(db, provider, rec)
        signal(db, provider, s, "recording")
    return ConsentOut(
        user_id=m.user_id,
        decision=row.decision,
        decided_at=row.created_at,
        policy_version=row.policy_version,
    )


def my_consent(db: Session, access: TenantAccess, session_id: uuid.UUID) -> ConsentOut:
    m = member(db, access, session_id)
    c = _latest_consent(db, m.session, m.user_id)
    return ConsentOut(
        user_id=m.user_id,
        decision=c.decision if c else None,
        decided_at=c.created_at if c else None,
        policy_version=CONSENT_POLICY_VERSION,
    )


def purge_expired_recordings(db: Session, settings: Settings, tenant_id: uuid.UUID) -> int:
    """Delete recordings past their retention date (one tenant; the CLI loops tenants)."""
    set_tenant(db, tenant_id)
    due = list(
        db.scalars(
            select(LiveRecording).where(
                LiveRecording.tenant_id == tenant_id,
                LiveRecording.status.in_(("complete", "failed")),
                LiveRecording.retain_until < now(),
            )
        )
    )
    for rec in due:
        delete_recording_file(db, settings, rec)
        audit.record(
            db,
            "live.recording_purged",
            "success",
            tenant_id=tenant_id,
            target_type="live_recording",
            target_id=rec.id,
        )
    return len(due)


# How long the media server's own report is waited for before a recording it does not know
# counts as lost.
_RECORDING_LOST_AFTER = timedelta(minutes=2)
# A recorder that died leaves its last report behind, "active" for good. Saving the file of a
# long class takes minutes, so a recording still open this long after its class ended is lost.
_RECORDING_STUCK_AFTER = timedelta(hours=2)
_SYNC_LOCK_KEY = 0x5C4007_0014


def sync_recordings(
    make_session: sessionmaker[Session], settings: Settings, provider: LiveProvider
) -> int | None:
    """Bring unfinished recordings in line with the media server.

    Webhooks normally do this. One that never arrives (the API was restarting) would leave the
    recording open for good: not playable, blocking the next one and never purged. A stop that
    did not reach the media server would leave a class being recorded. Returns how many
    recordings were looked at, or None when another worker holds the pass."""
    with make_session() as db, db.begin():
        if not db.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": _SYNC_LOCK_KEY}):
            return None
        try:
            seen = 0
            for tenant_id in list(db.scalars(select(Tenant.id))):
                with make_session() as tdb, tdb.begin():
                    set_tenant(tdb, tenant_id)
                    open_ids = list(
                        tdb.execute(
                            select(
                                LiveRecording.id, LiveRecording.session_id, LiveRecording.egress_id
                            ).where(
                                LiveRecording.tenant_id == tenant_id,
                                LiveRecording.status.in_(("starting", "active", "ending")),
                            )
                        )
                    )
                for rec_id, session_id, egress_id in open_ids:
                    seen += 1
                    try:
                        # Asked before the row lock: a slow media server must not hold it.
                        state = provider.recording_state(egress_id) if egress_id else None
                        with make_session() as tdb, tdb.begin():
                            set_tenant(tdb, tenant_id)
                            _sync_one(tdb, settings, provider, session_id, rec_id, egress_id, state)
                    except Exception:  # one recording must not stop the others
                        logger.exception("recording_sync_error", extra={"id": str(rec_id)})
            return seen
        finally:
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _SYNC_LOCK_KEY})


def _sync_one(
    db: Session,
    settings: Settings,
    provider: LiveProvider,
    session_id: uuid.UUID,
    rec_id: uuid.UUID,
    egress_id: str | None,
    state: RecordingState | None,
) -> None:
    from school_api.core.storage import get_store

    s = db.scalar(select(LiveSession).where(LiveSession.id == session_id).with_for_update())
    rec = db.scalar(select(LiveRecording).where(LiveRecording.id == rec_id).with_for_update())
    if s is None or rec is None or rec.egress_id != egress_id:
        return  # restarted meanwhile: the next pass asks about the new one
    open_still = state is not None and state.status not in ("complete", "failed")
    if open_still and s.ended_at is not None and now() - s.ended_at > _RECORDING_STUCK_AFTER:
        state = None
    if state is None:
        if rec.started_at is not None and now() - rec.started_at < _RECORDING_LOST_AFTER:
            return
        stored = get_store(settings).head(rec.storage_key)
        # No recorder is working on it any more: the file says whether it succeeded.
        state = RecordingState(
            status="complete" if stored else "failed",
            size_bytes=stored.size if stored else None,
            duration_seconds=None,
            error=None if stored else "the recorder was lost before it saved the file",
        )
    _apply_recording_state(db, provider, s, rec, state, now())
    if rec.status == "ending" or (rec.status in ("starting", "active") and s.status != "live"):
        _stop(db, provider, rec)
    else:
        stop_without_consent(db, provider, s)


# One worker purges at a time; any key unique in this codebase works.
_PURGE_LOCK_KEY = 0x5C4007_0013


def purge_all(make_session: sessionmaker[Session], settings: Settings) -> int | None:
    """Purge expired recordings of every tenant (suspended ones too: retention still applies),
    each tenant in its own transaction. Returns None when another worker holds the purge."""
    with make_session() as db, db.begin():
        if not db.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": _PURGE_LOCK_KEY}):
            return None
        try:
            tenant_ids = list(db.scalars(select(Tenant.id)))
            total = 0
            for tenant_id in tenant_ids:
                try:
                    with make_session() as tdb, tdb.begin():
                        total += purge_expired_recordings(tdb, settings, tenant_id)
                except Exception:  # a storage error for one tenant must not stop the others
                    logger.exception("recording_purge_error", extra={"tenant_id": str(tenant_id)})
            if total:
                logger.info("recordings_purged", extra={"count": total})
            return total
        finally:
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _PURGE_LOCK_KEY})


# --- Safeguarding review --------------------------------------------------------------------


def private_messages_for_review(
    db: Session, access: TenantAccess, school_id: uuid.UUID, session_id: uuid.UUID
) -> list[MessageOut]:
    """Every private message of a session, for the school's safeguarding staff (D-101).

    Reading them is audited, like the safety report queue."""
    if not access.has_in_school(Permission.SAFEGUARDING_MANAGE, school_id):
        raise not_found("live session")
    s = db.scalar(
        select(LiveSession).where(
            LiveSession.id == session_id,
            LiveSession.tenant_id == access.tenant.id,
            LiveSession.school_id == school_id,
        )
    )
    if s is None:
        raise not_found("live session")
    rows = list(
        db.scalars(
            select(LiveMessage)
            .where(LiveMessage.session_id == s.id, LiveMessage.kind == "private")
            .order_by(LiveMessage.created_at)
        )
    )
    audit.record(
        db,
        "live.private_messages_reviewed",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=s.tenant_id,
        target_type="live_session",
        target_id=s.id,
        details={"school_id": str(school_id), "count": len(rows)},
    )
    return message_outs(db, rows, moderator=True)
