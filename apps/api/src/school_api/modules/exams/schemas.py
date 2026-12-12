import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from school_api.modules.assignments.schemas import FileOut
from school_api.modules.grading.schemas import ScoreOut

QuestionKind = Literal[
    "single_choice",
    "multi_choice",
    "essay",
    "fill_blank",
    "true_false",
    "matching",
    "short_answer",
    "image",
]
Difficulty = Literal["easy", "medium", "hard"]
ExamStatus = Literal["draft", "published", "closed"]
ResultsPolicy = Literal["after_submit", "after_close", "manual"]
AttemptPolicy = Literal["best", "last"]
AttemptStatus = Literal["in_progress", "submitted", "graded"]
MAX_TEXT = 10_000


def _points(required: bool = True) -> Any:
    return Field(default=... if required else None, gt=0, le=1000, max_digits=7, decimal_places=2)


# --- Banks ----------------------------------------------------------------------------------


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    question_count: int


class BankCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    subject_id: uuid.UUID | None = None


class BankUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    subject_id: uuid.UUID | None = None
    archived: bool | None = None
    row_version: int | None = None


class BankOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    title: str
    description: str | None
    subject_id: uuid.UUID | None
    subject_name: str | None
    archived: bool
    created_by_user_id: uuid.UUID | None
    editable: bool
    question_count: int
    categories: list[CategoryOut]
    row_version: int


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def _clean_tags(tags: list[str] | None) -> list[str] | None:
    if tags is None:
        return None
    out: list[str] = []
    for t in tags:
        t = " ".join(t.split())
        if not t or len(t) > 50:
            raise ValueError("a tag is 1 to 50 characters")
        if t not in out:
            out.append(t)
    return out


class QuestionIn(BaseModel):
    kind: QuestionKind
    prompt: str = Field(min_length=1, max_length=MAX_TEXT)
    data: dict[str, Any]
    points: Decimal = _points()
    difficulty: Difficulty = "medium"
    tags: list[str] = Field(default_factory=list, max_length=10)
    category_id: uuid.UUID | None = None
    # The curriculum unit (سرفصل) the question tests; feeds adaptive learning (phase 10).
    unit_id: uuid.UUID | None = None
    explanation: str | None = Field(default=None, max_length=MAX_TEXT)
    # From POST …/question-banks/{id}/images; required for an image question.
    image_id: uuid.UUID | None = None

    _tags = field_validator("tags")(_clean_tags)


class QuestionUpdate(BaseModel):
    """Only the fields sent change. `data` is checked against the (new) kind."""

    kind: QuestionKind | None = None
    prompt: str | None = Field(default=None, min_length=1, max_length=MAX_TEXT)
    data: dict[str, Any] | None = None
    points: Decimal | None = _points(required=False)
    difficulty: Difficulty | None = None
    tags: list[str] | None = Field(default=None, max_length=10)
    category_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    explanation: str | None = Field(default=None, max_length=MAX_TEXT)
    image_id: uuid.UUID | None = None
    archived: bool | None = None
    row_version: int | None = None

    _tags = field_validator("tags")(_clean_tags)


class QuestionOut(BaseModel):
    id: uuid.UUID
    bank_id: uuid.UUID
    category_id: uuid.UUID | None
    unit_id: uuid.UUID | None
    kind: QuestionKind
    prompt: str
    data: dict[str, Any]
    points: ScoreOut
    difficulty: Difficulty
    tags: list[str]
    explanation: str | None
    image: FileOut | None
    archived: bool
    created_by_user_id: uuid.UUID | None
    editable: bool
    row_version: int


class QuestionPage(BaseModel):
    items: list[QuestionOut]
    total: int
    limit: int
    offset: int


# --- Exams ----------------------------------------------------------------------------------


class ExamCreate(BaseModel):
    teacher_assignment_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=MAX_TEXT)
    opens_at: datetime
    closes_at: datetime
    duration_minutes: int = Field(ge=1, le=600)
    max_attempts: int = Field(default=1, ge=1, le=10)
    attempt_policy: AttemptPolicy = "best"
    shuffle_questions: bool = False
    shuffle_options: bool = False
    results_policy: ResultsPolicy = "after_close"
    high_stakes: bool = False

    @model_validator(mode="after")
    def _window(self) -> "ExamCreate":
        if self.closes_at <= self.opens_at:
            raise ValueError("closes_at must be after opens_at")
        return self


class ExamUpdate(BaseModel):
    """Before publishing everything may change; after it only the wording, a later close
    time and the results settings (the questions and timing a learner relies on stay)."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=MAX_TEXT)
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=600)
    max_attempts: int | None = Field(default=None, ge=1, le=10)
    attempt_policy: AttemptPolicy | None = None
    shuffle_questions: bool | None = None
    shuffle_options: bool | None = None
    results_policy: ResultsPolicy | None = None
    results_released: bool | None = None
    high_stakes: bool | None = None
    row_version: int | None = None


class ExamCounts(BaseModel):
    students: int
    started: int
    submitted: int
    pending_review: int


class ExamOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    teacher_assignment_id: uuid.UUID
    classroom_id: uuid.UUID
    classroom_name: str
    subject_name: str
    teacher_user_id: uuid.UUID
    teacher_name: str
    title: str
    instructions: str | None
    status: ExamStatus
    opens_at: datetime
    closes_at: datetime
    duration_minutes: int
    max_attempts: int
    attempt_policy: AttemptPolicy
    shuffle_questions: bool
    shuffle_options: bool
    results_policy: ResultsPolicy
    results_released: bool
    high_stakes: bool
    published_at: datetime | None
    question_count: int
    max_score: ScoreOut
    counts: ExamCounts
    row_version: int


class ExamQuestionOut(BaseModel):
    id: uuid.UUID
    question_id: uuid.UUID | None
    unit_id: uuid.UUID | None
    position: int
    kind: QuestionKind
    prompt: str
    data: dict[str, Any]
    points: ScoreOut
    difficulty: Difficulty
    tags: list[str]
    explanation: str | None
    image: FileOut | None


class AddQuestionsIn(BaseModel):
    question_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    # Default: each question's own points.
    points: Decimal | None = _points(required=False)


class RandomQuestionsIn(BaseModel):
    bank_id: uuid.UUID
    count: int = Field(ge=1, le=100)
    category_id: uuid.UUID | None = None
    difficulty: Difficulty | None = None
    kind: QuestionKind | None = None
    tag: str | None = Field(default=None, max_length=50)
    unit_id: uuid.UUID | None = None
    points: Decimal | None = _points(required=False)


class ExamQuestionUpdate(BaseModel):
    points: Decimal | None = _points(required=False)
    position: int | None = Field(default=None, ge=1)
    # Send null to clear. The unit must be of the exam's subject.
    unit_id: uuid.UUID | None = None


# --- Results (staff) ------------------------------------------------------------------------


class AttemptRow(BaseModel):
    id: uuid.UUID
    student_user_id: uuid.UUID
    student_name: str
    number: int
    status: AttemptStatus
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None
    auto_submitted: bool
    score: ScoreOut | None
    max_score: ScoreOut
    pending_review: int


class AnswerOut(BaseModel):
    exam_question_id: uuid.UUID
    position: int
    kind: QuestionKind
    prompt: str
    points: ScoreOut
    response: dict[str, Any] | None
    auto_points: ScoreOut | None
    manual_points: ScoreOut | None
    final_points: ScoreOut | None
    feedback: str | None
    graded_by_user_id: uuid.UUID | None
    graded_at: datetime | None
    key: dict[str, Any]
    data: dict[str, Any]


class AttemptDetail(AttemptRow):
    answers: list[AnswerOut]


class AnswerGradeIn(BaseModel):
    exam_question_id: uuid.UUID
    points: Decimal = Field(ge=0, le=1000, max_digits=7, decimal_places=2)
    feedback: str | None = Field(default=None, max_length=5000)


class GradeAttemptIn(BaseModel):
    # Empty: confirm the automatic scores as they are (needed for a high-stakes exam).
    answers: list[AnswerGradeIn] = Field(default_factory=list, max_length=200)
    # Required when a score a learner may already rely on changes.
    reason: str | None = Field(default=None, max_length=1000)


class ScoreEventOut(BaseModel):
    id: uuid.UUID
    exam_question_id: uuid.UUID
    changed_by_user_id: uuid.UUID
    created_at: datetime
    old_points: ScoreOut | None
    new_points: ScoreOut
    reason: str | None


class Bucket(BaseModel):
    low: ScoreOut
    high: ScoreOut
    count: int


class OptionCount(BaseModel):
    id: str
    text: str
    count: int
    correct: bool


class QuestionStats(BaseModel):
    exam_question_id: uuid.UUID
    position: int
    kind: QuestionKind
    prompt: str
    points: ScoreOut
    answered: int
    average_points: ScoreOut | None
    correct_rate: float | None
    options: list[OptionCount] | None


class ExamAnalytics(BaseModel):
    """Counted per learner by the exam's attempt policy (best or last finished attempt)."""

    students: int
    finished: int
    pending_review: int
    max_score: ScoreOut
    average: ScoreOut | None
    median: ScoreOut | None
    lowest: ScoreOut | None
    highest: ScoreOut | None
    distribution: list[Bucket]
    questions: list[QuestionStats]


# --- Learner --------------------------------------------------------------------------------

ExamState = Literal["upcoming", "open", "closed"]


class MyAttemptSummary(BaseModel):
    id: uuid.UUID
    number: int
    status: AttemptStatus
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None
    score: ScoreOut | None


class MyExamRow(BaseModel):
    id: uuid.UUID
    title: str
    classroom_name: str
    subject_name: str
    teacher_name: str
    opens_at: datetime
    closes_at: datetime
    duration_minutes: int
    max_attempts: int
    attempts_used: int
    state: ExamState
    open_attempt_id: uuid.UUID | None
    can_start: bool
    results_visible: bool
    score: ScoreOut | None
    max_score: ScoreOut


class MyExamOut(MyExamRow):
    instructions: str | None
    question_count: int
    high_stakes: bool
    attempts: list[MyAttemptSummary]


class PaperQuestion(BaseModel):
    exam_question_id: uuid.UUID
    number: int
    kind: QuestionKind
    prompt: str
    points: ScoreOut
    image: FileOut | None
    data: dict[str, Any]
    response: dict[str, Any] | None
    revision: int
    # Only once results are visible to this learner.
    awarded: ScoreOut | None = None
    feedback: str | None = None
    # Only once the exam is over and results are visible.
    key: dict[str, Any] | None = None
    explanation: str | None = None


class MyAttemptOut(BaseModel):
    id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    number: int
    status: AttemptStatus
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None
    server_time: datetime
    results_visible: bool
    score: ScoreOut | None
    max_score: ScoreOut
    questions: list[PaperQuestion]


class AnswerIn(BaseModel):
    exam_question_id: uuid.UUID
    response: dict[str, Any] | None
    # Grows with each change on the device; an older or repeated save changes nothing.
    revision: int = Field(ge=1)


class SaveAnswersIn(BaseModel):
    answers: list[AnswerIn] = Field(min_length=1, max_length=200)


class SavedAnswer(BaseModel):
    exam_question_id: uuid.UUID
    revision: int
    accepted: bool


class SaveAnswersOut(BaseModel):
    saved: list[SavedAnswer]
    deadline_at: datetime
    server_time: datetime
