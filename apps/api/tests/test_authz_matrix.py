"""Executes docs/security/AUTHORIZATION_MATRIX.md: every tenant role against every endpoint."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from school_api.modules.tenancy.models import TENANT_ROLES
from tests.conftest import auth, grant, login, make_tenant, make_user

MEMBERS_ALLOWED = {
    "organization_owner",
    "organization_admin",
    "school_admin",
    "principal",
    "auditor",
}


@pytest.mark.parametrize("role", TENANT_ROLES)
def test_tenant_endpoints_by_role(role: str, client: TestClient, db: Session) -> None:
    tenant = make_tenant(db, "matrix")
    user = make_user(db, f"{role.replace('_', '-')}@matrix.example.com")
    grant(db, user, tenant, role)
    db.commit()
    token = login(client, user.email)
    assert client.get(f"/api/v1/tenants/{tenant.id}", headers=auth(token)).status_code == 200
    members = client.get(f"/api/v1/tenants/{tenant.id}/members", headers=auth(token))
    assert members.status_code == (200 if role in MEMBERS_ALLOWED else 403)
    for path in ("/api/v1/platform/tenants",):
        assert client.get(path, headers=auth(token)).status_code == 403
