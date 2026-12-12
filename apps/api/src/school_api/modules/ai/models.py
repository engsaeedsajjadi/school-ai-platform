"""AI education engine (phase 9, ADR-0021).

- `ai_policies`: one row per tenant; a missing row means the defaults (AI on, external
  providers off, block during exams).
- `ai_requests`: one row per call to a model or embedding provider (or a refusal before
  one): who, which feature, which provider and model, tokens, cost, latency and outcome.
  It never stores the prompt or the answer, so usage can be shown to admins without
  showing what a child asked.
- `ai_conversations` / `ai_messages`: a learner's tutor conversations, visible only to that
  learner (and deleted with them).
- `ai_cache`: answers to identical requests, per tenant, so a repeated request costs nothing.
- `ai_drafts`: what the teacher assistant produced. Nothing in a draft reaches a learner or
  a grade until a teacher acts on it (D-44).
- `knowledge_sources` / `knowledge_chunks`: the retrieval index over learning content. A
  chunk keeps the content's id, so access is decided at query time by the content's own
  visibility rules, never by the index.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from school_api.db.base import Base, CreatedAt, UUIDPk, utcnow
from school_api.modules.academics.models import _in, _school_fk

FEATURES = (
    "tutor",
    "draft",
    "essay_feedback",
    "embedding",
    "ocr",  # reading text from an image (REM-007)
    "stt",  # speech to text
    "tts",  # text to speech
)
REQUEST_STATUSES = (
    "ok",  # the provider answered
    "cached",  # answered from ai_cache, no provider call
    "error",  # every provider failed
    "limited",  # a usage limit refused it before any call
    "blocked",  # policy or safety refused it before any call, or the answer was withheld
)
TUTOR_MODES = ("explain", "hint", "solve_steps", "check_mistake", "practice")
DRAFT_KINDS = (
    "lesson_plan",
    "activities",
    "questions",
    "exam_outline",
    "summary",
    "flashcards",
    "key_points",
    "classify",
    "remedial_plan",
    "class_report",
    "essay_feedback",
)
DRAFT_STATUSES = ("pending", "ready", "failed", "accepted", "discarded")
INDEX_STATUSES = ("pending", "indexed", "failed", "skipped")


class Vector(UserDefinedType[list[float]]):
    """pgvector's `vector` without a fixed dimension: each chunk records the embedding model
    that produced it, and only vectors of the same model are compared."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "vector"

    def bind_processor(self, dialect: Any) -> Any:
        def process(value: list[float] | None) -> str | None:
            if value is None:
                return None
            return "[" + ",".join(repr(float(v)) for v in value) + "]"

        return process

    def result_processor(self, dialect: Any, coltype: Any) -> Any:
        def process(value: str | None) -> list[float] | None:
            if value is None:
                return None
            return [float(v) for v in value.strip("[]").split(",") if v]

        return process


ischema_names["vector"] = Vector


class TenantOwned(UUIDPk, CreatedAt):
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )


class AIPolicy(Base):
    __tablename__ = "ai_policies"
    __table_args__ = (
        CheckConstraint("student_daily_tokens >= 0", name="student_tokens_nonnegative"),
        CheckConstraint("staff_daily_tokens >= 0", name="staff_tokens_nonnegative"),
        CheckConstraint(
            "monthly_budget_usd IS NULL OR monthly_budget_usd >= 0", name="budget_nonnegative"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    tutor_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Off by default: no data leaves for a provider the platform does not run (TECHNICAL
    # DECISIONS §11). Turning it on is the tenant's decision, recorded in the audit log.
    allow_external: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    block_during_exams: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Learners under this age need a guardian's ai_tutoring consent to use the tutor.
    consent_required_under_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    student_daily_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=20_000)
    staff_daily_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=200_000)
    monthly_budget_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AIRequest(TenantOwned, Base):
    __tablename__ = "ai_requests"
    __table_args__ = (
        CheckConstraint(_in("feature", FEATURES), name="feature_valid"),
        CheckConstraint(_in("status", REQUEST_STATUSES), name="status_valid"),
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="tokens_nonnegative"),
        Index("ix_ai_requests_user_time", "tenant_id", "user_id", "created_at"),
        Index("ix_ai_requests_time", "tenant_id", "created_at"),
    )

    school_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # True for a learner's request: limits and reports separate learners from staff.
    learner: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    feature: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)  # mode or draft kind
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Safety signals (e.g. ["injection"]), never the text that raised them.
    flags: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )


class AIConversation(TenantOwned, Base):
    __tablename__ = "ai_conversations"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "id", name="uq_ai_conversations_scope_id"),
        CheckConstraint("char_length(title) BETWEEN 1 AND 120", name="title_length"),
        Index("ix_ai_conversations_user", "tenant_id", "user_id", "updated_at"),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class AIMessage(TenantOwned, Base):
    __tablename__ = "ai_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id"],
            ["ai_conversations.tenant_id", "ai_conversations.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("role IN ('user', 'assistant')", name="role_valid"),
        CheckConstraint(_in("mode", TUTOR_MODES), name="mode_valid"),
        CheckConstraint("char_length(content) BETWEEN 1 AND 20000", name="content_length"),
        Index("ix_ai_messages_conversation", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # [{content_id, title, chunk}] the answer drew on.
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    # False when the answer had no source to draw on; the UI says so.
    grounded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_requests.id", ondelete="SET NULL"), nullable=True
    )
    # The learner's thumbs up (True) or down (False) on an answer.
    helpful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class AICache(TenantOwned, Base):
    __tablename__ = "ai_cache"
    __table_args__ = (
        UniqueConstraint("tenant_id", "key", name="uq_ai_cache_key"),
        Index("ix_ai_cache_expires", "expires_at"),
    )

    key: Mapped[str] = mapped_column(String(64), nullable=False)  # sha256 hex
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    response: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AIDraft(TenantOwned, Base):
    __tablename__ = "ai_drafts"
    __table_args__ = (
        _school_fk(),
        UniqueConstraint("tenant_id", "id", name="uq_ai_drafts_scope_id"),
        CheckConstraint(_in("kind", DRAFT_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", DRAFT_STATUSES), name="status_valid"),
        Index("ix_ai_drafts_author", "tenant_id", "school_id", "created_by_user_id", "created_at"),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    # What the teacher asked for (topic, grade level, counts, the source content's id).
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # {"text": …} for prose kinds; {"items": […], "rejected": n} for questions and cards.
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_requests.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class KnowledgeSource(TenantOwned, Base):
    __tablename__ = "knowledge_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "content_id"],
            ["contents.tenant_id", "contents.school_id", "contents.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "content_id", name="uq_knowledge_sources_content"),
        CheckConstraint(_in("status", INDEX_STATUSES), name="status_valid"),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    content_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # The content version (or the lesson text's hash) last indexed: unchanged = no re-index.
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class KnowledgeChunk(TenantOwned, Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "school_id", "content_id"],
            ["contents.tenant_id", "contents.school_id", "contents.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("content_id", "ordinal", name="uq_knowledge_chunks_ordinal"),
        CheckConstraint("char_length(body) BETWEEN 1 AND 4000", name="body_length"),
        Index("ix_knowledge_chunks_school", "tenant_id", "school_id"),
        # Full-text search over the normalised text, with the language-neutral 'simple'
        # configuration (PostgreSQL ships no Persian stemmer).
        Index(
            "ix_knowledge_chunks_fts",
            text("to_tsvector('simple', search_text)"),
            postgresql_using="gin",
        ),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    content_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Persian-normalised, lower-cased body for full-text matching.
    search_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(), nullable=True, deferred=True)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
