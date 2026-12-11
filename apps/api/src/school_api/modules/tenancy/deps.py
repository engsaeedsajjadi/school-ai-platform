"""Tenant context is derived server-side from a verified membership, never from client input."""

import uuid
from dataclasses import dataclass

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from school_api.core.authz import Permission, tenant_permissions
from school_api.core.errors import forbidden, not_found
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity.deps import Principal, get_principal
from school_api.modules.tenancy.models import Tenant
from school_api.modules.tenancy.service import roles_in_tenant


@dataclass(frozen=True)
class TenantAccess:
    principal: Principal
    tenant: Tenant
    roles: tuple[str, ...]
    permissions: frozenset[Permission]


def require_tenant_permission(permission: Permission):  # type: ignore[no-untyped-def]
    def _dep(
        tenant_id: uuid.UUID = Path(),
        principal: Principal = Depends(get_principal),
        db: Session = Depends(get_db, scope="function"),
    ) -> TenantAccess:
        roles = roles_in_tenant(db, principal.user.id, tenant_id)
        if not roles:
            # Same answer whether the tenant exists or not: no existence oracle across tenants.
            raise not_found("tenant")
        perms = tenant_permissions(roles)
        if permission not in perms:
            audit.record(
                db,
                "authz.denied",
                "denied",
                actor_user_id=principal.user.id,
                tenant_id=tenant_id,
                details={"permission": permission.value},
            )
            db.commit()
            raise forbidden()
        tenant = db.get(Tenant, tenant_id)
        if tenant is None:  # pragma: no cover - roles_in_tenant already joined on it
            raise not_found("tenant")
        return TenantAccess(principal, tenant, tuple(roles), perms)

    return _dep
