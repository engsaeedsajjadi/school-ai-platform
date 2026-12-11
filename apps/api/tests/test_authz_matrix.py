"""Executes docs/security/AUTHORIZATION_MATRIX.md: every tenant role against every endpoint."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from school_api.modules.tenancy.models import TENANT_ROLES
from tests.conftest import auth, grant, login, main_school, make_tenant, make_user

MEMBERS_ALLOWED = {
    "organization_owner",
    "organization_admin",
    "regional_admin",
    "school_admin",
    "principal",
    "academic_deputy",
    "auditor",
}
ACADEMICS_READ = MEMBERS_ALLOWED | {"teacher", "counselor"}
ACADEMICS_MANAGE = {
    "organization_owner",
    "organization_admin",
    "school_admin",
    "principal",
    "academic_deputy",
}
REGIONS_MANAGE = {"organization_owner", "organization_admin"}


@pytest.mark.parametrize("role", TENANT_ROLES)
def test_tenant_endpoints_by_role(role: str, client: TestClient, db: Session) -> None:
    tenant = make_tenant(db, "matrix")
    user = make_user(db, f"{role.replace('_', '-')}@matrix.example.com")
    grant(db, user, tenant, role)
    school = main_school(db, tenant)
    db.commit()
    token = login(client, user.email)
    h = auth(token)
    base = f"/api/v1/tenants/{tenant.id}"
    assert client.get(base, headers=h).status_code == 200
    assert client.get(f"{base}/members", headers=h).status_code == (
        200 if role in MEMBERS_ALLOWED else 403
    )
    assert client.get(f"{base}/schools/{school.id}/grade-levels", headers=h).status_code == (
        200 if role in ACADEMICS_READ else 403
    )
    created = client.post(
        f"{base}/schools/{school.id}/grade-levels", headers=h, json={"name": "اول", "level": 1}
    )
    assert created.status_code == (201 if role in ACADEMICS_MANAGE else 403), created.text
    region = client.post(
        f"{base}/regions", headers=h, json={"kind": "province", "name": "تهران", "code": "thr"}
    )
    assert region.status_code == (201 if role in REGIONS_MANAGE else 403), region.text
    assert client.get(f"{base}/my-classes", headers=h).status_code == 200
    # Phase 4: planning is written by academic managers; schedules read like the structure;
    # the calendar and one's own timetable are open to every member of the school.
    sbase = f"{base}/schools/{school.id}"
    assert client.get(f"{sbase}/schedules", headers=h).status_code == (
        200 if role in ACADEMICS_READ else 403
    )
    holiday = client.post(
        f"{sbase}/holidays",
        headers=h,
        json={"name": "تعطیل", "starts_on": "2027-01-01", "ends_on": "2027-01-01"},
    )
    assert holiday.status_code == (201 if role in ACADEMICS_MANAGE else 403), holiday.text
    assert client.get(f"{base}/my-timetable", headers=h).status_code == 200
    calendar = client.get(f"{sbase}/calendar?from=2027-01-01&to=2027-01-07", headers=h)
    assert calendar.status_code == 200, (role, calendar.text)
    for path in ("/api/v1/platform/tenants",):
        assert client.get(path, headers=h).status_code == 403
