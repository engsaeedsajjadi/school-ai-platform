"""Live classes (phase 7, ADR-0019).

Staff side under a school (`/tenants/{t}/schools/{s}/live-sessions`): schedule, start, end,
cancel, roster, attendance, moderation and recordings. Member side under the tenant
(`/tenants/{t}/my-live-sessions`, `/tenants/{t}/live-sessions/{id}/…`): join (a short-lived
LiveKit token), the class state after a reconnect, chat and Q&A, polls, hands, whiteboard and
breakout rooms. LiveKit calls `/live/webhooks/livekit`, verified by signature and body hash.
"""

import hashlib
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Header, Query, Request, Response, UploadFile
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses
from school_api.core.redis import get_redis
from school_api.db.session import get_db
from school_api.modules.live import files as live_files
from school_api.modules.live import guests, service
from school_api.modules.live.models import LiveRecording, LiveSession
from school_api.modules.live.provider import LiveProvider, provider_for, unavailable
from school_api.modules.live.schemas import (
    AttendanceOut,
    BreakoutsIn,
    CancelIn,
    ConsentIn,
    ConsentOut,
    GuestDecision,
    GuestInviteCreated,
    GuestInviteIn,
    GuestInviteOut,
    GuestJoinOut,
    GuestOut,
    GuestRequested,
    GuestRequestIn,
    GuestStatusOut,
    HandOut,
    JoinOut,
    LiveFileLink,
    LiveFileOut,
    LiveSessionCreate,
    LiveSessionOut,
    LiveSessionUpdate,
    MessageIn,
    MessageOut,
    MuteIn,
    MyLiveSessionRow,
    ParticipantOut,
    ParticipantUpdate,
    PollCreate,
    PollOut,
    QualityIn,
    RecordingLink,
    RecordingOut,
    RecordingReadiness,
    RoomOut,
    RosterIn,
    StateOut,
    VoteIn,
    WebhookAck,
    WhiteboardOpIn,
    WhiteboardOut,
)
from school_api.modules.lms import service as lms
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

lms.register_file_kind("lr", LiveRecording)

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["live"],
    responses=error_responses(401, 403, 404, 409, 503),
)
webhook_router = APIRouter(prefix="/live/webhooks", tags=["live"])
# People without an account who came through a guest link (guests.py). No tenant in the path:
# the credential carries it.
guest_router = APIRouter(
    prefix="/live-guest", tags=["live"], responses=error_responses(401, 403, 404, 409, 429, 503)
)
logger = logging.getLogger(__name__)

S = "/schools/{school_id}/live-sessions"
M = "/live-sessions/{session_id}"
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
DB = Depends(get_db, scope="function")


def get_provider(settings: Settings = Depends(get_settings)) -> LiveProvider | None:
    return provider_for(settings)


Provider = Depends(get_provider)


def _staff(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> service.Staff:
    return service.staff(db, access, school_id)


StaffDep = Depends(_staff)


def _mod(st: service.Staff, s: LiveSession) -> service.Moderator:
    return service.Moderator(st.user_id, s.tenant_id, s.school_id)


# --- Staff ----------------------------------------------------------------------------------


@router.get(S, response_model=list[LiveSessionOut])
def list_sessions(
    classroom_id: uuid.UUID | None = None,
    status: Literal["scheduled", "live", "ended", "cancelled"] | None = None,
    st: service.Staff = StaffDep,
    db: Session = DB,
) -> list[LiveSessionOut]:
    rows = service.list_sessions(db, st, classroom_id=classroom_id, status=status)
    return service.session_outs(db, st, rows)


@router.post(S, response_model=LiveSessionOut, status_code=201)
def create_session(
    body: LiveSessionCreate, st: service.Staff = StaffDep, db: Session = DB
) -> LiveSessionOut:
    s = service.create_session(db, st, body)
    return service.session_out(db, s, can_moderate=True)


@router.get(S + "/{session_id}", response_model=LiveSessionOut)
def get_session(
    session_id: uuid.UUID, st: service.Staff = StaffDep, db: Session = DB
) -> LiveSessionOut:
    return service.session_out(db, service.get_session(db, st, session_id), can_moderate=True)


@router.patch(S + "/{session_id}", response_model=LiveSessionOut)
def update_session(
    session_id: uuid.UUID,
    body: LiveSessionUpdate,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> LiveSessionOut:
    s = service.update_session(db, st, provider, session_id, body)
    return service.session_out(db, s, can_moderate=True)


@router.post(S + "/{session_id}/start", response_model=LiveSessionOut)
def start_session(
    session_id: uuid.UUID,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> LiveSessionOut:
    s = service.start_session(db, st, provider, session_id)
    return service.session_out(db, s, can_moderate=True)


@router.post(S + "/{session_id}/end", response_model=LiveSessionOut)
def end_session(
    session_id: uuid.UUID,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> LiveSessionOut:
    s = service.end_session(db, st, provider, session_id)
    return service.session_out(db, s, can_moderate=True)


@router.post(S + "/{session_id}/cancel", response_model=LiveSessionOut)
def cancel_session(
    session_id: uuid.UUID, body: CancelIn, st: service.Staff = StaffDep, db: Session = DB
) -> LiveSessionOut:
    s = service.cancel_session(db, st, session_id, body.reason)
    return service.session_out(db, s, can_moderate=True)


@router.get(S + "/{session_id}/participants", response_model=list[ParticipantOut])
def list_participants(
    session_id: uuid.UUID, st: service.Staff = StaffDep, db: Session = DB
) -> list[ParticipantOut]:
    s = service.get_session(db, st, session_id)
    return service.participant_outs(db, service.participants(db, s.id))


@router.post(S + "/{session_id}/participants", response_model=list[ParticipantOut])
def add_students(
    session_id: uuid.UUID, body: RosterIn, st: service.Staff = StaffDep, db: Session = DB
) -> list[ParticipantOut]:
    s = service.get_session(db, st, session_id, lock=True)
    service.add_students(db, st, s, body.student_user_ids)
    return service.participant_outs(db, service.participants(db, s.id))


@router.patch(S + "/{session_id}/participants/{participant_id}", response_model=ParticipantOut)
def update_participant(
    session_id: uuid.UUID,
    participant_id: uuid.UUID,
    body: ParticipantUpdate,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> ParticipantOut:
    s = service.get_session(db, st, session_id)
    p = service.update_participant(db, _mod(st, s), provider, s, participant_id, body)
    return service.participant_outs(db, [p])[0]


@router.post(S + "/{session_id}/participants/{participant_id}/mute", status_code=204)
def mute_participant(
    session_id: uuid.UUID,
    participant_id: uuid.UUID,
    body: MuteIn,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> Response:
    s = service.get_session(db, st, session_id)
    service.mute(db, _mod(st, s), provider, s, participant_id, body.source)
    return Response(status_code=204)


@router.post(
    S + "/{session_id}/participants/{participant_id}/remove", response_model=ParticipantOut
)
def remove_participant(
    session_id: uuid.UUID,
    participant_id: uuid.UUID,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> ParticipantOut:
    s = service.get_session(db, st, session_id)
    p = service.remove_participant(db, _mod(st, s), provider, s, participant_id)
    return service.participant_outs(db, [p])[0]


@router.post(
    S + "/{session_id}/participants/{participant_id}/restore", response_model=ParticipantOut
)
def restore_participant(
    session_id: uuid.UUID,
    participant_id: uuid.UUID,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> ParticipantOut:
    s = service.get_session(db, st, session_id)
    p = service.restore_participant(db, _mod(st, s), provider, s, participant_id)
    return service.participant_outs(db, [p])[0]


@router.get(S + "/{session_id}/attendance", response_model=AttendanceOut)
def attendance(
    session_id: uuid.UUID, st: service.Staff = StaffDep, db: Session = DB
) -> AttendanceOut:
    s = service.get_session(db, st, session_id)
    st.audit(db, "live.attendance_viewed", "live_session", s.id)
    return service.attendance_report(db, s)


@router.get(S + "/{session_id}/recording-readiness", response_model=RecordingReadiness)
def recording_readiness(
    session_id: uuid.UUID,
    st: service.Staff = StaffDep,
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> RecordingReadiness:
    s = service.get_session(db, st, session_id)
    return service.recording_readiness(db, settings, provider, s)


@router.get(S + "/{session_id}/recordings", response_model=list[RecordingOut])
def list_recordings(
    session_id: uuid.UUID, st: service.Staff = StaffDep, db: Session = DB
) -> list[RecordingOut]:
    return [service.recording_out(r) for r in service.list_recordings(db, st, session_id)]


@router.post(S + "/{session_id}/recordings", response_model=RecordingOut, status_code=201)
def start_recording(
    session_id: uuid.UUID,
    st: service.Staff = StaffDep,
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> RecordingOut:
    return service.recording_out(service.start_recording(db, st, settings, provider, session_id))


@router.post(S + "/{session_id}/recordings/{recording_id}/stop", response_model=RecordingOut)
def stop_recording(
    session_id: uuid.UUID,
    recording_id: uuid.UUID,
    st: service.Staff = StaffDep,
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> RecordingOut:
    rec = service.stop_recording(db, st, provider, session_id, recording_id)
    return service.recording_out(rec)


@router.get(S + "/{session_id}/recordings/{recording_id}/link", response_model=RecordingLink)
def recording_link(
    session_id: uuid.UUID,
    recording_id: uuid.UUID,
    st: service.Staff = StaffDep,
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> RecordingLink:
    rec = service.get_recording(db, st, session_id, recording_id)
    if rec.status != "complete" or not rec.size_bytes:
        raise AppError(409, "recording_not_ready", "The recording is not ready yet")
    token, expires = lms.file_token(
        settings, user_id=st.user_id, tenant_id=st.tenant_id, kind="lr", file_id=rec.id
    )
    st.audit(db, "live.recording_link_issued", "live_recording", rec.id)
    return RecordingLink(url=f"/api/v1/files/{token}", expires_at=expires)


@router.delete(S + "/{session_id}/recordings/{recording_id}", status_code=204)
def delete_recording(
    session_id: uuid.UUID,
    recording_id: uuid.UUID,
    st: service.Staff = StaffDep,
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> Response:
    rec = service.get_recording(db, st, session_id, recording_id)
    if rec.status in ("starting", "active", "ending"):
        raise AppError(409, "recording_running", "Stop the recording first")
    service.delete_recording_file(db, settings, rec)
    st.audit(db, "live.recording_deleted", "live_recording", rec.id)
    return Response(status_code=204)


# --- Members --------------------------------------------------------------------------------


@router.get("/my-live-sessions", response_model=list[MyLiveSessionRow])
def my_sessions(
    include_past: bool = False,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> list[MyLiveSessionRow]:
    return service.my_sessions(db, access, include_past=include_past)


@router.post(M + "/join", response_model=JoinOut)
def join(
    session_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> JoinOut:
    return service.join(db, access, provider, settings, session_id)


@router.get(M + "/state", response_model=StateOut)
def state(
    session_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> StateOut:
    return service.state(db, access, provider, session_id)


@router.post(M + "/quality", status_code=204)
def quality(
    session_id: uuid.UUID,
    body: QualityIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> Response:
    service.report_quality(db, access, session_id, body.quality)
    return Response(status_code=204)


@router.get(M + "/messages", response_model=list[MessageOut])
def list_messages(
    session_id: uuid.UUID,
    kind: Literal["chat", "question", "announcement", "private"] | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> list[MessageOut]:
    return service.list_messages(db, access, session_id, kind=kind, limit=limit)


@router.post(M + "/messages", response_model=MessageOut, status_code=201)
def post_message(
    session_id: uuid.UUID,
    body: MessageIn,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> MessageOut:
    return service.post_message(db, access, provider, settings, session_id, body)


@router.post(M + "/messages/{message_id}/hide", response_model=MessageOut)
def hide_message(
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> MessageOut:
    return service.hide_message(db, access, provider, session_id, message_id)


@router.post(M + "/messages/{message_id}/answered", response_model=MessageOut)
def answer_question(
    session_id: uuid.UUID,
    message_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> MessageOut:
    return service.answer_question(db, access, provider, session_id, message_id)


@router.get(M + "/polls", response_model=list[PollOut])
def list_polls(
    session_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[PollOut]:
    return service.list_polls(db, access, session_id)


@router.post(M + "/polls", response_model=PollOut, status_code=201)
def create_poll(
    session_id: uuid.UUID,
    body: PollCreate,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> PollOut:
    return service.create_poll(db, access, provider, session_id, body)


@router.post(M + "/polls/{poll_id}/open", response_model=PollOut)
def open_poll(
    session_id: uuid.UUID,
    poll_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> PollOut:
    return service.set_poll_status(db, access, provider, session_id, poll_id, "open")


@router.post(M + "/polls/{poll_id}/close", response_model=PollOut)
def close_poll(
    session_id: uuid.UUID,
    poll_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> PollOut:
    return service.set_poll_status(db, access, provider, session_id, poll_id, "closed")


@router.post(M + "/polls/{poll_id}/vote", response_model=PollOut)
def vote(
    session_id: uuid.UUID,
    poll_id: uuid.UUID,
    body: VoteIn,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> PollOut:
    return service.vote(db, access, provider, session_id, poll_id, body.option_ids)


@router.get(M + "/hands", response_model=list[HandOut])
def hands(
    session_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[HandOut]:
    m = service.member(db, access, session_id)
    return service._hands(db, m.session)


@router.post(M + "/hands", response_model=list[HandOut])
def raise_hand(
    session_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> list[HandOut]:
    return service.raise_hand(db, access, provider, session_id)


@router.delete(M + "/hands", response_model=list[HandOut])
def lower_hand(
    session_id: uuid.UUID,
    participant_id: uuid.UUID | None = None,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> list[HandOut]:
    return service.lower_hand(db, access, provider, session_id, participant_id)


@router.get(M + "/whiteboard", response_model=WhiteboardOut)
def whiteboard(
    session_id: uuid.UUID,
    after_seq: int | None = Query(default=None, ge=0),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> WhiteboardOut:
    return service.whiteboard(db, access, session_id, after_seq)


@router.post(M + "/whiteboard", response_model=WhiteboardOut, status_code=201)
def draw(
    session_id: uuid.UUID,
    body: WhiteboardOpIn,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> WhiteboardOut:
    return service.draw(db, access, provider, session_id, body)


@router.post(M + "/breakouts", response_model=list[RoomOut])
def open_breakouts(
    session_id: uuid.UUID,
    body: BreakoutsIn,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> list[RoomOut]:
    return service.open_breakouts(db, access, provider, session_id, body)


@router.delete(M + "/breakouts", response_model=list[RoomOut])
def close_breakouts(
    session_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> list[RoomOut]:
    return service.close_breakouts(db, access, provider, session_id)


@router.get(M + "/recording-consent", response_model=ConsentOut)
def my_recording_consent(
    session_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> ConsentOut:
    return service.my_consent(db, access, session_id)


@router.post(M + "/recording-consent", response_model=ConsentOut, status_code=201)
def set_recording_consent(
    session_id: uuid.UUID,
    body: ConsentIn,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> ConsentOut:
    return service.set_consent(db, access, provider, session_id, body)


# --- Provider webhooks ----------------------------------------------------------------------


@webhook_router.post(
    "/livekit", response_model=WebhookAck, responses=error_responses(401, 413, 415, 503)
)
async def livekit_webhook(
    request: Request,
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
) -> WebhookAck:
    if provider is None:
        raise unavailable()
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype not in ("application/webhook+json", "application/json"):
        raise AppError(415, "unsupported_media_type", "Expected application/webhook+json")
    if not authorization:
        raise AppError(401, "invalid_webhook", "Webhook signature is not valid")
    limit = settings.livekit_webhook_max_body_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise AppError(413, "payload_too_large", "Webhook body is too large")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise AppError(413, "payload_too_large", "Webhook body is too large")
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(_process_webhook, provider, bytes(body), authorization)


def _process_webhook(provider: LiveProvider, body: bytes, authorization: str) -> WebhookAck:
    from school_api.db.session import get_sessionmaker

    db = get_sessionmaker()()
    try:
        ack = service.receive_webhook(db, provider, body, authorization)
        db.commit()
        return ack
    except AppError:
        db.commit()  # keeps the audit record of a rejected webhook
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# --- Private messages: safeguarding review ---------------------------------------------------


@router.get(S + "/{session_id}/private-messages", response_model=list[MessageOut])
def review_private_messages(
    school_id: uuid.UUID,
    session_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> list[MessageOut]:
    return service.private_messages_for_review(db, access, school_id, session_id)


# --- Files shared in class -------------------------------------------------------------------


@router.get(M + "/files", response_model=list[LiveFileOut])
def list_files(
    session_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[LiveFileOut]:
    return live_files.list_files(db, access, session_id)


@router.post(
    M + "/files",
    response_model=LiveFileOut,
    status_code=201,
    responses=error_responses(402, 413, 415),
)
def upload_file(
    session_id: uuid.UUID,
    file: UploadFile = File(),
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> LiveFileOut:
    return live_files.upload(db, access, provider, settings, session_id, file.file, file.filename)


@router.post(M + "/files/{file_id}/link", response_model=LiveFileLink)
def file_link(
    session_id: uuid.UUID,
    file_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> LiveFileLink:
    return live_files.link(db, access, settings, session_id, file_id)


@router.delete(M + "/files/{file_id}", status_code=204)
def delete_file(
    session_id: uuid.UUID,
    file_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> Response:
    live_files.delete(db, access, provider, session_id, file_id)
    return Response(status_code=204)


# --- Guests: moderator side ------------------------------------------------------------------


@router.get(M + "/guest-invites", response_model=list[GuestInviteOut])
def list_guest_invites(
    session_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[GuestInviteOut]:
    return guests.list_invites(db, access, session_id)


@router.post(M + "/guest-invites", response_model=GuestInviteCreated, status_code=201)
def create_guest_invite(
    session_id: uuid.UUID,
    body: GuestInviteIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> GuestInviteCreated:
    return guests.create_invite(db, access, session_id, body)


@router.post(M + "/guest-invites/{invite_id}/revoke", response_model=GuestInviteOut)
def revoke_guest_invite(
    session_id: uuid.UUID,
    invite_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> GuestInviteOut:
    return guests.revoke_invite(db, access, session_id, invite_id)


@router.get(M + "/guests", response_model=list[GuestOut])
def list_guests(
    session_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[GuestOut]:
    return guests.list_guests(db, access, session_id)


@router.post(M + "/guests/{guest_id}/decision", response_model=GuestOut)
def decide_guest(
    session_id: uuid.UUID,
    guest_id: uuid.UUID,
    body: GuestDecision,
    access: TenantAccess = Depends(TENANT_READ),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> GuestOut:
    return guests.decide(db, access, provider, session_id, guest_id, body)


# --- Guests: their own side (no account) -----------------------------------------------------

GUEST_TOKEN = Header(default=None, alias="X-Live-Guest-Token", include_in_schema=True)


def _guest_limit(request: Request, settings: Settings) -> None:
    ip = request.client.host if request.client else "unknown"
    key = "rl:live:guest:" + hashlib.sha256(ip.encode()).hexdigest()[:32]
    try:
        pipe = get_redis().pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, 3600, nx=True)
        pipe.ttl(key)
        count, _, ttl = pipe.execute()
    except RedisError:
        logger.warning("live_guest_limiter_unavailable")
        raise AppError(503, "service_unavailable", "Please try again in a moment") from None
    if int(count) > settings.live_guest_requests_per_hour:
        raise AppError(
            429,
            "too_many_requests",
            "Too many requests from this address",
            headers={"Retry-After": str(max(int(ttl), 1))},
        )


@guest_router.post("/requests", response_model=GuestRequested, status_code=201)
def guest_request(
    body: GuestRequestIn,
    request: Request,
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> GuestRequested:
    _guest_limit(request, settings)
    return guests.request_entry(db, provider, body)


@guest_router.get("/me", response_model=GuestStatusOut)
def guest_status(token: str | None = GUEST_TOKEN, db: Session = DB) -> GuestStatusOut:
    return guests.my_status(db, token)


@guest_router.post("/join", response_model=GuestJoinOut)
def guest_join(
    token: str | None = GUEST_TOKEN,
    settings: Settings = Depends(get_settings),
    provider: LiveProvider | None = Provider,
    db: Session = DB,
) -> GuestJoinOut:
    return guests.join(db, provider, settings, token)
