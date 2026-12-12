"""Parent portal (phase 8): link requests from guardians, and guardian-school conversations.

- A guardian may ask to be linked to a child by giving the child's student number and date
  of birth. The answer never says whether such a student exists; staff match the request
  and, after checking the guardian in person or against records, approve it, which creates
  a verified guardian_student_relation (the only thing that grants access, D-17).
- A conversation is about one child, between one guardian of that child and the school
  (optionally addressed to one of the child's teachers). Only that guardian, the addressed
  teacher and the school's staff with notifications.manage can read it.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk
from school_api.modules.tenancy.models import GUARDIAN_RELATIONSHIPS

LINK_REQUEST_STATUSES = ("pending", "approved", "rejected", "withdrawn")
CONVERSATION_STATUSES = ("open", "closed")


class GuardianLinkRequest(SchoolOwned, Base):
    __tablename__ = "guardian_link_requests"
    __table_args__ = (
        _school_fk(),
        CheckConstraint(_in("status", LINK_REQUEST_STATUSES), name="status_valid"),
        CheckConstraint(_in("relationship", GUARDIAN_RELATIONSHIPS), name="relationship_valid"),
        CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)", name="decided_when_not_pending"
        ),
        CheckConstraint("note IS NULL OR char_length(note) <= 500", name="note_length"),
        Index(
            "uq_guardian_link_requests_open",
            "tenant_id",
            "guardian_user_id",
            "student_number",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_guardian_link_requests_school", "school_id", "status", "created_at"),
    )

    guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    student_number: Mapped[str] = mapped_column(String(32), nullable=False)
    student_birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    relationship: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    relation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("guardian_student_relations.id", ondelete="SET NULL"), nullable=True
    )


class Conversation(SchoolOwned, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_conversations_scope_id"),
        CheckConstraint(_in("status", CONVERSATION_STATUSES), name="status_valid"),
        CheckConstraint("char_length(subject) BETWEEN 1 AND 200", name="subject_length"),
        Index("ix_conversations_guardian", "guardian_user_id", "last_message_at"),
        Index("ix_conversations_teacher", "teacher_user_id", "last_message_at"),
        Index("ix_conversations_school", "school_id", "last_message_at"),
    )

    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    guardian_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    # The teacher it is addressed to; None = the school office (staff with notifications.manage).
    teacher_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    guardian_read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    staff_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ConversationMessage(SchoolOwned, Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        _school_fk(),
        _parent_fk("conversation_id", "conversations"),
        CheckConstraint("char_length(body) BETWEEN 1 AND 4000", name="body_length"),
        Index("ix_conversation_messages_conversation", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    sender_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
