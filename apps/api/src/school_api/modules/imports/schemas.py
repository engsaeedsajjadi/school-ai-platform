import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ImportKind = Literal["students", "teachers"]


class ImportBatchOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    kind: ImportKind
    status: Literal["validating", "validated", "invalid", "committing", "committed", "failed"]
    file_name: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    created_accounts: int
    linked_accounts: int
    error: str | None
    # True while the uploader can still download the new accounts' temporary passwords.
    credentials_available: bool
    created_by_me: bool
    created_at: datetime


class ImportRowOut(BaseModel):
    row_number: int
    display_name: str | None
    email: str | None
    phone: str | None
    status: Literal["valid", "invalid", "skipped", "created", "linked"]
    issues: list[str]


class ImportBatchDetail(ImportBatchOut):
    rows: list[ImportRowOut]
