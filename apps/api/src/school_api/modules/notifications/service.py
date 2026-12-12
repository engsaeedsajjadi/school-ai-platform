"""Notification engine (phase 8, ADR-0020).

`notify()` is the one entry point for every event: it writes the in-app notification of each
recipient (idempotent by dedup key), then a delivery row per outside channel the recipient
keeps on and the platform has configured, each sent by a job on the PostgreSQL queue.

A delivery job re-reads everything at send time (the recipient's preference, their address,
the rate limit), so an opt-out or a removed phone number takes effect for queued messages too.
Retries are the delivery's own: a transient failure re-queues it with exponential backoff
until `notify_max_attempts`; a permanent one fails it at once. The job itself never fails.
"""

import hashlib
import hmac
import html
import logging
import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from school_api.core import crypto
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, not_found
from school_api.modules.branding import service as branding
from school_api.modules.branding.schemas import BrandingOut
from school_api.modules.identity.models import User
from school_api.modules.jobs import service as jobs
from school_api.modules.notifications import channels as ch
from school_api.modules.notifications import texts
from school_api.modules.notifications.models import (
    CATEGORIES,
    CHANNELS,
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationTemplate,
    PushDevice,
    PushSubscription,
)

logger = logging.getLogger("school_api.notifications")

DELIVER = "notifications.deliver"
BACKOFF = timedelta(seconds=30)

# Which outside channels a category uses unless the recipient turns them off. In-app is
# always written (it can be hidden, not prevented). SMS costs money per message, so it is on
# only where a parent most needs to know the same day.
DEFAULTS: dict[str, frozenset[str]] = {
    "assignment_new": frozenset({"push"}),
    "assignment_due_soon": frozenset({"push"}),
    "grade_recorded": frozenset({"push", "email"}),
    "attendance_absent": frozenset({"push", "email", "sms"}),
    "attendance_late": frozenset({"push", "sms"}),
    "exam_new": frozenset({"push"}),
    "exam_results": frozenset({"push", "email"}),
    "live_new": frozenset({"push"}),
    "live_changed": frozenset({"push", "sms"}),
    "message": frozenset({"push", "email"}),
    "conversation": frozenset({"push", "email"}),
    "academic_alert": frozenset({"push", "email"}),
    "weekly_report": frozenset({"email"}),
    "guardian_link": frozenset({"push", "email"}),
    "review_due": frozenset({"push"}),
}
if set(DEFAULTS) != set(CATEGORIES):  # pragma: no cover - a category added without a default
    raise RuntimeError("every notification category needs default channels")


def now() -> datetime:
    return datetime.now(UTC)


# --- Recipients and preferences -------------------------------------------------------


@dataclass(frozen=True)
class Recipient:
    """`about` names the student a guardian is told about (empty for the student)."""

    user_id: uuid.UUID
    about: str = ""
    student_user_id: uuid.UUID | None = None


def preferences(
    db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> dict[tuple[str, str], bool]:
    rows = db.scalars(
        select(NotificationPreference).where(
            NotificationPreference.tenant_id == tenant_id,
            NotificationPreference.user_id == user_id,
        )
    ).all()
    return {(r.category, r.channel): r.enabled for r in rows}


def channel_on(prefs: dict[tuple[str, str], bool], category: str, channel: str) -> bool:
    if (category, channel) in prefs:
        return prefs[(category, channel)]
    if channel == "in_app":
        return True
    return channel in DEFAULTS[category]


def configured(settings: Settings, channel: str) -> bool:
    return {
        "email": settings.email_configured,
        "sms": settings.sms_configured,
        "push": settings.push_configured or settings.fcm_configured,
    }[channel]


def _template(db: Session, tenant_id: uuid.UUID, category: str, locale: str) -> tuple[str, str]:
    row = db.scalar(
        select(NotificationTemplate).where(
            NotificationTemplate.tenant_id == tenant_id,
            NotificationTemplate.category == category,
            NotificationTemplate.locale == locale,
        )
    )
    if row is not None:
        return row.title, row.body
    return texts.TEXTS[category].get(locale) or texts.TEXTS[category]["fa"]


# --- notify ---------------------------------------------------------------------------------


def notify(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    category: str,
    recipients: Iterable[Recipient],
    params: Any,
    school_id: uuid.UUID | None = None,
    link: str | None = None,
    dedup_key: str | None = None,
    urgent: bool = False,
    settings: Settings | None = None,
) -> list[uuid.UUID]:
    """Write the notifications of one event and queue their outside deliveries.

    `params` is a dict, or a callable(locale) -> dict for texts that differ by language
    (dates, numbers). Returns the ids of the notifications created now (a recipient who
    already had this dedup key gets nothing new)."""
    if category not in CATEGORIES:
        raise ValueError(f"unknown category {category}")
    if link is not None and (not link.startswith("/") or link.startswith("//")):
        raise ValueError("notification links are app paths")
    settings = settings or get_settings()
    people = list(recipients)
    seen: set[uuid.UUID] = set()
    created: list[uuid.UUID] = []
    users = {
        u.id: u for u in db.scalars(select(User).where(User.id.in_([r.user_id for r in people])))
    }
    for r in people:
        user = users.get(r.user_id)
        if user is None or not user.is_active or r.user_id in seen:
            continue
        seen.add(r.user_id)
        locale = user.locale if user.locale in ("fa", "en") else "fa"
        base = params(locale) if callable(params) else dict(params)
        base["about"] = f"({r.about})" if r.about else ""
        base.setdefault("student", r.about)
        title, body = texts.render(*_template(db, tenant_id, category, locale), base)
        data: dict[str, Any] = {"urgent": True} if urgent else {}
        if r.student_user_id is not None:
            data["student_user_id"] = str(r.student_user_id)
        stmt = (
            pg_insert(Notification)
            .values(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                user_id=r.user_id,
                school_id=school_id,
                category=category,
                title=title,
                body=body,
                link=link,
                data=data,
                dedup_key=dedup_key,
            )
            .on_conflict_do_nothing(
                index_elements=["tenant_id", "user_id", "dedup_key"],
                index_where=Notification.dedup_key.isnot(None),
            )
            .returning(Notification.id)
        )
        nid = db.scalar(stmt)
        if nid is None:
            continue
        created.append(nid)
        prefs = preferences(db, tenant_id, r.user_id)
        if not channel_on(prefs, category, "in_app"):
            # Hidden from the inbox list, but kept: other channels still go out.
            db.execute(update(Notification).where(Notification.id == nid).values(read_at=now()))
        for channel in CHANNELS:
            if not configured(settings, channel) or not channel_on(prefs, category, channel):
                continue
            if channel == "sms" and not user.phone:
                continue
            d = NotificationDelivery(
                tenant_id=tenant_id,
                notification_id=nid,
                user_id=r.user_id,
                school_id=school_id,
                channel=channel,
                status="queued",
            )
            db.add(d)
            db.flush()
            jobs.enqueue(db, tenant_id, DELIVER, {"delivery_id": str(d.id)})
    return created


# --- Delivery (job) ---------------------------------------------------------------------


def _rate_limited(db: Session, settings: Settings, d: NotificationDelivery) -> bool:
    if d.channel == "sms":
        limit, window = settings.notify_sms_max_per_user_per_day, timedelta(days=1)
    elif d.channel == "email":
        limit, window = settings.notify_email_max_per_user_per_hour, timedelta(hours=1)
    else:
        return False
    sent = db.scalar(
        select(func.count())
        .select_from(NotificationDelivery)
        .where(
            NotificationDelivery.user_id == d.user_id,
            NotificationDelivery.channel == d.channel,
            NotificationDelivery.status == "sent",
            NotificationDelivery.sent_at > now() - window,
        )
    )
    return int(sent or 0) >= limit


def unsubscribe_token(
    settings: Settings, tenant_id: uuid.UUID, user_id: uuid.UUID, category: str
) -> str:
    msg = f"unsub|{tenant_id}|{user_id}|{category}".encode()
    mac = hmac.new(settings.jwt_secret.get_secret_value().encode(), msg, hashlib.sha256)
    return f"{tenant_id}.{user_id}.{category}.{mac.hexdigest()[:32]}"


def read_unsubscribe_token(settings: Settings, token: str) -> tuple[uuid.UUID, uuid.UUID, str]:
    try:
        t, u, category, _mac = token.split(".")
        tenant_id, user_id = uuid.UUID(t), uuid.UUID(u)
    except ValueError:
        raise AppError(400, "invalid_token", "This link is not valid") from None
    if category not in CATEGORIES or not hmac.compare_digest(
        unsubscribe_token(settings, tenant_id, user_id, category), token
    ):
        raise AppError(400, "invalid_token", "This link is not valid")
    return tenant_id, user_id, category


def _absolute(settings: Settings, link: str | None) -> str | None:
    if not link or not settings.public_web_url:
        return None
    return settings.public_web_url.rstrip("/") + link


def _branded_html(
    settings: Settings, brand: BrandingOut, n: Notification, url: str | None, lines: list[str]
) -> str:
    """A small, table-free HTML e-mail: the school's name, color and logo above the text.

    Everything that comes from people is escaped. The logo is linked only with an absolute
    public URL (mail clients cannot use a relative one) and has a text alternative.
    """
    e = html.escape
    color = brand.primary_color or "#0f766e"
    base = (settings.public_web_url or "").rstrip("/")
    logo = ""
    if brand.logo_url and base:
        logo = (
            f'<img src="{e(base + brand.logo_url)}" alt="{e(brand.display_name)}" '
            'height="40" style="height:40px;vertical-align:middle;margin-inline-end:8px">'
        )
    body = "".join(f"<p>{e(line)}</p>" for line in n.body.split("\n") if line.strip())
    link = f'<p><a href="{e(url)}" style="color:{color}">{e(url)}</a></p>' if url else ""
    footer = "<br>".join(e(x) for x in lines)
    return (
        '<!doctype html><html dir="auto"><body style="margin:0;font-family:Tahoma,sans-serif">'
        f'<div style="background:{color};color:{brand.on_primary or "#ffffff"};padding:12px 16px">'
        f"{logo}<strong>{e(brand.display_name)}</strong></div>"
        f'<div style="padding:16px"><h1 style="font-size:18px">{e(n.title)}</h1>{body}{link}'
        f'<hr><p style="color:#555;font-size:12px">{footer}</p></div></body></html>'
    )


def _email(
    settings: Settings, n: Notification, user: User, brand: BrandingOut | None = None
) -> ch.Email:
    url = _absolute(settings, n.link)
    unsub = None
    if settings.public_web_url:
        token = unsubscribe_token(settings, n.tenant_id, user.id, n.category)
        unsub = (
            f"{settings.public_web_url.rstrip('/')}/api/v1/notifications/unsubscribe?token={token}"
        )
    lines = [n.body]
    if url:
        lines += ["", url]
    footer = texts.phrase("email_footer", user.locale)
    lines += ["", "—", footer]
    if unsub:
        lines.append(unsub)
    page = _branded_html(settings, brand, n, url, [footer, unsub or ""]) if brand else None
    return ch.Email(
        to=user.email,
        subject=n.title,
        text="\n".join(lines),
        unsubscribe_url=unsub,
        html=page,
    )


def _sms_text(settings: Settings, n: Notification) -> str:
    text = f"{n.title}\n{n.body}"
    if len(text) > 300:
        text = text[:299] + "…"
    url = _absolute(settings, n.link)
    return f"{text}\n{url}" if url else text


def _push_targets(
    db: Session, settings: Settings, user_id: uuid.UUID, tenant_id: uuid.UUID
) -> list[tuple[PushSubscription, ch.PushTarget]]:
    out = []
    for sub in db.scalars(
        select(PushSubscription).where(
            PushSubscription.tenant_id == tenant_id,
            PushSubscription.user_id == user_id,
            PushSubscription.revoked_at.is_(None),
        )
    ):
        try:
            keys = crypto.decrypt(settings, sub.keys_encrypted, f"push:{sub.id}")
        except (ValueError, AppError):
            continue
        p256dh, _, auth = keys.partition(" ")
        out.append((sub, ch.PushTarget(sub.endpoint, p256dh, auth)))
    return out


def _push_devices(
    db: Session, settings: Settings, user_id: uuid.UUID, tenant_id: uuid.UUID
) -> list[tuple[PushDevice, str]]:
    out = []
    for device in db.scalars(
        select(PushDevice).where(
            PushDevice.tenant_id == tenant_id,
            PushDevice.user_id == user_id,
            PushDevice.revoked_at.is_(None),
        )
    ):
        try:
            out.append(
                (device, crypto.decrypt(settings, device.token_encrypted, f"fcm:{device.id}"))
            )
        except (ValueError, AppError):
            continue
    return out


# Swappable in tests that point a channel at a local server.
email_sender_factory = ch.SmtpSender
sms_sender_factory = ch.sms_sender
push_sender_factory = ch.WebPushSender
fcm_sender_factory = ch.FcmSender


def _send(
    db: Session, settings: Settings, d: NotificationDelivery, n: Notification, user: User
) -> ch.Sent:
    if d.channel == "email":
        brand = branding.for_message(db, settings, n.tenant_id, n.school_id)
        return email_sender_factory(settings).send(_email(settings, n, user, brand))
    if d.channel == "sms":
        if not user.phone:
            raise ch.PermanentSendError("no_address")
        sender = sms_sender_factory(settings)
        if sender is None:
            raise ch.PermanentSendError("channel_off")
        return sender.send(user.phone, _sms_text(settings, n))
    # One delivery row stands for every browser and phone of the recipient: it is sent when
    # at least one of them took the message.
    targets = _push_targets(db, settings, user.id, d.tenant_id) if settings.push_configured else []
    devices = _push_devices(db, settings, user.id, d.tenant_id) if settings.fcm_configured else []
    if not targets and not devices:
        raise ch.PermanentSendError("no_subscription")
    payload = {"id": str(n.id), "title": n.title, "body": n.body[:500], "link": n.link or "/"}
    urgent = bool(n.data.get("urgent"))
    ok: ch.Sent | None = None
    transient: ch.TransientSendError | None = None
    if targets:
        push = push_sender_factory(settings)
        for sub, target in targets:
            try:
                ok = push.send(target, payload, urgent=urgent)
                sub.last_success_at = now()
            except ch.PermanentSendError as exc:
                if exc.code in ("push_gone", "push_endpoint_not_allowed", "push_bad_keys"):
                    sub.revoked_at = now()
            except ch.TransientSendError as exc:
                transient = exc
    if devices:
        fcm = fcm_sender_factory(settings)
        for device, token in devices:
            try:
                ok = fcm.send(token, payload, urgent=urgent)
                device.last_success_at = now()
            except ch.PermanentSendError as exc:
                if exc.code in ("push_gone", "push_bad_token"):
                    device.revoked_at = now()
            except ch.TransientSendError as exc:
                transient = exc
    if ok is not None:
        return ok
    if transient is not None:
        raise transient
    raise ch.PermanentSendError("no_subscription")


def deliver(db: Session, payload: dict[str, Any]) -> None:
    settings = get_settings()
    d = db.get(NotificationDelivery, uuid.UUID(payload["delivery_id"]), with_for_update=True)
    if d is None or d.status not in ("queued", "sending"):
        return  # already sent, failed or skipped: a repeated job is harmless
    n = db.get(Notification, d.notification_id)
    user = db.get(User, d.user_id)
    d.updated_at = now()
    if n is None or user is None or not user.is_active:
        d.status, d.error_code = "skipped", "recipient_gone"
        return
    if not configured(settings, d.channel):
        d.status, d.error_code = "skipped", "channel_off"
        return
    if not channel_on(preferences(db, d.tenant_id, user.id), n.category, d.channel):
        d.status, d.error_code = "skipped", "opted_out"
        return
    if _rate_limited(db, settings, d):
        d.status, d.error_code = "skipped", "rate_limited"
        return
    d.attempts += 1
    try:
        sent = _send(db, settings, d, n, user)
    except ch.PermanentSendError as exc:
        d.status, d.error_code = (
            (
                "skipped"
                if exc.code in ("no_subscription", "no_address", "channel_off")
                else "failed"
            ),
            exc.code,
        )
        return
    except ch.TransientSendError as exc:
        d.error_code = exc.code
        if d.attempts >= settings.notify_max_attempts:
            d.status = "failed"
            return
        d.status = "queued"
        jobs.enqueue(
            db,
            d.tenant_id,
            DELIVER,
            {"delivery_id": str(d.id)},
            run_after=now() + BACKOFF * (2 ** (d.attempts - 1)),
        )
        return
    except Exception:  # an unexpected bug must not leave the row "sending" forever
        logger.exception("notification_send_error", extra={"delivery_id": str(d.id)})
        d.status, d.error_code = "failed", "internal_error"
        return
    d.status = "sent"
    d.sent_at = now()
    d.error_code = None
    d.provider = sent.provider
    d.provider_message_id = (sent.message_id or "")[:200] or None
    logger.info(
        "notification_sent",
        extra={"delivery_id": str(d.id), "channel": d.channel, "category": n.category},
    )


jobs.register(DELIVER, jobs.JobHandler(deliver))


def retry_delivery(
    db: Session, tenant_id: uuid.UUID, d: NotificationDelivery
) -> NotificationDelivery:
    if d.status != "failed":
        raise AppError(409, "conflict", "Only a failed delivery can be sent again")
    d.status, d.error_code, d.attempts, d.updated_at = "queued", None, 0, now()
    db.flush()
    jobs.enqueue(db, tenant_id, DELIVER, {"delivery_id": str(d.id)})
    return d


# --- Inbox ----------------------------------------------------------------------------------


def inbox(
    db: Session,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    unread: bool = False,
    before: datetime | None = None,
    limit: int = 50,
) -> list[Notification]:
    q = select(Notification).where(
        Notification.tenant_id == tenant_id, Notification.user_id == user_id
    )
    if unread:
        q = q.where(Notification.read_at.is_(None))
    if before is not None:
        q = q.where(Notification.created_at < before)
    return list(db.scalars(q.order_by(Notification.created_at.desc()).limit(limit)).all())


def unread_count(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.tenant_id == tenant_id,
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
            )
        )
        or 0
    )


def mark_read(
    db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID, ids: Sequence[uuid.UUID] | None
) -> int:
    q = update(Notification).where(
        Notification.tenant_id == tenant_id,
        Notification.user_id == user_id,
        Notification.read_at.is_(None),
    )
    if ids is not None:
        q = q.where(Notification.id.in_(ids))
    return db.execute(q.values(read_at=now())).rowcount  # type: ignore[attr-defined, no-any-return]


def deliveries_of(
    db: Session, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[NotificationDelivery]]:
    out: dict[uuid.UUID, list[NotificationDelivery]] = {}
    for d in db.scalars(
        select(NotificationDelivery).where(NotificationDelivery.notification_id.in_(ids))
    ):
        out.setdefault(d.notification_id, []).append(d)
    return out


def set_preferences(
    db: Session,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    items: Iterable[tuple[str, str, bool]],
) -> None:
    at = now()
    for category, channel, enabled in items:
        stmt = pg_insert(NotificationPreference).values(
            tenant_id=tenant_id,
            user_id=user_id,
            category=category,
            channel=channel,
            enabled=enabled,
            updated_at=at,
        )
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["tenant_id", "user_id", "category", "channel"],
                set_={"enabled": stmt.excluded.enabled, "updated_at": at},
            )
        )


# --- Push subscriptions -----------------------------------------------------------------


def subscribe_push(
    db: Session,
    settings: Settings,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    endpoint: str,
    p256dh: str,
    auth: str,
    label: str,
) -> PushSubscription:
    if not settings.push_configured:
        raise AppError(503, "not_configured", "Push notifications are not set up")
    if not ch.endpoint_allowed(settings, endpoint):
        raise AppError(
            422, "validation_error", "This push service is not supported", {"field": "endpoint"}
        )
    try:
        point = ch._unb64u(p256dh)
        if len(point) != 65 or len(ch._unb64u(auth)) != 16:
            raise ValueError
        # A browser's key is a point on P-256; anything else could never be encrypted for.
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    except ValueError:
        raise AppError(
            422, "validation_error", "Invalid subscription keys", {"field": "keys"}
        ) from None
    h = ch.endpoint_hash(endpoint)
    # The same browser subscribing again (or for another user on a shared device) replaces
    # the old row: one endpoint belongs to one user at a time.
    db.execute(
        update(PushSubscription)
        .where(
            PushSubscription.tenant_id == tenant_id,
            PushSubscription.endpoint_hash == h,
            PushSubscription.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    sub = PushSubscription(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        endpoint=endpoint,
        endpoint_hash=h,
        keys_encrypted="",
        label=texts.clean(label, 120),
    )
    sub.keys_encrypted = crypto.encrypt(settings, f"{p256dh} {auth}", f"push:{sub.id}")
    db.add(sub)
    db.flush()
    return sub


def unsubscribe_push(
    db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID, subscription_id: uuid.UUID
) -> None:
    sub = db.scalar(
        select(PushSubscription).where(
            PushSubscription.tenant_id == tenant_id,
            PushSubscription.user_id == user_id,
            PushSubscription.id == subscription_id,
        )
    )
    if sub is None:
        raise not_found("subscription")
    if sub.revoked_at is None:
        sub.revoked_at = now()


FCM_TOKEN = re.compile(r"^[A-Za-z0-9_:\-]{20,4096}$")


def register_device(
    db: Session,
    settings: Settings,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    platform: str,
    token: str,
    label: str,
    app_version: str,
) -> PushDevice:
    if not settings.fcm_configured:
        raise AppError(503, "not_configured", "Push notifications for the app are not set up")
    if not FCM_TOKEN.match(token):
        raise AppError(422, "validation_error", "Invalid device token", {"field": "token"})
    h = ch.device_token_hash(token)
    # The same phone registering again (a new sign-in, maybe another user) replaces the old
    # row: one device token belongs to one user at a time.
    db.execute(
        update(PushDevice)
        .where(
            PushDevice.tenant_id == tenant_id,
            PushDevice.token_hash == h,
            PushDevice.revoked_at.is_(None),
        )
        .values(revoked_at=now())
    )
    device = PushDevice(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        platform=platform,
        token_hash=h,
        token_encrypted="",
        label=texts.clean(label, 120),
        app_version=texts.clean(app_version, 32),
    )
    device.token_encrypted = crypto.encrypt(settings, token, f"fcm:{device.id}")
    db.add(device)
    db.flush()
    return device


def remove_device(
    db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID, device_id: uuid.UUID
) -> None:
    device = db.scalar(
        select(PushDevice).where(
            PushDevice.tenant_id == tenant_id,
            PushDevice.user_id == user_id,
            PushDevice.id == device_id,
        )
    )
    if device is None:
        raise not_found("device")
    if device.revoked_at is None:
        device.revoked_at = now()


def my_devices(db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID) -> list[PushDevice]:
    return list(
        db.scalars(
            select(PushDevice)
            .where(
                PushDevice.tenant_id == tenant_id,
                PushDevice.user_id == user_id,
                PushDevice.revoked_at.is_(None),
            )
            .order_by(PushDevice.created_at.desc())
        ).all()
    )


def my_subscriptions(
    db: Session, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> list[PushSubscription]:
    return list(
        db.scalars(
            select(PushSubscription)
            .where(
                PushSubscription.tenant_id == tenant_id,
                PushSubscription.user_id == user_id,
                PushSubscription.revoked_at.is_(None),
            )
            .order_by(PushSubscription.created_at)
        ).all()
    )


def failed_deliveries(
    db: Session, tenant_id: uuid.UUID, school_ids: frozenset[uuid.UUID] | None, limit: int = 200
) -> list[tuple[NotificationDelivery, Notification, User]]:
    q = (
        select(NotificationDelivery, Notification, User)
        .join(Notification, Notification.id == NotificationDelivery.notification_id)
        .join(User, User.id == NotificationDelivery.user_id)
        .where(
            NotificationDelivery.tenant_id == tenant_id,
            NotificationDelivery.status == "failed",
        )
    )
    if school_ids is not None:
        q = q.where(and_(NotificationDelivery.school_id.in_(school_ids)))
    rows = db.execute(q.order_by(NotificationDelivery.created_at.desc()).limit(limit)).all()
    return [(d, n, u) for d, n, u in rows]


# --- Templates ------------------------------------------------------------------------------

_PLACEHOLDER = re.compile(r"\$(?:\{(\w+)\}|(\w+))")


def placeholders(category: str) -> list[str]:
    """The $names the built-in texts of a category use; a tenant template may use only these."""
    names: set[str] = set()
    for title, body in texts.TEXTS[category].values():
        for m in _PLACEHOLDER.finditer(title + " " + body):
            names.add(m.group(1) or m.group(2))
    return sorted(names)


def templates(db: Session, tenant_id: uuid.UUID) -> list[NotificationTemplate]:
    return list(
        db.scalars(
            select(NotificationTemplate)
            .where(NotificationTemplate.tenant_id == tenant_id)
            .order_by(NotificationTemplate.category, NotificationTemplate.locale)
        ).all()
    )


def save_template(
    db: Session,
    tenant_id: uuid.UUID,
    actor: uuid.UUID,
    category: str,
    locale: str,
    title: str,
    body: str,
) -> NotificationTemplate:
    allowed = set(placeholders(category))
    used = {m.group(1) or m.group(2) for m in _PLACEHOLDER.finditer(title + " " + body)}
    unknown = sorted(used - allowed)
    if unknown:
        raise AppError(
            422,
            "validation_error",
            "Unknown placeholder",
            {"field": "body", "unknown": unknown, "allowed": sorted(allowed)},
        )
    row = db.scalar(
        select(NotificationTemplate)
        .where(
            NotificationTemplate.tenant_id == tenant_id,
            NotificationTemplate.category == category,
            NotificationTemplate.locale == locale,
        )
        .with_for_update()
    )
    if row is None:
        row = NotificationTemplate(tenant_id=tenant_id, category=category, locale=locale)
        db.add(row)
    row.title, row.body, row.updated_by_user_id, row.updated_at = title, body, actor, now()
    db.flush()
    return row


def delete_template(db: Session, tenant_id: uuid.UUID, category: str, locale: str) -> None:
    row = db.scalar(
        select(NotificationTemplate).where(
            NotificationTemplate.tenant_id == tenant_id,
            NotificationTemplate.category == category,
            NotificationTemplate.locale == locale,
        )
    )
    if row is None:
        raise not_found("template")
    db.delete(row)
