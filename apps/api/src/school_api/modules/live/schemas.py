import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

SessionStatus = Literal["scheduled", "live", "ended", "cancelled"]
Role = Literal["host", "moderator", "student"]
Quality = Literal["excellent", "good", "poor", "lost"]
Source = Literal["camera", "microphone", "screen_share"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ClientId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,64}$")]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LiveSessionCreate(_In):
    teacher_assignment_id: uuid.UUID
    title: Title
    description: str | None = Field(default=None, max_length=5000)
    scheduled_start_at: AwareDatetime
    scheduled_end_at: AwareDatetime
    # None = the whole class (students enrolled later included); a list = only them.
    student_user_ids: list[uuid.UUID] | None = Field(default=None, max_length=1000)
    chat_enabled: bool = True
    students_can_unmute: bool = True
    students_can_video: bool = True
    recording_allowed: bool = False
    max_participants: int = Field(default=100, ge=2, le=1000)

    @model_validator(mode="after")
    def _window(self) -> "LiveSessionCreate":
        if self.scheduled_end_at <= self.scheduled_start_at:
            raise ValueError("scheduled_end_at must be after scheduled_start_at")
        if (self.scheduled_end_at - self.scheduled_start_at).total_seconds() > 12 * 3600:
            raise ValueError("a live class lasts at most 12 hours")
        return self


class LiveSessionUpdate(_In):
    row_version: int
    title: Title | None = None
    description: str | None = Field(default=None, max_length=5000)
    scheduled_start_at: AwareDatetime | None = None
    scheduled_end_at: AwareDatetime | None = None
    chat_enabled: bool | None = None
    students_can_unmute: bool | None = None
    students_can_video: bool | None = None
    recording_allowed: bool | None = None
    max_participants: int | None = Field(default=None, ge=2, le=1000)


class CancelIn(_In):
    reason: str | None = Field(default=None, max_length=500)


class LiveSessionOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    teacher_assignment_id: uuid.UUID
    classroom_id: uuid.UUID
    classroom_name: str
    subject_name: str
    teacher_user_id: uuid.UUID
    teacher_name: str
    title: str
    description: str | None
    status: SessionStatus
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    everyone_in_class: bool
    chat_enabled: bool
    students_can_unmute: bool
    students_can_video: bool
    recording_allowed: bool
    max_participants: int
    row_version: int
    participant_count: int
    connected_count: int
    # For the caller: may they open the session's moderation tools.
    can_moderate: bool


class ParticipantOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    role: Role
    status: Literal["allowed", "removed"]
    can_unmute: bool
    can_video: bool
    can_share_screen: bool
    can_draw: bool
    connected: bool
    assigned_room_id: uuid.UUID | None
    current_room_id: uuid.UUID | None
    first_joined_at: datetime | None
    last_left_at: datetime | None
    attended_seconds: int
    join_count: int
    last_quality: Quality | None


class ParticipantUpdate(_In):
    can_unmute: bool | None = None
    can_video: bool | None = None
    can_share_screen: bool | None = None
    can_draw: bool | None = None


class RosterIn(_In):
    student_user_ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)


class MuteIn(_In):
    source: Literal["camera", "microphone", "screen_share"] = "microphone"


class AttendanceRow(BaseModel):
    participant_id: uuid.UUID | None
    user_id: uuid.UUID
    display_name: str
    role: Role
    status: Literal["present", "absent", "removed"]
    attended_seconds: int
    # Share of the class time (started to ended, or to now), 0-100.
    attended_percent: int
    first_joined_at: datetime | None
    last_left_at: datetime | None
    join_count: int


class AttendanceOut(BaseModel):
    session_id: uuid.UUID
    status: SessionStatus
    started_at: datetime | None
    ended_at: datetime | None
    class_seconds: int
    rows: list[AttendanceRow]


class JoinOut(BaseModel):
    url: str
    token: str
    expires_at: datetime
    room_name: str
    room_id: uuid.UUID
    room_kind: Literal["main", "breakout"]
    identity: str
    role: Role
    sources: list[str]


class MessageIn(_In):
    kind: Literal["chat", "question", "announcement"] = "chat"
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    client_msg_id: ClientId


class MessageOut(BaseModel):
    id: uuid.UUID
    kind: Literal["chat", "question", "announcement"]
    body: str | None  # None when hidden (moderators still see it)
    hidden: bool
    sender_participant_id: uuid.UUID
    sender_name: str
    sender_role: Role
    created_at: datetime
    answered_at: datetime | None


class PollCreate(_In):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    options: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    ] = Field(min_length=2, max_length=10)
    multiple: bool = False
    results_visibility: Literal["live", "after_close", "hidden"] = "after_close"
    open_now: bool = True


class PollOptionOut(BaseModel):
    id: uuid.UUID
    text: str
    votes: int | None


class PollOut(BaseModel):
    id: uuid.UUID
    question: str
    multiple: bool
    status: Literal["draft", "open", "closed"]
    results_visibility: Literal["live", "after_close", "hidden"]
    options: list[PollOptionOut]
    my_option_ids: list[uuid.UUID]
    voters: int | None
    created_at: datetime


class VoteIn(_In):
    option_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)


class HandOut(BaseModel):
    participant_id: uuid.UUID
    display_name: str
    raised_at: datetime


Point = tuple[float, float]


class WhiteboardOpIn(_In):
    kind: Literal["stroke", "erase", "clear"]
    data: dict[str, Any] = Field(default_factory=dict)
    # The client's last seen seq: lets it know whether it missed ops.
    after_seq: int | None = None

    @field_validator("data")
    @classmethod
    def _small(cls, v: dict[str, Any]) -> dict[str, Any]:
        if len(repr(v)) > 64_000:
            raise ValueError("whiteboard operation too large")
        return v


class WhiteboardOp(BaseModel):
    seq: int
    kind: Literal["stroke", "erase", "clear"]
    data: dict[str, Any]
    author_participant_id: uuid.UUID
    created_at: datetime


class WhiteboardOut(BaseModel):
    seq: int
    ops: list[WhiteboardOp]
    # True: the client's after_seq was older than the last clear; it should redraw from ops.
    reset: bool


class BreakoutRoomIn(_In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    participant_ids: list[uuid.UUID] = Field(default_factory=list, max_length=1000)


class BreakoutsIn(_In):
    rooms: list[BreakoutRoomIn] = Field(min_length=1, max_length=50)


class RoomOut(BaseModel):
    id: uuid.UUID
    kind: Literal["main", "breakout"]
    name: str
    status: Literal["open", "closed"]
    participant_ids: list[uuid.UUID]


class QualityIn(_In):
    quality: Quality


class MeOut(BaseModel):
    participant_id: uuid.UUID
    role: Role
    can_moderate: bool
    can_draw: bool
    sources: list[str]
    assigned_room_id: uuid.UUID | None
    hand_raised: bool


class StateOut(BaseModel):
    """Everything a client needs to draw the class after a (re)connect."""

    session: LiveSessionOut
    me: MeOut
    participants: list[ParticipantOut]
    rooms: list[RoomOut]
    messages: list[MessageOut]
    polls: list[PollOut]
    hands: list[HandOut]
    whiteboard_seq: int
    recording: bool


class MyLiveSessionRow(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    title: str
    classroom_name: str
    subject_name: str
    teacher_name: str
    status: SessionStatus
    scheduled_start_at: datetime
    scheduled_end_at: datetime
    started_at: datetime | None
    role: Role
    can_join: bool


class RecordingOut(BaseModel):
    id: uuid.UUID
    status: Literal["starting", "active", "ending", "complete", "failed", "deleted"]
    started_at: datetime | None
    ended_at: datetime | None
    size_bytes: int | None
    duration_seconds: int | None
    retain_until: datetime
    started_by_user_id: uuid.UUID | None


class RecordingLink(BaseModel):
    url: str
    expires_at: datetime


class RecordingReadiness(BaseModel):
    can_start: bool
    # disabled | storage | provider | not_allowed | not_live | host_consent | student_consent
    reasons: list[str]
    students_without_consent: int


class ConsentIn(_In):
    decision: Literal["granted", "withdrawn"]
    policy_version: str = Field(max_length=32)


class ConsentOut(BaseModel):
    user_id: uuid.UUID
    decision: Literal["granted", "withdrawn"] | None
    decided_at: datetime | None
    policy_version: str


class WebhookAck(BaseModel):
    status: Literal["processed", "duplicate", "ignored"]
