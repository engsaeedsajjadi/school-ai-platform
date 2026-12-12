"""Branding (REM-010): who may set it, how a school inherits it, and the public logo."""

import hashlib
import uuid
from typing import IO

from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.storage import get_store
from school_api.db.context import set_tenant
from school_api.modules.audit import service as audit
from school_api.modules.branding.models import LOGO_TYPES, Branding
from school_api.modules.branding.schemas import BrandingIn, BrandingOut, BrandingRow
from school_api.modules.jobs import service as jobs
from school_api.modules.lms import files as filetypes
from school_api.modules.tenancy.deps import TenantAccess
from school_api.modules.tenancy.models import School

MIN_CONTRAST = 4.5  # WCAG 2.2 AA for normal text, against the white page surface


def _luminance(hex_color: str) -> float:
    def channel(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _row(db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID | None) -> Branding | None:
    return db.scalar(
        select(Branding).where(
            Branding.tenant_id == tenant_id,
            Branding.school_id.is_(None) if school_id is None else Branding.school_id == school_id,
        )
    )


def logo_url(settings: Settings, row: Branding | None) -> str | None:
    if row is None or row.logo_sha256 is None:
        return None
    # Immutable: a new logo has a new hash, so caches never show the old one.
    path = f"/api/v1/branding/{row.tenant_id}/{row.id}/logo/{row.logo_sha256[:16]}"
    return path


def _own(settings: Settings, row: Branding | None) -> BrandingRow:
    return BrandingRow(
        display_name=row.display_name if row else None,
        primary_color=row.primary_color if row else None,
        logo_url=logo_url(settings, row),
    )


def _school(db: Session, tenant_id: uuid.UUID, school_id: uuid.UUID) -> School:
    s = db.scalar(select(School).where(School.tenant_id == tenant_id, School.id == school_id))
    if s is None:
        raise not_found("school")
    return s


def effective(
    db: Session,
    settings: Settings,
    tenant_id: uuid.UUID,
    tenant_name: str,
    school_id: uuid.UUID | None,
) -> BrandingOut:
    org = _row(db, tenant_id, None)
    own = org
    name = (org.display_name if org else None) or tenant_name
    color = org.primary_color if org else None
    logo = logo_url(settings, org)
    if school_id is not None:
        school = _school(db, tenant_id, school_id)
        own = _row(db, tenant_id, school_id)
        name = (own.display_name if own else None) or school.name
        color = (own.primary_color if own else None) or color
        logo = logo_url(settings, own) or logo
    return BrandingOut(
        tenant_id=tenant_id,
        school_id=school_id,
        display_name=name,
        primary_color=color,
        on_primary="#ffffff" if color else None,
        logo_url=logo,
        own=_own(settings, own),
    )


def for_message(
    db: Session, settings: Settings, tenant_id: uuid.UUID, school_id: uuid.UUID | None
) -> BrandingOut | None:
    """The branding to put on an e-mail, or None while neither level has set any."""
    rows = db.scalars(
        select(Branding).where(
            Branding.tenant_id == tenant_id,
            Branding.school_id.is_(None)
            if school_id is None
            else (Branding.school_id.is_(None) | (Branding.school_id == school_id)),
        )
    ).all()
    if not rows:
        return None
    from school_api.modules.tenancy.models import Tenant

    tenant = db.get(Tenant, tenant_id)
    try:
        return effective(db, settings, tenant_id, tenant.name if tenant else "", school_id)
    except AppError:  # the school is gone: fall back to the organization's
        return effective(db, settings, tenant_id, tenant.name if tenant else "", None)


def get(
    db: Session, settings: Settings, access: TenantAccess, school_id: uuid.UUID | None
) -> BrandingOut:
    # Every member sees the branding of the organization and of any of its schools: it is
    # what the school shows on its own pages and e-mails, nothing private.
    return effective(db, settings, access.tenant.id, access.tenant.name, school_id)


def _may_edit(access: TenantAccess, school_id: uuid.UUID | None) -> None:
    if Permission.BRANDING_MANAGE not in access.permissions:
        raise forbidden()
    scope = access.scope_for(Permission.BRANDING_MANAGE)
    if school_id is None and scope is not None:
        raise forbidden()  # the organization's branding needs an organization-wide role
    if school_id is not None and scope is not None and school_id not in scope:
        raise forbidden()


def _for_update(db: Session, access: TenantAccess, school_id: uuid.UUID | None) -> Branding:
    _may_edit(access, school_id)
    tid = access.tenant.id
    if school_id is not None:
        _school(db, tid, school_id)
    row = _row(db, tid, school_id)
    if row is None:
        row = Branding(tenant_id=tid, school_id=school_id)
        db.add(row)
    row.updated_by_user_id = access.principal.user.id
    return row


def update(
    db: Session,
    settings: Settings,
    access: TenantAccess,
    school_id: uuid.UUID | None,
    body: BrandingIn,
) -> BrandingOut:
    changes = body.model_dump(exclude_unset=True)
    color = changes.get("primary_color")
    if color is not None and contrast(color, "#ffffff") < MIN_CONTRAST:
        raise AppError(
            422,
            "brand_color_low_contrast",
            "Pick a darker color: white text on it and it on white pages must stay readable",
            {"field": "primary_color", "min_contrast": MIN_CONTRAST},
        )
    row = _for_update(db, access, school_id)
    for k, v in changes.items():
        setattr(row, k, v)
    db.flush()
    audit.record(
        db,
        "branding.updated",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="branding",
        target_id=row.id,
        details={"school_id": str(school_id) if school_id else None, "fields": sorted(changes)},
    )
    return get(db, settings, access, school_id)


def set_logo(
    db: Session,
    settings: Settings,
    access: TenantAccess,
    school_id: uuid.UUID | None,
    f: IO[bytes],
) -> BrandingOut:
    _may_edit(access, school_id)
    limit = settings.branding_logo_max_kb * 1024
    f.seek(0)
    data = f.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "file_too_large", f"A logo up to {settings.branding_logo_max_kb} KB")
    if not data:
        raise AppError(422, "validation_error", "The file is empty", {"field": "file"})
    f.seek(0)
    mime = filetypes.sniff(f)
    if mime not in LOGO_TYPES:
        raise AppError(
            415,
            "unsupported_file_type",
            "A logo is a PNG, JPEG or WebP image",
            {"allowed": list(LOGO_TYPES)},
        )
    from school_api.modules.billing import entitlements

    entitlements.check_storage(db, access.tenant.id, len(data), settings)
    row = _for_update(db, access, school_id)
    db.flush()
    old = row.logo_key
    key = f"{access.tenant.id}/{school_id or 'org'}/branding/{uuid.uuid4()}"
    f.seek(0)
    get_store(settings).put(key, f, mime)
    row.logo_key, row.logo_mime, row.logo_size = key, mime, len(data)
    row.logo_sha256 = hashlib.sha256(data).hexdigest()
    if old:
        jobs.enqueue(db, access.tenant.id, "lms.delete_objects", {"keys": [old]})
    audit.record(
        db,
        "branding.logo_set",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="branding",
        target_id=row.id,
        details={
            "school_id": str(school_id) if school_id else None,
            "bytes": len(data),
            "mime": mime,
        },
    )
    return get(db, settings, access, school_id)


def remove_logo(
    db: Session, settings: Settings, access: TenantAccess, school_id: uuid.UUID | None
) -> BrandingOut:
    row = _for_update(db, access, school_id)
    if row.logo_key:
        jobs.enqueue(db, access.tenant.id, "lms.delete_objects", {"keys": [row.logo_key]})
        row.logo_key = row.logo_mime = row.logo_size = row.logo_sha256 = None
        audit.record(
            db,
            "branding.logo_removed",
            "success",
            actor_user_id=access.principal.user.id,
            tenant_id=access.tenant.id,
            target_type="branding",
            target_id=row.id,
        )
    db.flush()
    return get(db, settings, access, school_id)


def public_logo(
    db: Session, tenant_id: uuid.UUID, branding_id: uuid.UUID, version: str
) -> Branding:
    """The logo behind a public URL. Wrong ids or an old version are a plain 404."""
    set_tenant(db, tenant_id)
    row = db.scalar(
        select(Branding).where(Branding.tenant_id == tenant_id, Branding.id == branding_id)
    )
    if (
        row is None
        or row.logo_key is None
        or len(version) != 16
        or not (row.logo_sha256 or "").startswith(version)
    ):
        raise not_found("logo")
    return row
