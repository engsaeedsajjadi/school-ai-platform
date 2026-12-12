"""Excel import of students and teachers through the background job queue (phase 3b)."""

import csv
import io
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from school_api.core.context import correlation_id_var, get_correlation_id
from school_api.core.phone import normalize_phone
from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.identity.models import User
from school_api.modules.imports import service as imports
from school_api.modules.imports.models import ImportBatch
from school_api.modules.jobs import service as jobs
from school_api.modules.jobs.models import BackgroundJob
from school_api.modules.tenancy.models import Membership
from tests.conftest import (
    AdminSession,
    World,
    auth,
    grant,
    login,
    main_school,
    make_school,
    make_user,
)


def xlsx(rows: list[list[object]], header: list[str] | None = None) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(header or ["نام و نام خانوادگی", "ایمیل", "تلفن همراه"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def url(tenant_id: object, path: str = "") -> str:
    return f"/api/v1/tenants/{tenant_id}/imports{path}"


def upload(
    client: TestClient,
    token: str,
    tenant_id: object,
    school_id: object,
    data: bytes,
    kind: str = "students",
) -> Any:
    return client.post(
        url(tenant_id),
        data={"kind": kind, "school_id": str(school_id)},
        files={"file": ("class-7.xlsx", data, imports.XLSX_MEDIA_TYPE)},
        headers=auth(token),
    )


def work() -> int:
    return jobs.run_pending(get_sessionmaker())


# --- Parsing --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("09121234567", "+989121234567"),
        ("۰۹۱۲ ۱۲۳ ۴۵۶۷", "+989121234567"),
        ("9121234567", "+989121234567"),
        ("+98 912-123-4567", "+989121234567"),
        ("00989121234567", "+989121234567"),
        ("12345", None),
        ("phone", None),
    ],
)
def test_normalize_phone(raw: str, expected: str | None) -> None:
    assert normalize_phone(raw) == expected


def test_parse_rows_maps_headers_and_skips_empty_rows() -> None:
    data = xlsx(
        [["Ali Test", "ali@example.com"], [None, None], ["  Sara  ", "sara@example.com"]],
        header=["Email", "Name"][::-1],
    )
    # Row numbers are the worksheet's: the blank row 3 is skipped but still counted.
    assert imports.parse_rows(data) == [
        (2, {"display_name": "Ali Test", "email": "ali@example.com"}),
        (4, {"display_name": "Sara", "email": "sara@example.com"}),
    ]


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"PK\x03\x04 not really a zip", "not_xlsx"),
        (xlsx([], header=["something", "else"]), "missing_columns"),
        (xlsx([]), "empty_file"),
    ],
)
def test_parse_rows_rejects_unusable_files(data: bytes, code: str) -> None:
    with pytest.raises(imports.FileRejectedError) as err:
        imports.parse_rows(data)
    assert err.value.code == code


def test_parse_rows_rejects_a_zip_bomb_before_opening_it() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/worksheets/sheet1.xml", b"\0" * (imports.MAX_UNCOMPRESSED_BYTES + 1))
    assert len(buf.getvalue()) < imports.MAX_FILE_BYTES  # small on the wire
    with pytest.raises(imports.FileRejectedError) as err:
        imports.parse_rows(buf.getvalue())
    assert err.value.code == "file_too_large"


def test_parse_rows_limits_the_number_of_rows() -> None:
    data = xlsx([[f"P {i}", f"p{i}@example.com"] for i in range(imports.MAX_ROWS + 1)])
    with pytest.raises(imports.FileRejectedError) as err:
        imports.parse_rows(data)
    assert err.value.code == "too_many_rows"


def test_template_is_a_valid_empty_import(client: TestClient, world: World) -> None:
    owner = login(client, "owner@a.example.com")
    r = client.get(
        url(world.tenant_a.id, "/template"), params={"kind": "teachers"}, headers=auth(owner)
    )
    assert r.status_code == 200
    assert r.headers["content-type"] == imports.XLSX_MEDIA_TYPE
    with pytest.raises(imports.FileRejectedError) as err:
        imports.parse_rows(r.content)
    assert err.value.code == "empty_file"  # headers are recognised, no people yet


# --- End to end -----------------------------------------------------------------------------


def test_upload_validate_commit_and_first_login(
    client: TestClient, world: World, db: Session
) -> None:
    school = main_school(db, world.tenant_a)
    owner = login(client, "owner@a.example.com")
    data = xlsx(
        [
            ["New Student", "New.Student@Example.com", "۰۹۱۲۱۲۳۴۵۶۷"],
            ["Teacher Also Student", "teacher@a.example.com", None],
            ["Bad Email", "not-an-email", None],
            ["Twice", "new.student@example.com", None],
            ["Already", "student@a.example.com", None],
            [None, "nameless@example.com", None],
            ["Bad Phone", "phone@example.com", "123"],
        ]
    )
    r = upload(client, owner, world.tenant_a.id, school.id, data)
    assert r.status_code == 202, r.text
    batch_id = r.json()["id"]
    assert r.json()["status"] == "validating"
    assert work() == 1

    detail = client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(owner)).json()
    assert detail["status"] == "validated"
    assert (detail["total_rows"], detail["valid_rows"], detail["invalid_rows"]) == (7, 2, 4)
    rows = {r["row_number"]: (r["status"], r["issues"]) for r in detail["rows"]}
    assert rows == {
        2: ("valid", []),
        3: ("valid", ["existing_account"]),
        4: ("invalid", ["email_invalid"]),
        5: ("invalid", ["email_duplicate_in_file"]),
        6: ("skipped", ["already_member"]),
        7: ("invalid", ["name_required"]),
        8: ("invalid", ["phone_invalid"]),
    }
    assert detail["rows"][0]["email"] == "new.student@example.com"
    assert detail["rows"][0]["phone"] == "+989121234567"
    # nothing exists yet
    assert db.scalar(select(User).where(User.email == "new.student@example.com")) is None

    r = client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    assert r.status_code == 202 and r.json()["status"] == "committing"
    # a second commit request is a conflict, not a second run
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    assert r.status_code == 409
    assert work() == 1

    batch = client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(owner)).json()
    assert batch["status"] == "committed"
    assert (batch["created_accounts"], batch["linked_accounts"]) == (1, 1)
    assert batch["credentials_available"] is True
    db.expire_all()
    student_roles = db.scalars(
        select(Membership.user_id).where(
            Membership.tenant_id == world.tenant_a.id,
            Membership.role == "student",
            Membership.school_id == school.id,
        )
    ).all()
    new_user = db.scalar(select(User).where(User.email == "new.student@example.com"))
    assert new_user is not None and new_user.must_change_password
    assert new_user.phone == "+989121234567"
    assert {new_user.id, world.teacher_a.id, world.student_a.id} == set(student_roles)
    # the stored file is gone once committed
    assert db.scalar(select(ImportBatch.file_data).where(ImportBatch.id == batch_id)) is None

    # temporary passwords: once, for the uploader
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/credentials"), headers=auth(owner))
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    lines = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert lines[0] == ["نام و نام خانوادگی", "ایمیل", "رمز موقت"]
    assert [line[:2] for line in lines[1:]] == [["New Student", "new.student@example.com"]]
    temp_password = lines[1][2]
    assert len(temp_password) >= 12
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/credentials"), headers=auth(owner))
    assert r.status_code == 410

    # first login: everything but /me, /password and /logout asks for a new password
    r = client.post(
        "/api/v1/auth/login", json={"email": "new.student@example.com", "password": temp_password}
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    assert r.json()["user"]["must_change_password"] is True
    tenant = f"/api/v1/tenants/{world.tenant_a.id}/access"
    r = client.get(tenant, headers=auth(token))
    assert r.status_code == 403 and r.json()["error"]["code"] == "password_change_required"
    r = client.post(
        "/api/v1/auth/password",
        json={"current_password": temp_password, "new_password": "a-new-long-password"},
        headers=auth(token),
    )
    assert r.status_code == 200 and r.json()["must_change_password"] is False
    assert client.get(tenant, headers=auth(token)).status_code == 200


def test_import_permissions_and_scope(client: TestClient, world: World, db: Session) -> None:
    main = main_school(db, world.tenant_a)
    north = make_school(db, world.tenant_a, "north")
    north_admin = make_user(db, "admin-north@a.example.com")
    grant(db, north_admin, world.tenant_a, "school_admin", school=north)
    db.commit()
    data = xlsx([["Someone", "someone@example.com"]])
    owner = login(client, "owner@a.example.com")
    batch_id = upload(client, owner, world.tenant_a.id, main.id, data).json()["id"]

    other = login(client, "admin-north@a.example.com")
    # cannot import into another school, nor see or commit that school's batch
    assert upload(client, other, world.tenant_a.id, main.id, data).status_code == 403
    assert (
        client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(other)).status_code == 404
    )
    assert client.get(url(world.tenant_a.id), headers=auth(other)).json() == []
    # but can import into their own school
    assert upload(client, other, world.tenant_a.id, north.id, data).status_code == 202
    # teachers have no import at all; tenant B does not see tenant A
    teacher = login(client, "teacher@a.example.com")
    assert upload(client, teacher, world.tenant_a.id, main.id, data).status_code == 403
    b = login(client, "owner@b.example.com")
    assert client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(b)).status_code == 404
    assert client.get(url(world.tenant_b.id, f"/{batch_id}"), headers=auth(b)).status_code == 404
    # a school of tenant B cannot be targeted from tenant A
    b_school = main_school(db, world.tenant_b)
    assert upload(client, owner, world.tenant_a.id, b_school.id, data).status_code == 404


def test_only_the_uploader_gets_the_passwords(
    client: TestClient, world: World, db: Session
) -> None:
    co_owner = make_user(db, "co-owner@a.example.com")
    grant(db, co_owner, world.tenant_a, "organization_owner")
    db.commit()
    owner = login(client, "owner@a.example.com")
    school = main_school(db, world.tenant_a)
    batch_id = upload(
        client, owner, world.tenant_a.id, school.id, xlsx([["N", "n@example.com"]])
    ).json()["id"]
    work()
    client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    work()
    other = login(client, "co-owner@a.example.com")
    listed = client.get(url(world.tenant_a.id), headers=auth(other)).json()
    assert listed[0]["credentials_available"] is False
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/credentials"), headers=auth(other))
    assert r.status_code == 403
    # after expiry, nobody gets them and the ciphertext is erased
    with AdminSession() as s:
        s.execute(
            text("UPDATE import_batches SET credentials_expires_at = now() - interval '1 minute'")
        )
        s.commit()
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/credentials"), headers=auth(owner))
    assert r.status_code == 410
    with AdminSession() as s:
        assert s.scalar(select(ImportBatch.credentials_enc)) is None


def test_invalid_file_and_oversized_upload(client: TestClient, world: World, db: Session) -> None:
    owner = login(client, "owner@a.example.com")
    school = main_school(db, world.tenant_a)
    r = upload(client, owner, world.tenant_a.id, school.id, b"name,email\nA,a@example.com\n")
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_xlsx"
    big = b"PK" + b"\0" * imports.MAX_FILE_BYTES
    r = upload(client, owner, world.tenant_a.id, school.id, big)
    assert r.status_code == 413
    r = upload(client, owner, world.tenant_a.id, school.id, xlsx([], header=["x"]))
    batch_id = r.json()["id"]
    work()
    batch = client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(owner)).json()
    assert (batch["status"], batch["error"]) == ("invalid", "missing_columns")
    r = client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    assert r.status_code == 409


# --- Password change ------------------------------------------------------------------------


def test_password_change_rules(client: TestClient, world: World) -> None:
    other_session = login(client, "teacher@a.example.com")
    token = login(client, "teacher@a.example.com")
    path = "/api/v1/auth/password"
    r = client.post(
        path,
        json={"current_password": "wrong-password", "new_password": "another-long-password"},
        headers=auth(token),
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_password"
    r = client.post(
        path,
        json={"current_password": "correct-horse-battery-staple", "new_password": "short"},
        headers=auth(token),
    )
    assert r.status_code == 422
    same = "correct-horse-battery-staple"
    r = client.post(
        path, json={"current_password": same, "new_password": same}, headers=auth(token)
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "password_unchanged"
    r = client.post(
        path,
        json={"current_password": same, "new_password": "another-long-password"},
        headers=auth(token),
    )
    assert r.status_code == 200
    # this session continues, the other one is signed out
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(other_session)).status_code == 401
    login(client, "teacher@a.example.com", "another-long-password")


# --- Job queue ------------------------------------------------------------------------------


@pytest.fixture
def flaky_kind() -> Any:
    calls: dict[str, int] = {"run": 0, "final": 0}

    def run(db: Session, payload: dict[str, Any]) -> None:
        calls["run"] += 1
        raise RuntimeError("boom")

    def final(db: Session, payload: dict[str, Any]) -> None:
        calls["final"] += 1

    jobs.register("test.flaky", jobs.JobHandler(run, final))
    yield calls
    jobs.HANDLERS.pop("test.flaky", None)


def test_undownloaded_passwords_are_erased_at_expiry(
    client: TestClient, world: World, db: Session
) -> None:
    owner = login(client, "owner@a.example.com")
    school = main_school(db, world.tenant_a)
    batch_id = upload(
        client, owner, world.tenant_a.id, school.id, xlsx([["N", "n@example.com"]])
    ).json()["id"]
    work()
    client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    work()
    assert work() == 0  # the purge waits for the 24-hour window
    with AdminSession() as s:
        assert s.scalar(select(ImportBatch.credentials_enc)) is not None
        s.execute(
            text("UPDATE import_batches SET credentials_expires_at = now() - interval '1 minute'")
        )
        s.execute(
            text(
                "UPDATE background_jobs SET run_after = now() - interval '1 second' "
                "WHERE kind = 'import.purge_credentials'"
            )
        )
        s.commit()
    assert work() == 1
    with AdminSession() as s:
        batch = s.scalars(select(ImportBatch)).one()
        assert (batch.credentials_enc, batch.credentials_expires_at) == (None, None)


def test_role_at_another_school_does_not_skip_the_row(
    client: TestClient, world: World, db: Session
) -> None:
    north = make_school(db, world.tenant_a, "north")
    grant(db, make_user(db, "both@example.com"), world.tenant_a, "student", north)
    db.commit()
    owner = login(client, "owner@a.example.com")
    school = main_school(db, world.tenant_a)
    batch_id = upload(
        client, owner, world.tenant_a.id, school.id, xlsx([["Both", "both@example.com"]])
    ).json()["id"]
    work()
    detail = client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(owner)).json()
    assert [r["status"] for r in detail["rows"]] == ["valid"]
    client.post(url(world.tenant_a.id, f"/{batch_id}/commit"), headers=auth(owner))
    work()
    detail = client.get(url(world.tenant_a.id, f"/{batch_id}"), headers=auth(owner)).json()
    assert [r["status"] for r in detail["rows"]] == ["linked"]
    schools = db.scalars(
        select(Membership.school_id)
        .where(Membership.role == "student")
        .join(User, User.id == Membership.user_id)
        .where(User.email == "both@example.com")
    ).all()
    assert set(schools) == {north.id, school.id}


def _enqueue(world: World, kind: str) -> uuid.UUID:
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        job = jobs.enqueue(s, world.tenant_a.id, kind, {})
        s.commit()
        return job.id


def _make_runnable(job_id: uuid.UUID) -> None:
    with AdminSession() as s:
        s.execute(
            text(
                "UPDATE background_jobs SET run_after = now() - interval '1 second' WHERE id = :i"
            ),
            {"i": job_id},
        )
        s.commit()


def test_failing_job_is_retried_with_backoff_then_fails(world: World, flaky_kind: Any) -> None:
    job_id = _enqueue(world, "test.flaky")
    assert work() == 1
    with AdminSession() as s:
        job = s.get(BackgroundJob, job_id)
        assert job is not None
        assert (job.status, job.attempts) == ("queued", 1)
        assert job.run_after > datetime.now(UTC)  # backoff: not runnable right away
        assert job.last_error == "RuntimeError: boom"
    assert work() == 0
    for _ in range(jobs.MAX_ATTEMPTS - 1):
        _make_runnable(job_id)
        assert work() == 1
    with AdminSession() as s:
        job = s.get(BackgroundJob, job_id)
        assert job is not None and (job.status, job.attempts) == ("failed", jobs.MAX_ATTEMPTS)
    assert flaky_kind == {"run": jobs.MAX_ATTEMPTS, "final": 1}


def test_a_locked_job_is_skipped_and_a_stale_one_is_reclaimed(
    world: World, flaky_kind: Any
) -> None:
    job_id = _enqueue(world, "test.flaky")
    with AdminSession() as s:
        s.execute(text("SELECT 1 FROM background_jobs WHERE id = :i FOR UPDATE"), {"i": job_id})
        assert work() == 0  # another worker holds it: SKIP LOCKED, no double run
        s.rollback()
    with AdminSession() as s:
        s.execute(
            text(
                "UPDATE background_jobs SET status = 'running', attempts = 1, locked_by = 'dead', "
                "locked_at = :t WHERE id = :i"
            ),
            {"t": datetime.now(UTC) - jobs.STALE_AFTER - timedelta(minutes=1), "i": job_id},
        )
        s.commit()
    assert work() == 1  # its worker died: picked up again
    assert flaky_kind["run"] == 1


def test_jobs_and_imports_are_tenant_isolated(
    client: TestClient, world: World, db: Session
) -> None:
    owner = login(client, "owner@a.example.com")
    upload(
        client,
        owner,
        world.tenant_a.id,
        main_school(db, world.tenant_a).id,
        xlsx([["A", "a@example.com"]]),
    )
    with get_sessionmaker()() as s:
        for model in (BackgroundJob, ImportBatch):
            assert s.scalar(select(func.count()).select_from(model)) == 0
        set_tenant(s, world.tenant_b.id)
        for model in (BackgroundJob, ImportBatch):
            assert s.scalar(select(func.count()).select_from(model)) == 0
    with get_sessionmaker()() as s:
        set_tenant(s, world.tenant_a.id)
        assert s.scalar(select(func.count()).select_from(ImportBatch)) == 1


def test_a_job_runs_under_the_correlation_id_of_the_request_that_queued_it(
    world: World,
) -> None:
    seen: list[str | None] = []

    def run(db: Session, payload: dict[str, Any]) -> None:
        seen.append(get_correlation_id())

    jobs.register("test.trace", jobs.JobHandler(run))
    try:
        token = correlation_id_var.set("req-trace-0001")
        try:
            traced = _enqueue(world, "test.trace")
        finally:
            correlation_id_var.reset(token)
        untraced = _enqueue(world, "test.trace")  # queued outside any request
        with AdminSession() as s:
            assert s.get(BackgroundJob, traced).correlation_id == "req-trace-0001"  # type: ignore[union-attr]
            assert s.get(BackgroundJob, untraced).correlation_id is None  # type: ignore[union-attr]
        assert work() == 2
    finally:
        jobs.HANDLERS.pop("test.trace", None)
    assert seen[0] == "req-trace-0001"
    assert seen[1] is not None and len(seen[1]) == 32  # a fresh id of its own, not None
    assert get_correlation_id() is None  # the worker does not leak the job's id
