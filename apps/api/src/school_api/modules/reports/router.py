from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.reports import service
from school_api.modules.reports.schemas import Overview
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}/reports",
    tags=["reports"],
    responses=error_responses(401, 403, 404),
)


@router.get("/overview", response_model=Overview)
def overview(
    access: TenantAccess = Depends(require_tenant_permission(Permission.REPORTS_READ)),
    db: Session = Depends(get_db, scope="function"),
) -> Overview:
    """Aggregate counts for each school, region and the tenant, limited to the caller's scope."""
    return service.overview(db, access)
