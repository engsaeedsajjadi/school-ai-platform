from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.billing.deps import require_tenant_feature
from school_api.modules.reports import service
from school_api.modules.reports.schemas import Overview
from school_api.modules.tenancy.deps import TenantAccess

router = APIRouter(
    prefix="/tenants/{tenant_id}/reports",
    tags=["reports"],
    responses=error_responses(401, 403, 404),
)


@router.get("/overview", response_model=Overview)
def overview(
    access: TenantAccess = Depends(
        require_tenant_feature(Permission.REPORTS_READ, "advanced_reports")
    ),
    db: Session = Depends(get_db, scope="function"),
) -> Overview:
    """Aggregate counts for each school, region and the tenant, limited to the caller's scope."""
    return service.overview(db, access)
