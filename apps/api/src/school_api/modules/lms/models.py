"""Learning content and offline learning (phase 5).

Same rules as the academic structure: every row carries tenant_id and school_id, composite
foreign keys keep a row inside its school, and row-level security (migration 0009) keeps it
inside its tenant.

- A content item is filed under a course and one of its curriculum units (فصل), and through
  the course under a subject and a grade. Its file lives in object storage, one row per
  uploaded version; `current_version_id` says which version learners get.
- Learners see a published item only through its audience (the classrooms it was published
  to) and only inside its availability window.
- Progress and notes are per learner and per item, and carry a record version. Offline
  changes arrive as operations with a unique id (`sync_operations`), so a replayed
  operation is answered from the stored result instead of being applied twice.
- Rows that devices mirror carry `change_xid`, the id of the transaction that last wrote
  them (set by a trigger). `GET /sync/changes` hands out a snapshot xmin as its cursor, so a
  transaction that commits late is still picked up by the next call (ADR-0016).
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
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from school_api.db.base import Base, CreatedAt, UUIDPk
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk

CONTENT_KINDS = ("video", "audio", "pdf", "slide", "handout", "image", "lesson")
CONTENT_STATUSES = ("draft", "published", "archived")
PATH_STATUSES = ("draft", "published", "archived")
SYNC_STATUSES = ("applied", "conflict", "rejected")


class XID8(UserDefinedType[int]):
    """PostgreSQL's 64-bit transaction id (pg_current_xact_id())."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "xid8"


# So reflection (alembic check) knows the type instead of warning about it.
ischema_names["xid8"] = XID8


def _change_xid() -> Mapped[int]:
    return mapped_column(
        XID8(), nullable=False, server_default=text("pg_current_xact_id()"), deferred=True
    )


def _content_fk(ondelete: str = "CASCADE") -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", "content_id"],
        ["contents.tenant_id", "contents.school_id", "contents.id"],
        ondelete=ondelete,
    )


class Content(SchoolOwned, Base):
    __tablename__ = "contents"
    __table_args__ = (
        _school_fk(),
        _parent_fk("course_id", "courses"),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "course_id", "unit_id"],
            [
                "curriculum_units.tenant_id",
                "curriculum_units.school_id",
                "curriculum_units.course_id",
                "curriculum_units.id",
            ],
            ondelete="RESTRICT",
            name="fk_contents_unit_of_course",
        ),
        _parent_fk("subject_id", "subjects"),
        _parent_fk("grade_level_id", "grade_levels"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_contents_scope_id"),
        CheckConstraint(_in("kind", CONTENT_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", CONTENT_STATUSES), name="status_valid"),
        CheckConstraint("unit_id IS NULL OR course_id IS NOT NULL", name="unit_needs_course"),
        CheckConstraint(
            "available_until IS NULL OR available_from IS NULL OR available_until > available_from",
            name="window_ordered",
        ),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_contents_school_status", "school_id", "status"),
    )

    course_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    grade_level_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The text of a "lesson" (درسنامه); other kinds carry a file instead.
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # May learners keep a copy on their device for offline use.
    downloadable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Plain column (no FK): versions reference their content, and the service only ever sets
    # it to a version of this same content.
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    change_xid: Mapped[int] = _change_xid()


class ContentVersion(SchoolOwned, Base):
    """One uploaded file of a content item. Older versions stay, so a manager can go back."""

    __tablename__ = "content_versions"
    __table_args__ = (
        _school_fk(),
        _content_fk(),
        UniqueConstraint("content_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
    )

    content_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ContentAudience(Base):
    """A classroom a content item is published to."""

    __tablename__ = "content_audiences"
    __table_args__ = (
        _school_fk(),
        _content_fk(),
        _parent_fk("classroom_id", "classrooms"),
        Index("ix_content_audiences_classroom", "classroom_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    content_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    classroom_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)


class ContentDownload(UUIDPk, CreatedAt, Base):
    """Every signed file URL handed out: who took which version, to view or to keep offline."""

    __tablename__ = "content_downloads"
    __table_args__ = (
        _school_fk(),
        _content_fk(),
        CheckConstraint("purpose IN ('view', 'offline')", name="purpose_valid"),
        Index("ix_content_downloads_content", "content_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    content_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("content_versions.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)


class LearningPath(SchoolOwned, Base):
    """An ordered route through content items (مسیر یادگیری). A learner sees a published path
    with the items of it they can see."""

    __tablename__ = "learning_paths"
    __table_args__ = (
        _school_fk(),
        _parent_fk("course_id", "courses"),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_learning_paths_scope_id"),
        CheckConstraint(_in("status", PATH_STATUSES), name="status_valid"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
    )

    course_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    change_xid: Mapped[int] = _change_xid()


class LearningPathItem(Base):
    __tablename__ = "learning_path_items"
    __table_args__ = (
        _school_fk(),
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "path_id"],
            ["learning_paths.tenant_id", "learning_paths.school_id", "learning_paths.id"],
            ondelete="CASCADE",
        ),
        _content_fk(),
        UniqueConstraint(
            "path_id",
            "position",
            name="uq_learning_path_items_path_id_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    path_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    content_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class ContentProgress(SchoolOwned, Base):
    """How far one learner got through one item. Merged, never overwritten (ADR-0016):
    percent only grows, completion sticks, time spent adds up, and the resume position is the
    one the learner's device recorded last."""

    __tablename__ = "content_progress"
    __table_args__ = (
        _school_fk(),
        _content_fk(),
        UniqueConstraint("content_id", "user_id"),
        CheckConstraint("percent BETWEEN 0 AND 100", name="percent_range"),
        CheckConstraint("position_seconds >= 0", name="position_non_negative"),
        CheckConstraint("time_spent_seconds >= 0", name="time_non_negative"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_content_progress_user", "user_id"),
    )

    content_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    percent: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    position_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Device time of the event that set the position: a later event wins the position.
    position_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_spent_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    first_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    change_xid: Mapped[int] = _change_xid()


class ContentNote(SchoolOwned, Base):
    """A learner's own note on an item. Edits carry the version they were based on; an edit
    based on an older version is a conflict and does not overwrite (ADR-0016)."""

    __tablename__ = "content_notes"
    __table_args__ = (
        _school_fk(),
        _content_fk(),
        UniqueConstraint("content_id", "user_id"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
    )

    content_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    change_xid: Mapped[int] = _change_xid()


class SyncOperation(CreatedAt, Base):
    """The outcome of every offline operation a device sent, by its operation id."""

    __tablename__ = "sync_operations"
    __table_args__ = (
        CheckConstraint(_in("status", SYNC_STATUSES), name="status_valid"),
        Index("ix_sync_operations_created", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    op_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
