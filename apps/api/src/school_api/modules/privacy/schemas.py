import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


class ErasureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: uuid.UUID
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    # The admin types the person's e-mail address again, so a slip of the list cannot erase
    # the wrong account.
    confirm_email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)]


class ErasureOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    status: Literal["scheduled", "completed", "cancelled", "failed"]
    reason: str
    requested_by_user_id: uuid.UUID | None
    run_after: datetime
    finished_at: datetime | None
    created_at: datetime
    report: dict[str, Any] | None
    error_code: str | None


class RetentionRule(BaseModel):
    data: str
    days: int  # 0: kept until erased on request


class PrivacyPolicyOut(BaseModel):
    """What the server deletes on its own, and how long an erasure can be cancelled."""

    erasure_grace_days: int
    retention: list[RetentionRule]
    kept: list[str]
