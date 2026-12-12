"""Password reset by an e-mailed one-time link (REM-014, D-108).

`request` answers the same way whether or not the address belongs to an account, and the
e-mail is sent after the response, so neither the answer nor its timing tells an attacker
which addresses exist. The link carries a random token in the URL fragment (never sent to a
server, so it is not in proxy logs or a Referer); only its SHA-256 is stored. A link works
once, for SCHOOL_PASSWORD_RESET_TTL_MINUTES. Using it sets the new password, clears a
temporary-password flag and signs out every session. Two-step sign-in (TOTP) stays on: a
reset never removes the second factor.
"""

import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from redis.exceptions import RedisError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError
from school_api.core.redis import get_redis
from school_api.core.security import hash_password, verify_password
from school_api.modules.audit import service as audit
from school_api.modules.identity import service
from school_api.modules.identity.models import AuthSession, PasswordResetToken, User
from school_api.modules.notifications import channels as ch

logger = logging.getLogger(__name__)

_TEXT = {
    "fa": (
        "بازیابی رمز عبور",
        "سلام {name}،\n\nدرخواستی برای تعیین رمز عبور تازه برای حساب شما رسید. "
        "برای تعیین رمز تازه این پیوند را باز کنید؛ "
        "پیوند تا {minutes} دقیقه و فقط یک بار کار می‌کند:\n\n"
        "{link}\n\nاگر این درخواست از شما نبوده است، این پیام را نادیده بگیرید؛ رمز فعلی شما "
        "تغییر نمی‌کند.",
    ),
    "en": (
        "Reset your password",
        "Hello {name},\n\nWe received a request to set a new password for your account. "
        "Open this link to choose one; it works once, for {minutes} minutes:\n\n{link}\n\n"
        "If you did not ask for this, ignore this message; your password stays the same.",
    ),
}


def _now() -> datetime:
    return datetime.now(UTC)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def available(settings: Settings) -> bool:
    return bool(
        settings.password_reset_enabled and settings.email_configured and settings.public_web_url
    )


def _limit(settings: Settings, email: str, ip: str) -> None:
    keys = (
        (
            "rl:pwreset:acct:" + hashlib.sha256(email.encode()).hexdigest()[:32],
            settings.password_reset_per_account_per_hour,
        ),
        (
            "rl:pwreset:ip:" + hashlib.sha256(ip.encode()).hexdigest()[:32],
            settings.password_reset_per_ip_per_hour,
        ),
    )
    try:
        pipe = get_redis().pipeline(transaction=True)
        for key, _ in keys:
            pipe.incr(key)
            pipe.expire(key, 3600, nx=True)
            pipe.ttl(key)
        out = pipe.execute()
    except RedisError:
        logger.error("password_reset_limiter_unavailable")
        raise AppError(503, "service_unavailable", "Please try again in a moment") from None
    for i, (_, cap) in enumerate(keys):
        count, ttl = int(out[i * 3]), int(out[i * 3 + 2])
        if count > cap:
            raise AppError(
                429,
                "too_many_requests",
                "Too many reset requests; try again later",
                headers={"Retry-After": str(max(ttl, 1))},
            )


def end_open(db: Session, user_id: uuid.UUID, reason: str) -> None:
    """End every unused link of the user (a newer link, or the password was changed)."""
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
        .values(used_at=_now(), ended_reason=reason)
    )


def request(db: Session, settings: Settings, email: str, ip: str) -> ch.Email | None:
    """Create a link for an active account; the caller sends the returned e-mail later."""
    if not available(settings):
        raise AppError(
            503, "password_reset_unavailable", "Password reset by e-mail is not set up here"
        )
    email = service.normalize_email(email)
    _limit(settings, email, ip)
    user = service.find_user_by_email(db, email)
    if user is None or not user.is_active:
        return None
    end_open(db, user.id, "replaced")
    token = secrets.token_urlsafe(32)
    minutes = settings.password_reset_ttl_minutes
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=_now() + timedelta(minutes=minutes),
        )
    )
    audit.record(db, "auth.password_reset_requested", "success", actor_user_id=user.id)
    db.flush()
    subject, body = _TEXT.get(user.locale, _TEXT["fa"])
    base = (settings.public_web_url or "").rstrip("/")
    link = f"{base}/reset-password#token={token}"
    return ch.Email(
        to=user.email,
        subject=subject,
        text=body.format(name=user.display_name, minutes=minutes, link=link),
    )


def send(settings: Settings, msg: ch.Email) -> None:
    """Send after the response. A failure is logged without the address or the link."""
    try:
        email_sender_factory(settings).send(msg)
    except ch.SendError as e:
        logger.warning("password_reset_email_failed", extra={"code": str(e)})


email_sender_factory = ch.SmtpSender


def confirm(db: Session, token: str, new_password: str) -> User:
    """Set the new password with a valid link; any other link is refused the same way."""
    row = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash(token))
        .with_for_update()
    )
    user = db.get(User, row.user_id, with_for_update=True) if row is not None else None
    if row is None or user is None or row.used_at is not None or row.expires_at <= _now():
        audit.record(
            db,
            "auth.password_reset",
            "failure",
            actor_user_id=user.id if user else None,
            details={"reason": "used" if row and row.used_at else "invalid_or_expired"},
        )
        db.commit()  # keep the audit row though the request fails
        raise AppError(
            400, "reset_link_invalid", "This link is not valid any more; ask for a new one"
        )
    if not user.is_active:
        raise AppError(400, "reset_link_invalid", "This link is not valid any more")
    if verify_password(user.password_hash, new_password):
        raise AppError(422, "password_unchanged", "Choose a password you have not used here")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    row.used_at, row.ended_reason = _now(), "used"
    end_open(db, user.id, "replaced")
    signed_out = 0
    for s in db.scalars(
        select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
    ).all():
        service.revoke_session(s, "password_reset")
        signed_out += 1
    audit.record(
        db,
        "auth.password_reset",
        "success",
        actor_user_id=user.id,
        details={"sessions_signed_out": signed_out},
    )
    db.flush()
    return user
