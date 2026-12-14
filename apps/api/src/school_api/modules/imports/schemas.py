import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ImportKind = Literal["students", "teachers", "school_setup"]
SetupSheet = Literal[
    "years",
    "grades",
    "fields",
    "subjects",
    "classes",
    "courses",
    "teachers",
    "students",
    "guardians",
    "assignments",
    "timetable",
    "holidays",
]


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
    # school_setup: the sheets the uploader may write, and row counts per sheet and status
    # ("validation", then "commit").
    sheets: list[SetupSheet] | None = None
    summary: dict[str, dict[str, dict[str, int]]] | None = None


class ImportRowOut(BaseModel):
    sheet: SetupSheet | None = None
    row_number: int
    display_name: str | None
    email: str | None
    phone: str | None
    status: Literal["valid", "invalid", "skipped", "created", "linked"]
    issues: list[str]
    # school_setup, before the commit: the row's cells by column key.
    data: dict[str, str] | None = None


class ImportBatchDetail(ImportBatchOut):
    rows: list[ImportRowOut]
