"""Central authorization policy: permission = role grant AND scope (tenant membership).

The frontend never decides access; every check below runs server-side. The matrix is
mirrored in docs/security/AUTHORIZATION_MATRIX.md and exercised by tests/test_authz_matrix.py.
"""

from enum import StrEnum


class Permission(StrEnum):
    PLATFORM_TENANTS_READ = "platform.tenants.read"
    PLATFORM_TENANTS_CREATE = "platform.tenants.create"
    TENANT_READ = "tenant.read"
    TENANT_MEMBERS_READ = "tenant.members.read"


PLATFORM_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    # Platform operators manage tenant lifecycle. They get no implicit access to tenant data:
    # support access to a tenant must be granted explicitly, time-bound and audited (phase C).
    "platform_super_admin": frozenset(
        {Permission.PLATFORM_TENANTS_READ, Permission.PLATFORM_TENANTS_CREATE}
    ),
}

_ALL_TENANT_ROLES_READ = frozenset({Permission.TENANT_READ})
_TENANT_ADMIN = frozenset({Permission.TENANT_READ, Permission.TENANT_MEMBERS_READ})

TENANT_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "organization_owner": _TENANT_ADMIN,
    "organization_admin": _TENANT_ADMIN,
    "school_admin": _TENANT_ADMIN,
    "principal": _TENANT_ADMIN,
    "auditor": _TENANT_ADMIN,
    "vice_principal": _ALL_TENANT_ROLES_READ,
    "teacher": _ALL_TENANT_ROLES_READ,
    "student": _ALL_TENANT_ROLES_READ,
    "parent_guardian": _ALL_TENANT_ROLES_READ,
    "counselor": _ALL_TENANT_ROLES_READ,
    "content_manager": _ALL_TENANT_ROLES_READ,
}


def platform_permissions(platform_role: str | None) -> frozenset[Permission]:
    if platform_role is None:
        return frozenset()
    return PLATFORM_ROLE_PERMISSIONS.get(platform_role, frozenset())


def tenant_permissions(roles: list[str]) -> frozenset[Permission]:
    granted: set[Permission] = set()
    for role in roles:
        granted |= TENANT_ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(granted)
