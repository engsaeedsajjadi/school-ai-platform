"""Assignments, submissions and their files (phase 6a).

- An assignment hangs off a teacher assignment (class + subject + teacher), so it always
  belongs to one class and one teacher; the copied classroom and teacher ids are kept honest
  by a composite key, as in schedule_entries.
- Recipients: the whole class (audience = 'class') or chosen students ('selected'). A
  student row may also carry a note meant only for that student.
- A group assignment splits its recipients into groups; one submission per group, and each
  member gets their own grade.
- A submission is one per student (or group). Every send is a new, immutable version with its
  own files; `client_op_id` makes a repeated send return the version it already created.
"""

import uuid
from datetime import datetime
from decimal import Decimal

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
)
from sqlalchemy.orm import Mapped, mapped_column

from school_api.db.base import Base
from school_api.modules.academics.models import SchoolOwned, _in, _parent_fk, _school_fk
from school_api.modules.grading.models import Score
from school_api.modules.planning.models import unit_fk

ASSIGNMENT_KINDS = ("individual", "group")
ASSIGNMENT_STATUSES = ("draft", "published", "closed")
AUDIENCES = ("class", "selected")
SUBMISSION_STATUSES = ("submitted", "returned", "graded")


def _assignment_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["tenant_id", "school_id", "assignment_id"],
        ["assignments.tenant_id", "assignments.school_id", "assignments.id"],
        ondelete="CASCADE",
    )


class StoredFileColumns:
    """What /files/{token} needs to serve a file."""

    storage_key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class Assignment(SchoolOwned, Base):
    __tablename__ = "assignments"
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
            name="fk_assignments_teacher_assignment",
        ),
        _parent_fk("rubric_id", "rubrics"),
        unit_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_assignments_scope_id"),
        CheckConstraint(_in("kind", ASSIGNMENT_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", ASSIGNMENT_STATUSES), name="status_valid"),
        CheckConstraint(_in("audience", AUDIENCES), name="audience_valid"),
        CheckConstraint("max_score > 0", name="max_positive"),
        CheckConstraint("late_until IS NULL OR late_until > due_at", name="late_after_due"),
        CheckConstraint("late_until IS NULL OR accept_late", name="late_until_needs_late"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
        Index("ix_assignments_classroom", "classroom_id", "status"),
        Index("ix_assignments_teacher", "teacher_user_id"),
    )

    teacher_assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    classroom_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    teacher_user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="draft", server_default="draft"
    )
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accept_late: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    late_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    max_score: Mapped[Decimal] = mapped_column(Score, nullable=False)
    rubric_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # The curriculum unit this work assesses (adaptive learning, phase 10).
    unit_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class AssignmentStudent(Base):
    """A chosen recipient (audience 'selected') and/or a note for one student."""

    __tablename__ = "assignment_students"
    __table_args__ = (_assignment_fk(),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    assignment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class AssignmentGroup(SchoolOwned, Base):
    __tablename__ = "assignment_groups"
    __table_args__ = (
        _assignment_fk(),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_assignment_groups_scope_id"),
        UniqueConstraint("assignment_id", "id", name="uq_assignment_groups_assignment_id"),
        UniqueConstraint("assignment_id", "name"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


class AssignmentGroupMember(Base):
    __tablename__ = "assignment_group_members"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assignment_id", "group_id"],
            ["assignment_groups.assignment_id", "assignment_groups.id"],
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    # One group per student per assignment.
    assignment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    group_id: Mapped[uuid.UUID] = mapped_column(nullable=False)


class AssignmentAttachment(StoredFileColumns, SchoolOwned, Base):
    __tablename__ = "assignment_attachments"
    __table_args__ = (_assignment_fk(),)

    assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Submission(SchoolOwned, Base):
    __tablename__ = "submissions"
    __table_args__ = (
        _assignment_fk(),
        ForeignKeyConstraint(
            ["assignment_id", "group_id"],
            ["assignment_groups.assignment_id", "assignment_groups.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_submissions_scope_id"),
        UniqueConstraint("assignment_id", "student_user_id"),
        UniqueConstraint("assignment_id", "group_id"),
        CheckConstraint("(student_user_id IS NULL) <> (group_id IS NULL)", name="one_owner"),
        CheckConstraint(_in("status", SUBMISSION_STATUSES), name="status_valid"),
        CheckConstraint("row_version >= 1", name="row_version_positive"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    student_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False)
    first_submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    late: Mapped[bool] = mapped_column(Boolean, nullable=False)
    returned_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resubmit_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")


class SubmissionVersion(SchoolOwned, Base):
    __tablename__ = "submission_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "submission_id"],
            ["submissions.tenant_id", "submissions.school_id", "submissions.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "school_id", "id", name="uq_submission_versions_scope_id"),
        UniqueConstraint("submission_id", "version"),
        # A repeated send (same device operation) is answered with the version it made.
        UniqueConstraint("submitted_by_user_id", "client_op_id"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    client_op_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    late: Mapped[bool] = mapped_column(Boolean, nullable=False)


class SubmissionFile(StoredFileColumns, SchoolOwned, Base):
    __tablename__ = "submission_files"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "version_id"],
            [
                "submission_versions.tenant_id",
                "submission_versions.school_id",
                "submission_versions.id",
            ],
            ondelete="CASCADE",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
