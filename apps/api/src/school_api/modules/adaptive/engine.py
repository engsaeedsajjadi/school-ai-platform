"""The adaptive-learning model (ADR-0022): pure functions, no database.

Mastery of a unit is the mean of a Beta posterior over "share of the unit's work the learner
gets right", starting from Beta(1, 1) (no opinion: 0.5) and updated by every piece of
evidence, each weighted by how much it says (a hard question counts a little more than an
easy one, a graded assignment more than one question) and by how recent it is (half-life
`HALF_LIFE_DAYS`): what a learner did last week says more than what they did last term.

How much we know is `effective_evidence`, the decayed weight behind the estimate.
Confidence is effective / (effective + CONFIDENCE_K). Below MIN_EVIDENCE nothing is said about
the unit at all (status `insufficient_data`), so one bad answer never labels a learner.

Spaced repetition is SM-2 (Wozniak 1990) on whole units, with the four buttons of modern
reviewers mapped to SM-2 quality 1 / 3 / 4 / 5.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

HALF_LIFE_DAYS = 45.0
PRIOR_A = 1.0
PRIOR_B = 1.0
CONFIDENCE_K = 3.0
# Effective weight below which a unit is "insufficient data": about two answers or one graded
# assignment, given today. Slightly under 2 so that work graded seconds ago (decayed by a hair)
# counts the same as work graded now; a week of decay already takes one assignment under.
MIN_EVIDENCE = 1.95
MASTERED = 0.8
DEVELOPING = 0.6
# A judgement that drives a recommendation needs this confidence: exactly what MIN_EVIDENCE
# gives, so every unit with enough evidence to have a status can be acted on.
MIN_CONFIDENT = MIN_EVIDENCE / (MIN_EVIDENCE + CONFIDENCE_K)

DIFFICULTY_WEIGHT = {"easy": 0.8, "medium": 1.0, "hard": 1.2}
ASSIGNMENT_WEIGHT = 2.0

DECLINE_WINDOW_DAYS = 30
DECLINE_MIN_ITEMS = 3
DECLINE_DROP = 0.15

MISTAKE_FRACTION = 0.5
MISTAKE_MIN_COUNT = 2

LOW_ATTENDANCE = 0.8


@dataclass(frozen=True)
class Evidence:
    unit_id: object
    fraction: float  # 0..1: the share of the points earned
    weight: float
    at: datetime
    tags: tuple[str, ...] = ()
    kind: str = "exam"  # "exam" | "assignment"


@dataclass(frozen=True)
class Estimate:
    mastery: float
    confidence: float
    effective: float
    count: int
    status: str
    last_at: datetime | None


def decay(at: datetime, now: datetime) -> float:
    age = max((now - at).total_seconds() / 86400.0, 0.0)
    return float(0.5 ** (age / HALF_LIFE_DAYS))


def status_of(mastery: float, effective: float, count: int) -> str:
    if count == 0:
        return "not_started"
    if effective < MIN_EVIDENCE:
        return "insufficient_data"
    if mastery >= MASTERED:
        return "mastered"
    if mastery >= DEVELOPING:
        return "developing"
    return "learning"


def estimate(items: Sequence[Evidence], now: datetime) -> Estimate:
    a, b, eff = PRIOR_A, PRIOR_B, 0.0
    for e in items:
        w = e.weight * decay(e.at, now)
        f = min(max(e.fraction, 0.0), 1.0)
        a += w * f
        b += w * (1.0 - f)
        eff += w
    mastery = a / (a + b)
    confidence = eff / (eff + CONFIDENCE_K)
    last = max((e.at for e in items), default=None)
    return Estimate(mastery, confidence, eff, len(items), status_of(mastery, eff, len(items)), last)


def fraction(value: float) -> Decimal:
    """For a Numeric(4,3) column."""
    return Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


# --- Trend, mistakes ----------------------------------------------------------------------


@dataclass(frozen=True)
class Trend:
    recent: float | None
    previous: float | None
    declining: bool


def trend(items: Iterable[Evidence], now: datetime) -> Trend:
    """Mean score of the last DECLINE_WINDOW_DAYS against the window before it. A decline is
    a drop of DECLINE_DROP or more with at least DECLINE_MIN_ITEMS pieces of work on both
    sides; anything less is not called a decline."""
    cut = now - timedelta(days=DECLINE_WINDOW_DAYS)
    before = cut - timedelta(days=DECLINE_WINDOW_DAYS)
    recent = [e.fraction for e in items if e.at >= cut]
    previous = [e.fraction for e in items if before <= e.at < cut]
    r = sum(recent) / len(recent) if recent else None
    p = sum(previous) / len(previous) if previous else None
    declining = (
        r is not None
        and p is not None
        and len(recent) >= DECLINE_MIN_ITEMS
        and len(previous) >= DECLINE_MIN_ITEMS
        and p - r >= DECLINE_DROP
    )
    return Trend(r, p, declining)


def recurring_mistakes(items: Iterable[Evidence], limit: int = 5) -> list[dict[str, object]]:
    counts: dict[str, int] = {}
    for e in items:
        if e.fraction < MISTAKE_FRACTION:
            for tag in set(e.tags):
                counts[tag] = counts.get(tag, 0) + 1
    rows = [(t, c) for t, c in counts.items() if c >= MISTAKE_MIN_COUNT]
    rows.sort(key=lambda x: (-x[1], x[0]))
    return [{"tag": t, "count": c} for t, c in rows[:limit]]


# --- Intervention -------------------------------------------------------------------------


@dataclass
class Intervention:
    level: str
    reasons: list[dict[str, object]] = field(default_factory=list)


def intervention(
    estimates: dict[object, Estimate],
    t: Trend,
    attendance_rate: float | None,
    total_effective: float,
) -> Intervention:
    """Whether a teacher should look, and why. Only confident facts count; with too little
    evidence overall the answer is "insufficient_data", never "fine"."""
    if total_effective < MIN_EVIDENCE * 2:
        return Intervention("insufficient_data")
    weak = [
        u
        for u, e in estimates.items()
        if e.status == "learning" and e.confidence >= MIN_CONFIDENT and e.mastery < 0.5
    ]
    reasons: list[dict[str, object]] = []
    if weak:
        reasons.append({"code": "low_mastery_units", "count": len(weak)})
    if t.declining and t.recent is not None and t.previous is not None:
        reasons.append(
            {"code": "declining", "recent": round(t.recent, 3), "previous": round(t.previous, 3)}
        )
    if attendance_rate is not None and attendance_rate < LOW_ATTENDANCE:
        reasons.append({"code": "low_attendance", "rate": round(attendance_rate, 3)})
    serious = len(weak) >= 2 or (t.declining and bool(weak))
    if serious:
        return Intervention("support", reasons)
    if reasons:
        return Intervention("watch", reasons)
    return Intervention("none")


# --- Practice difficulty ------------------------------------------------------------------


def practice_difficulty(mastery: float) -> str:
    if mastery < 0.4:
        return "easy"
    if mastery < 0.7:
        return "medium"
    return "hard"


# --- Spaced repetition (SM-2) -------------------------------------------------------------

QUALITY = {"again": 1, "hard": 3, "good": 4, "easy": 5}
MIN_EASE = 1.3
MAX_EASE = 3.0


@dataclass(frozen=True)
class Schedule:
    ease: float
    interval_days: int
    repetitions: int
    lapses: int
    state: str


def review(s: Schedule, rating: str) -> Schedule:
    q = QUALITY[rating]
    ease = s.ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    ease = min(max(ease, MIN_EASE), MAX_EASE)
    if q < 3:
        # Forgotten: start the unit's reviews over, tomorrow.
        return Schedule(ease, 1, 0, s.lapses + 1, "relearning")
    reps = s.repetitions + 1
    if reps == 1:
        interval = 1
    elif reps == 2:
        interval = 6
    else:
        interval = math.ceil(s.interval_days * ease)
    if rating == "hard":
        interval = max(1, math.ceil(s.interval_days * 1.2)) if reps > 2 else interval
    return Schedule(ease, min(interval, 3650), reps, s.lapses, "review")


def lapse(s: Schedule) -> Schedule:
    """New graded work on a mastered unit went badly: treat it as forgotten."""
    return Schedule(max(s.ease - 0.2, MIN_EASE), 1, 0, s.lapses + 1, "relearning")


def first_schedule() -> Schedule:
    return Schedule(2.5, 1, 0, 0, "review")
