import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from school_api.modules.tenancy.schemas import VerificationMethod

Relationship = Literal["mother", "father", "legal_guardian", "other"]
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
StudentNumber = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=32, pattern=r"^[0-9A-Za-z-]+$"
    ),
]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Link requests ------------------------------------------------------------------------


class LinkRequestCreate(_In):
    school_id: uuid.UUID
    student_number: StudentNumber
    student_birth_date: date
    relationship: Relationship
    note: Text500 | None = None


class LinkRequestOut(BaseModel):
    """What the guardian sees: their own request, never whether the student was found."""

    id: uuid.UUID
    school_id: uuid.UUID
    school_name: str
    student_number: str
    relationship: str
    status: str
    created_at: datetime
    decided_at: datetime | None
    decision_reason: str | None


class LinkRequestReview(BaseModel):
    """What school staff see: the request and the student it matches, if any."""

    id: uuid.UUID
    guardian_user_id: uuid.UUID
    guardian_name: str
    guardian_email: str
    student_number: str
    student_birth_date: date
    relationship: str
    note: str | None
    status: str
    created_at: datetime
    decided_at: datetime | None
    decision_reason: str | None
    matched_student_user_id: uuid.UUID | None
    matched_student_name: str | None
    already_linked: bool


class LinkApprove(_In):
    method: VerificationMethod
    note: Text500 | None = None


class LinkReject(_In):
    reason: Text500


# --- Child views --------------------------------------------------------------------------


class ChildOverview(BaseModel):
    student_user_id: uuid.UUID
    display_name: str
    relationship: str
    school_ids: list[uuid.UUID]
    classroom_names: list[str]
    assignments_open: int
    assignments_missing: int
    absences_30d: int
    lates_30d: int
    exams_upcoming: int
    next_live_at: datetime | None
    average_percent: Decimal | None = Field(
        description="Mean of recorded scores as a percent of each full mark; not an official grade"
    )
    alerts: int


class GradeRow(BaseModel):
    source: Literal["assignment", "exam"]
    title: str
    subject_name: str
    score: Decimal
    max_score: Decimal
    graded_at: datetime


class ReportCardRow(BaseModel):
    subject_name: str
    items: int
    average_percent: Decimal


class ReportCard(BaseModel):
    """Averages of the scores recorded so far, by subject. Not the school's official card."""

    official: Literal[False] = False
    rows: list[ReportCardRow]
    overall_percent: Decimal | None


class ChildLiveRow(BaseModel):
    id: uuid.UUID
    title: str
    subject_name: str
    status: str
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    attended_seconds: int | None


class ProgressOut(BaseModel):
    completed: int
    in_progress: int


class WeekSummary(BaseModel):
    grades: int
    absences: int
    lates: int
    due: int
    exams: int


class AlertOut(BaseModel):
    id: uuid.UUID
    title: str
    body: str
    created_at: datetime


# --- Conversations ------------------------------------------------------------------------


class ConversationCreate(_In):
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    # A teacher of the child's class; None = the school office.
    teacher_user_id: uuid.UUID | None = None


class MessageIn(_In):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class ConversationOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    student_user_id: uuid.UUID
    student_name: str
    guardian_user_id: uuid.UUID
    guardian_name: str
    teacher_user_id: uuid.UUID | None
    teacher_name: str | None
    subject: str
    status: str
    last_message_at: datetime
    unread: bool
    my_side: Literal["guardian", "staff"]


class MessageOut(BaseModel):
    id: uuid.UUID
    sender_user_id: uuid.UUID
    sender_name: str
    mine: bool
    body: str
    created_at: datetime


class TeacherOption(BaseModel):
    teacher_user_id: uuid.UUID
    display_name: str
    subject_name: str
