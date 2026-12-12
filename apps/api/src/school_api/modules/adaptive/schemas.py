import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Rating = Literal["again", "hard", "good", "easy"]
OverrideLevel = Literal["none", "watch", "support"]


class ContentRef(BaseModel):
    id: uuid.UUID
    title: str
    kind: str
    completed: bool = False


class UnitState(BaseModel):
    unit_id: uuid.UUID
    title: str
    position: int
    status: str
    # Shown only when there is enough evidence (status other than not_started/insufficient).
    mastery: float | None
    confidence: float
    evidence_count: int
    attempts: int
    last_evidence_at: datetime | None
    review_due_at: datetime | None = None
    prerequisite_unit_ids: list[uuid.UUID] = []


class CourseState(BaseModel):
    course_id: uuid.UUID
    title: str
    subject_name: str
    units: list[UnitState]


class RecommendationOut(BaseModel):
    id: uuid.UUID
    student_user_id: uuid.UUID
    kind: str
    unit_id: uuid.UUID
    unit_title: str
    course_title: str
    reason_code: str
    reason_params: dict[str, Any]
    difficulty: str | None
    contents: list[ContentRef]
    prerequisite_unit_title: str | None
    confidence: float
    status: str
    note: str | None
    by_teacher: bool
    created_at: datetime
    decided_at: datetime | None


class ReviewOut(BaseModel):
    id: uuid.UUID
    unit_id: uuid.UUID
    unit_title: str
    course_title: str
    due_at: datetime
    interval_days: int
    repetitions: int
    lapses: int
    state: str


class OverrideOut(BaseModel):
    level: str
    note: str | None
    by_name: str
    at: datetime


class ProfileOut(BaseModel):
    # Staff only (None for the learner): what applies, the teacher's override when there is
    # one, and the engine's own call with its reasons (D-77: a learner is never labelled).
    intervention: str | None
    engine_intervention: str | None
    reasons: list[dict[str, Any]] | None
    override: OverrideOut | None
    recurring_mistakes: list[dict[str, Any]]
    recent_mean: float | None
    previous_mean: float | None
    declining: bool
    units_mastered_30d: int
    review_retention: float | None
    reviews_30d: int
    attendance_rate_30d: float | None
    contents_completed: int
    evidence_count: int
    computed_at: datetime


class LearningOut(BaseModel):
    school_id: uuid.UUID
    student_user_id: uuid.UUID
    student_name: str
    courses: list[CourseState]
    recommendations: list[RecommendationOut]
    reviews_due: list[ReviewOut]
    reviews_upcoming: list[ReviewOut]
    profile: ProfileOut


class ReviewIn(BaseModel):
    rating: Rating


class DecisionIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class TeacherRecommendationIn(BaseModel):
    unit_id: uuid.UUID
    note: str = Field(min_length=1, max_length=1000)
    content_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)


class OverrideIn(BaseModel):
    """level None removes the override; a level needs a note saying why."""

    level: OverrideLevel | None
    note: str | None = Field(default=None, max_length=1000)


class ClassStudent(BaseModel):
    student_user_id: uuid.UUID
    name: str
    units: dict[str, UnitState]
    intervention: str
    engine_intervention: str
    reasons: list[dict[str, Any]]
    override: OverrideOut | None
    declining: bool
    open_recommendations: int


class HardUnit(BaseModel):
    unit_id: uuid.UUID
    title: str
    learners_with_evidence: int
    learning: int
    mean_mastery: float | None


class ClassSuggestion(BaseModel):
    """A class-level remedial activity: reteach a unit most of the class has not got, or run
    group practice for the few who have not."""

    kind: Literal["reteach", "group_practice"]
    unit_id: uuid.UUID
    unit_title: str
    student_user_ids: list[uuid.UUID]
    contents: list[ContentRef]


class ClassInsightOut(BaseModel):
    classroom_id: uuid.UUID
    classroom_name: str
    subject_id: uuid.UUID
    subject_name: str
    course_id: uuid.UUID | None
    course_title: str | None
    units: list[UnitState]  # the course's units, in order, without a learner's data
    students: list[ClassStudent]
    hard_units: list[HardUnit]
    suggestions: list[ClassSuggestion]
    computed_at: datetime | None


class ChildLearningOut(BaseModel):
    """What a guardian reads: plain words, no scores (D-77)."""

    student_user_id: uuid.UUID
    trend: Literal["improving", "steady", "declining", "unknown"]
    strengths: list[str]
    focus: list[str]
    suggestions: list[str]  # phrase codes the app words: "review_due", "practice", ...
    reviews_due: int
    teacher_watching: bool
    computed_at: datetime | None


class PrerequisitesIn(BaseModel):
    prerequisite_unit_ids: list[uuid.UUID] = Field(max_length=20)


class PrerequisitesOut(BaseModel):
    unit_id: uuid.UUID
    prerequisite_unit_ids: list[uuid.UUID]


class RecomputeOut(BaseModel):
    students: int


class OutcomeRow(BaseModel):
    kind: str
    total: int
    done: int
    dismissed: int
    overridden: int
    expired: int
    open: int
    # Mean mastery change of the unit, from when the suggestion was made to now.
    mastery_change_done: float | None
    mastery_change_not_done: float | None


class GroupRate(BaseModel):
    group: str
    learners: int
    flagged: int
    rate: float | None  # None when the group is too small to report (privacy)


class QualityOut(BaseModel):
    school_id: uuid.UUID
    learners: int
    outcomes: list[OutcomeRow]
    acceptance_rate: float | None
    teacher_overrides: int
    overrides_lowering: int
    overrides_raising: int
    # Engine flags (watch or support) a teacher has reviewed by setting a level, and how many
    # the teacher kept at the same level or higher: the share is the flags' precision as
    # judged by the people who know the learner.
    flags_reviewed: int
    flags_confirmed: int
    flag_precision: float | None
    insufficient_data_share: float | None
    by_classroom: list[GroupRate]
    max_rate_ratio: float | None
    min_group_size: int
    review_retention: float | None
