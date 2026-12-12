import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Category = Literal[
    "bullying",
    "harassment",
    "inappropriate_content",
    "unknown_contact",
    "wellbeing_concern",
    "other",
]
Context = Literal["live_class", "conversation", "ai_tutor", "content", "school", "other"]
Status = Literal["open", "in_review", "resolved", "dismissed"]


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    school_id: uuid.UUID
    category: Category
    context: Context = "other"
    context_ref: str | None = Field(default=None, max_length=64)
    subject_user_id: uuid.UUID | None = None
    description: str = Field(min_length=10, max_length=4000)


class MyReportOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    category: Category
    context: Context
    status: Status
    created_at: datetime
    handled_at: datetime | None


class ReportOut(MyReportOut):
    reporter_user_id: uuid.UUID
    reporter_name: str
    subject_user_id: uuid.UUID | None
    subject_name: str | None
    context_ref: str | None
    description: str
    handled_by_user_id: uuid.UUID | None
    resolution: str | None


class ReportDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["in_review", "resolved", "dismissed"]
    resolution: str | None = Field(default=None, max_length=1000)


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=8000)
    follow_up_on: date | None = None


class NoteOut(BaseModel):
    id: uuid.UUID
    student_user_id: uuid.UUID
    author_user_id: uuid.UUID
    author_name: str
    body: str
    follow_up_on: date | None
    created_at: datetime
