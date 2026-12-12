import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Status = Literal["requested", "accepted", "rejected", "cancelled"]


class TransferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_user_id: uuid.UUID
    to_school_id: uuid.UUID
    reason: Reason


class TransferAccept(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Optional: a class of the receiving school to enroll the student in at once.
    classroom_id: uuid.UUID | None = None
    note: Note | None = None


class TransferReject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Note


class TransferOut(BaseModel):
    id: uuid.UUID
    student_user_id: uuid.UUID
    student_name: str
    from_school_id: uuid.UUID
    from_school_name: str
    to_school_id: uuid.UUID
    to_school_name: str
    status: Status
    reason: str
    requested_by_name: str | None
    created_at: datetime
    decided_by_name: str | None
    decided_at: datetime | None
    decision_note: str | None
    ended_enrollments: int | None
    target_classroom_id: uuid.UUID | None
    # What the caller may do with it now.
    can_decide: bool
    can_cancel: bool
