import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.authz import platform_permissions
from school_api.core.config import Settings
from school_api.core.security import (
    hash_password,
    hash_refresh_secret,
    needs_rehash,
    new_refresh_secret,
    refresh_secret_matches,
    verify_password,
)
from school_api.db.context import set_user
from school_api.modules.identity.models import AuthSession, User
from school_api.modules.identity.schemas import Locale, MembershipOut, Theme, UserOut
from school_api.modules.tenancy.models import Membership, Tenant


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = find_user_by_email(db, email)
    ok = verify_password(user.password_hash if user else None, password)
    if not ok or user is None or not user.is_active:
        return None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


@dataclass(frozen=True)
class IssuedSession:
    session: AuthSession
    refresh_token: str
    recovered: bool = False


def _token(session_id: uuid.UUID, secret: str) -> str:
    return f"{session_id}.{secret}"


def create_session(
    db: Session,
    settings: Settings,
    user: User,
    user_agent: str | None,
    amr: str = "pwd",
    client: str = "web",
) -> IssuedSession:
    secret = new_refresh_secret()
    now = datetime.now(UTC)
    session = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        refresh_token_hash=hash_refresh_secret(secret),
        expires_at=now + timedelta(seconds=settings.refresh_token_ttl_seconds),
        last_used_at=now,
        user_agent=(user_agent or "")[:256] or None,
        amr=amr,
        client=client,
    )
    db.add(session)
    db.flush()
    return IssuedSession(session, _token(session.id, secret))


class RefreshError(Exception):
    def __init__(self, reason: str, session: AuthSession | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.session = session


def rotate_session(
    db: Session,
    refresh_token: str,
    race_grace_seconds: int = 0,
    client: str = "web",
    recover: bool = False,
) -> IssuedSession:
    """Rotate a refresh token. Presenting a superseded token revokes the whole session,
    except the token superseded by the latest rotation within `race_grace_seconds`: that is
    a concurrent refresh from another tab, answered with "superseded" (retry, nothing issued).

    With `recover`, that same just-superseded token is rotated instead. The client asks for
    this only after its retry still sent the old token, which means the response carrying the
    new one never reached it (the page was reloaded or closed while the refresh was in flight).
    The token it was never given stays usable within the grace, as the previous one. Only one
    recovery in a row is allowed: a second is treated as reuse and revokes the session."""
    raw_id, _, secret = refresh_token.partition(".")
    try:
        session_id = uuid.UUID(raw_id)
    except ValueError:
        raise RefreshError("malformed") from None
    if not secret:
        raise RefreshError("malformed")
    session = db.get(AuthSession, session_id, with_for_update=True)
    now = datetime.now(UTC)
    if session is None:
        raise RefreshError("unknown_session")
    if session.revoked_at is not None:
        raise RefreshError("revoked", session)
    if session.client != client:
        # A web cookie presented to the native path or the other way round: never valid.
        raise RefreshError("wrong_client", session)
    if session.expires_at <= now:
        raise RefreshError("expired", session)
    recovered = False
    if not refresh_secret_matches(secret, session.refresh_token_hash):
        if (
            session.previous_refresh_token_hash is not None
            and session.rotated_at is not None
            and now - session.rotated_at <= timedelta(seconds=race_grace_seconds)
            and refresh_secret_matches(secret, session.previous_refresh_token_hash)
        ):
            if not recover:
                raise RefreshError("superseded", session)
            if session.last_rotation_recovered:
                # Two recoveries in a row: two holders are trading the session.
                session.revoked_at = now
                session.revoked_reason = "refresh_reuse_detected"
                raise RefreshError("reuse_detected", session)
            recovered = True
        else:
            session.revoked_at = now
            session.revoked_reason = "refresh_reuse_detected"
            raise RefreshError("reuse_detected", session)
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        session.revoked_at = now
        session.revoked_reason = "user_inactive"
        raise RefreshError("user_inactive", session)
    new_secret = new_refresh_secret()
    session.previous_refresh_token_hash = session.refresh_token_hash
    session.rotated_at = now
    session.last_rotation_recovered = recovered
    session.refresh_token_hash = hash_refresh_secret(new_secret)
    session.rotation_counter += 1
    session.last_used_at = now
    return IssuedSession(session, _token(session.id, new_secret), recovered)


def revoke_session(session: AuthSession, reason: str) -> None:
    if session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        session.revoked_reason = reason


def revoke_other_sessions(db: Session, user_id: uuid.UUID, keep: uuid.UUID) -> int:
    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.id != keep,
        )
    ).all()
    for session in sessions:
        revoke_session(session, "password_changed")
    return len(sessions)


def active_memberships(db: Session, user_id: uuid.UUID) -> list[tuple[Membership, Tenant]]:
    rows = db.execute(
        select(Membership, Tenant)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(
            Membership.user_id == user_id, Membership.status == "active", Tenant.status == "active"
        )
        .order_by(Tenant.name, Membership.role)
    ).all()
    return [(m, t) for m, t in rows]


def user_out(db: Session, user: User) -> UserOut:
    set_user(db, user.id)  # RLS: let this transaction see the user's own memberships
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        phone=user.phone,
        platform_role=user.platform_role,
        permissions=sorted(p.value for p in platform_permissions(user.platform_role)),
        memberships=[
            MembershipOut(
                tenant_id=t.id,
                tenant_name=t.name,
                tenant_slug=t.slug,
                role=m.role,
                school_id=m.school_id,
            )
            for m, t in active_memberships(db, user.id)
        ],
        mfa_enabled=user.mfa_enabled_at is not None,
        must_change_password=user.must_change_password,
        locale=cast(Locale, user.locale),
        theme=cast(Theme, user.theme),
    )
