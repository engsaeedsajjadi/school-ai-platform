import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ContentKind = Literal["video", "audio", "pdf", "slide", "handout", "image", "lesson"]
ContentStatus = Literal["draft", "published", "archived"]
PathStatus = Literal["draft", "published", "archived"]

MAX_BODY = 200_000
MAX_NOTE = 20_000
MAX_AUDIENCE = 200
MAX_PATH_ITEMS = 200
MAX_SYNC_OPS = 200


def _window_ok(start: datetime | None, end: datetime | None) -> None:
    if start is not None and end is not None and end <= start:
        raise ValueError("available_until must be after available_from")


class ContentCreate(BaseModel):
    kind: ContentKind
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    # The text of a lesson; only for kind "lesson".
    body: str | None = Field(default=None, max_length=MAX_BODY)
    course_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    subject_id: uuid.UUID | None = None
    grade_level_id: uuid.UUID | None = None
    required: bool = False
    downloadable: bool = True
    available_from: datetime | None = None
    available_until: datetime | None = None
    classroom_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_AUDIENCE)

    @model_validator(mode="after")
    def _check(self) -> "ContentCreate":
        _window_ok(self.available_from, self.available_until)
        if self.unit_id is not None and self.course_id is None:
            raise ValueError("unit_id needs course_id")
        if self.kind != "lesson" and self.body:
            raise ValueError("only a lesson has a body; other kinds carry a file")
        return self


class ContentUpdate(BaseModel):
    """Only the fields sent change. Send null to clear an optional field."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    body: str | None = Field(default=None, max_length=MAX_BODY)
    course_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    required: bool | None = None
    downloadable: bool | None = None
    available_from: datetime | None = None
    available_until: datetime | None = None
    status: ContentStatus | None = None
    current_version_id: uuid.UUID | None = None
    classroom_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_AUDIENCE)


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int
    file_name: str
    mime_type: str
    size_bytes: int
    sha256: str
    created_at: datetime


class ContentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    kind: ContentKind
    title: str
    description: str | None
    body: str | None
    course_id: uuid.UUID | None
    course_title: str | None
    unit_id: uuid.UUID | None
    unit_title: str | None
    subject_id: uuid.UUID | None
    subject_name: str | None
    grade_level_id: uuid.UUID | None
    status: ContentStatus
    required: bool
    downloadable: bool
    available_from: datetime | None
    available_until: datetime | None
    current_version: VersionOut | None
    classroom_ids: list[uuid.UUID]
    created_by_user_id: uuid.UUID | None
    # True when the caller may change it (managers; the teacher who wrote it).
    editable: bool
    created_at: datetime
    updated_at: datetime | None
    row_version: int


class LearnerContent(BaseModel):
    """What a learner's device keeps about an item it can see."""

    id: uuid.UUID
    school_id: uuid.UUID
    kind: ContentKind
    title: str
    description: str | None
    body: str | None
    course_id: uuid.UUID | None
    course_title: str | None
    unit_id: uuid.UUID | None
    unit_title: str | None
    unit_position: int | None
    subject_name: str | None
    required: bool
    downloadable: bool
    available_until: datetime | None
    version: VersionOut | None
    updated_at: datetime | None
    row_version: int


class DownloadRequest(BaseModel):
    purpose: Literal["view", "offline"] = "view"


class DownloadOut(BaseModel):
    url: str
    expires_at: datetime
    version: VersionOut
    # For purpose "offline": when the device must drop its copy unless it can re-check.
    offline_expires_at: datetime | None


class ProgressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    content_id: uuid.UUID
    percent: int
    position_seconds: int
    time_spent_seconds: int
    view_count: int
    first_viewed_at: datetime | None
    last_viewed_at: datetime | None
    completed_at: datetime | None
    updated_at: datetime | None
    row_version: int


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    content_id: uuid.UUID
    body: str
    updated_at: datetime | None
    row_version: int


class _Op(BaseModel):
    op_id: uuid.UUID
    content_id: uuid.UUID
    # When it happened on the device (the device's clock).
    occurred_at: datetime


class ProgressOp(_Op):
    kind: Literal["progress"] = "progress"
    percent: int | None = Field(default=None, ge=0, le=100)
    position_seconds: int | None = Field(default=None, ge=0, le=100_000)
    # Seconds spent since the previous event of this device; added up on the server.
    time_spent_seconds: int = Field(default=0, ge=0, le=6 * 3600)
    viewed: bool = False
    completed: bool = False


class NoteOp(_Op):
    kind: Literal["note"] = "note"
    body: str = Field(max_length=MAX_NOTE)
    # row_version the edit was made on; 0 for a new note.
    base_version: int = Field(ge=0)


SyncOp = Annotated[ProgressOp | NoteOp, Field(discriminator="kind")]


class ProgressIn(BaseModel):
    """One progress event sent while online; same rules as a "progress" sync operation."""

    op_id: uuid.UUID
    client_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    occurred_at: datetime
    percent: int | None = Field(default=None, ge=0, le=100)
    position_seconds: int | None = Field(default=None, ge=0, le=100_000)
    time_spent_seconds: int = Field(default=0, ge=0, le=6 * 3600)
    viewed: bool = False
    completed: bool = False


class SyncRequest(BaseModel):
    client_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    operations: list[SyncOp] = Field(min_length=1, max_length=MAX_SYNC_OPS)


class SyncResult(BaseModel):
    op_id: uuid.UUID
    status: Literal["applied", "conflict", "rejected"]
    # True when this operation id was seen before: nothing was applied again.
    duplicate: bool = False
    error: str | None = None
    progress: ProgressOut | None = None
    # For a note: the note as it stands on the server (on conflict: the server's version).
    note: NoteOut | None = None


class SyncResponse(BaseModel):
    results: list[SyncResult]
    server_time: datetime


class PathItemIn(BaseModel):
    content_id: uuid.UUID
    required: bool = True


class PathCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    course_id: uuid.UUID | None = None
    items: list[PathItemIn] = Field(default_factory=list, max_length=MAX_PATH_ITEMS)


class PathUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    course_id: uuid.UUID | None = None
    status: PathStatus | None = None
    items: list[PathItemIn] | None = Field(default=None, max_length=MAX_PATH_ITEMS)


class PathItemOut(BaseModel):
    content_id: uuid.UUID
    title: str
    kind: ContentKind
    position: int
    required: bool


class PathOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    title: str
    description: str | None
    course_id: uuid.UUID | None
    status: PathStatus
    items: list[PathItemOut]
    editable: bool
    created_at: datetime
    updated_at: datetime | None
    row_version: int


class LearnerPathItem(BaseModel):
    content_id: uuid.UUID
    position: int
    required: bool


class LearnerPath(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    title: str
    description: str | None
    course_title: str | None
    items: list[LearnerPathItem]
    row_version: int


class ChangesOut(BaseModel):
    """Everything a device mirrors. With a cursor only rows written since then are listed in
    full, but `content_ids` and `path_ids` always list everything visible now: the device
    drops what is not listed, and asks again without a cursor if it misses something."""

    cursor: str
    full: bool
    server_time: datetime
    contents: list[LearnerContent]
    content_ids: list[uuid.UUID]
    paths: list[LearnerPath]
    path_ids: list[uuid.UUID]
    progress: list[ProgressOut]
    notes: list[NoteOut]


class ProgressReportRow(BaseModel):
    student_user_id: uuid.UUID
    student_name: str
    classroom_id: uuid.UUID
    percent: int
    completed_at: datetime | None
    view_count: int
    time_spent_seconds: int
    last_viewed_at: datetime | None
