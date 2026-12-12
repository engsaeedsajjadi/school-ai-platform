"""Erasure on request and the retention policy (REM-014 part 2, D-109).

Organization owners and admins schedule an erasure of a member's personal data
(`POST /tenants/{t}/privacy/erasures`), which runs after a grace period and can be cancelled
until then (`/privacy/erasures/{id}/cancel`). `GET /privacy/policy` says what the server
deletes on its own and what it keeps.
"""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.privacy import service
from school_api.modules.privacy.schemas import ErasureCreate, ErasureOut, PrivacyPolicyOut
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}/privacy",
    tags=["privacy"],
    responses=error_responses(401, 403, 404, 409, 422, 429),
)

ADMIN = require_tenant_permission(Permission.DATA_ERASE)
DB = Depends(get_db, scope="function")


@router.get("/policy", response_model=PrivacyPolicyOut)
def get_policy(
    access: TenantAccess = Depends(ADMIN), settings: Settings = Depends(get_settings)
) -> PrivacyPolicyOut:
    return service.policy(settings)


@router.get("/erasures", response_model=list[ErasureOut])
def list_erasures(access: TenantAccess = Depends(ADMIN), db: Session = DB) -> list[ErasureOut]:
    return service.list_requests(db, access)


@router.post("/erasures", response_model=ErasureOut, status_code=201)
def request_erasure(
    body: ErasureCreate,
    access: TenantAccess = Depends(ADMIN),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> ErasureOut:
    return service.create(db, settings, access, body)


@router.post("/erasures/{request_id}/cancel", response_model=ErasureOut)
def cancel_erasure(
    request_id: uuid.UUID, access: TenantAccess = Depends(ADMIN), db: Session = DB
) -> ErasureOut:
    return service.cancel(db, access, request_id)
