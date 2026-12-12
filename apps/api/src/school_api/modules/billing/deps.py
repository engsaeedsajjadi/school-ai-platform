"""Route guards for plan features (ADR-0024). The permission check runs first, so a caller
without access learns nothing about the tenant's plan."""

from collections.abc import Callable

from fastapi import Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.db.session import get_db
from school_api.modules.billing import entitlements
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission


def require_tenant_feature(permission: Permission, feature: str) -> Callable[..., TenantAccess]:
    """`require_tenant_permission(permission)`, then 402 when the plan lacks `feature`."""
    permitted = require_tenant_permission(permission)

    def _dep(
        access: TenantAccess = Depends(permitted),
        db: Session = Depends(get_db, scope="function"),
        settings: Settings = Depends(get_settings),
    ) -> TenantAccess:
        entitlements.require_feature(db, access.tenant.id, feature, settings)
        return access

    return _dep
