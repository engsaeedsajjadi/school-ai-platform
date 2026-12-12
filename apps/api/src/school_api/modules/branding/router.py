"""Branding (REM-010, spec v2 §5.2 and §11.1).

Members read the effective branding of the organization or of one school
(`GET /tenants/{t}/branding?school_id=`). Organization admins set the organization's
(`/tenants/{t}/branding`), school admins and principals their school's
(`/tenants/{t}/schools/{s}/branding`). The logo is served from a public, immutable URL
(`/branding/{tenant}/{id}/logo/{version}`) so that e-mails and the sign-in page can show it.
"""

import uuid
from collections.abc import Iterator

from fastapi import APIRouter, Depends, File, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import error_responses
from school_api.core.storage import get_store
from school_api.db.session import get_db
from school_api.modules.branding import service
from school_api.modules.branding.schemas import BrandingIn, BrandingOut
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["branding"],
    responses=error_responses(401, 403, 404, 422, 429),
)
public_router = APIRouter(tags=["branding"], responses=error_responses(404))

MEMBER = require_tenant_permission(Permission.TENANT_READ)
DB = Depends(get_db, scope="function")
UPLOAD_ERRORS = error_responses(402, 413, 415, 503)


@router.get("/branding", response_model=BrandingOut)
def read_branding(
    school_id: uuid.UUID | None = None,
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.get(db, settings, access, school_id)


@router.patch("/branding", response_model=BrandingOut)
def update_org_branding(
    body: BrandingIn,
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.update(db, settings, access, None, body)


@router.patch("/schools/{school_id}/branding", response_model=BrandingOut)
def update_school_branding(
    school_id: uuid.UUID,
    body: BrandingIn,
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.update(db, settings, access, school_id, body)


@router.post("/branding/logo", response_model=BrandingOut, responses=UPLOAD_ERRORS)
def set_org_logo(
    file: UploadFile = File(),
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.set_logo(db, settings, access, None, file.file)


@router.post(
    "/schools/{school_id}/branding/logo", response_model=BrandingOut, responses=UPLOAD_ERRORS
)
def set_school_logo(
    school_id: uuid.UUID,
    file: UploadFile = File(),
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.set_logo(db, settings, access, school_id, file.file)


@router.delete("/branding/logo", response_model=BrandingOut)
def remove_org_logo(
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.remove_logo(db, settings, access, None)


@router.delete("/schools/{school_id}/branding/logo", response_model=BrandingOut)
def remove_school_logo(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(MEMBER),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> BrandingOut:
    return service.remove_logo(db, settings, access, school_id)


@public_router.get(
    "/branding/{tenant_id}/{branding_id}/logo/{version}",
    response_class=StreamingResponse,
    responses=error_responses(503),
)
def serve_logo(
    tenant_id: uuid.UUID,
    branding_id: uuid.UUID,
    version: str,
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> Response:
    row = service.public_logo(db, tenant_id, branding_id, version)
    key, mime = row.logo_key or "", row.logo_mime or "application/octet-stream"
    stream = get_store(settings).open(key)
    headers = {
        "Content-Length": str(stream.size),
        # The version is part of the URL: a new logo gets a new URL.
        "Cache-Control": "public, max-age=31536000, immutable",
        "ETag": f'"{row.logo_sha256}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        # Mail clients and the sign-in page load it from other origins.
        "Cross-Origin-Resource-Policy": "cross-origin",
    }

    def body() -> Iterator[bytes]:
        yield from stream.body

    return StreamingResponse(body(), media_type=mime, headers=headers)
