"""Phase 10: adaptive learning on PostgreSQL, through the API.

A course of three units (عددها → کسرها → معادله, each needing the one before). Work that
names a unit becomes evidence; the engine keeps per-unit mastery with its confidence, a
profile, spaced-repetition reviews and suggestions. Learners see their own picture without
any label about them; teachers see their own classes and subjects and can set a suggestion
aside, replace it or judge the need themselves; guardians get a plain summary in which a
need for support appears only when a teacher has said so.
"""

import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from school_api.db.session import get_sessionmaker
from school_api.modules.adaptive import service as adaptive
from school_api.modules.tenancy.models import School
from tests.conftest import World, auth, login
from tests.test_assignments import Hw, _published, _send
from tests.test_assignments import hw as _hw  # noqa: F401 - the 6a fixture
from tests.test_exams import _at, _bank, _question, _save, _start
from tests.test_notifications import add_guardian, run_jobs


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


@dataclass
class Course:
    id: str
    u1: str  # عددها
    u2: str  # کسرها, needs u1
    u3: str  # معادله, needs u2


@pytest.fixture
def course(client: TestClient, hw: Hw) -> Course:
    ac = hw.ac
    body = {
        "academic_year_id": ac.year,
        "subject_id": ac.subject,
        "grade_level_id": ac.grade,
        "title": "ریاضی هفتم",
    }
    r = client.post(hw.s("/courses"), json=body, headers=hw.owner)
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    ids = []
    for title in ("عددها", "کسرها", "معادله"):
        r = client.post(hw.s(f"/courses/{cid}/units"), json={"title": title}, headers=hw.owner)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    c = Course(cid, *ids)
    for unit, needs in ((c.u2, c.u1), (c.u3, c.u2)):
        r = client.put(
            hw.s(f"/units/{unit}/prerequisites"),
            json={"prerequisite_unit_ids": [needs]},
            headers=hw.owner,
        )
        assert r.status_code == 200, r.text
    return c


def graded_work(
    client: TestClient, hw: Hw, unit: str | None, scores: dict[str, float], title: str = "تمرین"
) -> str:
    """Published work on a unit, handed in and graded out of 20 for each learner given."""
    a = _published(client, hw, unit_id=unit, title=title)
    for who, score in scores.items():
        headers = hw.student if who == "s1" else hw.student2
        sub = _send(client, hw, a["id"], headers).json()["submission"]
        r = client.post(
            hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}/grade"),
            json={"score": score},
            headers=hw.teacher,
        )
        assert r.status_code == 200, r.text
    return str(a["id"])


def recompute(db: Session, hw: Hw, *students: str) -> None:
    db.commit()
    with get_sessionmaker()() as s, s.begin():
        adaptive.as_tenant(s, hw.tid)
        school = s.get(School, hw.ac.school.id)
        assert school is not None
        for student in students:
            adaptive.recompute(s, school, uuid.UUID(student))


def mine(client: TestClient, hw: Hw, headers: dict[str, str]) -> dict[str, Any]:
    r = client.get(hw.t("/my-learning"), headers=headers)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    return dict(r.json()[0])


def units(view: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {u["title"]: u for c in view["courses"] for u in c["units"]}


def recs(view: dict[str, Any]) -> list[tuple[str, str]]:
    return [(r["kind"], r["unit_title"]) for r in view["recommendations"]]


@pytest.fixture
def taught(client: TestClient, hw: Hw, course: Course, db: Session) -> Course:
    """s1 has mastered u1 and struggles with u2; s2 struggles with both."""
    graded_work(client, hw, course.u1, {"s1": 20, "s2": 4}, "عددها ۱")
    graded_work(client, hw, course.u1, {"s1": 20, "s2": 4}, "عددها ۲")
    graded_work(client, hw, course.u2, {"s1": 4, "s2": 4}, "کسرها ۱")
    graded_work(client, hw, course.u2, {"s1": 4, "s2": 4}, "کسرها ۲")
    recompute(db, hw, hw.student_id, hw.student2_id)
    return course


# --- Units on questions and work ------------------------------------------------------------


def test_questions_and_work_name_a_unit_of_the_school_and_subject(
    client: TestClient, hw: Hw, course: Course
) -> None:
    b = _bank(client, hw)
    q = _question(client, hw, b["id"], unit_id=course.u1)
    assert q["unit_id"] == course.u1
    bad = client.post(
        hw.s(f"/question-banks/{b['id']}/questions"),
        json={
            "kind": "true_false",
            "prompt": "؟",
            "data": {"correct": True},
            "points": 1,
            "unit_id": str(uuid.uuid4()),
        },
        headers=hw.teacher,
    )
    assert bad.status_code == 422, bad.text
    assert bad.json()["error"]["details"] == {"field": "unit_id"}, bad.text
    listed = client.get(
        hw.s(f"/question-banks/{b['id']}/questions"),
        params={"unit_id": course.u1},
        headers=hw.teacher,
    ).json()
    assert [x["id"] for x in listed["items"]] == [q["id"]]
    # An exam copies the unit with the question; the teacher can change it while a draft.
    r = client.post(
        hw.s("/exams"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "آزمونک",
            "opens_at": _at(-5),
            "closes_at": _at(60),
            "duration_minutes": 10,
        },
        headers=hw.teacher,
    )
    eid = r.json()["id"]
    eqs = client.post(
        hw.s(f"/exams/{eid}/questions"), json={"question_ids": [q["id"]]}, headers=hw.teacher
    ).json()
    assert eqs[0]["unit_id"] == course.u1
    r = client.patch(
        hw.s(f"/exams/{eid}/questions/{eqs[0]['id']}"),
        json={"unit_id": course.u2},
        headers=hw.teacher,
    )
    assert r.status_code in (200, 204), r.text
    a = _published(client, hw, unit_id=course.u2)
    assert a["unit_id"] == course.u2
    r = client.patch(
        hw.s(f"/assignments/{a['id']}"), json={"unit_id": str(uuid.uuid4())}, headers=hw.teacher
    )
    assert r.status_code == 422


def test_prerequisites_stay_a_tree_and_only_planners_set_them(
    client: TestClient, hw: Hw, course: Course
) -> None:
    url = hw.s(f"/units/{course.u1}/prerequisites")
    loop = client.put(url, json={"prerequisite_unit_ids": [course.u3]}, headers=hw.owner)
    assert loop.status_code == 409 and loop.json()["error"]["code"] == "prerequisite_cycle"
    itself = client.put(url, json={"prerequisite_unit_ids": [course.u1]}, headers=hw.owner)
    assert itself.status_code == 422
    other = client.put(url, json={"prerequisite_unit_ids": [str(uuid.uuid4())]}, headers=hw.owner)
    assert other.status_code == 422
    # A teacher reads them but cannot change them.
    got = client.get(hw.s(f"/units/{course.u3}/prerequisites"), headers=hw.teacher)
    assert got.status_code == 200 and got.json()["prerequisite_unit_ids"] == [course.u2]
    assert client.put(url, json={"prerequisite_unit_ids": []}, headers=hw.teacher).status_code == (
        404
    )


# --- The learner's picture ------------------------------------------------------------------


def test_a_learner_without_work_gets_a_starting_point_and_no_judgement(
    client: TestClient, hw: Hw, course: Course
) -> None:
    view = mine(client, hw, hw.outsider)  # class_b: same grade and year, no graded work yet
    u = units(view)
    assert {x["status"] for x in u.values()} == {"not_started"}
    assert all(x["mastery"] is None for x in u.values())
    assert recs(view) == [("next_content", "عددها")]
    assert view["recommendations"][0]["reason_code"] == "start_course"
    # A learner never sees a need-for-support label, not even "insufficient data".
    p = view["profile"]
    assert p["intervention"] is None and p["engine_intervention"] is None
    assert p["reasons"] is None and p["override"] is None


def test_mastery_reviews_and_suggestions_follow_the_graded_work(
    client: TestClient, hw: Hw, taught: Course, db: Session
) -> None:
    view = mine(client, hw, hw.student)
    u = units(view)
    assert u["عددها"]["status"] == "mastered" and u["عددها"]["mastery"] == pytest.approx(0.833)
    assert u["کسرها"]["status"] == "learning" and u["کسرها"]["mastery"] == pytest.approx(0.3)
    assert u["معادله"]["status"] == "not_started" and u["معادله"]["mastery"] is None
    assert u["کسرها"]["prerequisite_unit_ids"] == [taught.u1]
    # u3 waits until u2 is at least developing; u2 gets practice at an easy level.
    assert recs(view) == [("remedial", "کسرها")]
    assert view["recommendations"][0]["difficulty"] == "easy"
    # A mastered unit enters spaced repetition, first due tomorrow.
    assert view["reviews_due"] == []
    assert [r["unit_title"] for r in view["reviews_upcoming"]] == ["عددها"]

    # s2 is weak on u1 as well: the gap in the prerequisite comes first.
    view2 = mine(client, hw, hw.student2)
    assert recs(view2)[0] == ("prerequisite", "عددها")
    assert ("remedial", "عددها") in recs(view2)
    pre = view2["recommendations"][0]
    assert pre["prerequisite_unit_title"] == "کسرها"


def test_a_review_moves_the_next_one_and_forgetting_shows_in_new_work(
    client: TestClient, hw: Hw, taught: Course, db: Session
) -> None:
    item = mine(client, hw, hw.student)["reviews_upcoming"][0]
    url = hw.t(f"/my-learning/reviews/{item['id']}")
    early = client.post(url, json={"rating": "good"}, headers=hw.student)
    assert early.status_code == 409 and early.json()["error"]["code"] == "review_not_due"
    # Not someone else's.
    assert client.post(url, json={"rating": "good"}, headers=hw.student2).status_code == 404
    db.execute(text("UPDATE review_items SET due_at = now() - interval '1 hour'"))
    db.commit()
    recompute(db, hw, hw.student_id)
    view = mine(client, hw, hw.student)
    assert [r["unit_title"] for r in view["reviews_due"]] == ["عددها"]
    assert ("review", "عددها") in recs(view)
    r = client.post(url, json={"rating": "good"}, headers=hw.student)
    assert r.status_code == 200, r.text
    assert (r.json()["repetitions"], r.json()["interval_days"]) == (1, 1)
    view = mine(client, hw, hw.student)
    assert view["reviews_due"] == [] and ("review", "عددها") not in recs(view)
    # The review log cannot be rewritten.
    with pytest.raises(Exception, match="append-only"):
        db.execute(text("UPDATE review_logs SET rating = 'easy'"))
    db.rollback()

    # New work on u1 goes badly: the unit is treated as forgotten.
    graded_work(client, hw, taught.u1, {"s1": 2}, "عددها ۳")
    recompute(db, hw, hw.student_id)
    row = db.execute(
        text("SELECT state, lapses, interval_days FROM review_items WHERE unit_id = :u"),
        {"u": taught.u1},
    ).one()
    assert (row.state, row.lapses, row.interval_days) == ("relearning", 1, 1)
    ratings = db.scalars(text("SELECT rating FROM review_logs ORDER BY created_at")).all()
    assert ratings == ["good", "evidence_lapse"]
    p = mine(client, hw, hw.student)["profile"]
    assert p["review_retention"] == pytest.approx(0.5)


def test_hidden_exam_results_do_not_reach_mastery(
    client: TestClient, hw: Hw, course: Course, db: Session
) -> None:
    b = _bank(client, hw)
    qs = [
        _question(
            client,
            hw,
            b["id"],
            kind="true_false",
            prompt=f"گزاره {i}",
            data={"correct": True},
            points=1,
            difficulty="hard",
            unit_id=course.u3,
        )["id"]
        for i in range(3)
    ]
    r = client.post(
        hw.s("/exams"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "آزمون معادله",
            "opens_at": _at(-5),
            "closes_at": _at(60),
            "duration_minutes": 10,
            "results_policy": "after_close",
        },
        headers=hw.teacher,
    )
    eid = r.json()["id"]
    client.post(hw.s(f"/exams/{eid}/questions"), json={"question_ids": qs}, headers=hw.teacher)
    assert client.post(hw.s(f"/exams/{eid}/publish"), headers=hw.teacher).status_code == 200
    paper = _start(client, hw, eid, hw.student).json()
    answers = [
        {"exam_question_id": q["exam_question_id"], "response": {"value": True}, "revision": 1}
        for q in paper["questions"]
    ]
    assert _save(client, hw, eid, paper["id"], hw.student, answers).status_code == 200
    r = client.post(hw.t(f"/my-exams/{eid}/attempts/{paper['id']}/finish"), headers=hw.student)
    assert r.status_code == 200, r.text
    recompute(db, hw, hw.student_id)
    assert units(mine(client, hw, hw.student))["معادله"]["evidence_count"] == 0
    # Once the exam closes the results are the learner's, and the evidence counts.
    assert client.post(hw.s(f"/exams/{eid}/close"), headers=hw.teacher).status_code == 200
    recompute(db, hw, hw.student_id)
    u3 = units(mine(client, hw, hw.student))["معادله"]
    assert u3["evidence_count"] == 3 and u3["status"] == "mastered"


def test_new_grades_queue_a_recompute_once(
    client: TestClient, hw: Hw, course: Course, db: Session
) -> None:
    graded_work(client, hw, course.u1, {"s1": 18, "s2": 10})
    graded_work(client, hw, None, {"s1": 18})  # no unit: nothing to learn from
    queued = db.execute(
        text(
            "SELECT payload->>'student_user_id' FROM background_jobs "
            "WHERE kind = 'adaptive.recompute' AND status = 'queued'"
        )
    ).scalars()
    assert sorted(queued) == sorted([hw.student_id, hw.student2_id])
    run_jobs()
    db.expire_all()
    n = db.scalar(text("SELECT count(*) FROM learner_mastery WHERE status <> 'not_started'"))
    assert n == 2


# --- Staff views ----------------------------------------------------------------------------


def test_teachers_see_their_own_classes_and_subjects_only(
    client: TestClient, hw: Hw, taught: Course, db: Session, world: World
) -> None:
    url = hw.s(f"/learners/{hw.student2_id}/learning")
    r = client.get(url, headers=hw.teacher)
    assert r.status_code == 200, r.text
    p = r.json()["profile"]
    assert p["intervention"] == "support" and p["engine_intervention"] == "support"
    assert p["reasons"][0] == {"code": "low_mastery_units", "count": 2}
    # Not the teacher of class_b, not a classmate, not another tenant.
    assert client.get(url, headers=hw.other_teacher).status_code == 404
    assert client.get(url, headers=hw.student).status_code == 404
    other = auth(login(client, "owner@b.example.com"))
    assert client.get(url, headers=other).status_code in (403, 404)
    # A teacher of another subject in the same class sees no course of this subject.
    r = client.post(
        hw.s("/subjects"),
        json={"name": "علوم", "code": "sci-7", "grade_level_id": hw.ac.grade},
        headers=hw.owner,
    )
    sci = r.json()["id"]
    r = client.post(
        hw.s("/teacher-assignments"),
        json={
            "classroom_id": hw.ac.class_a,
            "subject_id": sci,
            "teacher_user_id": str(
                db.scalar(
                    text("SELECT id FROM users WHERE email = :e"), {"e": "teacher2@a.example.com"}
                )
            ),
        },
        headers=hw.owner,
    )
    assert r.status_code == 201, r.text
    r = client.get(url, headers=hw.other_teacher)
    assert r.status_code == 200 and r.json()["courses"] == [] and r.json()["recommendations"] == []
    actions = db.scalars(text("SELECT action FROM audit_events WHERE action LIKE 'learning.%'"))
    assert "learning.learner_viewed" in set(actions)


def test_the_class_view_points_at_hard_units_and_groups(
    client: TestClient, hw: Hw, taught: Course
) -> None:
    url = hw.s(f"/classrooms/{hw.ac.class_a}/learning")
    r = client.get(url, params={"subject_id": hw.ac.subject}, headers=hw.teacher)
    assert r.status_code == 200, r.text
    view = r.json()
    hard = {h["title"]: h for h in view["hard_units"]}
    assert hard["کسرها"]["learning"] == 2 and hard["عددها"]["learning"] == 1
    sugg = {(s["kind"], s["unit_title"]) for s in view["suggestions"]}
    assert ("group_practice", "کسرها") in sugg
    levels = {s["name"]: s["intervention"] for s in view["students"]}
    assert set(levels.values()) == {"watch", "support"}
    assert (
        client.get(url, params={"subject_id": hw.ac.subject}, headers=hw.other_teacher).status_code
        == 404
    )
    r = client.post(url + "/recompute", headers=hw.teacher)
    assert r.status_code == 202 and r.json()["students"] == 2


def test_teachers_correct_the_engine_and_the_engine_listens(
    client: TestClient, hw: Hw, taught: Course, db: Session
) -> None:
    rec = mine(client, hw, hw.student)["recommendations"][0]
    assert rec["kind"] == "remedial"
    # Set aside: not suggested again for 30 days.
    r = client.post(
        hw.s(f"/recommendations/{rec['id']}/dismiss"),
        json={"note": "در کلاس جبرانی کار می‌کنیم"},
        headers=hw.teacher,
    )
    assert r.status_code == 200 and r.json()["status"] == "dismissed"
    assert (
        client.post(
            hw.s(f"/recommendations/{rec['id']}/dismiss"), json={}, headers=hw.teacher
        ).status_code
        == 409
    )
    recompute(db, hw, hw.student_id)
    assert ("remedial", "کسرها") not in recs(mine(client, hw, hw.student))
    # Replace: the teacher's own suggestion, with their note; the old one is kept.
    rec2 = next(
        r for r in mine(client, hw, hw.student2)["recommendations"] if r["kind"] == "remedial"
    )
    r = client.post(
        hw.s(f"/recommendations/{rec2['id']}/override"),
        json={"unit_id": taught.u1, "note": "اول تمرین‌های صفحه ۱۲"},
        headers=hw.teacher,
    )
    assert r.status_code == 201, r.text
    assert r.json()["by_teacher"] is True and r.json()["note"] == "اول تمرین‌های صفحه ۱۲"
    view2 = mine(client, hw, hw.student2)
    assert recs(view2)[0] == ("teacher", "عددها")
    # The teacher's own judgement of need outranks the engine's, and needs a reason.
    url = hw.s(f"/learners/{hw.student2_id}/support")
    assert client.put(url, json={"level": "watch"}, headers=hw.teacher).status_code == 422
    r = client.put(url, json={"level": "watch", "note": "با خانواده صحبت شد"}, headers=hw.teacher)
    assert r.status_code == 200, r.text
    assert (r.json()["intervention"], r.json()["engine_intervention"]) == ("watch", "support")
    assert r.json()["override"]["by_name"] == "teacher"
    assert (
        client.put(url, json={"level": "none", "note": "x"}, headers=hw.other_teacher).status_code
        == 404
    )

    q = client.get(hw.s("/learning/quality"), headers=hw.owner)
    assert q.status_code == 200, q.text
    report = q.json()
    rows = {o["kind"]: o for o in report["outcomes"]}
    assert rows["remedial"]["dismissed"] == 1 and rows["remedial"]["overridden"] == 1
    assert report["teacher_overrides"] == 1 and report["overrides_lowering"] == 1
    assert report["flags_reviewed"] == 1 and report["flags_confirmed"] == 0
    # Groups under five learners are not reported.
    assert all(g["rate"] is None for g in report["by_classroom"])
    assert client.get(hw.s("/learning/quality"), headers=hw.teacher).status_code == 404
    actions = set(
        db.scalars(text("SELECT action FROM audit_events WHERE action LIKE 'learning.%'"))
    )
    assert {
        "learning.recommendation_dismissed",
        "learning.recommendation_overridden",
        "learning.intervention_overridden",
        "learning.quality_viewed",
    } <= actions


def test_a_guardian_reads_a_plain_summary_without_labels(
    client: TestClient, hw: Hw, taught: Course, db: Session, world: World
) -> None:
    _, gh = add_guardian(client, db, world, hw.student2_id, "parent@a.example.com")
    url = hw.t(f"/my-children/{hw.student2_id}/learning")
    r = client.get(url, headers=gh)
    assert r.status_code == 200, r.text
    (summary,) = r.json()
    assert summary["focus"] == ["عددها", "کسرها"] and summary["strengths"] == []
    assert "practice" in summary["suggestions"]
    # The engine says "support", but a guardian hears it only from a teacher.
    assert summary["teacher_watching"] is False and "talk_to_teacher" not in summary["suggestions"]
    assert "mastery" not in str(summary) and "support" not in str(summary)
    client.put(
        hw.s(f"/learners/{hw.student2_id}/support"),
        json={"level": "support", "note": "جلسه با مشاور"},
        headers=hw.teacher,
    )
    (summary,) = client.get(url, headers=gh).json()
    assert summary["teacher_watching"] is True and "talk_to_teacher" in summary["suggestions"]
    # Not another child.
    assert client.get(hw.t(f"/my-children/{hw.student_id}/learning"), headers=gh).status_code == (
        404
    )
