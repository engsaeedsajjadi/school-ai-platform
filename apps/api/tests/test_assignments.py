"""Phase 6a: assignments, submissions, rubrics and grades."""

import io
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from school_api.main import create_app
from tests.conftest import World, auth, grant, login, main_school, make_user
from tests.test_lms import PDF, PNG, storage  # noqa: F401 - the storage fixture
from tests.test_phase_3 import Academic, build_academics, s_url, t_url


@dataclass
class Hw:
    ac: Academic
    ta: str  # teacher_a teaches the subject to class_a
    owner: dict[str, str]
    teacher: dict[str, str]
    other_teacher: dict[str, str]  # teaches class_b
    student: dict[str, str]  # class_a
    student2: dict[str, str]  # class_a
    outsider: dict[str, str]  # class_b
    student_id: str
    student2_id: str

    @property
    def tid(self) -> uuid.UUID:
        return self.ac.school.tenant_id

    def s(self, path: str) -> str:
        return s_url(self.tid, self.ac.school.id, path)

    def t(self, path: str) -> str:
        return t_url(self.tid, path)


@pytest.fixture
def hw(client: TestClient, world: World, db: Session) -> Hw:
    token = login(client, "owner@a.example.com")
    owner = auth(token)
    ac = build_academics(client, token, world.tenant_a.id, main_school(db, world.tenant_a))
    s2 = make_user(db, "student2@a.example.com")
    s3 = make_user(db, "student3@a.example.com")
    t2 = make_user(db, "teacher2@a.example.com")
    for u, role in ((s2, "student"), (s3, "student"), (t2, "teacher")):
        grant(db, u, world.tenant_a, role)
    db.commit()

    def post(path: str, body: dict[str, object]) -> str:
        r = client.post(s_url(world.tenant_a.id, ac.school.id, path), json=body, headers=owner)
        assert r.status_code == 201, r.text
        return str(r.json()["id"])

    ta = post(
        "/teacher-assignments",
        {
            "classroom_id": ac.class_a,
            "subject_id": ac.subject,
            "teacher_user_id": str(world.teacher_a.id),
        },
    )
    post(
        "/teacher-assignments",
        {"classroom_id": ac.class_b, "subject_id": ac.subject, "teacher_user_id": str(t2.id)},
    )
    post(f"/classrooms/{ac.class_a}/enrollments", {"student_user_id": str(world.student_a.id)})
    post(f"/classrooms/{ac.class_a}/enrollments", {"student_user_id": str(s2.id)})
    post(f"/classrooms/{ac.class_b}/enrollments", {"student_user_id": str(s3.id)})
    return Hw(
        ac,
        ta,
        owner,
        auth(login(client, "teacher@a.example.com")),
        auth(login(client, "teacher2@a.example.com")),
        auth(login(client, "student@a.example.com")),
        auth(login(client, "student2@a.example.com")),
        auth(login(client, "student3@a.example.com")),
        str(world.student_a.id),
        str(s2.id),
    )


def _soon(days: int = 3) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def _create(
    client: TestClient, hw: Hw, headers: dict[str, str] | None = None, **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "teacher_assignment_id": hw.ta,
        "title": "تمرین فصل ۱",
        "instructions": "پرسش‌های ۱ تا ۵ را حل کنید.",
        "due_at": _soon(),
        "max_score": 20,
        **extra,
    }
    r = client.post(hw.s("/assignments"), json=body, headers=headers or hw.teacher)
    assert r.status_code == 201, r.text
    return dict(r.json())


def _published(client: TestClient, hw: Hw, **extra: Any) -> dict[str, Any]:
    a = _create(client, hw, **extra)
    r = client.post(hw.s(f"/assignments/{a['id']}/publish"), headers=hw.teacher)
    assert r.status_code == 200, r.text
    return dict(r.json())


def _send(
    client: TestClient,
    hw: Hw,
    aid: str,
    headers: dict[str, str],
    body: str | None = "پاسخ من",
    op: str | None = None,
    files: list[tuple[str, bytes]] | None = None,
) -> Any:
    data = {"client_op_id": op or str(uuid.uuid4())}
    if body is not None:
        data["body"] = body
    upload = [("files", (n, io.BytesIO(b), "application/octet-stream")) for n, b in files or []]
    return client.post(
        hw.t(f"/my-assignments/{aid}/submissions"),
        data=data,
        files=upload or None,
        headers=headers,
    )


def _move_due(db: Session, aid: str, due: datetime, late_until: datetime | None = None) -> None:
    db.execute(
        text("UPDATE assignments SET due_at = :d, late_until = :l WHERE id = :i"),
        {"d": due, "l": late_until, "i": aid},
    )
    db.commit()


def _work(client: TestClient, hw: Hw, aid: str) -> list[dict[str, Any]]:
    r = client.get(hw.s(f"/assignments/{aid}/work"), headers=hw.teacher)
    assert r.status_code == 200, r.text
    return list(r.json())


# --- Setting work ---------------------------------------------------------------------------


def test_teacher_sets_work_only_for_own_classes_and_learners_see_it_once_published(
    client: TestClient, hw: Hw
) -> None:
    a = _create(client, hw)
    assert (a["status"], a["classroom_name"], a["max_score"]) == ("draft", "۷/۱", "20.00")
    # Not visible to learners as a draft.
    assert client.get(hw.t("/my-assignments"), headers=hw.student).json() == []
    assert client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).status_code == 404
    # Another teacher's class and subject are not the teacher's to use.
    r = client.post(
        hw.s("/assignments"),
        json={"teacher_assignment_id": hw.ta, "title": "x", "due_at": _soon(), "max_score": 5},
        headers=hw.other_teacher,
    )
    assert r.status_code == 422
    r = client.post(hw.s(f"/assignments/{a['id']}/publish"), headers=hw.teacher)
    assert r.status_code == 200 and r.json()["status"] == "published"
    mine = client.get(hw.t("/my-assignments"), headers=hw.student).json()
    assert [(m["title"], m["work_status"], m["can_submit"]) for m in mine] == [
        ("تمرین فصل ۱", "not_submitted", True)
    ]
    # A student of another class does not see it, nor can open it.
    assert client.get(hw.t("/my-assignments"), headers=hw.outsider).json() == []
    assert client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.outsider).status_code == 404
    # The other teacher neither lists nor opens it; staff see everything.
    assert client.get(hw.s("/assignments"), headers=hw.other_teacher).json() == []
    assert client.get(hw.s(f"/assignments/{a['id']}"), headers=hw.other_teacher).status_code == 404
    assert [x["id"] for x in client.get(hw.s("/assignments"), headers=hw.owner).json()] == [a["id"]]


def test_publishing_needs_a_future_due_time_and_late_rules_hold(
    client: TestClient, hw: Hw, db: Session
) -> None:
    r = client.post(
        hw.s("/assignments"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "x",
            "due_at": _soon(),
            "late_until": _soon(1),
            "accept_late": True,
            "max_score": 10,
        },
        headers=hw.teacher,
    )
    assert r.status_code == 422  # late_until before due_at
    a = _create(client, hw)
    _move_due(db, a["id"], datetime.now(UTC) - timedelta(hours=1))
    r = client.post(hw.s(f"/assignments/{a['id']}/publish"), headers=hw.teacher)
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "due_at"


def test_chosen_students_and_private_notes(client: TestClient, hw: Hw) -> None:
    a = _published(
        client,
        hw,
        audience="selected",
        students=[{"student_user_id": hw.student_id, "note": "فقط پرسش‌های زوج"}],
    )
    mine = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).json()
    assert mine["note"] == "فقط پرسش‌های زوج"
    # The classmate who was not chosen does not see it.
    assert client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student2).status_code == 404
    # A note for one student is not shown to others even when the whole class gets the work.
    b = _published(
        client, hw, students=[{"student_user_id": hw.student_id, "note": "یادداشت خصوصی"}]
    )
    assert (
        client.get(hw.t(f"/my-assignments/{b['id']}"), headers=hw.student2).json()["note"] is None
    )
    # Only students of the class can be chosen.
    r = client.post(
        hw.s("/assignments"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "x",
            "due_at": _soon(),
            "max_score": 5,
            "audience": "selected",
            "students": [{"student_user_id": str(uuid.uuid4())}],
        },
        headers=hw.teacher,
    )
    assert r.status_code == 422


# --- Sending work ---------------------------------------------------------------------------


def test_versions_are_kept_and_a_repeated_send_is_answered_once(
    client: TestClient, hw: Hw, db: Session
) -> None:
    a = _published(client, hw)
    op = str(uuid.uuid4())
    r = _send(client, hw, a["id"], hw.student, "نسخه اول", op=op)
    assert r.status_code == 201, r.text
    assert r.json()["work_status"] == "submitted" and not r.json()["late"]
    # The same send again (a retry after a lost answer): same result, nothing new stored.
    again = _send(client, hw, a["id"], hw.student, "نسخه اول", op=op)
    assert again.status_code == 200
    assert len(again.json()["submission"]["versions"]) == 1
    # A second send before the due time is an edit: a new version, the old one kept.
    r = _send(client, hw, a["id"], hw.student, "نسخه دوم")
    versions = r.json()["submission"]["versions"]
    assert [(v["version"], v["body"]) for v in versions] == [(2, "نسخه دوم"), (1, "نسخه اول")]
    assert _send(client, hw, a["id"], hw.student, body=None).status_code == 422  # empty
    rows = _work(client, hw, a["id"])
    assert {(r["name"], r["status"], r["versions"]) for r in rows} == {
        ("student", "submitted", 2),
        ("student2", "not_submitted", 0),
    }


def test_concurrent_copies_of_one_send_store_one_version(client: TestClient, hw: Hw) -> None:
    a = _published(client, hw)
    op = str(uuid.uuid4())
    statuses: list[int] = []

    def send() -> None:
        with TestClient(create_app()) as c:
            statuses.append(_send(c, hw, a["id"], hw.student, "هم‌زمان", op=op).status_code)

    threads = [threading.Thread(target=send) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(statuses) == [200, 200, 200, 201]
    mine = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).json()
    assert len(mine["submission"]["versions"]) == 1


def test_due_time_late_window_and_closing(client: TestClient, hw: Hw, db: Session) -> None:
    a = _published(client, hw)
    _move_due(db, a["id"], datetime.now(UTC) - timedelta(minutes=1))
    r = _send(client, hw, a["id"], hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "deadline_passed"
    mine = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).json()
    assert mine["can_submit"] is False
    # Late work accepted until a set time: it goes in, marked late.
    r = client.patch(
        hw.s(f"/assignments/{a['id']}"),
        json={"accept_late": True, "late_until": _soon(1)},
        headers=hw.teacher,
    )
    assert r.status_code == 200, r.text
    r = _send(client, hw, a["id"], hw.student)
    assert r.status_code == 201 and r.json()["late"] is True
    _move_due(
        db,
        a["id"],
        datetime.now(UTC) - timedelta(hours=2),
        datetime.now(UTC) - timedelta(hours=1),
    )
    assert _send(client, hw, a["id"], hw.student2).json()["error"]["code"] == "deadline_passed"
    report = client.get(hw.s("/assignment-report"), headers=hw.teacher).json()
    assert report[0]["counts"] == {
        "recipients": 2,
        "submitted": 1,
        "late": 1,
        "missing": 1,
        "graded": 0,
    }
    # A closed assignment takes nothing more, and cannot be deleted once work came in.
    r = client.post(hw.s(f"/assignments/{a['id']}/close"), headers=hw.teacher)
    assert r.status_code == 200 and r.json()["status"] == "closed"
    assert _send(client, hw, a["id"], hw.student).json()["error"]["code"] == "assignment_closed"
    r = client.delete(hw.s(f"/assignments/{a['id']}"), headers=hw.teacher)
    assert r.status_code == 409 and r.json()["error"]["code"] == "assignment_in_progress"


def test_returned_work_can_be_corrected_after_the_due_time(
    client: TestClient, hw: Hw, db: Session
) -> None:
    a = _published(client, hw)
    sub = _send(client, hw, a["id"], hw.student, "ناقص").json()["submission"]
    _move_due(db, a["id"], datetime.now(UTC) - timedelta(minutes=1))
    r = client.post(
        hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}/return"),
        json={"note": "پرسش ۳ را کامل کن", "resubmit_until": _soon(1)},
        headers=hw.teacher,
    )
    assert r.status_code == 200 and r.json()["status"] == "returned"
    mine = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).json()
    assert mine["work_status"] == "returned" and mine["can_submit"] is True
    assert mine["submission"]["returned_note"] == "پرسش ۳ را کامل کن"
    r = _send(client, hw, a["id"], hw.student, "کامل")
    assert r.status_code == 201 and r.json()["work_status"] == "submitted"
    assert r.json()["late"] is True  # still after the original due time


# --- Grading --------------------------------------------------------------------------------


def test_grades_are_checked_visible_to_the_learner_and_every_change_is_kept(
    client: TestClient, hw: Hw, db: Session
) -> None:
    a = _published(client, hw)
    sub = _send(client, hw, a["id"], hw.student).json()["submission"]
    url = hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}")
    assert client.post(url + "/grade", json={"score": 21}, headers=hw.teacher).status_code == 422
    r = client.post(url + "/grade", json={"score": 17.5, "feedback": "خوب"}, headers=hw.teacher)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "graded"
    mine = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).json()
    assert (mine["grade"]["score"], mine["grade"]["feedback"]) == ("17.50", "خوب")
    assert mine["can_submit"] is False
    assert _send(client, hw, a["id"], hw.student).json()["error"]["code"] == "already_graded"
    # Another learner never sees it.
    assert (
        client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student2).json()["grade"] is None
    )
    # Changing a grade needs a reason; the history keeps both.
    r = client.post(url + "/grade", json={"score": 19, "feedback": "خوب"}, headers=hw.teacher)
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "reason"
    r = client.post(
        url + "/grade",
        json={"score": 19, "feedback": "خوب", "reason": "پرسش ۴ دوباره بررسی شد"},
        headers=hw.teacher,
    )
    assert r.status_code == 200
    history = client.get(url + "/grade-history", headers=hw.teacher).json()
    assert [(h["old_score"], h["new_score"], h["reason"]) for h in history] == [
        (None, "17.50", None),
        ("17.50", "19.00", "پرسش ۴ دوباره بررسی شد"),
    ]
    actions = db.scalars(
        text("SELECT action FROM audit_events WHERE action LIKE 'grade.%' ORDER BY created_at")
    ).all()
    assert actions == ["grade.set", "grade.changed"]
    # The history cannot be rewritten, even by the schema owner.
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE grade_events SET new_score = 20"))
    db.rollback()
    # Scoring rules cannot change after grading.
    r = client.patch(hw.s(f"/assignments/{a['id']}"), json={"max_score": 100}, headers=hw.teacher)
    assert r.status_code == 409 and r.json()["error"]["code"] == "grades_exist"


def test_only_the_teacher_of_the_class_or_staff_grade(client: TestClient, hw: Hw) -> None:
    a = _published(client, hw)
    sub = _send(client, hw, a["id"], hw.student).json()["submission"]
    url = hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}")
    assert client.get(url, headers=hw.other_teacher).status_code == 404
    assert (
        client.post(url + "/grade", json={"score": 1}, headers=hw.other_teacher).status_code == 404
    )
    # A student cannot reach the teaching side at all.
    assert client.post(url + "/grade", json={"score": 20}, headers=hw.student).status_code == 403
    assert client.post(url + "/grade", json={"score": 12}, headers=hw.owner).status_code == 200


def test_rubric_scores_add_up_and_a_used_rubric_is_frozen(client: TestClient, hw: Hw) -> None:
    r = client.post(
        hw.s("/rubrics"),
        json={
            "title": "روبریک گزارش",
            "criteria": [
                {"title": "درستی", "max_points": 10},
                {"title": "نظم", "max_points": 5},
            ],
        },
        headers=hw.teacher,
    )
    assert r.status_code == 201 and r.json()["max_points"] == "15.00"
    rubric = r.json()
    a = _published(client, hw, rubric_id=rubric["id"], max_score=None)
    assert a["max_score"] == "15.00"
    sub = _send(client, hw, a["id"], hw.student).json()["submission"]
    url = hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}/grade")
    c1, c2 = (c["id"] for c in rubric["criteria"])
    # Every criterion, within its points.
    assert (
        client.post(
            url, json={"criteria": [{"criterion_id": c1, "points": 8}]}, headers=hw.teacher
        ).status_code
        == 422
    )
    bad = [{"criterion_id": c1, "points": 11}, {"criterion_id": c2, "points": 5}]
    assert client.post(url, json={"criteria": bad}, headers=hw.teacher).status_code == 422
    good = [
        {"criterion_id": c1, "points": 8, "comment": "یک خطای محاسبه"},
        {"criterion_id": c2, "points": 4.5},
    ]
    r = client.post(url, json={"criteria": good}, headers=hw.teacher)
    assert r.status_code == 200, r.text
    assert r.json()["grades"][0]["score"] == "12.50"
    mine = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student).json()
    assert [c["title"] for c in mine["rubric"]] == ["درستی", "نظم"]
    assert {c["comment"] for c in mine["grade"]["criteria"]} == {"یک خطای محاسبه", None}
    r = client.patch(
        hw.s(f"/rubrics/{rubric['id']}"),
        json={"criteria": [{"title": "همه", "max_points": 20}]},
        headers=hw.teacher,
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "rubric_in_use"
    assert client.delete(hw.s(f"/rubrics/{rubric['id']}"), headers=hw.teacher).status_code == 409
    # Another teacher may use it but not edit it.
    r = client.patch(
        hw.s(f"/rubrics/{rubric['id']}"), json={"title": "x"}, headers=hw.other_teacher
    )
    assert r.status_code == 404


def test_group_work_is_sent_once_and_graded_for_every_member(client: TestClient, hw: Hw) -> None:
    r = client.post(
        hw.s("/assignments"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "پروژه گروهی",
            "kind": "group",
            "due_at": _soon(),
            "max_score": 20,
        },
        headers=hw.teacher,
    )
    a = r.json()
    # A group assignment needs groups before it is published.
    assert (
        client.post(hw.s(f"/assignments/{a['id']}/publish"), headers=hw.teacher).status_code == 422
    )
    r = client.patch(
        hw.s(f"/assignments/{a['id']}"),
        json={"groups": [{"name": "گروه ۱", "student_user_ids": [hw.student_id, hw.student2_id]}]},
        headers=hw.teacher,
    )
    assert r.status_code == 200, r.text
    assert (
        client.post(hw.s(f"/assignments/{a['id']}/publish"), headers=hw.teacher).status_code == 200
    )
    r = _send(client, hw, a["id"], hw.student, "گزارش گروه")
    assert r.status_code == 201
    assert [m["display_name"] for m in r.json()["group"]["members"]] == ["student", "student2"]
    # The other member sees the same work and can send the next version.
    other = client.get(hw.t(f"/my-assignments/{a['id']}"), headers=hw.student2).json()
    assert other["submission"]["versions"][0]["body"] == "گزارش گروه"
    r = _send(client, hw, a["id"], hw.student2, "نسخه کامل‌تر")
    assert r.json()["submission"]["versions"][0]["submitted_by_name"] == "student2"
    rows = _work(client, hw, a["id"])
    assert [(x["name"], x["status"], x["versions"]) for x in rows] == [("گروه ۱", "submitted", 2)]
    sub_id = rows[0]["submission_id"]
    r = client.post(
        hw.s(f"/assignments/{a['id']}/submissions/{sub_id}/grade"),
        json={"score": 18},
        headers=hw.teacher,
    )
    assert len(r.json()["grades"]) == 2
    for h in (hw.student, hw.student2):
        assert (
            client.get(hw.t(f"/my-assignments/{a['id']}"), headers=h).json()["grade"]["score"]
            == "18.00"
        )
    # Groups are fixed once work came in.
    r = client.patch(
        hw.s(f"/assignments/{a['id']}"),
        json={"groups": [{"name": "گروه ۱", "student_user_ids": [hw.student_id]}]},
        headers=hw.teacher,
    )
    assert r.status_code == 409


# --- Files ----------------------------------------------------------------------------------


@pytest.mark.usefixtures("storage")
def test_files_are_checked_and_reach_only_who_may_see_them(
    client: TestClient, hw: Hw, world: World
) -> None:
    a = _create(client, hw)
    r = client.post(
        hw.s(f"/assignments/{a['id']}/attachments"),
        files={"file": ("worksheet.pdf", io.BytesIO(PDF), "application/pdf")},
        headers=hw.teacher,
    )
    assert r.status_code == 201, r.text
    att = r.json()
    client.post(hw.s(f"/assignments/{a['id']}/publish"), headers=hw.teacher)
    # A file that is not what it claims is refused; a photo of handwritten work is fine.
    r = _send(client, hw, a["id"], hw.student, files=[("answer.png", b"<html>x</html>")])
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_file_type"
    r = _send(client, hw, a["id"], hw.student, body=None, files=[("answer.png", PNG)])
    assert r.status_code == 201, r.text
    photo = r.json()["submission"]["versions"][0]["files"][0]
    assert photo["mime_type"] == "image/png"

    def link(fid: str, kind: str, headers: dict[str, str], tenant: uuid.UUID | None = None) -> Any:
        return client.post(
            t_url(tenant or hw.tid, f"/assignment-files/{fid}/link"),
            json={"kind": kind},
            headers=headers,
        )

    url = link(att["id"], "attachment", hw.student).json()["url"]
    got = client.get(url)
    assert got.status_code == 200 and got.content == PDF
    assert link(att["id"], "attachment", hw.outsider).status_code == 404
    url = link(photo["id"], "submission", hw.teacher).json()["url"]
    assert client.get(url).content == PNG
    csp = client.get(url).headers["content-security-policy"]
    # Sandboxed with no script source: an uploaded file can never run script on this origin.
    assert csp.startswith("sandbox;") and "default-src 'none'" in csp and "script-src" not in csp
    # A classmate, the other teacher and another tenant cannot get a link to the answer.
    assert link(photo["id"], "submission", hw.student2).status_code == 404
    assert link(photo["id"], "submission", hw.other_teacher).status_code == 404
    owner_b = auth(login(client, "owner@b.example.com"))
    assert link(photo["id"], "submission", owner_b).status_code == 404
    assert link(photo["id"], "submission", owner_b, world.tenant_b.id).status_code == 404


def test_other_tenant_and_other_roles_cannot_reach_assessment(
    client: TestClient, hw: Hw, world: World, db: Session
) -> None:
    a = _published(client, hw)
    owner_b = auth(login(client, "owner@b.example.com"))
    assert client.get(hw.s(f"/assignments/{a['id']}"), headers=owner_b).status_code == 404
    assert client.get(hw.t("/my-assignments"), headers=owner_b).status_code == 404
    r = client.get(t_url(world.tenant_b.id, f"/my-assignments/{a['id']}"), headers=owner_b)
    assert r.status_code == 404
    cm = make_user(db, "content@a.example.com")
    grant(db, cm, world.tenant_a, "content_manager")
    db.commit()
    cm_h = auth(login(client, "content@a.example.com"))
    assert client.get(hw.s("/assignments"), headers=cm_h).status_code == 403
    assert client.get(hw.s("/rubrics"), headers=hw.student).status_code == 403


def _statements(client: TestClient, url: str, headers: dict[str, str]) -> tuple[Any, int]:
    """The response to one GET and how many SQL statements the API ran for it."""
    from sqlalchemy import event

    from school_api.db.session import get_engine

    seen: list[str] = []

    def count(*_: Any) -> None:
        seen.append("x")

    engine = get_engine()
    event.listen(engine, "before_cursor_execute", count)
    try:
        r = client.get(url, headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert r.status_code == 200, r.text
    return r.json(), len(seen)


def test_the_class_list_reads_a_fixed_number_of_queries_and_matches_each_assignment(
    client: TestClient, hw: Hw
) -> None:
    """Phase 13 load test: the list used to cost nine queries for every assignment in it."""

    def one_of_each() -> None:
        _published(client, hw)
        _published(
            client,
            hw,
            audience="selected",
            students=[{"student_user_id": hw.student_id, "note": "فقط زوج‌ها"}],
        )
        g = _create(client, hw, kind="group", title="پروژه گروهی")
        r = client.patch(
            hw.s(f"/assignments/{g['id']}"),
            json={"groups": [{"name": "گروه ۱", "student_user_ids": [hw.student_id]}]},
            headers=hw.teacher,
        )
        assert r.status_code == 200, r.text
        aid = _published(client, hw)["id"]
        assert _send(client, hw, aid, hw.student).status_code == 201

    url = hw.s(f"/assignments?classroom_id={hw.ac.class_a}")
    one_of_each()
    small, few = _statements(client, url, hw.teacher)
    for _ in range(4):
        one_of_each()
    large, many = _statements(client, url, hw.teacher)
    assert len(small) == 4 and len(large) == 20
    assert many == few, (few, many)
    # Each item of the list is exactly what the assignment's own page shows.
    for item in large:
        own = client.get(hw.s(f"/assignments/{item['id']}"), headers=hw.teacher)
        assert own.status_code == 200
        assert own.json() == item
    submitted = [i for i in large if i["counts"]["submitted"] == 1]
    assert len(submitted) == 5 and all(i["counts"]["recipients"] == 2 for i in submitted)
    chosen = [i for i in large if i["audience"] == "selected"]
    assert all(i["counts"]["recipients"] == 1 and i["students"] for i in chosen)
    groups = [i for i in large if i["kind"] == "group"]
    assert all(i["counts"]["recipients"] == 1 and i["groups"][0]["members"] for i in groups)


def test_the_learner_list_and_the_report_do_not_grow_a_query_per_assignment(
    client: TestClient, hw: Hw
) -> None:
    def one_of_each() -> str:
        _published(client, hw)
        g = _create(client, hw, kind="group", title="پروژه گروهی")
        r = client.patch(
            hw.s(f"/assignments/{g['id']}"),
            json={"groups": [{"name": "گروه ۱", "student_user_ids": [hw.student_id]}]},
            headers=hw.teacher,
        )
        assert r.status_code == 200, r.text
        r = client.post(hw.s(f"/assignments/{g['id']}/publish"), headers=hw.teacher)
        assert r.status_code == 200, r.text
        assert _send(client, hw, g["id"], hw.student).status_code == 201
        aid = str(_published(client, hw)["id"])
        assert _send(client, hw, aid, hw.student).status_code == 201
        return aid

    one_of_each()
    mine_small, mine_few = _statements(client, hw.t("/my-assignments"), hw.student)
    report_small, report_few = _statements(client, hw.s("/assignment-report"), hw.teacher)
    sent = [one_of_each() for _ in range(4)]
    mine, mine_many = _statements(client, hw.t("/my-assignments"), hw.student)
    report, report_many = _statements(client, hw.s("/assignment-report"), hw.teacher)
    assert (len(mine_small), len(mine)) == (3, 15)
    assert (len(report_small), len(report)) == (3, 15)
    assert mine_many == mine_few, (mine_few, mine_many)
    assert report_many == report_few, (report_few, report_many)
    # What the list says about each piece of work is what was really sent.
    status = {m["id"]: m["work_status"] for m in mine}
    assert all(status[a] == "submitted" for a in sent)
    assert sum(1 for m in mine if m["kind"] == "group" and m["work_status"] == "submitted") == 5
    assert sum(1 for m in mine if m["work_status"] != "submitted") == 5
    assert all(m["can_submit"] for m in mine if m["work_status"] != "submitted")
    sent_counts = [r["counts"]["submitted"] for r in report]
    assert sorted(sent_counts) == [0] * 5 + [1] * 10
