"""Phase 6b: question banks, exams, attempts, grading and analytics."""

import io
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from school_api.main import create_app
from tests.conftest import World, auth, grant, login, make_user
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - used through the fixture below
from tests.test_lms import PNG, storage  # noqa: F401 - the storage fixture
from tests.test_phase_3 import t_url


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    """The phase 6a setting: a school, two classes, their teachers and students."""
    return _hw


CHOICE = {"options": [{"id": "a", "text": "۲"}, {"id": "b", "text": "۳"}], "correct": "b"}


def _at(minutes: int) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


def _bank(
    client: TestClient, hw: Hw, headers: dict[str, str] | None = None, title: str = "بانک ریاضی"
) -> dict[str, Any]:
    r = client.post(hw.s("/question-banks"), json={"title": title}, headers=headers or hw.teacher)
    assert r.status_code == 201, r.text
    return dict(r.json())


def _question(
    client: TestClient, hw: Hw, bank_id: str, headers: dict[str, str] | None = None, **body: Any
) -> dict[str, Any]:
    payload = {"kind": "single_choice", "prompt": "۱+۲؟", "data": CHOICE, "points": 2, **body}
    r = client.post(
        hw.s(f"/question-banks/{bank_id}/questions"), json=payload, headers=headers or hw.teacher
    )
    assert r.status_code == 201, r.text
    return dict(r.json())


def _set(client: TestClient, hw: Hw) -> tuple[str, dict[str, str]]:
    """A bank with one question of several kinds; returns the bank id and question ids."""
    b = _bank(client, hw)
    ids = {
        "choice": _question(client, hw, b["id"])["id"],
        "tf": _question(
            client,
            hw,
            b["id"],
            kind="true_false",
            prompt="زمین گرد است.",
            data={"correct": True},
            points=1,
        )["id"],
        "short": _question(
            client,
            hw,
            b["id"],
            kind="short_answer",
            prompt="پایتخت ایران؟",
            data={"accepted": ["تهران"]},
            points=2,
        )["id"],
        "match": _question(
            client,
            hw,
            b["id"],
            kind="matching",
            prompt="وصل کنید",
            data={
                "pairs": [
                    {"id": "1", "left": "۲ در ۲", "right": "۴"},
                    {"id": "2", "left": "۳ در ۳", "right": "۹"},
                ]
            },
            points=2,
        )["id"],
        "essay": _question(client, hw, b["id"], kind="essay", prompt="چرا؟", data={}, points=3)[
            "id"
        ],
    }
    return b["id"], ids


def _exam(client: TestClient, hw: Hw, qids: list[str], **extra: Any) -> dict[str, Any]:
    body = {
        "teacher_assignment_id": hw.ta,
        "title": "آزمون فصل ۱",
        "opens_at": _at(-5),
        "closes_at": _at(120),
        "duration_minutes": 30,
        **extra,
    }
    r = client.post(hw.s("/exams"), json=body, headers=hw.teacher)
    assert r.status_code == 201, r.text
    exam = r.json()
    r = client.post(
        hw.s(f"/exams/{exam['id']}/questions"), json={"question_ids": qids}, headers=hw.teacher
    )
    assert r.status_code == 200, r.text
    r = client.post(hw.s(f"/exams/{exam['id']}/publish"), headers=hw.teacher)
    assert r.status_code == 200, r.text
    return dict(r.json())


def _start(client: TestClient, hw: Hw, eid: str, headers: dict[str, str]) -> Any:
    return client.post(hw.t(f"/my-exams/{eid}/attempts"), headers=headers)


def _save(
    client: TestClient,
    hw: Hw,
    eid: str,
    aid: str,
    headers: dict[str, str],
    answers: list[dict[str, Any]],
) -> Any:
    return client.put(
        hw.t(f"/my-exams/{eid}/attempts/{aid}/answers"), json={"answers": answers}, headers=headers
    )


def _by_prompt(paper: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {x["prompt"]: x for x in paper["questions"]}


# --- Banks ----------------------------------------------------------------------------------


def test_bank_questions_are_validated_shared_in_the_school_and_edited_by_their_authors(
    client: TestClient, hw: Hw
) -> None:
    b = _bank(client, hw)
    r = client.post(
        hw.s(f"/question-banks/{b['id']}/categories"), json={"name": "جمع"}, headers=hw.teacher
    )
    assert r.status_code == 201
    cat = r.json()["id"]
    qn = _question(client, hw, b["id"], category_id=cat, tags=["جمع", " جمع "], difficulty="easy")
    assert qn["tags"] == ["جمع"] and qn["points"] == "2.00"
    # A key that does not fit the kind is refused, with the field named.
    r = client.post(
        hw.s(f"/question-banks/{b['id']}/questions"),
        json={
            "kind": "single_choice",
            "prompt": "x",
            "data": {**CHOICE, "correct": "z"},
            "points": 1,
        },
        headers=hw.teacher,
    )
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "data.correct"
    r = client.post(
        hw.s(f"/question-banks/{b['id']}/questions"),
        json={"kind": "image", "prompt": "x", "data": CHOICE, "points": 1},
        headers=hw.teacher,
    )
    assert r.status_code == 422  # an image question needs an image
    # Another teacher of the school reads and uses it, but does not edit it.
    r = client.get(
        hw.s(f"/question-banks/{b['id']}/questions?tag=جمع&difficulty=easy"),
        headers=hw.other_teacher,
    )
    assert r.status_code == 200 and r.json()["total"] == 1 and not r.json()["items"][0]["editable"]
    r = client.patch(
        hw.s(f"/question-banks/{b['id']}/questions/{qn['id']}"),
        json={"points": 5},
        headers=hw.other_teacher,
    )
    assert r.status_code == 403
    r = client.patch(
        hw.s(f"/question-banks/{b['id']}/questions/{qn['id']}"),
        json={"points": 5},
        headers=hw.owner,
    )
    assert r.status_code == 200 and r.json()["points"] == "5.00"
    # Deleting the category keeps the question.
    assert (
        client.delete(
            hw.s(f"/question-banks/{b['id']}/categories/{cat}"), headers=hw.teacher
        ).status_code
        == 204
    )
    r = client.get(hw.s(f"/question-banks/{b['id']}"), headers=hw.teacher)
    assert r.json()["question_count"] == 1 and r.json()["categories"] == []
    # A bank with questions is archived, not deleted.
    r = client.delete(hw.s(f"/question-banks/{b['id']}"), headers=hw.teacher)
    assert r.status_code == 409 and r.json()["error"]["code"] == "bank_in_use"
    # Students do not reach banks.
    assert client.get(hw.s("/question-banks"), headers=hw.student).status_code == 403


def test_exam_copies_questions_and_picks_at_random(client: TestClient, hw: Hw) -> None:
    b = _bank(client, hw)
    for i in range(5):
        _question(client, hw, b["id"], prompt=f"سؤال {i}", difficulty="hard" if i < 3 else "easy")
    r = client.post(
        hw.s("/exams"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "آزمونک",
            "opens_at": _at(-1),
            "closes_at": _at(60),
            "duration_minutes": 10,
        },
        headers=hw.teacher,
    )
    eid = r.json()["id"]
    assert client.post(hw.s(f"/exams/{eid}/publish"), headers=hw.teacher).status_code == 422
    r = client.post(
        hw.s(f"/exams/{eid}/questions/random"),
        json={"bank_id": b["id"], "count": 2, "difficulty": "hard", "points": 4},
        headers=hw.teacher,
    )
    assert r.status_code == 200 and len(r.json()) == 2
    assert {x["difficulty"] for x in r.json()} == {"hard"} and {x["points"] for x in r.json()} == {
        "4.00"
    }
    r = client.post(
        hw.s(f"/exams/{eid}/questions/random"),
        json={"bank_id": b["id"], "count": 2, "difficulty": "hard"},
        headers=hw.teacher,
    )
    assert r.status_code == 409 and r.json()["error"]["details"]["available"] == 1
    # Editing the bank later does not change the exam's copy.
    first = r = client.get(hw.s(f"/exams/{eid}/questions"), headers=hw.teacher).json()[0]
    client.patch(
        hw.s(f"/question-banks/{b['id']}/questions/{first['question_id']}"),
        json={"prompt": "تغییر"},
        headers=hw.teacher,
    )
    assert (
        client.get(hw.s(f"/exams/{eid}/questions"), headers=hw.teacher).json()[0]["prompt"]
        == first["prompt"]
    )
    # Another teacher cannot see or change this exam; it is only for the own class.
    assert client.get(hw.s(f"/exams/{eid}"), headers=hw.other_teacher).status_code == 404
    client.post(hw.s(f"/exams/{eid}/publish"), headers=hw.teacher)
    r = client.post(
        hw.s(f"/exams/{eid}/questions/random"),
        json={"bank_id": b["id"], "count": 1},
        headers=hw.teacher,
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "exam_published"
    r = client.patch(hw.s(f"/exams/{eid}"), json={"duration_minutes": 50}, headers=hw.teacher)
    assert r.status_code == 409


# --- Taking an exam -------------------------------------------------------------------------


def test_full_cycle_key_hidden_answers_saved_by_revision_auto_and_manual_grading(
    client: TestClient, hw: Hw
) -> None:
    _, ids = _set(client, hw)
    exam = _exam(client, hw, list(ids.values()), results_policy="after_close", shuffle_options=True)
    assert client.get(hw.t("/my-exams"), headers=hw.outsider).json() == []
    r = _start(client, hw, exam["id"], hw.student)
    assert r.status_code == 201, r.text
    paper = r.json()
    assert _start(client, hw, exam["id"], hw.student).json()["id"] == paper["id"]  # repeat: same
    assert "correct" not in str(paper["questions"]) and "accepted" not in str(paper["questions"])
    q = _by_prompt(paper)
    match = q["وصل کنید"]["data"]
    four = next(r["id"] for r in match["right"] if r["text"] == "۴")
    nine = next(r["id"] for r in match["right"] if r["text"] == "۹")
    answers = [
        {
            "exam_question_id": q["۱+۲؟"]["exam_question_id"],
            "response": {"choice": "a"},
            "revision": 1,
        },
        {
            "exam_question_id": q["۱+۲؟"]["exam_question_id"],
            "response": {"choice": "b"},
            "revision": 2,
        },
        {
            "exam_question_id": q["زمین گرد است."]["exam_question_id"],
            "response": {"value": True},
            "revision": 1,
        },
        {
            "exam_question_id": q["پایتخت ایران؟"]["exam_question_id"],
            "response": {"text": "تهران"},
            "revision": 1,
        },
        {
            "exam_question_id": q["وصل کنید"]["exam_question_id"],
            "response": {"matches": {"1": four, "2": nine}},
            "revision": 1,
        },
        {
            "exam_question_id": q["چرا؟"]["exam_question_id"],
            "response": {"text": "چون ..."},
            "revision": 3,
        },
    ]
    r = _save(client, hw, exam["id"], paper["id"], hw.student, answers)
    assert r.status_code == 200, r.text
    # An older save arriving late changes nothing.
    r = _save(client, hw, exam["id"], paper["id"], hw.student, [{**answers[0], "revision": 1}])
    assert r.json()["saved"][0]["accepted"] is False
    again = client.get(
        hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}"), headers=hw.student
    ).json()
    assert _by_prompt(again)["۱+۲؟"]["response"] == {"choice": "b"}
    assert _by_prompt(again)["وصل کنید"]["response"] == {"matches": {"1": four, "2": nine}}
    # A classmate cannot read or answer this attempt.
    assert (
        client.get(
            hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}"), headers=hw.student2
        ).status_code
        == 404
    )
    assert _save(client, hw, exam["id"], paper["id"], hw.student2, answers[:1]).status_code == 404

    r = client.post(
        hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}/finish"), headers=hw.student
    )
    assert r.status_code == 200 and r.json()["status"] == "submitted"
    assert r.json()["score"] is None  # the essay waits; results come after the exam closes
    assert (
        client.post(
            hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}/finish"), headers=hw.student
        ).status_code
        == 200
    )
    r = _save(client, hw, exam["id"], paper["id"], hw.student, [{**answers[0], "revision": 9}])
    assert r.status_code == 409 and r.json()["error"]["code"] == "attempt_closed"

    # The teacher sees the automatic marks and grades the essay.
    rows = client.get(hw.s(f"/exams/{exam['id']}/results"), headers=hw.teacher).json()
    assert (
        rows[0]["status"] == "submitted"
        and rows[0]["pending_review"] == 1
        and rows[0]["score"] == "7.00"
    )
    detail = client.get(
        hw.s(f"/exams/{exam['id']}/attempts/{paper['id']}"), headers=hw.teacher
    ).json()
    essay = next(a for a in detail["answers"] if a["kind"] == "essay")
    assert essay["final_points"] is None
    grade = {
        "answers": [
            {"exam_question_id": essay["exam_question_id"], "points": 2.5, "feedback": "خوب"}
        ]
    }
    r = client.post(
        hw.s(f"/exams/{exam['id']}/attempts/{paper['id']}/grade"),
        json={"answers": [{**grade["answers"][0], "points": 9}]},
        headers=hw.teacher,
    )
    assert r.status_code == 422  # above the question's points
    r = client.post(
        hw.s(f"/exams/{exam['id']}/attempts/{paper['id']}/grade"), json=grade, headers=hw.teacher
    )
    assert r.status_code == 200 and r.json()["status"] == "graded" and r.json()["score"] == "9.50"
    # Still hidden from the learner until the exam closes (policy after_close).
    mine = client.get(hw.t(f"/my-exams/{exam['id']}"), headers=hw.student).json()
    assert mine["results_visible"] is False and mine["score"] is None
    assert client.post(hw.s(f"/exams/{exam['id']}/close"), headers=hw.teacher).status_code == 200
    mine = client.get(hw.t(f"/my-exams/{exam['id']}"), headers=hw.student).json()
    assert mine["results_visible"] and mine["score"] == "9.50"
    after = client.get(
        hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}"), headers=hw.student
    ).json()
    shown = _by_prompt(after)
    assert shown["چرا؟"]["feedback"] == "خوب" and shown["چرا؟"]["awarded"] == "2.50"
    assert shown["۱+۲؟"]["key"] == {"correct": "b"}
    assert shown["وصل کنید"]["key"] == {"matches": {"1": four, "2": nine}}


def test_deadline_ends_the_attempt_and_the_limit_and_window_hold(
    client: TestClient, hw: Hw, db: Session
) -> None:
    _, ids = _set(client, hw)
    exam = _exam(
        client, hw, [ids["choice"], ids["tf"]], max_attempts=1, results_policy="after_submit"
    )
    paper = _start(client, hw, exam["id"], hw.student).json()
    eq = paper["questions"][0]["exam_question_id"]
    db.execute(
        text(
            "UPDATE exam_attempts SET started_at = now() - interval '2 hours', "
            "deadline_at = now() - interval '1 minute' WHERE id = :i"
        ),
        {"i": paper["id"]},
    )
    db.commit()
    r = _save(
        client,
        hw,
        exam["id"],
        paper["id"],
        hw.student,
        [{"exam_question_id": eq, "response": None, "revision": 1}],
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "attempt_closed"
    got = client.get(
        hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}"), headers=hw.student
    ).json()
    assert got["status"] == "graded" and got["score"] == "0.00" and got["results_visible"]
    r = _start(client, hw, exam["id"], hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "attempt_limit"
    # An exam that has not opened yet cannot be started.
    later = _exam(client, hw, [ids["choice"]], opens_at=_at(60), closes_at=_at(120))
    r = _start(client, hw, later["id"], hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "exam_not_open"
    row = next(
        x
        for x in client.get(hw.t("/my-exams"), headers=hw.student).json()
        if x["id"] == later["id"]
    )
    assert row["state"] == "upcoming" and row["can_start"] is False


def test_concurrent_starts_make_one_attempt(client: TestClient, hw: Hw) -> None:
    _, ids = _set(client, hw)
    exam = _exam(client, hw, [ids["choice"]], max_attempts=3)
    codes: list[int] = []
    attempt_ids: set[str] = set()

    def go() -> None:
        with TestClient(create_app()) as c:
            r = c.post(hw.t(f"/my-exams/{exam['id']}/attempts"), headers=hw.student)
            codes.append(r.status_code)
            attempt_ids.add(r.json()["id"])

    threads = [threading.Thread(target=go) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [200, 200, 200, 201] and len(attempt_ids) == 1


def test_high_stakes_scores_wait_for_a_teacher_and_changes_need_a_reason(
    client: TestClient, hw: Hw, db: Session
) -> None:
    _, ids = _set(client, hw)
    exam = _exam(
        client, hw, [ids["choice"], ids["short"]], high_stakes=True, results_policy="after_submit"
    )
    paper = _start(client, hw, exam["id"], hw.student).json()
    q = _by_prompt(paper)
    _save(
        client,
        hw,
        exam["id"],
        paper["id"],
        hw.student,
        [
            {
                "exam_question_id": q["۱+۲؟"]["exam_question_id"],
                "response": {"choice": "b"},
                "revision": 1,
            },
            {
                "exam_question_id": q["پایتخت ایران؟"]["exam_question_id"],
                "response": {"text": "طهران"},
                "revision": 1,
            },
        ],
    )
    done = client.post(
        hw.t(f"/my-exams/{exam['id']}/attempts/{paper['id']}/finish"), headers=hw.student
    ).json()
    assert done["status"] == "submitted" and done["score"] is None  # nothing final yet
    url = hw.s(f"/exams/{exam['id']}/attempts/{paper['id']}")
    short = q["پایتخت ایران؟"]["exam_question_id"]
    r = client.post(
        url + "/grade",
        json={"answers": [{"exam_question_id": short, "points": 2}]},
        headers=hw.teacher,
    )
    assert r.status_code == 422 and r.json()["error"]["details"]["field"] == "reason"
    r = client.post(
        url + "/grade",
        json={
            "answers": [{"exam_question_id": short, "points": 2}],
            "reason": "املای قدیمی پذیرفته شد",
        },
        headers=hw.teacher,
    )
    assert r.status_code == 200 and r.json()["status"] == "graded" and r.json()["score"] == "4.00"
    events = client.get(url + "/score-history", headers=hw.teacher).json()
    assert [(e["old_points"], e["new_points"], e["reason"]) for e in events] == [
        ("0.00", "2.00", "املای قدیمی پذیرفته شد")
    ]
    mine = client.get(hw.t(f"/my-exams/{exam['id']}"), headers=hw.student).json()
    assert mine["score"] == "4.00"
    # The history cannot be rewritten, even by the API's own database role.
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE exam_score_events SET reason = 'x'"))
        db.flush()
    db.rollback()


def test_analytics_count_the_best_attempt_and_option_choices(client: TestClient, hw: Hw) -> None:
    _, ids = _set(client, hw)
    exam = _exam(
        client, hw, [ids["choice"], ids["tf"]], max_attempts=2, results_policy="after_submit"
    )
    for headers, choice in ((hw.student, "b"), (hw.student2, "a")):
        p = _start(client, hw, exam["id"], headers).json()
        q = _by_prompt(p)
        _save(
            client,
            hw,
            exam["id"],
            p["id"],
            headers,
            [
                {
                    "exam_question_id": q["۱+۲؟"]["exam_question_id"],
                    "response": {"choice": choice},
                    "revision": 1,
                },
                {
                    "exam_question_id": q["زمین گرد است."]["exam_question_id"],
                    "response": {"value": True},
                    "revision": 1,
                },
            ],
        )
        client.post(hw.t(f"/my-exams/{exam['id']}/attempts/{p['id']}/finish"), headers=headers)
    # A second, worse try by the first learner does not lower what counts (policy: best).
    p = _start(client, hw, exam["id"], hw.student).json()
    client.post(hw.t(f"/my-exams/{exam['id']}/attempts/{p['id']}/finish"), headers=hw.student)
    a = client.get(hw.s(f"/exams/{exam['id']}/analytics"), headers=hw.teacher).json()
    assert a["finished"] == 2 and a["max_score"] == "3.00"
    assert (a["highest"], a["lowest"], a["average"]) == ("3.00", "1.00", "2.00")
    choice = next(x for x in a["questions"] if x["kind"] == "single_choice")
    assert choice["correct_rate"] == 0.5
    assert {o["id"]: (o["count"], o["correct"]) for o in choice["options"]} == {
        "a": (1, False),
        "b": (1, True),
    }
    assert sum(b["count"] for b in a["distribution"]) == 2
    assert (
        client.get(hw.s(f"/exams/{exam['id']}/analytics"), headers=hw.other_teacher).status_code
        == 404
    )


def test_image_questions_reach_only_staff_and_learners_who_took_the_exam(
    client: TestClient, hw: Hw, world: World
) -> None:
    b = _bank(client, hw)
    r = client.post(
        hw.s(f"/question-banks/{b['id']}/images"),
        files={"file": ("shape.png", io.BytesIO(PNG), "image/png")},
        headers=hw.teacher,
    )
    assert r.status_code == 201, r.text
    img = r.json()
    bad = client.post(
        hw.s(f"/question-banks/{b['id']}/images"),
        files={"file": ("x.png", io.BytesIO(b"<svg/>"), "image/png")},
        headers=hw.teacher,
    )
    assert bad.status_code == 415
    qn = _question(client, hw, b["id"], kind="image", prompt="این شکل؟", image_id=img["id"])
    exam = _exam(client, hw, [qn["id"]])

    def link(headers: dict[str, str], tenant: Any = None) -> Any:
        return client.post(
            t_url(tenant or hw.tid, f"/question-images/{img['id']}/link"), headers=headers
        )

    assert link(hw.student).status_code == 404  # not before taking the exam
    paper = _start(client, hw, exam["id"], hw.student).json()
    assert paper["questions"][0]["image"]["id"] == img["id"]
    url = link(hw.student).json()["url"]
    assert client.get(url).content == PNG
    assert link(hw.other_teacher).status_code == 200  # staff of the school (bank readers)
    assert link(hw.outsider).status_code == 404
    owner_b = auth(login(client, "owner@b.example.com"))
    assert link(owner_b, world.tenant_b.id).status_code == 404


def test_other_tenants_and_roles_do_not_reach_exams(
    client: TestClient, hw: Hw, world: World, db: Session
) -> None:
    _, ids = _set(client, hw)
    exam = _exam(client, hw, [ids["choice"]])
    owner_b = auth(login(client, "owner@b.example.com"))
    assert client.get(hw.s(f"/exams/{exam['id']}"), headers=owner_b).status_code == 404
    assert (
        client.get(t_url(world.tenant_b.id, f"/my-exams/{exam['id']}"), headers=owner_b).status_code
        == 404
    )
    assert _start(client, hw, exam["id"], hw.outsider).status_code == 404
    cm = make_user(db, "content@a.example.com")
    grant(db, cm, world.tenant_a, "content_manager")
    db.commit()
    cm_h = auth(login(client, "content@a.example.com"))
    assert client.get(hw.s("/exams"), headers=cm_h).status_code == 403
    assert client.get(hw.s("/question-banks"), headers=cm_h).status_code == 403
    # Staff see every exam of the school; a learner never sees the staff view.
    assert client.get(hw.s(f"/exams/{exam['id']}/results"), headers=hw.owner).status_code == 200
    assert client.get(hw.s(f"/exams/{exam['id']}/results"), headers=hw.student).status_code == 403
