from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity.deps import Principal, require_platform_permission
from school_api.modules.tenancy import service
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission
from school_api.modules.tenancy.schemas import (
    MemberPage,
    TenantBootstrapRequest,
    TenantBootstrapResponse,
    TenantOut,
    TenantPage,
)

platform_router = APIRouter(
    prefix="/platform/tenants", tags=["platform"], responses=error_responses(401, 403, 404, 409)
)
tenant_router = APIRouter(
    prefix="/tenants", tags=["tenants"], responses=error_responses(401, 403, 404)
)


@platform_router.post("", response_model=TenantBootstrapResponse, status_code=201)
def bootstrap_tenant(
    body: TenantBootstrapRequest,
    principal: Principal = Depends(require_platform_permission(Permission.PLATFORM_TENANTS_CREATE)),
    db: Session = Depends(get_db, scope="function"),
) -> TenantBootstrapResponse:
    tenant, owner, created = service.bootstrap_tenant(db, body)
    audit.record(
        db,
        "tenant.bootstrap",
        "success",
        actor_user_id=principal.user.id,
        tenant_id=tenant.id,
        target_type="tenant",
        target_id=tenant.id,
        details={"owner_user_id": str(owner.id), "owner_created": created},
    )
    audit.record(
        db,
        "membership.role_granted",
        "success",
        actor_user_id=principal.user.id,
        tenant_id=tenant.id,
        target_type="user",
        target_id=owner.id,
        details={"role": "organization_owner"},
    )
    return TenantBootstrapResponse(
        tenant=TenantOut.model_validate(tenant), owner_user_id=owner.id, owner_created=created
    )


@platform_router.get("", response_model=TenantPage)
def list_tenants(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_platform_permission(Permission.PLATFORM_TENANTS_READ)),
    db: Session = Depends(get_db, scope="function"),
) -> TenantPage:
    items, total = service.list_tenants(db, limit, offset)
    return TenantPage(
        items=[TenantOut.model_validate(t) for t in items], total=total, limit=limit, offset=offset
    )


@tenant_router.get("/{tenant_id}", response_model=TenantOut)
def get_tenant(
    access: TenantAccess = Depends(require_tenant_permission(Permission.TENANT_READ)),
) -> TenantOut:
    return TenantOut.model_validate(access.tenant)


@tenant_router.get("/{tenant_id}/members", response_model=MemberPage)
def list_members(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    access: TenantAccess = Depends(require_tenant_permission(Permission.TENANT_MEMBERS_READ)),
    db: Session = Depends(get_db, scope="function"),
) -> MemberPage:
    items, total = service.list_members(db, access.tenant.id, limit, offset)
    return MemberPage(items=items, total=total, limit=limit, offset=offset)
