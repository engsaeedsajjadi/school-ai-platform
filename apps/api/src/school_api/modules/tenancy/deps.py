"""Tenant context is derived server-side from a verified membership, never from client input."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.authz import (
    ADMIN_PERMISSIONS,
    GRANTABLE_ROLES,
    SUPPORT_GRANT_PERMISSIONS,
    TENANT_ROLE_PERMISSIONS,
    Permission,
    tenant_permissions,
)
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.db.context import set_tenant
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.identity.deps import Principal, get_principal
from school_api.modules.tenancy.models import (
    Membership,
    Region,
    School,
    SupportAccessGrant,
    Tenant,
)


@dataclass(frozen=True)
class RoleAssignment:
    role: str
    school_id: uuid.UUID | None
    region_id: uuid.UUID | None = None
    # For a region-scoped assignment: every school in the region's subtree, resolved at load.
    region_schools: frozenset[uuid.UUID] = frozenset()

    @property
    def tenant_wide(self) -> bool:
        return self.school_id is None and self.region_id is None

    def covers(self, school_id: uuid.UUID | None) -> bool:
        if self.tenant_wide:
            return True
        if school_id is None:
            return False
        return school_id == self.school_id or school_id in self.region_schools


@dataclass(frozen=True)
class TenantAccess:
    principal: Principal
    tenant: Tenant
    assignments: tuple[RoleAssignment, ...]
    permissions: frozenset[Permission]
    via_support_grant: bool = False

    @property
    def roles(self) -> tuple[str, ...]:
        return tuple(sorted({a.role for a in self.assignments}))

    def scope_for(self, permission: Permission) -> frozenset[uuid.UUID] | None:
        """None = the whole tenant; otherwise the schools in which `permission` applies."""
        if self.via_support_grant:
            return None
        schools: set[uuid.UUID] = set()
        for a in self.assignments:
            if permission in TENANT_ROLE_PERMISSIONS.get(a.role, frozenset()):
                if a.tenant_wide:
                    return None
                if a.school_id is not None:
                    schools.add(a.school_id)
                schools |= a.region_schools
        return frozenset(schools)

    def has_in_school(self, permission: Permission, school_id: uuid.UUID) -> bool:
        scope = self.scope_for(permission)
        return permission in self.permissions and (scope is None or school_id in scope)

    def can_grant(self, role: str, school_id: uuid.UUID | None) -> bool:
        """True if one of the actor's assignments may hand out `role` at `school_id`."""
        for a in self.assignments:
            if role not in GRANTABLE_ROLES.get(a.role, frozenset()):
                continue
            if a.covers(school_id):
                return True
        return False


def load_assignments(
    db: Session, user_id: uuid.UUID, tenant_id: uuid.UUID
) -> tuple[RoleAssignment, ...]:
    rows = db.execute(
        select(Membership.role, Membership.school_id, Membership.region_id)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
            Membership.status == "active",
            Tenant.status == "active",
        )
    ).all()
    out = []
    for role, school_id, region_id in rows:
        schools = (
            frozenset(schools_in_region(db, tenant_id, region_id))
            if region_id is not None
            else frozenset()
        )
        out.append(RoleAssignment(role, school_id, region_id, schools))
    return tuple(out)


def region_subtree(db: Session, tenant_id: uuid.UUID, region_id: uuid.UUID) -> list[uuid.UUID]:
    """The region and every region below it (recursive; regions are at most 3 levels deep)."""
    tree = (
        select(Region.id)
        .where(Region.tenant_id == tenant_id, Region.id == region_id)
        .cte("tree", recursive=True)
    )
    tree = tree.union_all(
        select(Region.id).where(Region.tenant_id == tenant_id, Region.parent_id == tree.c.id)
    )
    return list(db.scalars(select(tree.c.id)).all())


def schools_in_region(db: Session, tenant_id: uuid.UUID, region_id: uuid.UUID) -> list[uuid.UUID]:
    subtree = region_subtree(db, tenant_id, region_id)
    if not subtree:
        return []
    return list(
        db.scalars(
            select(School.id).where(School.tenant_id == tenant_id, School.region_id.in_(subtree))
        ).all()
    )


def _active_support_grant(db: Session, principal: Principal, tenant_id: uuid.UUID) -> bool:
    if principal.user.platform_role != "support_agent":
        return False
    grant = db.scalar(
        select(SupportAccessGrant.id)
        .join(Tenant, Tenant.id == SupportAccessGrant.tenant_id)
        .where(
            SupportAccessGrant.tenant_id == tenant_id,
            SupportAccessGrant.support_user_id == principal.user.id,
            SupportAccessGrant.revoked_at.is_(None),
            SupportAccessGrant.expires_at > datetime.now(UTC),
            Tenant.status == "active",
        )
    )
    return grant is not None


def require_tenant_permission(permission: Permission):  # type: ignore[no-untyped-def]
    def _dep(
        tenant_id: uuid.UUID = Path(),
        principal: Principal = Depends(get_principal),
        db: Session = Depends(get_db, scope="function"),
        settings: Settings = Depends(get_settings),
    ) -> TenantAccess:
        # RLS: from here on this transaction can only see rows of this tenant.
        set_tenant(db, tenant_id)
        assignments = load_assignments(db, principal.user.id, tenant_id)
        via_support = False
        if assignments:
            perms = tenant_permissions([a.role for a in assignments])
        elif _active_support_grant(db, principal, tenant_id):
            perms, via_support = SUPPORT_GRANT_PERMISSIONS, True
        else:
            # Same answer whether the tenant exists or not: no existence oracle across tenants.
            raise not_found("tenant")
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
        if (
            settings.mfa_required_for_admins
            and permission in ADMIN_PERMISSIONS
            and not principal.mfa_verified
        ):
            audit.record(
                db,
                "authz.denied",
                "denied",
                actor_user_id=principal.user.id,
                tenant_id=tenant_id,
                details={"permission": permission.value, "reason": "mfa_required"},
            )
            db.commit()
            raise AppError(403, "mfa_required", "Multi-factor authentication is required")
        tenant = db.get(Tenant, tenant_id)
        if tenant is None:  # pragma: no cover - load_assignments already joined on it
            raise not_found("tenant")
        if via_support:
            # Every use of support access is on the tenant's audit trail.
            audit.record(
                db,
                "support.access",
                "success",
                actor_user_id=principal.user.id,
                tenant_id=tenant_id,
                details={"permission": permission.value},
            )
        return TenantAccess(principal, tenant, assignments, perms, via_support)

    return _dep
