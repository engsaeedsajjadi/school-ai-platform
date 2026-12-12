import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Status = Literal["present", "absent", "late", "excused"]


class MarkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_user_id: uuid.UUID
    status: Status
    late_minutes: int | None = Field(default=None, ge=1, le=600)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _late(self) -> "MarkIn":
        if (self.status == "late") != (self.late_minutes is not None):
            raise ValueError("late_minutes is given exactly when the status is late")
        return self


class SheetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    teacher_assignment_id: uuid.UUID
    on_date: date
    marks: list[MarkIn] = Field(min_length=1, max_length=200)


class SheetRow(BaseModel):
    student_user_id: uuid.UUID
    display_name: str
    status: Status | None
    late_minutes: int | None
    note: str | None
    recorded_at: datetime | None
    row_version: int | None


class SheetOut(BaseModel):
    teacher_assignment_id: uuid.UUID
    classroom_id: uuid.UUID
    classroom_name: str
    subject_name: str
    on_date: date
    rows: list[SheetRow]


class SummaryRow(BaseModel):
    student_user_id: uuid.UUID
    display_name: str
    present: int
    absent: int
    late: int
    excused: int


class RecordOut(BaseModel):
    on_date: date
    subject_name: str
    status: Status
    late_minutes: int | None
