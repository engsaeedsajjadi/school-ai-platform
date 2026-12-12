"""Phase 10: the adaptive-learning model on its own (no database)."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest

from school_api.modules.adaptive import engine
from school_api.modules.adaptive.service import Syllabus, plan

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
U1, U2, U3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def ev(fraction: float, days_ago: float = 0, weight: float = 1.0, *tags: str) -> engine.Evidence:
    return engine.Evidence(U1, fraction, weight, NOW - timedelta(days=days_ago), tags)


# --- Mastery --------------------------------------------------------------------------------


def test_no_evidence_says_nothing_and_little_evidence_is_not_a_judgement() -> None:
    none = engine.estimate([], NOW)
    assert (none.status, none.count, none.confidence) == ("not_started", 0, 0.0)
    # One wrong answer: not "learning", only "insufficient data".
    one = engine.estimate([ev(0.0)], NOW)
    assert one.status == "insufficient_data"
    assert one.mastery == pytest.approx(1 / 3)  # Beta(1,1) prior pulls it toward 0.5


def test_one_graded_assignment_is_enough_the_same_minute_and_not_after_a_week() -> None:
    """Found on the real stack: a grade written seconds before the recompute decayed by a hair
    and fell under the evidence line. The line now holds for work of today and still drops
    one assignment that is a week old."""
    w = engine.ASSIGNMENT_WEIGHT
    for seconds in (0, 5, 3600):
        e = engine.estimate([ev(0.1, days_ago=seconds / 86400, weight=w)], NOW)
        assert e.status == "learning", seconds
        assert e.confidence >= engine.MIN_CONFIDENT, seconds
    old = engine.estimate([ev(0.1, days_ago=7, weight=w)], NOW)
    assert old.status == "insufficient_data"
    # Two answers of today: enough. One: not.
    assert engine.estimate([ev(0.0, 0.01), ev(0.0, 0.01)], NOW).status == "learning"
    assert engine.estimate([ev(0.0, 0.01)], NOW).status == "insufficient_data"


def test_mastery_follows_the_evidence_with_its_weight() -> None:
    good = engine.estimate([ev(1.0, weight=2), ev(1.0, weight=2)], NOW)
    assert good.status == "mastered" and good.mastery == pytest.approx(5 / 6)
    assert good.confidence == pytest.approx(4 / 7)
    weak = engine.estimate([ev(0.2, weight=2), ev(0.2, weight=2)], NOW)
    assert weak.status == "learning" and weak.mastery == pytest.approx(0.3)
    mid = engine.estimate([ev(0.75, weight=2), ev(0.75, weight=2)], NOW)
    assert mid.status == "developing"


def test_old_evidence_counts_less_and_can_fall_below_the_threshold() -> None:
    assert engine.decay(NOW - timedelta(days=45), NOW) == pytest.approx(0.5)
    fresh = engine.estimate([ev(1.0, weight=2)], NOW)
    stale = engine.estimate([ev(1.0, days_ago=90, weight=2)], NOW)
    assert fresh.status == "developing"
    assert stale.status == "insufficient_data" and stale.effective == pytest.approx(0.5)
    # A recent failure outweighs an old success.
    mixed = engine.estimate([ev(1.0, days_ago=120, weight=2), ev(0.0, weight=2)], NOW)
    assert mixed.mastery < 0.5


def test_fraction_rounds_for_the_column() -> None:
    assert str(engine.fraction(2 / 3)) == "0.667"
    assert str(engine.fraction(1.0)) == "1.000"


# --- Trend, mistakes, intervention ----------------------------------------------------------


def test_a_decline_needs_enough_work_on_both_sides() -> None:
    before = [ev(0.9, days_ago=40 + i) for i in range(3)]
    after = [ev(0.6, days_ago=i) for i in range(3)]
    t = engine.trend(before + after, NOW)
    assert t.declining and t.previous == pytest.approx(0.9) and t.recent == pytest.approx(0.6)
    assert not engine.trend(before + after[:2], NOW).declining
    # A small drop is not called a decline.
    assert not engine.trend([ev(0.7, 40 + i) for i in range(3)] + after, NOW).declining
    assert engine.trend([], NOW) == engine.Trend(None, None, False)


def test_recurring_mistakes_need_two_misses_on_a_tag() -> None:
    items = [ev(0.0, 0, 1, "کسر"), ev(0.2, 1, 1, "کسر", "علامت"), ev(0.9, 2, 1, "علامت")]
    assert engine.recurring_mistakes(items) == [{"tag": "کسر", "count": 2}]


def _est(status: str, mastery: float, confidence: float = 0.6) -> engine.Estimate:
    return engine.Estimate(mastery, confidence, 4.0, 2, status, NOW)


def test_intervention_says_insufficient_data_rather_than_fine() -> None:
    flat = engine.Trend(None, None, False)
    assert engine.intervention({}, flat, None, 0.0).level == "insufficient_data"
    ok = {U1: _est("mastered", 0.9)}
    assert engine.intervention(cast(dict[object, engine.Estimate], ok), flat, 1.0, 8).level == (
        "none"
    )


def test_intervention_levels_and_reasons() -> None:
    flat = engine.Trend(None, None, False)
    one_weak: dict[object, engine.Estimate] = {U1: _est("learning", 0.3), U2: _est("mastered", 0.9)}
    w = engine.intervention(one_weak, flat, None, 8)
    assert w.level == "watch" and w.reasons == [{"code": "low_mastery_units", "count": 1}]
    two_weak: dict[object, engine.Estimate] = {U1: _est("learning", 0.3), U2: _est("learning", 0.4)}
    assert engine.intervention(two_weak, flat, None, 8).level == "support"
    # A weak unit judged with little confidence is not counted.
    unsure: dict[object, engine.Estimate] = {U1: _est("learning", 0.3, confidence=0.2)}
    assert engine.intervention(unsure, flat, None, 8).level == "none"
    low = engine.intervention({}, flat, 0.5, 8)
    assert low.level == "watch" and low.reasons[0]["code"] == "low_attendance"
    falling = engine.Trend(0.5, 0.8, True)
    assert engine.intervention(one_weak, falling, None, 8).level == "support"


# --- Spaced repetition ----------------------------------------------------------------------


def test_sm2_intervals_grow_and_a_miss_starts_over() -> None:
    s = engine.first_schedule()
    s = engine.review(s, "good")
    assert (s.interval_days, s.repetitions, s.state) == (1, 1, "review")
    s = engine.review(s, "good")
    assert s.interval_days == 6
    s = engine.review(s, "easy")
    assert s.interval_days >= 15 and s.ease > 2.5
    missed = engine.review(s, "again")
    assert (missed.interval_days, missed.repetitions, missed.lapses, missed.state) == (
        1,
        0,
        1,
        "relearning",
    )
    assert missed.ease < s.ease
    # "Hard" grows the interval slowly.
    hard = engine.review(engine.Schedule(2.5, 10, 3, 0, "review"), "hard")
    assert hard.interval_days == 12
    # Ease never drops below 1.3.
    low = engine.Schedule(1.3, 1, 0, 5, "relearning")
    assert engine.review(low, "again").ease == pytest.approx(1.3)
    assert engine.lapse(engine.Schedule(2.5, 30, 4, 0, "review")).interval_days == 1


def test_practice_difficulty_follows_mastery() -> None:
    assert [engine.practice_difficulty(m) for m in (0.2, 0.5, 0.75)] == ["easy", "medium", "hard"]


# --- What the engine suggests ---------------------------------------------------------------


def _syllabus(prereqs: dict[uuid.UUID, list[uuid.UUID]]) -> Syllabus:
    course = SimpleNamespace(id=uuid.uuid4(), title="ریاضی", subject_id=uuid.uuid4())
    units = [
        SimpleNamespace(id=u, course_id=course.id, position=i + 1, title=f"u{i + 1}")
        for i, u in enumerate((U1, U2, U3))
    ]
    c: Any = course
    us: Any = units
    return Syllabus([c], {u.id: u for u in us}, {course.id: us}, {}, prereqs)


def _e(status: str, mastery: float = 0.5, count: int = 2, conf: float = 0.6) -> engine.Estimate:
    return engine.Estimate(mastery, conf, 4.0 if count else 0.0, count, status, NOW)


def test_a_new_course_starts_at_its_first_unit() -> None:
    syl = _syllabus({U2: [U1], U3: [U2]})
    blank = {u: _e("not_started", count=0, conf=0) for u in (U1, U2, U3)}
    wants = plan(syl, blank, set())
    assert [(w.kind, w.unit_id, w.reason_code) for w in wants] == [
        ("next_content", U1, "start_course")
    ]


def test_a_gap_in_a_prerequisite_comes_before_the_unit_itself() -> None:
    syl = _syllabus({U2: [U1]})
    est = {
        U1: _e("learning", 0.4),
        U2: _e("learning", 0.3),
        U3: _e("not_started", count=0, conf=0),
    }
    wants = plan(syl, est, set())
    kinds = [(w.kind, w.unit_id) for w in wants]
    assert ("prerequisite", U1) in kinds and ("remedial", U1) in kinds
    assert ("remedial", U2) not in kinds  # first the gap, then the unit
    pre = next(w for w in wants if w.kind == "prerequisite")
    assert pre.params == {"for_unit_ids": [str(U2)]}
    assert kinds[0] == ("prerequisite", U1)  # most pressing first


def test_unsure_judgements_make_no_suggestion_and_progress_moves_on() -> None:
    syl = _syllabus({})
    unsure = {
        U1: _e("learning", 0.3, conf=0.2),
        U2: _e("not_started", count=0, conf=0),
        U3: _e("not_started", count=0, conf=0),
    }
    assert plan(syl, unsure, set()) == []
    done = {
        U1: _e("mastered", 0.9),
        U2: _e("developing", 0.7),
        U3: _e("not_started", count=0, conf=0),
    }
    wants = plan(syl, done, {U1})
    kinds = [(w.kind, w.unit_id) for w in wants]
    assert kinds == [("review", U1), ("practice", U2), ("next_content", U3)]
    assert next(w for w in wants if w.kind == "practice").difficulty == "hard"


def test_at_most_five_suggestions_per_course() -> None:
    many = [uuid.uuid4() for _ in range(8)]
    course = SimpleNamespace(id=uuid.uuid4(), title="ریاضی", subject_id=uuid.uuid4())
    units: Any = [
        SimpleNamespace(id=u, course_id=course.id, position=i + 1, title=str(i))
        for i, u in enumerate(many)
    ]
    c: Any = course
    syl = Syllabus([c], {u.id: u for u in units}, {course.id: units}, {}, {})
    est = {u: _e("learning", 0.3) for u in many}
    assert len(plan(syl, est, set())) == 5
