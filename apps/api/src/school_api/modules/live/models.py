"""Live classroom (phase 7, ADR-0019): sessions, participants, rooms, provider events and the
interactive state of a class.

- A live session hangs off a teacher assignment (class + subject + teacher), like an exam, so
  it is tied to the school, the class (and with it the grade level) and the subject.
- LiveKit only carries media. Everything a class needs to survive a reconnect or to be
  audited (roster, permissions, chat, polls, hands, whiteboard, breakouts, attendance,
  recordings, consents) lives here, behind the API's authorization and row-level security.
- Nothing that identifies a person reaches LiveKit: the room name is random and the identity
  of a participant is the id of their live_session_participants row.
- live_session_events is the append-only log of verified provider webhooks. Attendance is
  derived from it, never from what a browser reports.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk

SESSION_STATUSES = ("scheduled", "live", "ended", "cancelled")
PARTICIPANT_ROLES = ("host", "moderator", "student")
PARTICIPANT_STATUSES = ("allowed", "removed")
ROOM_KINDS = ("main", "breakout")
ROOM_STATUSES = ("open", "closed")
MESSAGE_KINDS = ("chat", "announcement", "question", "private")
GUEST_STATUSES = ("waiting", "admitted", "denied", "removed")
POLL_STATUSES = ("draft", "open", "closed")
POLL_RESULTS = ("live", "after_close", "hidden")
WHITEBOARD_OPS = ("stroke", "clear", "erase")
RECORDING_STATUSES = ("starting", "active", "ending", "complete", "failed", "deleted")
QUALITY_LEVELS = ("excellent", "good", "poor", "lost")
CONSENT_DECISIONS = ("granted", "withdrawn")


def _room_fk(column: str) -> ForeignKeyConstraint:
    """A named room FK: two of them on one table would collide under the naming convention."""
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", column],
        ["live_rooms.tenant_id", "live_rooms.school_id", "live_rooms.id"],
        ondelete="RESTRICT",
        name=f"fk_live_participants_{column}_live_rooms",
    )


def _session_fk() -> ForeignKeyConstraint:
    return _parent_fk("session_id", "live_sessions")


class LiveSession(SchoolOwned, Base):
    __tablename__ = "live_sessions"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "teacher_assignment_id", "classroom_id", "teacher_user_id"],
            [
                "teacher_assignments.tenant_id",
                "teacher_assignments.school_id",
                "teacher_assignments.id",
                "teacher_assignments.classroom_id",
                "teacher_assignments.teacher_user_id",
            ],
            ondelete="RESTRICT",
            name="fk_live_sessions_teacher_assignment",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_sessions_scope_id"),
        CheckConstraint(_in("status", SESSION_STATUSES), name="status_valid"),
        CheckConstraint("scheduled_end_at > scheduled_start_at", name="window_ordered"),
        CheckConstraint("max_participants BETWEEN 2 AND 1000", name="capacity_range"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        CheckConstraint("whiteboard_seq >= 0", name="whiteboard_seq_positive"),
        Index("ix_live_sessions_classroom", "classroom_id", "scheduled_start_at"),
        Index("ix_live_sessions_teacher", "teacher_user_id", "scheduled_start_at"),
    )

    teacher_assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="scheduled", server_default="scheduled"
    )
    scheduled_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Settings a teacher can change while the class runs.
    chat_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    students_can_unmute: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    students_can_video: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # True: every student actively enrolled in the class (at join time) may attend.
    # False: only the students added to the roster.
    everyone_in_class: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # Off by default (ADR-0019): starting a recording also needs consent, see recordings.
    recording_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    max_participants: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default="100"
    )
    # Child protection (D-101): a student may write privately to the class's staff only, and
    # every private message to or from a student is visible to all staff of the session.
    private_chat_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # Staff may always share files in class; students only when this is on.
    students_can_share_files: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Off by default (D-102): guests need an invite link and a moderator's admission.
    guests_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    whiteboard_seq: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class LiveRoom(SchoolOwned, Base):
    """A LiveKit room of a session: the main room, and breakout rooms while they are open."""

    __tablename__ = "live_rooms"
    __table_args__ = (
        _session_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_rooms_scope_id"),
        UniqueConstraint("room_name"),
        CheckConstraint(_in("kind", ROOM_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", ROOM_STATUSES), name="status_valid"),
        Index(
            "uq_live_rooms_one_main",
            "session_id",
            unique=True,
            postgresql_where=text("kind = 'main'"),
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Opaque: "<tenant id hex>-<random>", so a signed webhook can find the tenant first.
    room_name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="open", server_default="open"
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LiveParticipant(SchoolOwned, Base):
    """Who may be in a session, with what rights, and how long they were connected.

    The row id is the participant's identity in LiveKit. Attendance columns are a cache of
    the reducer over live_session_events (see attendance.py), rebuilt on every event.
    """

    __tablename__ = "live_participants"
    __table_args__ = (
        _session_fk(),
        _room_fk("current_room_id"),
        _room_fk("assigned_room_id"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_participants_scope_id"),
        UniqueConstraint("session_id", "user_id"),
        CheckConstraint(_in("role", PARTICIPANT_ROLES), name="role_valid"),
        CheckConstraint(_in("status", PARTICIPANT_STATUSES), name="status_valid"),
        CheckConstraint(
            "last_quality IS NULL OR " + _in("last_quality", QUALITY_LEVELS), name="quality_valid"
        ),
        CheckConstraint("attended_seconds >= 0", name="attended_positive"),
        Index("ix_live_participants_user", "user_id"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="allowed", server_default="allowed"
    )
    # Per-person overrides of what a student may publish; hosts and moderators always may.
    can_unmute: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    can_video: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    can_share_screen: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    can_draw: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # The breakout room a moderator sent them to; None = the main room.
    assigned_room_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # Where the provider last saw them (from webhooks).
    current_room_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    connected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    first_joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attended_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    join_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_quality: Mapped[str | None] = mapped_column(String(16), nullable=True)
    quality_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tokens_issued: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LiveSessionEvent(SchoolOwned, Base):
    """One verified provider webhook, once (unique provider event id). Append-only."""

    __tablename__ = "live_session_events"
    __table_args__ = (
        _session_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_session_events_scope_id"),
        UniqueConstraint("tenant_id", "provider", "provider_event_id"),
        Index("ix_live_session_events_session", "session_id", "occurred_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    room_name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Not a foreign key: an identity that is not one of ours is logged and removed.
    participant_identity: Mapped[str | None] = mapped_column(String(80), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Ids, kinds and states only. Never names, metadata or anything a client wrote.
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


class LiveMessage(SchoolOwned, Base):
    __tablename__ = "live_messages"
    __table_args__ = (
        _session_fk(),
        _parent_fk("sender_participant_id", "live_participants"),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "recipient_participant_id"],
            ["live_participants.tenant_id", "live_participants.school_id", "live_participants.id"],
            ondelete="RESTRICT",
            name="fk_live_messages_recipient_live_participants",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_messages_scope_id"),
        # A resend of the same message (flaky network) is the same row.
        UniqueConstraint("session_id", "sender_participant_id", "client_msg_id"),
        CheckConstraint(_in("kind", MESSAGE_KINDS), name="kind_valid"),
        CheckConstraint(
            "(kind = 'private') = (recipient_participant_id IS NOT NULL)", name="private_recipient"
        ),
        CheckConstraint(
            "recipient_participant_id IS DISTINCT FROM sender_participant_id", name="not_to_self"
        ),
        CheckConstraint("char_length(body) BETWEEN 1 AND 1000", name="body_length"),
        Index("ix_live_messages_session", "session_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    sender_participant_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    # Only for kind "private".
    recipient_participant_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    client_msg_id: Mapped[str] = mapped_column(String(64), nullable=False)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LivePoll(SchoolOwned, Base):
    __tablename__ = "live_polls"
    __table_args__ = (
        _session_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_polls_scope_id"),
        CheckConstraint(_in("status", POLL_STATUSES), name="status_valid"),
        CheckConstraint(_in("results_visibility", POLL_RESULTS), name="results_valid"),
        Index("ix_live_polls_session", "session_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    question: Mapped[str] = mapped_column(String(500), nullable=False)
    multiple: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    results_visibility: Mapped[str] = mapped_column(
        String(16), nullable=False, default="after_close", server_default="after_close"
    )
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LivePollOption(SchoolOwned, Base):
    __tablename__ = "live_poll_options"
    __table_args__ = (
        _parent_fk("poll_id", "live_polls"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_poll_options_scope_id"),
        UniqueConstraint("poll_id", "position"),
    )

    poll_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(200), nullable=False)


class LivePollVote(SchoolOwned, Base):
    __tablename__ = "live_poll_votes"
    __table_args__ = (
        _parent_fk("poll_id", "live_polls"),
        _parent_fk("option_id", "live_poll_options"),
        _parent_fk("participant_id", "live_participants"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_poll_votes_scope_id"),
        UniqueConstraint("poll_id", "participant_id", "option_id"),
    )

    poll_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    option_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(nullable=False)


class LiveHandRaise(SchoolOwned, Base):
    __tablename__ = "live_hand_raises"
    __table_args__ = (
        _session_fk(),
        _parent_fk("participant_id", "live_participants"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_hand_raises_scope_id"),
        # One raised hand per person at a time; the queue is ordered by created_at.
        Index(
            "uq_live_hand_raises_one_open",
            "participant_id",
            unique=True,
            postgresql_where=text("lowered_at IS NULL"),
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    participant_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    lowered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lowered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class LiveWhiteboardOp(SchoolOwned, Base):
    """One whiteboard operation with a gap-free sequence number per session. The board is
    rebuilt by replaying the ops after the last "clear"; a client catches up from its last
    seq after a reconnect."""

    __tablename__ = "live_whiteboard_ops"
    __table_args__ = (
        _session_fk(),
        _parent_fk("author_participant_id", "live_participants"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_whiteboard_ops_scope_id"),
        UniqueConstraint("session_id", "seq"),
        CheckConstraint(_in("kind", WHITEBOARD_OPS), name="kind_valid"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    author_participant_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class LiveRecording(SchoolOwned, Base):
    __tablename__ = "live_recordings"
    __table_args__ = (
        _session_fk(),
        _parent_fk("room_id", "live_rooms"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_recordings_scope_id"),
        UniqueConstraint("egress_id"),
        CheckConstraint(_in("status", RECORDING_STATUSES), name="status_valid"),
        # At most one recording running per room.
        Index(
            "uq_live_recordings_one_running",
            "room_id",
            unique=True,
            postgresql_where=text("status IN ('starting', 'active', 'ending')"),
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    egress_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retain_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # What the shared file route (lms.router.serve_file) reads from a stored file.
    mime_type = "video/mp4"

    @property
    def file_name(self) -> str:
        return f"live-class-{self.started_at:%Y%m%d-%H%M}.mp4" if self.started_at else "live.mp4"

    @property
    def sha256(self) -> str:
        return self.egress_id or self.id.hex


class LiveSessionConsent(SchoolOwned, Base):
    """A host's or moderator's own decision to be recorded in one session. Append-only.

    Students are minors: their consent is the guardian's class_recording consent
    (consent_records, D-26), checked for every student of the class before recording.
    """

    __tablename__ = "live_session_consents"
    __table_args__ = (
        _session_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_session_consents_scope_id"),
        CheckConstraint(_in("decision", CONSENT_DECISIONS), name="decision_valid"),
        Index("ix_live_session_consents_user", "session_id", "user_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)


class LiveFile(SchoolOwned, Base):
    """A file shared in a live class (slides, a worksheet, a photo of the board).

    Checked by its first bytes like every upload (lms.files), stored in the object store and
    served through the shared signed file route, only to people who may take part.
    """

    __tablename__ = "live_files"
    __table_args__ = (
        _session_fk(),
        _parent_fk("uploader_participant_id", "live_participants"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_files_scope_id"),
        UniqueConstraint("storage_key"),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        Index("ix_live_files_session", "session_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    uploader_participant_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class LiveGuestInvite(SchoolOwned, Base):
    """A link a moderator made for people outside the school (a guest speaker, a parent).

    Only a hash of the link's secret is kept. A guest who opens it waits until a moderator
    admits them by name; the link itself admits nobody.
    """

    __tablename__ = "live_guest_invites"
    __table_args__ = (
        _session_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_guest_invites_scope_id"),
        UniqueConstraint("token_hash"),
        CheckConstraint("max_uses BETWEEN 1 AND 50", name="max_uses_range"),
        CheckConstraint("uses >= 0 AND uses <= max_uses", name="uses_range"),
        Index("ix_live_guest_invites_session", "session_id"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False)
    uses: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LiveGuest(SchoolOwned, Base):
    """One person who came through a guest link. Their LiveKit identity is "guest-<id>".

    A guest has no account: they hold a random secret (only its hash is here) for the
    duration of the class. Guests get audio and video only: no chat, files, whiteboard or
    roster, so they never see students' names (D-102).
    """

    __tablename__ = "live_guests"
    __table_args__ = (
        _session_fk(),
        _parent_fk("invite_id", "live_guest_invites"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_live_guests_scope_id"),
        UniqueConstraint("secret_hash"),
        CheckConstraint(_in("status", GUEST_STATUSES), name="status_valid"),
        CheckConstraint("char_length(display_name) BETWEEN 2 AND 80", name="name_length"),
        CheckConstraint(
            "(status = 'waiting') = (decided_at IS NULL)", name="decided_when_not_waiting"
        ),
        Index("ix_live_guests_session", "session_id", "status"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    invite_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="waiting", server_default="waiting"
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    can_unmute: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    can_video: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    connected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    join_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    first_joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
