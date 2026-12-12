"""Notifications (phase 8, ADR-0020).

Each member's inbox, preferences and push subscriptions under `/tenants/{t}/…`; staff messages
under a school (`/tenants/{t}/schools/{s}/broadcasts`); a tenant's own wording for the texts
and the list of failed sends for the academic admins. `/notifications/unsubscribe` is the
signed link at the foot of each email: it turns that kind of email off without a sign-in.
"""

import html
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses, forbidden, not_found
from school_api.db.context import set_tenant
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.notifications import broadcasts, service, texts
from school_api.modules.notifications import channels as ch
from school_api.modules.notifications.models import (
    CATEGORIES,
    CHANNELS,
    LOCALES,
    NotificationBroadcast,
    NotificationDelivery,
)
from school_api.modules.notifications.schemas import (
    BroadcastCreate,
    BroadcastOut,
    Category,
    DeliveryOut,
    DeliveryState,
    FailedDelivery,
    Locale,
    MarkReadIn,
    MarkReadOut,
    NotificationOut,
    PreferenceRow,
    PreferencesIn,
    PushConfig,
    PushDeviceIn,
    PushDeviceOut,
    PushSubscribeIn,
    PushSubscriptionOut,
    TemplateIn,
    TemplateRow,
    UnreadCount,
)
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["notifications"],
    responses=error_responses(401, 403, 404, 409, 422, 429, 503),
)
public_router = APIRouter(prefix="/notifications", tags=["notifications"])

TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
DB = Depends(get_db, scope="function")


def _me(access: TenantAccess) -> tuple[uuid.UUID, uuid.UUID]:
    return access.tenant.id, access.principal.user.id


# --- Inbox ----------------------------------------------------------------------------------


@router.get("/notifications", response_model=list[NotificationOut])
def inbox(
    unread: bool = False,
    before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> list[NotificationOut]:
    tid, me = _me(access)
    rows = service.inbox(db, tid, me, unread=unread, before=before, limit=limit)
    sends = service.deliveries_of(db, [n.id for n in rows])
    return [
        NotificationOut(
            id=n.id,
            category=n.category,
            title=n.title,
            body=n.body,
            link=n.link,
            created_at=n.created_at,
            read_at=n.read_at,
            deliveries=[
                DeliveryState(channel=d.channel, status=d.status, sent_at=d.sent_at)
                for d in sends.get(n.id, [])
            ],
        )
        for n in rows
    ]


@router.get("/notifications/unread-count", response_model=UnreadCount)
def unread_count(access: TenantAccess = Depends(TENANT_READ), db: Session = DB) -> UnreadCount:
    return UnreadCount(count=service.unread_count(db, *_me(access)))


@router.post("/notifications/read", response_model=MarkReadOut)
def mark_read(
    body: MarkReadIn, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> MarkReadOut:
    return MarkReadOut(updated=service.mark_read(db, *_me(access), body.ids))


# --- Preferences ----------------------------------------------------------------------------


def _preference_rows(
    db: Session, settings: Settings, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> list[PreferenceRow]:
    prefs = service.preferences(db, tenant_id, user_id)
    out = []
    for category in CATEGORIES:
        for channel in ("in_app", *CHANNELS):
            default = channel == "in_app" or channel in service.DEFAULTS[category]
            out.append(
                PreferenceRow(
                    category=category,
                    channel=channel,
                    enabled=service.channel_on(prefs, category, channel),
                    default=default,
                    available=channel == "in_app" or service.configured(settings, channel),
                )
            )
    return out


@router.get("/notification-preferences", response_model=list[PreferenceRow])
def get_preferences(
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> list[PreferenceRow]:
    return _preference_rows(db, settings, *_me(access))


@router.put("/notification-preferences", response_model=list[PreferenceRow])
def put_preferences(
    body: PreferencesIn,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> list[PreferenceRow]:
    tid, me = _me(access)
    service.set_preferences(db, tid, me, [(i.category, i.channel, i.enabled) for i in body.items])
    return _preference_rows(db, settings, tid, me)


# --- Push -----------------------------------------------------------------------------------


@router.get("/push/config", response_model=PushConfig)
def push_config(
    access: TenantAccess = Depends(TENANT_READ), settings: Settings = Depends(get_settings)
) -> PushConfig:
    native = settings.fcm_configured
    if not settings.push_configured:
        return PushConfig(enabled=False, vapid_public_key=None, native_enabled=native)
    return PushConfig(
        enabled=True, vapid_public_key=ch.vapid_public_key(settings), native_enabled=native
    )


def _sub_out(s: object) -> PushSubscriptionOut:
    return PushSubscriptionOut.model_validate(s, from_attributes=True)


@router.get("/push/subscriptions", response_model=list[PushSubscriptionOut])
def push_subscriptions(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[PushSubscriptionOut]:
    return [_sub_out(s) for s in service.my_subscriptions(db, *_me(access))]


@router.post("/push/subscriptions", response_model=PushSubscriptionOut, status_code=201)
def subscribe(
    body: PushSubscribeIn,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> PushSubscriptionOut:
    tid, me = _me(access)
    sub = service.subscribe_push(
        db, settings, tid, me, body.endpoint, body.keys.p256dh, body.keys.auth, body.label
    )
    return _sub_out(sub)


@router.delete("/push/subscriptions/{subscription_id}", status_code=204)
def unsubscribe(
    subscription_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> None:
    service.unsubscribe_push(db, *_me(access), subscription_id)


@router.get("/push/devices", response_model=list[PushDeviceOut])
def push_devices(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[PushDeviceOut]:
    return [
        PushDeviceOut.model_validate(d, from_attributes=True)
        for d in service.my_devices(db, *_me(access))
    ]


@router.post("/push/devices", response_model=PushDeviceOut, status_code=201)
def register_device(
    body: PushDeviceIn,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> PushDeviceOut:
    tid, me = _me(access)
    device = service.register_device(
        db, settings, tid, me, body.platform, body.token, body.label, body.app_version
    )
    return PushDeviceOut.model_validate(device, from_attributes=True)


@router.delete("/push/devices/{device_id}", status_code=204)
def remove_device(
    device_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> None:
    service.remove_device(db, *_me(access), device_id)


# --- Broadcasts -----------------------------------------------------------------------------

B = "/schools/{school_id}/broadcasts"


def _broadcast_out(b: NotificationBroadcast) -> BroadcastOut:
    return BroadcastOut.model_validate(b, from_attributes=True)


@router.get(B, response_model=list[BroadcastOut])
def list_broadcasts(
    school_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[BroadcastOut]:
    return [_broadcast_out(b) for b in broadcasts.listing(db, access, school_id)]


@router.post(B, response_model=BroadcastOut, status_code=201)
def create_broadcast(
    school_id: uuid.UUID,
    body: BroadcastCreate,
    access: TenantAccess = Depends(TENANT_READ),
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> BroadcastOut:
    b = broadcasts.create(
        db,
        access,
        school_id,
        audience_kind=body.audience,
        target_id=body.target_id,
        to_students=body.to_students,
        to_guardians=body.to_guardians,
        to_teachers=body.to_teachers,
        urgent=body.urgent,
        title=body.title,
        body=body.body,
        scheduled_at=body.scheduled_at,
        settings=settings,
    )
    return _broadcast_out(b)


@router.post(B + "/{broadcast_id}/cancel", response_model=BroadcastOut)
def cancel_broadcast(
    school_id: uuid.UUID,
    broadcast_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> BroadcastOut:
    return _broadcast_out(broadcasts.cancel(db, access, school_id, broadcast_id))


# --- Templates (tenant-wide academic admins) ----------------------------------------------


def _tenant_manager(access: TenantAccess) -> None:
    if (
        Permission.NOTIFICATIONS_MANAGE not in access.permissions
        or access.scope_for(Permission.NOTIFICATIONS_MANAGE) is not None
    ):
        raise forbidden()


@router.get("/notification-templates", response_model=list[TemplateRow])
def list_templates(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[TemplateRow]:
    _tenant_manager(access)
    custom = {(t.category, t.locale): t for t in service.templates(db, access.tenant.id)}
    out = []
    for category in CATEGORIES:
        names = service.placeholders(category)
        for locale in LOCALES:
            t = custom.get((category, locale))
            title, body = (t.title, t.body) if t else texts.TEXTS[category][locale]
            out.append(
                TemplateRow(
                    category=category,
                    locale=locale,
                    title=title,
                    body=body,
                    custom=t is not None,
                    placeholders=names,
                    updated_at=t.updated_at if t else None,
                )
            )
    return out


@router.put("/notification-templates/{category}/{locale}", response_model=TemplateRow)
def save_template(
    category: Category,
    locale: Locale,
    body: TemplateIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> TemplateRow:
    _tenant_manager(access)
    tid, me = _me(access)
    t = service.save_template(db, tid, me, category, locale, body.title, body.body)
    audit.record(
        db,
        "notification.template_saved",
        "success",
        actor_user_id=me,
        tenant_id=tid,
        target_type="notification_template",
        target_id=t.id,
        details={"category": category, "locale": locale},
    )
    return TemplateRow(
        category=t.category,
        locale=t.locale,
        title=t.title,
        body=t.body,
        custom=True,
        placeholders=service.placeholders(category),
        updated_at=t.updated_at,
    )


@router.delete("/notification-templates/{category}/{locale}", status_code=204)
def delete_template(
    category: Category,
    locale: Locale,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> None:
    _tenant_manager(access)
    tid, me = _me(access)
    service.delete_template(db, tid, category, locale)
    audit.record(
        db,
        "notification.template_reset",
        "success",
        actor_user_id=me,
        tenant_id=tid,
        target_type="notification_template",
        details={"category": category, "locale": locale},
    )


# --- Failed sends ---------------------------------------------------------------------------


def _manage_scope(access: TenantAccess) -> frozenset[uuid.UUID] | None:
    if Permission.NOTIFICATIONS_MANAGE not in access.permissions:
        raise forbidden()
    return access.scope_for(Permission.NOTIFICATIONS_MANAGE)


@router.get("/notification-deliveries/failed", response_model=list[FailedDelivery])
def failed(access: TenantAccess = Depends(TENANT_READ), db: Session = DB) -> list[FailedDelivery]:
    scope = _manage_scope(access)
    return [
        FailedDelivery(
            id=d.id,
            notification_id=n.id,
            category=n.category,
            title=n.title,
            user_id=u.id,
            display_name=u.display_name,
            channel=d.channel,
            attempts=d.attempts,
            error_code=d.error_code,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d, n, u in service.failed_deliveries(db, access.tenant.id, scope)
    ]


@router.post("/notification-deliveries/{delivery_id}/retry", response_model=DeliveryOut)
def retry(
    delivery_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> DeliveryOut:
    scope = _manage_scope(access)
    d = db.scalar(
        select(NotificationDelivery)
        .where(
            NotificationDelivery.tenant_id == access.tenant.id,
            NotificationDelivery.id == delivery_id,
        )
        .with_for_update()
    )
    if d is None or (scope is not None and d.school_id not in scope):
        raise not_found("delivery")
    service.retry_delivery(db, access.tenant.id, d)
    audit.record(
        db,
        "notification.delivery_retried",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="notification_delivery",
        target_id=d.id,
    )
    return DeliveryOut(id=d.id, channel=d.channel, status=d.status, attempts=d.attempts)


# --- Unsubscribe link (no sign-in) ---------------------------------------------------------

_PAGE = """<!doctype html><html lang="{lang}" dir="{dir}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots"
content="noindex"><title>{title}</title><body style="font-family:system-ui,sans-serif;
max-width:32rem;margin:3rem auto;padding:0 1rem;line-height:1.7">{content}</body></html>"""

_WORDS = {
    "fa": {
        "title": "لغو ایمیل‌های این نوع",
        "ask": "دیگر ایمیلی از این نوع دریافت نکنید؟",
        "button": "بله، قطع شود",
        "done": "انجام شد. دیگر ایمیلی از این نوع برای شما فرستاده نمی‌شود.",
        "bad": "این پیوند معتبر نیست.",
    },
    "en": {
        "title": "Stop these emails",
        "ask": "Stop getting this kind of email?",
        "button": "Yes, stop them",
        "done": "Done. You will not get this kind of email any more.",
        "bad": "This link is not valid.",
    },
}


def _page(lang: Literal["fa", "en"], content: str, status: int = 200) -> HTMLResponse:
    words = _WORDS[lang]
    return HTMLResponse(
        _PAGE.format(
            lang=lang,
            dir="rtl" if lang == "fa" else "ltr",
            title=html.escape(words["title"]),
            content=content,
        ),
        status_code=status,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@public_router.get("/unsubscribe", response_class=HTMLResponse, include_in_schema=False)
def unsubscribe_page(
    token: str = Query(max_length=300),
    lang: Literal["fa", "en"] = "fa",
    settings: Settings = Depends(get_settings),
) -> HTMLResponse:
    # A GET changes nothing (mail scanners open links); the button posts the form.
    words = _WORDS[lang]
    try:
        service.read_unsubscribe_token(settings, token)
    except AppError:
        return _page(lang, f"<p>{html.escape(words['bad'])}</p>", 400)
    form = (
        f'<p>{html.escape(words["ask"])}</p><form method="post">'
        f'<button type="submit">{html.escape(words["button"])}</button></form>'
    )
    return _page(lang, form)


@public_router.post("/unsubscribe", response_class=HTMLResponse, include_in_schema=False)
def unsubscribe_post(
    token: str = Query(max_length=300),
    lang: Literal["fa", "en"] = "fa",
    settings: Settings = Depends(get_settings),
    db: Session = DB,
) -> HTMLResponse:
    """Also the RFC 8058 one-click target (List-Unsubscribe-Post). The form on the GET page
    posts back to the same URL, so the token is always in the query string."""
    words = _WORDS[lang]
    try:
        tenant_id, user_id, category = service.read_unsubscribe_token(settings, token)
    except AppError:
        return _page(lang, f"<p>{html.escape(words['bad'])}</p>", 400)
    set_tenant(db, tenant_id)
    service.set_preferences(db, tenant_id, user_id, [(category, "email", False)])
    audit.record(
        db,
        "notification.unsubscribed",
        "success",
        actor_user_id=user_id,
        tenant_id=tenant_id,
        target_type="user",
        target_id=user_id,
        details={"category": category, "channel": "email"},
    )
    return _page(lang, f"<p>{html.escape(words['done'])}</p>")
