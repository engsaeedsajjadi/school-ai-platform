"""The bulk load-test seeder (school_api/load_seed.py), on real PostgreSQL."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api import cli
from school_api.modules.attendance.models import AttendanceRecord
from school_api.modules.notifications.models import Notification
from tests.conftest import login
from tests.test_cli import SEED_PW

SHAPE = ["--schools", "2", "--classes", "6", "--students", "4", "--days", "5"]


@pytest.fixture
def seeded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    from school_api.dev_seed import SEED_PASSWORD_ENV

    monkeypatch.setenv(SEED_PASSWORD_ENV, SEED_PW)
    out = tmp_path / "load.json"
    assert cli.main(["seed-load", "--fixture", str(out), *SHAPE]) == 0
    data: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return data


def test_it_writes_the_rows_and_a_fixture_without_a_password(
    seeded: dict[str, Any], db: Session, tmp_path: Path
) -> None:
    counts = seeded["counts"]
    # 2 schools x 6 classes x 4 students; teachers: 3 subjects x 2 groups of five classes.
    students, teachers, guardians, admins = 48, 2 * 3 * 2, 24, 2
    assert counts["users"] == students + teachers + guardians + admins
    assert counts["enrollments"] == students
    assert counts["teacher_assignments"] == 2 * 6 * 3
    assert counts["attendance_records"] == students * 5
    assert counts["notifications"] == students * 20
    assert db.scalar(select(func.count()).select_from(AttendanceRecord)) == students * 5
    unread = db.scalar(
        select(func.count()).select_from(Notification).where(Notification.read_at.is_(None))
    )
    assert unread is not None
    assert 0 < unread < students * 20
    assert SEED_PW not in json.dumps(seeded)
    assert "password" not in json.dumps(seeded).lower()
    # A second run changes nothing, and an existing fixture file is never overwritten.
    again = tmp_path / "again.json"
    assert cli.main(["seed-load", "--fixture", str(again), *SHAPE]) == 1
    assert not again.exists()


def test_the_seeded_accounts_work_through_the_api(
    seeded: dict[str, Any], client: TestClient
) -> None:
    tid = seeded["tenant_id"]
    school = seeded["schools"][0]
    student = school["students"][0]
    token = login(client, student["email"], SEED_PW)
    auth = {"Authorization": f"Bearer {token}"}
    inbox = client.get(f"/api/v1/tenants/{tid}/notifications", headers=auth)
    assert inbox.status_code == 200
    unread = client.get(f"/api/v1/tenants/{tid}/notifications/unread-count", headers=auth)
    assert unread.status_code == 200 and unread.json()["count"] >= 1
    att = client.get(f"/api/v1/tenants/{tid}/my-attendance", headers=auth)
    assert att.status_code == 200

    teacher = school["teachers"][0]
    tauth = {"Authorization": f"Bearer {login(client, teacher['email'], SEED_PW)}"}
    roster = client.get(
        f"/api/v1/tenants/{tid}/schools/{school['school_id']}/classrooms/"
        f"{teacher['classroom_ids'][0]}/enrollments",
        headers=tauth,
    )
    assert roster.status_code == 200

    # A guardian sees their own child and not a child of another family.
    guardian = school["guardians"][0]
    gauth = {"Authorization": f"Bearer {login(client, guardian['email'], SEED_PW)}"}
    own = client.get(
        f"/api/v1/tenants/{tid}/my-children/{guardian['student_user_id']}/attendance",
        headers=gauth,
    )
    assert own.status_code == 200
    other = school["students"][1]["user_id"]
    assert other != guardian["student_user_id"]
    denied = client.get(f"/api/v1/tenants/{tid}/my-children/{other}/attendance", headers=gauth)
    assert denied.status_code in (403, 404)


def test_it_refuses_outside_development(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from school_api.core.config import get_settings
    from school_api.dev_seed import SEED_PASSWORD_ENV

    monkeypatch.setenv(SEED_PASSWORD_ENV, SEED_PW)
    monkeypatch.setenv("SCHOOL_ENVIRONMENT", "staging")
    monkeypatch.setenv("SCHOOL_COOKIE_SECURE", "true")
    get_settings.cache_clear()
    try:
        assert cli.main(["seed-load", "--fixture", str(tmp_path / "x.json")]) == 1
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_it_rejects_an_unreasonable_shape(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from school_api.dev_seed import SEED_PASSWORD_ENV

    monkeypatch.setenv(SEED_PASSWORD_ENV, SEED_PW)
    assert cli.main(["seed-load", "--fixture", str(tmp_path / "x.json"), "--students", "0"]) == 1
