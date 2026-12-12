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
ACADEMICS_READ = MEMBERS_ALLOWED | {"teacher", "counselor", "content_manager"}
ACADEMICS_MANAGE = {
    "organization_owner",
    "organization_admin",
    "school_admin",
    "principal",
    "academic_deputy",
}
REGIONS_MANAGE = {"organization_owner", "organization_admin"}
# Phase 5: content of the whole school; teachers author for their own classes.
CONTENT_MANAGE = ACADEMICS_MANAGE | {"content_manager"}
CONTENT_ACCESS = CONTENT_MANAGE | {"teacher"}
# Phase 6: assessment of the whole school; teachers set and grade work for their own classes.
ASSESSMENT_ACCESS = ACADEMICS_MANAGE | {"teacher"}
# Phase 9: the AI policy and its usage report belong to the organization's admins only.
AI_MANAGE = {"organization_owner", "organization_admin"}
# Phase 10: the school's learning picture and the engine's quality report; teachers see
# their own classes by relationship instead (tested in test_adaptive.py).
LEARNING_INSIGHTS = ACADEMICS_MANAGE | {"counselor"}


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
    # Phase 5: content management needs a content permission; learning is open to members
    # (what they see comes from their classes).
    assert client.get(f"{sbase}/contents", headers=h).status_code == (
        200 if role in CONTENT_ACCESS else 403
    )
    content = client.post(
        f"{sbase}/contents", headers=h, json={"kind": "lesson", "title": "درس", "body": "متن"}
    )
    # A teacher without classes gets 422 (they must publish to one of their classes).
    expected = 201 if role in CONTENT_MANAGE else 422 if role == "teacher" else 403
    assert content.status_code == expected, (role, content.text)
    assert client.get(f"{base}/learning/contents", headers=h).status_code == 200
    assert client.get(f"{base}/sync/changes", headers=h).status_code == 200
    # Phase 6: assignments and rubrics need an assessment permission; one's own assignments
    # are open to every member (what they see comes from their classes).
    for path in ("/assignments", "/rubrics", "/assignment-report", "/exams", "/question-banks"):
        assert client.get(f"{sbase}{path}", headers=h).status_code == (
            200 if role in ASSESSMENT_ACCESS else 403
        ), (role, path)
    rubric = client.post(
        f"{sbase}/rubrics",
        headers=h,
        json={"title": "روبریک", "criteria": [{"title": "درستی", "max_points": 5}]},
    )
    assert rubric.status_code == (201 if role in ASSESSMENT_ACCESS else 403), rubric.text
    assert client.get(f"{base}/my-assignments", headers=h).status_code == 200
    assert client.get(f"{base}/my-exams", headers=h).status_code == 200
    # Phase 9: everyone may ask whether the assistant is open to them and list their own
    # conversations; teacher drafts follow assessment, the knowledge index follows content.
    assert client.get(f"{base}/ai/status", headers=h).status_code == 200
    assert client.get(f"{base}/ai/conversations", headers=h).status_code == 200
    for path in ("/ai/policy", "/ai/usage"):
        assert client.get(f"{base}{path}", headers=h).status_code == (
            200 if role in AI_MANAGE else 403
        ), (role, path)
    assert client.get(f"{sbase}/ai/drafts", headers=h).status_code == (
        200 if role in ASSESSMENT_ACCESS else 403
    ), role
    assert client.get(f"{sbase}/ai/knowledge", headers=h).status_code == (
        200 if role in CONTENT_MANAGE else 403
    ), role
    # Phase 10: everyone may read their own learning path; the quality report needs the
    # learning-insights permission and hides the school otherwise (404, like other reads).
    assert client.get(f"{base}/my-learning", headers=h).status_code == 200
    assert client.get(f"{sbase}/learning/quality", headers=h).status_code == (
        200 if role in LEARNING_INSIGHTS else 404
    ), role
    for path in ("/api/v1/platform/tenants",):
        assert client.get(path, headers=h).status_code == 403
