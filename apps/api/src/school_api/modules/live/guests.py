"""Guests in a live class (REM-008, D-102): people without an account, such as a guest
speaker or a parent at an open lesson.

Child protection first:
- Off unless a moderator turns `guests_allowed` on for the session.
- A moderator makes an invite link (it expires, has a use limit, can be revoked). Only a hash
  of its secret is stored, and the link alone admits nobody: whoever opens it gives a name
  and waits until a moderator admits them by that name.
- An admitted guest gets audio and video in the main room only: no chat, files, whiteboard,
  polls, roster or names of students. Everyone in the class sees that a guest is present.
- A guest's credential is a random secret for this one class (only its hash is stored), sent
  as X-Live-Guest-Token. Turning guests off, removing a guest or ending the class puts every
  guest out; a removed guest's still-valid media token is refused at the next webhook.
- Every request, admission, refusal and removal is in the audit log.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError, not_found
from school_api.db.context import set_tenant
from school_api.modules.audit import service as audit
from school_api.modules.live import attendance as att
from school_api.modules.live.models import LiveGuest, LiveGuestInvite, LiveRoom, LiveSession
from school_api.modules.live.provider import (
    CAMERA,
    MICROPHONE,
    LiveProvider,
    ProviderError,
    ProviderEvent,
    unavailable,
)
from school_api.modules.live.schemas import (
    GuestDecision,
    GuestInviteCreated,
    GuestInviteIn,
    GuestInviteOut,
    GuestJoinOut,
    GuestOut,
    GuestRequested,
    GuestRequestIn,
    GuestStatusOut,
)
from school_api.modules.live.service import (
    Member,
    _after_commit,
    conflict,
    member,
    now,
    signal,
)
from school_api.modules.tenancy.deps import TenantAccess

IDENTITY_PREFIX = "guest-"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token(tenant_id: uuid.UUID) -> str:
    # The tenant comes first so a public request can set the row-level-security tenant
    # before it looks anything up; the secret part is 256 random bits.
    return f"{tenant_id.hex}.{secrets.token_urlsafe(32)}"


def _tenant_of(token: str) -> uuid.UUID | None:
    head, _, rest = token.partition(".")
    if not rest:
        return None
    try:
        return uuid.UUID(hex=head)
    except ValueError:
        return None


def identity(guest_id: uuid.UUID) -> str:
    return f"{IDENTITY_PREFIX}{guest_id}"


def _audit(
    db: Session, action: str, s: LiveSession, target: uuid.UUID, actor: uuid.UUID | None, **kw: str
) -> None:
    audit.record(
        db,
        action,
        "success",
        actor_user_id=actor,
        tenant_id=s.tenant_id,
        target_type="live_guest" if action != "live.guest_invite_created" else "live_guest_invite",
        target_id=target,
        details={"session_id": str(s.id), **kw},
    )


# --- Moderator side -------------------------------------------------------------------------


def _moderating(db: Session, access: TenantAccess, session_id: uuid.UUID) -> Member:
    m = member(db, access, session_id, lock=True)
    m.moderator()
    return m


def _open_for_guests(s: LiveSession) -> None:
    if s.status in ("ended", "cancelled"):
        raise conflict("live_session_closed", "This live class is over")
    if not s.guests_allowed:
        raise conflict("live_guests_disabled", "Guests are not allowed in this class")


def invite_out(i: LiveGuestInvite) -> GuestInviteOut:
    return GuestInviteOut(
        id=i.id,
        label=i.label,
        expires_at=i.expires_at,
        max_uses=i.max_uses,
        uses=i.uses,
        revoked=i.revoked_at is not None,
        created_at=i.created_at,
    )


def create_invite(
    db: Session, access: TenantAccess, session_id: uuid.UUID, body: GuestInviteIn
) -> GuestInviteCreated:
    m = _moderating(db, access, session_id)
    s = m.session
    _open_for_guests(s)
    token = _new_token(s.tenant_id)
    # Never past two hours after the class should end, or after now for a class that runs late
    # (ending the class revokes every link anyway).
    at = now()
    expires = min(
        at + timedelta(minutes=body.expires_in_minutes),
        max(s.scheduled_end_at, at) + timedelta(hours=2),
    )
    row = LiveGuestInvite(
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        label=body.label,
        token_hash=_hash(token),
        expires_at=expires,
        max_uses=body.max_uses,
        created_by_user_id=m.user_id,
    )
    db.add(row)
    db.flush()
    _audit(db, "live.guest_invite_created", s, row.id, m.user_id, max_uses=str(body.max_uses))
    return GuestInviteCreated(**invite_out(row).model_dump(), token=token)


def list_invites(db: Session, access: TenantAccess, session_id: uuid.UUID) -> list[GuestInviteOut]:
    m = member(db, access, session_id)
    m.moderator()
    rows = db.scalars(
        select(LiveGuestInvite)
        .where(LiveGuestInvite.session_id == m.session.id)
        .order_by(LiveGuestInvite.created_at)
    )
    return [invite_out(r) for r in rows]


def revoke_invite(
    db: Session, access: TenantAccess, session_id: uuid.UUID, invite_id: uuid.UUID
) -> GuestInviteOut:
    m = _moderating(db, access, session_id)
    row = db.scalar(
        select(LiveGuestInvite).where(
            LiveGuestInvite.id == invite_id, LiveGuestInvite.session_id == m.session.id
        )
    )
    if row is None:
        raise not_found("invite")
    if row.revoked_at is None:
        row.revoked_at = now()
        audit.record(
            db,
            "live.guest_invite_revoked",
            "success",
            actor_user_id=m.user_id,
            tenant_id=row.tenant_id,
            target_type="live_guest_invite",
            target_id=row.id,
            details={"session_id": str(m.session.id)},
        )
    return invite_out(row)


def guest_outs(db: Session, s: LiveSession, *, moderator: bool) -> list[GuestOut]:
    stmt = select(LiveGuest).where(LiveGuest.session_id == s.id)
    if not moderator:
        stmt = stmt.where(LiveGuest.status == "admitted")
    else:
        stmt = stmt.where(LiveGuest.status.in_(("waiting", "admitted")))
    rows = list(db.scalars(stmt.order_by(LiveGuest.created_at)))
    labels = {
        i.id: i.label
        for i in db.scalars(
            select(LiveGuestInvite).where(LiveGuestInvite.id.in_({r.invite_id for r in rows}))
        )
    }
    return [
        GuestOut(
            id=r.id,
            display_name=r.display_name,
            status=r.status,
            invite_label=labels.get(r.invite_id, "") if moderator else "",
            connected=r.connected,
            can_unmute=r.can_unmute,
            can_video=r.can_video,
            created_at=r.created_at,
            decided_at=r.decided_at,
        )
        for r in rows
    ]


def list_guests(db: Session, access: TenantAccess, session_id: uuid.UUID) -> list[GuestOut]:
    m = member(db, access, session_id)
    m.moderator()
    return guest_outs(db, m.session, moderator=True)


def _main_room(db: Session, s: LiveSession) -> LiveRoom | None:
    return db.scalar(select(LiveRoom).where(LiveRoom.session_id == s.id, LiveRoom.kind == "main"))


def _put_out(db: Session, provider: LiveProvider | None, s: LiveSession, g: LiveGuest) -> None:
    room = _main_room(db, s)
    if provider is None or room is None:
        return
    name, who = room.room_name, identity(g.id)
    _after_commit(db, lambda: provider.remove_participant(name, who))


def decide(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    guest_id: uuid.UUID,
    body: GuestDecision,
) -> GuestOut:
    m = _moderating(db, access, session_id)
    s = m.session
    g = db.scalar(
        select(LiveGuest)
        .where(LiveGuest.id == guest_id, LiveGuest.session_id == s.id)
        .with_for_update()
    )
    if g is None:
        raise not_found("guest")
    if body.decision == "admit":
        _open_for_guests(s)
        if g.status not in ("waiting", "admitted"):
            raise conflict("live_guest_closed", "This guest was refused or removed")
        g.status = "admitted"
        g.can_unmute, g.can_video = body.can_unmute, body.can_video
    elif body.decision == "deny":
        if g.status != "waiting":
            raise conflict("live_guest_closed", "Only a waiting guest can be refused")
        g.status = "denied"
    else:
        if g.status not in ("waiting", "admitted"):
            raise conflict("live_guest_closed", "This guest is not in the class")
        g.status = "removed"
        _put_out(db, provider, s, g)
    g.decided_at = g.decided_at or now()
    g.decided_by_user_id = m.user_id
    action = {"admit": "admitted", "deny": "denied", "remove": "removed"}[body.decision]
    _audit(db, f"live.guest_{action}", s, g.id, m.user_id)
    signal(db, provider, s, "guests")
    return _one(db, g)


def _one(db: Session, g: LiveGuest) -> GuestOut:
    inv = db.scalar(select(LiveGuestInvite).where(LiveGuestInvite.id == g.invite_id))
    return GuestOut(
        id=g.id,
        display_name=g.display_name,
        status=g.status,
        invite_label=inv.label if inv else "",
        connected=g.connected,
        can_unmute=g.can_unmute,
        can_video=g.can_video,
        created_at=g.created_at,
        decided_at=g.decided_at,
    )


def close_doors(
    db: Session, provider: LiveProvider | None, s: LiveSession, by_user_id: uuid.UUID | None
) -> int:
    """Guests were turned off or the class ended: refuse the waiting, put out the admitted,
    and revoke every link."""
    rows = list(
        db.scalars(
            select(LiveGuest).where(
                LiveGuest.session_id == s.id, LiveGuest.status.in_(("waiting", "admitted"))
            )
        )
    )
    for g in rows:
        if g.status == "admitted":
            _put_out(db, provider, s, g)
        g.status = "removed" if g.status == "admitted" else "denied"
        g.decided_at = g.decided_at or now()
        g.decided_by_user_id = g.decided_by_user_id or by_user_id
        g.connected = False
    db.execute(
        update(LiveGuestInvite)
        .where(LiveGuestInvite.session_id == s.id, LiveGuestInvite.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    if rows:
        audit.record(
            db,
            "live.guests_closed",
            "success",
            actor_user_id=by_user_id,
            tenant_id=s.tenant_id,
            target_type="live_session",
            target_id=s.id,
            details={"guests": len(rows)},
        )
    return len(rows)


# --- Guest side (no account) ----------------------------------------------------------------


def _session_of(db: Session, session_id: uuid.UUID) -> LiveSession:
    s = db.scalar(select(LiveSession).where(LiveSession.id == session_id))
    if s is None:  # pragma: no cover - guarded by the foreign key
        raise not_found("live session")
    return s


def _status(db: Session, g: LiveGuest) -> GuestStatusOut:
    s = _session_of(db, g.session_id)
    return GuestStatusOut(
        guest_id=g.id,
        status=g.status,
        session_title=s.title,
        session_status=s.status,
        display_name=g.display_name,
    )


def request_entry(
    db: Session, provider: LiveProvider | None, body: GuestRequestIn
) -> GuestRequested:
    tenant_id = _tenant_of(body.invite_token)
    if tenant_id is None:
        raise not_found("invite")
    set_tenant(db, tenant_id)
    inv = db.scalar(
        select(LiveGuestInvite)
        .where(LiveGuestInvite.token_hash == _hash(body.invite_token))
        .with_for_update()
    )
    # One answer for every unusable link, so a guess learns nothing.
    if (
        inv is None
        or inv.revoked_at is not None
        or inv.expires_at <= now()
        or inv.uses >= inv.max_uses
    ):
        raise not_found("invite")
    s = _session_of(db, inv.session_id)
    if s.status in ("ended", "cancelled") or not s.guests_allowed:
        raise not_found("invite")
    secret = _new_token(tenant_id)
    inv.uses += 1
    g = LiveGuest(
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        invite_id=inv.id,
        display_name=body.display_name,
        secret_hash=_hash(secret),
    )
    db.add(g)
    db.flush()
    _audit(db, "live.guest_requested", s, g.id, None, invite_id=str(inv.id))
    signal(db, provider, s, "guests")
    return GuestRequested(**_status(db, g).model_dump(), guest_token=secret)


def guest_from_token(db: Session, token: str | None) -> LiveGuest:
    if not token or len(token) > 200:
        raise AppError(401, "unauthorized", "Guest credential required")
    tenant_id = _tenant_of(token)
    if tenant_id is None:
        raise AppError(401, "unauthorized", "Guest credential required")
    set_tenant(db, tenant_id)
    g = db.scalar(select(LiveGuest).where(LiveGuest.secret_hash == _hash(token)))
    if g is None:
        raise AppError(401, "unauthorized", "Guest credential required")
    return g


def my_status(db: Session, token: str | None) -> GuestStatusOut:
    return _status(db, guest_from_token(db, token))


def sources_of(s: LiveSession, g: LiveGuest) -> list[str]:
    out = []
    if g.can_unmute:
        out.append(MICROPHONE)
    if g.can_video:
        out.append(CAMERA)
    return out


def join(
    db: Session, provider: LiveProvider | None, settings: Settings, token: str | None
) -> GuestJoinOut:
    g = guest_from_token(db, token)
    s = _session_of(db, g.session_id)
    if g.status != "admitted":
        raise AppError(403, "live_guest_not_admitted", "A teacher has not admitted you yet")
    if s.status != "live":
        raise conflict("live_not_started", "The teacher has not started the class yet")
    if provider is None:
        raise unavailable()
    room = _main_room(db, s)
    if room is None:
        raise not_found("live room")
    sources = sources_of(s, g)
    try:
        # As for members: the server may have dropped the room while the class was empty.
        provider.ensure_room(room.room_name, max_participants=s.max_participants)
        lk_token, expires = provider.issue_token(
            room=room.room_name,
            identity=identity(g.id),
            name="",
            sources=sources,
            ttl_seconds=settings.livekit_token_ttl_seconds,
        )
    except ProviderError:
        raise unavailable() from None
    _audit(db, "live.guest_token_issued", s, g.id, None)
    return GuestJoinOut(
        url=provider.public_url(),
        token=lk_token,
        expires_at=expires,
        identity=identity(g.id),
        sources=sources,
    )


def on_presence(
    db: Session, provider: LiveProvider, s: LiveSession, room: LiveRoom, ev: ProviderEvent
) -> None:
    """A webhook about a "guest-…" identity. Anyone not admitted is put out."""
    raw = (ev.identity or "")[len(IDENTITY_PREFIX) :]
    gid = att.identity_uuid(raw)
    g = (
        db.scalar(select(LiveGuest).where(LiveGuest.id == gid, LiveGuest.session_id == s.id))
        if gid
        else None
    )
    if ev.kind == att.JOIN and (g is None or g.status != "admitted" or room.kind != "main"):
        who = ev.identity or ""
        _after_commit(db, lambda: provider.remove_participant(ev.room, who))
        audit.record(
            db,
            "live.intruder_removed",
            "failure",
            tenant_id=s.tenant_id,
            target_type="live_session",
            target_id=s.id,
            details={"room_kind": room.kind, "known": g is not None, "guest": True},
        )
        return
    if g is None:
        return
    if ev.kind == att.JOIN:
        g.connected = True
        g.join_count += 1
        g.first_joined_at = g.first_joined_at or ev.occurred_at
    elif ev.kind in att.LEAVES or ev.kind == att.ROOM_FINISHED:
        g.connected = False
        g.last_left_at = ev.occurred_at
    signal(db, provider, s, "guests")
