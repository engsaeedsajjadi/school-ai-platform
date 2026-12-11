"""Phase 5: learning content, files with signed URLs, learning paths, progress and the offline
sync protocol (idempotent operations, merge and conflict rules, change cursors)."""

import io
import os
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from school_api.core.config import get_settings
from school_api.core.storage import get_store, storage_configured
from school_api.main import create_app
from school_api.modules.jobs.models import BackgroundJob
from school_api.modules.lms.models import Content
from tests.conftest import World, auth, grant, login, main_school, make_user, random_uuid
from tests.test_phase_3 import Academic, build_academics, s_url, t_url

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + b"x" * 2000
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


@pytest.fixture
def storage() -> None:
    settings = get_settings()
    if not storage_configured(settings):
        if os.environ.get("SCHOOL_TEST_REQUIRE_STORAGE"):
            pytest.fail("object storage is required here but SCHOOL_STORAGE_* is not set")
        pytest.skip("object storage not configured (SCHOOL_STORAGE_ENDPOINT_URL)")
    get_store(settings).ensure_bucket()


@dataclass
class Lms:
    ac: Academic
    owner: dict[str, str]
    teacher: dict[str, str]
    student: dict[str, str]  # enrolled in class_a
    other_student: dict[str, str]  # enrolled in class_b
    course: str
    unit: str

    @property
    def tid(self) -> uuid.UUID:
        return self.ac.school.tenant_id

    @property
    def sid(self) -> uuid.UUID:
        return self.ac.school.id

    def s(self, path: str) -> str:
        return s_url(self.tid, self.sid, path)

    def t(self, path: str) -> str:
        return t_url(self.tid, path)


@pytest.fixture
def lms(client: TestClient, world: World, db: Session) -> Lms:
    token = login(client, "owner@a.example.com")
    owner = auth(token)
    ac = build_academics(client, token, world.tenant_a.id, main_school(db, world.tenant_a))
    other = make_user(db, "student2@a.example.com")
    grant(db, other, world.tenant_a, "student")
    db.commit()

    def post(path: str, body: dict[str, object]) -> str:
        r = client.post(s_url(world.tenant_a.id, ac.school.id, path), json=body, headers=owner)
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    post(
        "/teacher-assignments",
        {
            "classroom_id": ac.class_a,
            "subject_id": ac.subject,
            "teacher_user_id": str(world.teacher_a.id),
        },
    )
    post(f"/classrooms/{ac.class_a}/enrollments", {"student_user_id": str(world.student_a.id)})
    post(f"/classrooms/{ac.class_b}/enrollments", {"student_user_id": str(other.id)})
    course = post(
        "/courses",
        {
            "academic_year_id": ac.year,
            "subject_id": ac.subject,
            "grade_level_id": ac.grade,
            "title": "ریاضی هفتم",
        },
    )
    unit = post(f"/courses/{course}/units", {"title": "فصل ۱: عددهای صحیح"})
    return Lms(
        ac,
        owner,
        auth(login(client, "teacher@a.example.com")),
        auth(login(client, "student@a.example.com")),
        auth(login(client, "student2@a.example.com")),
        course,
        unit,
    )


def _lesson(client: TestClient, lms: Lms, **extra: Any) -> dict[str, Any]:
    body = {
        "kind": "lesson",
        "title": "درسنامه عددهای صحیح",
        "body": "عدد صحیح یعنی ...",
        "course_id": lms.course,
        "unit_id": lms.unit,
        "classroom_ids": [lms.ac.class_a],
        **extra,
    }
    r = client.post(lms.s("/contents"), json=body, headers=lms.owner)
    assert r.status_code == 201, r.text
    return dict(r.json())


def _publish(
    client: TestClient, lms: Lms, content_id: str, headers: dict[str, str] | None = None
) -> Any:
    return client.patch(
        lms.s(f"/contents/{content_id}"), json={"status": "published"}, headers=headers or lms.owner
    )


def _published_lesson(client: TestClient, lms: Lms, **extra: Any) -> str:
    cid = str(_lesson(client, lms, **extra)["id"])
    r = _publish(client, lms, cid)
    assert r.status_code == 200, r.text
    return cid


def _upload(
    client: TestClient,
    lms: Lms,
    content_id: str,
    data: bytes,
    name: str,
    headers: dict[str, str] | None = None,
) -> Any:
    return client.post(
        lms.s(f"/contents/{content_id}/versions"),
        files={"file": (name, io.BytesIO(data), "application/octet-stream")},
        headers=headers or lms.owner,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


# --- Content management ---------------------------------------------------------------------


def test_lesson_is_filed_published_and_seen_only_by_its_audience(
    client: TestClient, lms: Lms
) -> None:
    created = _lesson(client, lms)
    assert created["status"] == "draft"
    assert created["course_title"] == "ریاضی هفتم" and created["unit_title"].startswith("فصل ۱")
    assert created["subject_name"] == "ریاضی" and created["grade_level_id"] == lms.ac.grade
    # A draft is invisible to learners.
    assert client.get(lms.t("/learning/contents"), headers=lms.student).json() == []
    r = _publish(client, lms, created["id"])
    assert r.status_code == 200 and r.json()["row_version"] == 2
    seen = client.get(lms.t("/learning/contents"), headers=lms.student).json()
    assert [c["id"] for c in seen] == [created["id"]]
    assert seen[0]["unit_position"] == 1
    # Not published to class_b.
    assert client.get(lms.t("/learning/contents"), headers=lms.other_student).json() == []
    r = client.get(lms.t(f"/learning/contents/{created['id']}"), headers=lms.other_student)
    assert r.status_code == 404
    # The teacher of class_a sees it too (read-only in management).
    mine = client.get(lms.s("/contents"), headers=lms.teacher).json()
    assert [(c["id"], c["editable"]) for c in mine] == [(created["id"], False)]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"body": "   "}, "body"),  # a lesson needs its text
        ({"classroom_ids": []}, "classroom_ids"),  # and an audience
    ],
)
def test_publishing_needs_text_and_audience(
    client: TestClient, lms: Lms, body: dict[str, Any], field: str
) -> None:
    cid = _lesson(client, lms)["id"]
    r = client.patch(
        lms.s(f"/contents/{cid}"), json={**body, "status": "published"}, headers=lms.owner
    )
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == field


def test_file_kind_cannot_be_published_without_a_file(client: TestClient, lms: Lms) -> None:
    r = client.post(
        lms.s("/contents"),
        json={"kind": "pdf", "title": "جزوه", "classroom_ids": [lms.ac.class_a]},
        headers=lms.owner,
    )
    assert r.status_code == 201
    r = _publish(client, lms, r.json()["id"])
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "current_version_id"


def test_placement_is_validated(client: TestClient, lms: Lms, world: World) -> None:
    # A unit without its course, a body on a file kind, an unknown course.
    for body, code in (
        ({"kind": "lesson", "title": "x", "unit_id": lms.unit}, 422),
        ({"kind": "pdf", "title": "x", "body": "متن"}, 422),
        ({"kind": "lesson", "title": "x", "course_id": random_uuid()}, 404),
        ({"kind": "lesson", "title": "x", "classroom_ids": [random_uuid()]}, 404),
        (
            {
                "kind": "lesson",
                "title": "x",
                "available_from": "2027-01-02T00:00:00Z",
                "available_until": "2027-01-01T00:00:00Z",
            },
            422,
        ),
    ):
        r = client.post(lms.s("/contents"), json=body, headers=lms.owner)
        assert r.status_code == code, (body, r.text)


def test_teacher_authors_only_for_own_classes(client: TestClient, lms: Lms) -> None:
    base = {"kind": "lesson", "title": "تمرین", "body": "متن"}
    r = client.post(
        lms.s("/contents"), json={**base, "classroom_ids": [lms.ac.class_b]}, headers=lms.teacher
    )
    assert r.status_code == 403
    r = client.post(lms.s("/contents"), json=base, headers=lms.teacher)
    assert r.status_code == 422  # must pick one of their classes
    r = client.post(
        lms.s("/contents"), json={**base, "classroom_ids": [lms.ac.class_a]}, headers=lms.teacher
    )
    assert r.status_code == 201 and r.json()["editable"] is True
    own = r.json()["id"]
    assert _publish(client, lms, own, lms.teacher).status_code == 200
    # Cannot widen the audience to a class they do not teach.
    r = client.patch(
        lms.s(f"/contents/{own}"),
        json={"classroom_ids": [lms.ac.class_a, lms.ac.class_b]},
        headers=lms.teacher,
    )
    assert r.status_code == 403
    # The manager's item for class_a: visible to the teacher, not editable.
    managers = _published_lesson(client, lms)
    r = client.patch(lms.s(f"/contents/{managers}"), json={"title": "x"}, headers=lms.teacher)
    assert r.status_code == 403
    # The manager's item for class_b only: invisible to the teacher.
    only_b = _published_lesson(client, lms, classroom_ids=[lms.ac.class_b])
    assert client.get(lms.s(f"/contents/{only_b}"), headers=lms.teacher).status_code == 404
    # A student has no content management at all.
    assert client.get(lms.s("/contents"), headers=lms.student).status_code == 403


def test_other_tenant_and_other_school_cannot_reach_content(
    client: TestClient, lms: Lms, world: World
) -> None:
    cid = _published_lesson(client, lms)
    owner_b = auth(login(client, "owner@b.example.com"))
    assert client.get(lms.s(f"/contents/{cid}"), headers=owner_b).status_code == 404
    assert client.get(lms.t("/learning/contents"), headers=owner_b).status_code == 404
    # Tenant B's own routes do not resolve tenant A's ids.
    r = client.get(t_url(world.tenant_b.id, f"/learning/contents/{cid}"), headers=owner_b)
    assert r.status_code == 404
    r = client.post(
        t_url(world.tenant_b.id, "/sync"),
        json={
            "client_id": "dev-b",
            "operations": [
                {
                    "kind": "progress",
                    "op_id": random_uuid(),
                    "content_id": cid,
                    "occurred_at": _now(),
                    "viewed": True,
                }
            ],
        },
        headers=owner_b,
    )
    assert r.status_code == 200 and r.json()["results"][0]["status"] == "rejected"


def test_availability_window_hides_items(client: TestClient, lms: Lms) -> None:
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    _published_lesson(
        client,
        lms,
        available_until=past,
        available_from=(datetime.now(UTC) - timedelta(days=3)).isoformat(),
    )
    _published_lesson(client, lms, available_from=future)
    open_now = _published_lesson(client, lms, available_until=future)
    seen = client.get(lms.t("/learning/contents"), headers=lms.student).json()
    assert [c["id"] for c in seen] == [open_now]


def test_archived_items_disappear_and_used_items_cannot_be_deleted(
    client: TestClient, lms: Lms
) -> None:
    cid = _published_lesson(client, lms)
    r = client.post(
        lms.t(f"/learning/contents/{cid}/progress"),
        json={"op_id": random_uuid(), "client_id": "web", "occurred_at": _now(), "viewed": True},
        headers=lms.student,
    )
    assert r.status_code == 200
    r = client.delete(lms.s(f"/contents/{cid}"), headers=lms.owner)
    assert r.status_code == 409 and r.json()["error"]["code"] == "content_in_use"
    r = client.patch(lms.s(f"/contents/{cid}"), json={"status": "archived"}, headers=lms.owner)
    assert r.status_code == 200
    assert client.get(lms.t("/learning/contents"), headers=lms.student).json() == []
    # Its course and unit cannot be deleted while content is filed under them.
    assert client.delete(lms.s(f"/courses/{lms.course}"), headers=lms.owner).status_code == 409
    r = client.delete(lms.s(f"/courses/{lms.course}/units/{lms.unit}"), headers=lms.owner)
    assert r.status_code == 409


# --- Files ----------------------------------------------------------------------------------


@pytest.mark.usefixtures("storage")
def test_upload_versions_and_signed_download(client: TestClient, lms: Lms, db: Session) -> None:
    r = client.post(
        lms.s("/contents"),
        json={
            "kind": "pdf",
            "title": "جزوه فصل ۱",
            "classroom_ids": [lms.ac.class_a],
            "course_id": lms.course,
        },
        headers=lms.owner,
    )
    cid = r.json()["id"]
    v1 = _upload(client, lms, cid, PDF, "jozve.pdf")
    assert v1.status_code == 201, v1.text
    assert (v1.json()["version"], v1.json()["mime_type"]) == (1, "application/pdf")
    assert v1.json()["size_bytes"] == len(PDF)
    second = PDF.replace(b"x" * 10, b"y" * 10, 1)
    v2 = _upload(client, lms, cid, second, "../../etc/passwd.pdf")
    assert v2.status_code == 201 and v2.json()["version"] == 2
    assert v2.json()["file_name"] == "passwd.pdf"  # no path parts survive
    assert _publish(client, lms, cid).status_code == 200
    item = client.get(lms.t(f"/learning/contents/{cid}"), headers=lms.student).json()
    assert item["version"]["version"] == 2

    d = client.post(
        lms.t(f"/learning/contents/{cid}/download"),
        json={"purpose": "offline"},
        headers=lms.student,
    )
    assert d.status_code == 200, d.text
    url = d.json()["url"]
    assert url.startswith("/api/v1/files/") and d.json()["offline_expires_at"] is not None
    # The signed URL needs no Authorization header (a <video> tag cannot send one).
    f = client.get(url)
    assert f.status_code == 200 and f.content == second
    assert f.headers["content-type"] == "application/pdf"
    assert f.headers["x-content-type-options"] == "nosniff"
    assert f.headers["accept-ranges"] == "bytes"
    part = client.get(url, headers={"Range": "bytes=0-4"})
    assert part.status_code == 206 and part.content == b"%PDF-"
    assert part.headers["content-range"] == f"bytes 0-4/{len(second)}"
    tail = client.get(url, headers={"Range": "bytes=-3"})
    assert tail.status_code == 206 and tail.content == second[-3:]
    assert client.get(url, headers={"Range": f"bytes={len(second) + 5}-"}).status_code == 416
    # A tampered or foreign token is just "not found".
    assert client.get(url[:-2] + ("aa" if not url.endswith("aa") else "bb")).status_code == 404
    assert client.get("/api/v1/files/not-a-token").status_code == 404
    # Going back to version 1.
    r = client.patch(
        lms.s(f"/contents/{cid}"), json={"current_version_id": v1.json()["id"]}, headers=lms.owner
    )
    assert r.status_code == 200 and r.json()["current_version"]["version"] == 1
    versions = client.get(lms.s(f"/contents/{cid}/versions"), headers=lms.owner).json()
    assert [v["version"] for v in versions] == [2, 1]
    # Every signed URL handed out was recorded.
    count = db.scalar(
        text("SELECT count(*) FROM content_downloads WHERE content_id = :c"), {"c": cid}
    )
    assert count == 1


@pytest.mark.usefixtures("storage")
def test_file_tokens_expire_and_cannot_be_forged_or_reused_elsewhere(
    client: TestClient, lms: Lms, world: World
) -> None:
    r = client.post(
        lms.s("/contents"),
        json={"kind": "pdf", "title": "جزوه", "classroom_ids": [lms.ac.class_a]},
        headers=lms.owner,
    )
    cid = r.json()["id"]
    vid = _upload(client, lms, cid, PDF, "a.pdf").json()["id"]
    settings = get_settings()
    now = datetime.now(UTC)

    def mint(**over: Any) -> str:
        claims = {
            "sub": str(uuid.uuid4()),
            "tid": str(lms.tid),
            "vid": vid,
            "iss": settings.jwt_issuer,
            "aud": "school-ai-platform-files",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        } | over
        return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")

    assert client.get(f"/api/v1/files/{mint()}").status_code == 200  # the control case
    expired = mint(iat=now - timedelta(hours=2), exp=now - timedelta(hours=1))
    assert client.get(f"/api/v1/files/{expired}").status_code == 404
    # A sign-in token is not a file token, even when signed with the same key.
    assert client.get(f"/api/v1/files/{mint(aud='school-ai-platform')}").status_code == 404
    # Pointing a token at another tenant does not reach this tenant's file (RLS).
    assert client.get(f"/api/v1/files/{mint(tid=str(world.tenant_b.id))}").status_code == 404
    forged = jwt.encode(
        jwt.decode(mint(), options={"verify_signature": False}),
        "a-different-key-that-is-long-enough-to-sign",  # gitleaks:allow
        algorithm="HS256",
    )
    assert client.get(f"/api/v1/files/{forged}").status_code == 404


@pytest.mark.usefixtures("storage")
@pytest.mark.parametrize(
    ("kind", "data", "name"),
    [
        ("pdf", b"<html><script>alert(1)</script></html>", "evil.pdf"),  # not what it claims
        ("image", PDF, "photo.png"),  # a real PDF, but not an image
        ("video", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "clip.mp4"),
    ],
)
def test_upload_checks_the_real_file_type(
    client: TestClient, lms: Lms, kind: str, data: bytes, name: str
) -> None:
    cid = client.post(
        lms.s("/contents"), json={"kind": kind, "title": "x"}, headers=lms.owner
    ).json()["id"]
    r = _upload(client, lms, cid, data, name)
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_file_type"


@pytest.mark.usefixtures("storage")
def test_offline_copy_respects_the_downloadable_flag(client: TestClient, lms: Lms) -> None:
    r = client.post(
        lms.s("/contents"),
        json={
            "kind": "image",
            "title": "نمودار",
            "classroom_ids": [lms.ac.class_a],
            "downloadable": False,
        },
        headers=lms.owner,
    )
    cid = r.json()["id"]
    assert _upload(client, lms, cid, PNG, "chart.png").status_code == 201
    assert _publish(client, lms, cid).status_code == 200
    url = f"/learning/contents/{cid}/download"
    r = client.post(lms.t(url), json={"purpose": "offline"}, headers=lms.student)
    assert r.status_code == 403 and r.json()["error"]["code"] == "download_not_allowed"
    r = client.post(lms.t(url), json={"purpose": "view"}, headers=lms.student)
    assert r.status_code == 200 and r.json()["offline_expires_at"] is None
    # The student of another class cannot get a URL at all.
    assert client.post(lms.t(url), json={}, headers=lms.other_student).status_code == 404


@pytest.mark.usefixtures("storage")
def test_deleting_content_queues_its_files_for_removal(
    client: TestClient, lms: Lms, db: Session
) -> None:
    cid = client.post(
        lms.s("/contents"), json={"kind": "pdf", "title": "x"}, headers=lms.owner
    ).json()["id"]
    key_version = _upload(client, lms, cid, PDF, "a.pdf").json()["id"]
    assert client.delete(lms.s(f"/contents/{cid}"), headers=lms.owner).status_code == 204
    job = db.scalar(select(BackgroundJob).where(BackgroundJob.kind == "lms.delete_objects"))
    assert job is not None and job.payload["keys"][0].endswith(key_version)
    assert job.payload["keys"][0].startswith(f"{lms.tid}/{lms.sid}/contents/{cid}/")


def test_upload_without_storage_is_a_clear_503(
    client: TestClient, lms: Lms, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCHOOL_STORAGE_ENDPOINT_URL", "")
    get_settings.cache_clear()
    try:
        cid = client.post(
            lms.s("/contents"), json={"kind": "pdf", "title": "x"}, headers=lms.owner
        ).json()["id"]
        r = _upload(client, lms, cid, PDF, "a.pdf")
        assert r.status_code == 503 and r.json()["error"]["code"] == "storage_unavailable"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


# --- Progress and sync ----------------------------------------------------------------------


def _sync(
    client: TestClient,
    lms: Lms,
    ops: list[dict[str, Any]],
    headers: dict[str, str] | None = None,
    device: str = "phone-1",
) -> Any:
    return client.post(
        lms.t("/sync"),
        json={"client_id": device, "operations": ops},
        headers=headers or lms.student,
    )


def test_progress_is_idempotent_and_merged(client: TestClient, lms: Lms) -> None:
    cid = _published_lesson(client, lms)
    t0 = datetime.now(UTC) - timedelta(hours=2)
    first = {
        "kind": "progress",
        "op_id": random_uuid(),
        "content_id": cid,
        "occurred_at": (t0 + timedelta(minutes=30)).isoformat(),
        "percent": 60,
        "position_seconds": 300,
        "time_spent_seconds": 120,
        "viewed": True,
    }
    r = _sync(client, lms, [first])
    assert r.status_code == 200, r.text
    res = r.json()["results"][0]
    assert res["status"] == "applied" and res["duplicate"] is False
    assert res["progress"]["view_count"] == 1 and res["progress"]["time_spent_seconds"] == 120
    # The same operation again (a retry after a lost answer): nothing is counted twice.
    again = _sync(client, lms, [first]).json()["results"][0]
    assert again["duplicate"] is True and again["progress"]["time_spent_seconds"] == 120
    # An older event from another device arrives late: percent never goes down, the resume
    # position stays the newer one, time still adds up.
    late = {
        **first,
        "op_id": random_uuid(),
        "occurred_at": t0.isoformat(),
        "percent": 20,
        "position_seconds": 40,
        "time_spent_seconds": 30,
    }
    res = _sync(client, lms, [late], device="laptop").json()["results"][0]["progress"]
    assert (res["percent"], res["position_seconds"], res["time_spent_seconds"]) == (60, 300, 150)
    assert res["view_count"] == 2 and res["first_viewed_at"].startswith(t0.isoformat()[:16])
    done = {
        "kind": "progress",
        "op_id": random_uuid(),
        "content_id": cid,
        "occurred_at": _now(),
        "completed": True,
    }
    res = _sync(client, lms, [done]).json()["results"][0]["progress"]
    assert res["percent"] == 100 and res["completed_at"] is not None
    listed = client.get(lms.t("/learning-progress"), headers=lms.student).json()
    assert [(p["content_id"], p["percent"]) for p in listed] == [(cid, 100)]
    report = client.get(lms.s(f"/contents/{cid}/progress-report"), headers=lms.teacher).json()
    assert [(row["student_name"], row["percent"]) for row in report] == [("student", 100)]


MERGED = "\n".join(["یادداشت گوشی", "یادداشت رایانه"])


def test_note_edits_conflict_instead_of_overwriting(client: TestClient, lms: Lms) -> None:
    cid = _published_lesson(client, lms)

    def note(body: str, base: int, device: str) -> dict[str, Any]:
        op = {
            "kind": "note",
            "op_id": random_uuid(),
            "content_id": cid,
            "occurred_at": _now(),
            "body": body,
            "base_version": base,
        }
        return dict(_sync(client, lms, [op], device=device).json()["results"][0])

    a = note("یادداشت گوشی", 0, "phone")
    assert a["status"] == "applied" and a["note"]["row_version"] == 1
    # The laptop also started from "no note": its edit must not silently replace the phone's.
    b = note("یادداشت رایانه", 0, "laptop")
    assert b["status"] == "conflict" and b["error"] == "version_conflict"
    assert b["note"]["body"] == "یادداشت گوشی" and b["note"]["row_version"] == 1
    # The learner merged both and saves on top of the server's version.
    merged = note(MERGED, 1, "laptop")
    assert merged["status"] == "applied" and merged["note"]["row_version"] == 2
    changes = client.get(lms.t("/sync/changes"), headers=lms.student).json()
    assert [n["body"] for n in changes["notes"]] == [MERGED]


def test_sync_rejects_invisible_items_without_failing_the_batch(
    client: TestClient, lms: Lms
) -> None:
    visible = _published_lesson(client, lms)
    hidden = _published_lesson(client, lms, classroom_ids=[lms.ac.class_b])
    ops = [
        {
            "kind": "progress",
            "op_id": random_uuid(),
            "content_id": hidden,
            "occurred_at": _now(),
            "viewed": True,
        },
        {
            "kind": "progress",
            "op_id": random_uuid(),
            "content_id": visible,
            "occurred_at": _now(),
            "viewed": True,
        },
        {
            "kind": "progress",
            "op_id": random_uuid(),
            "content_id": random_uuid(),
            "occurred_at": _now(),
            "viewed": True,
        },
    ]
    statuses = [r["status"] for r in _sync(client, lms, ops).json()["results"]]
    assert statuses == ["rejected", "applied", "rejected"]
    # Malformed batches are refused as a whole.
    assert _sync(client, lms, []).status_code == 422
    too_many = [{**ops[1], "op_id": random_uuid()} for _ in range(201)]
    assert _sync(client, lms, too_many).status_code == 422
    bad_kind = [{**ops[1], "kind": "grade"}]
    assert _sync(client, lms, bad_kind).status_code == 422
    r = client.post(
        lms.t("/sync"), json={"client_id": "bad id!", "operations": ops[1:2]}, headers=lms.student
    )
    assert r.status_code == 422


def test_concurrent_copies_of_one_operation_apply_once(client: TestClient, lms: Lms) -> None:
    cid = _published_lesson(client, lms)
    op = {
        "kind": "progress",
        "op_id": random_uuid(),
        "content_id": cid,
        "occurred_at": _now(),
        "time_spent_seconds": 60,
        "viewed": True,
    }
    results: list[dict[str, Any]] = []

    def send() -> None:
        with TestClient(create_app()) as c:
            r = c.post(
                lms.t("/sync"), json={"client_id": "racer", "operations": [op]}, headers=lms.student
            )
            results.append(r.json()["results"][0])

    threads = [threading.Thread(target=send) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(r["duplicate"] for r in results) == [False, True, True, True]
    progress = client.get(lms.t("/learning-progress"), headers=lms.student).json()
    assert progress[0]["time_spent_seconds"] == 60 and progress[0]["view_count"] == 1


def test_changes_feed_and_cursor(client: TestClient, lms: Lms, db: Session) -> None:
    a = _published_lesson(client, lms)
    b = _published_lesson(client, lms, title="دوم")
    full = client.get(lms.t("/sync/changes"), headers=lms.student).json()
    assert full["full"] is True and sorted(full["content_ids"]) == sorted([a, b])
    assert {c["id"] for c in full["contents"]} == {a, b}
    cursor = full["cursor"]
    quiet = client.get(
        lms.t("/sync/changes"), params={"cursor": cursor}, headers=lms.student
    ).json()
    assert quiet["full"] is False and quiet["contents"] == [] and len(quiet["content_ids"]) == 2
    client.patch(lms.s(f"/contents/{b}"), json={"title": "دوم (ویرایش)"}, headers=lms.owner)
    _sync(
        client,
        lms,
        [
            {
                "kind": "progress",
                "op_id": random_uuid(),
                "content_id": a,
                "occurred_at": _now(),
                "percent": 10,
            }
        ],
    )
    delta = client.get(
        lms.t("/sync/changes"), params={"cursor": cursor}, headers=lms.student
    ).json()
    assert [c["title"] for c in delta["contents"]] == ["دوم (ویرایش)"]
    assert [p["content_id"] for p in delta["progress"]] == [a]
    # Unpublishing takes an item off the visible list, so the device drops its copy.
    client.patch(lms.s(f"/contents/{a}"), json={"status": "archived"}, headers=lms.owner)
    after = client.get(
        lms.t("/sync/changes"), params={"cursor": delta["cursor"]}, headers=lms.student
    ).json()
    assert after["content_ids"] == [b]
    assert (
        client.get(
            lms.t("/sync/changes"), params={"cursor": "12x"}, headers=lms.student
        ).status_code
        == 422
    )


def test_changes_cursor_does_not_skip_a_transaction_that_commits_late(
    client: TestClient, lms: Lms, db: Session
) -> None:
    cid = _published_lesson(client, lms)
    # A slow writer starts before the device asks for changes and commits after.
    db.execute(text("UPDATE contents SET title = 'دیر' WHERE id = :c"), {"c": cid})
    snapshot = client.get(lms.t("/sync/changes"), headers=lms.student).json()
    db.commit()
    later = client.get(
        lms.t("/sync/changes"), params={"cursor": snapshot["cursor"]}, headers=lms.student
    ).json()
    assert [c["title"] for c in later["contents"]] == ["دیر"]
    assert db.scalar(select(Content.title).where(Content.id == cid)) == "دیر"


# --- Learning paths -------------------------------------------------------------------------


def test_learning_path_shows_learners_only_what_they_can_see(client: TestClient, lms: Lms) -> None:
    for_a = _published_lesson(client, lms, title="الف")
    for_b = _published_lesson(client, lms, title="ب", classroom_ids=[lms.ac.class_b])
    r = client.post(
        lms.s("/learning-paths"),
        json={
            "title": "مسیر فصل ۱",
            "course_id": lms.course,
            "items": [{"content_id": for_b}, {"content_id": for_a, "required": False}],
        },
        headers=lms.owner,
    )
    assert r.status_code == 201, r.text
    path = r.json()
    assert [(i["position"], i["title"]) for i in path["items"]] == [(1, "ب"), (2, "الف")]
    assert client.get(lms.t("/learning/paths"), headers=lms.student).json() == []  # draft
    r = client.patch(
        lms.s(f"/learning-paths/{path['id']}"), json={"status": "published"}, headers=lms.owner
    )
    assert r.status_code == 200
    mine = client.get(lms.t("/learning/paths"), headers=lms.student).json()
    assert [(p["title"], [(i["content_id"], i["required"]) for i in p["items"]]) for p in mine] == [
        ("مسیر فصل ۱", [(for_a, False)])
    ]
    assert mine[0]["course_title"] == "ریاضی هفتم"
    # Reordering keeps positions consecutive.
    r = client.patch(
        lms.s(f"/learning-paths/{path['id']}"),
        json={"items": [{"content_id": for_a}, {"content_id": for_b}]},
        headers=lms.owner,
    )
    assert [i["content_id"] for i in r.json()["items"]] == [for_a, for_b]
    # Duplicates, unknown items and an empty published path are refused.
    bad = client.patch(
        lms.s(f"/learning-paths/{path['id']}"),
        json={"items": [{"content_id": for_a}, {"content_id": for_a}]},
        headers=lms.owner,
    )
    assert bad.status_code == 422
    bad = client.patch(
        lms.s(f"/learning-paths/{path['id']}"),
        json={"items": [{"content_id": random_uuid()}]},
        headers=lms.owner,
    )
    assert bad.status_code == 404
    bad = client.patch(
        lms.s(f"/learning-paths/{path['id']}"), json={"items": []}, headers=lms.owner
    )
    assert bad.status_code == 422
    # A teacher sees only their own paths.
    assert client.get(lms.s("/learning-paths"), headers=lms.teacher).json() == []
    assert (
        client.get(lms.s(f"/learning-paths/{path['id']}"), headers=lms.teacher).status_code == 404
    )
