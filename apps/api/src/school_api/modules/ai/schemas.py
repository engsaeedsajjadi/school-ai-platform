import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

TutorMode = Literal["explain", "hint", "solve_steps", "check_mistake", "practice"]
DraftKind = Literal[
    "lesson_plan",
    "activities",
    "questions",
    "exam_outline",
    "summary",
    "flashcards",
    "key_points",
    "classify",
    "remedial_plan",
    "class_report",
]
QuestionKindIn = Literal["single_choice", "multi_choice", "true_false", "short_answer", "essay"]

# --- Policy and status ------------------------------------------------------------------------


class PolicyOut(BaseModel):
    enabled: bool
    tutor_enabled: bool
    allow_external: bool
    block_during_exams: bool
    consent_required_under_age: int
    student_daily_tokens: int
    staff_daily_tokens: int
    monthly_budget_usd: Decimal | None
    updated_at: datetime | None


class PolicyUpdate(BaseModel):
    """Only the fields sent change."""

    enabled: bool | None = None
    tutor_enabled: bool | None = None
    allow_external: bool | None = None
    block_during_exams: bool | None = None
    consent_required_under_age: int | None = Field(default=None, ge=0, le=25)
    student_daily_tokens: int | None = Field(default=None, ge=0, le=10_000_000)
    staff_daily_tokens: int | None = Field(default=None, ge=0, le=100_000_000)
    monthly_budget_usd: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))
    # Send true to remove the budget (null alone means "leave it as it is").
    clear_budget: bool = False


class ProviderOut(BaseModel):
    slot: Literal["primary", "fallback", "embedding"]
    provider: str
    model: str
    external: bool
    usable: bool  # false when it is external and the policy allows none


class StatusOut(BaseModel):
    """What the caller may use now. `reason` explains why the tutor is closed to them."""

    enabled: bool
    configured: bool
    providers: list[ProviderOut]
    tutor_available: bool
    reason: (
        Literal[
            "disabled",
            "not_configured",
            "tutor_disabled",
            "not_a_learner",
            "consent_required",
            "exam_in_progress",
        ]
        | None
    )
    assistant_available: bool
    # POST /ai/tutor/stream is on (REM-012); otherwise use POST /ai/tutor.
    streaming: bool = False


# --- Tutor ------------------------------------------------------------------------------------


class TutorAsk(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    mode: TutorMode = "explain"
    conversation_id: uuid.UUID | None = None
    # Look only in this learning item (the lesson the learner has open).
    content_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None


class Citation(BaseModel):
    n: int
    content_id: uuid.UUID
    title: str


class MessageOut(BaseModel):
    id: uuid.UUID
    role: Literal["user", "assistant"]
    mode: TutorMode
    content: str
    citations: list[Citation]
    grounded: bool
    helpful: bool | None
    created_at: datetime


class TutorReply(BaseModel):
    conversation_id: uuid.UUID
    question: MessageOut
    answer: MessageOut


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str
    subject_id: uuid.UUID | None
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class FeedbackIn(BaseModel):
    helpful: bool | None


# --- Teacher assistant ------------------------------------------------------------------------


class DraftCreate(BaseModel):
    kind: DraftKind
    topic: str = Field(min_length=1, max_length=300)
    # Material to work from: pasted text, or one of the school's learning items.
    material: str | None = Field(default=None, max_length=20_000)
    content_id: uuid.UUID | None = None
    grade_level_id: uuid.UUID | None = None
    # questions: how many and, optionally, only one kind.
    count: int = Field(default=5, ge=1, le=20)
    question_kind: QuestionKindIn | None = None
    # class_report / remedial_plan: the exam whose aggregate results are the data.
    exam_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=1000)


class DraftOut(BaseModel):
    id: uuid.UUID
    kind: str
    status: Literal["pending", "ready", "failed", "accepted", "discarded"]
    title: str
    input: dict[str, Any]
    output: dict[str, Any] | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class AcceptQuestionsIn(BaseModel):
    bank_id: uuid.UUID
    # Positions in the draft's questions list; all of them when left out.
    indexes: list[int] | None = Field(default=None, max_length=20)
    points: Decimal = Field(default=Decimal(1), gt=0, le=100)
    category_id: uuid.UUID | None = None


class AcceptedOut(BaseModel):
    question_ids: list[uuid.UUID]


class EssayFeedbackIn(BaseModel):
    attempt_id: uuid.UUID
    exam_question_id: uuid.UUID
    rubric: str | None = Field(default=None, max_length=4000)


# --- Usage and knowledge ----------------------------------------------------------------------


class UsageRow(BaseModel):
    day: date
    feature: str
    status: str
    requests: int
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


class UsageOut(BaseModel):
    """Counts only: never a prompt, an answer or who asked what."""

    since: date
    until: date
    requests: int
    learners: int
    staff: int
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    month_cost_usd: Decimal
    monthly_budget_usd: Decimal | None
    fallback_requests: int
    flagged_requests: int
    rows: list[UsageRow]


class KnowledgeOut(BaseModel):
    content_id: uuid.UUID
    title: str
    kind: str
    status: Literal["pending", "indexed", "failed", "skipped"] | None
    chunk_count: int
    embedding_model: str | None
    error_code: str | None
    indexed_at: datetime | None


# --- Images and speech (REM-007) ---------------------------------------------------------------


class MediaStatus(BaseModel):
    """Which of reading images, speech to text and text to speech the caller may use now."""

    ocr: bool
    stt: bool
    tts: bool
    max_mb: int
    tts_max_chars: int


class MediaText(BaseModel):
    text: str
    request_id: uuid.UUID
    provider: str


class SpeechIn(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)
    language: Literal["fa", "en"] = "fa"
