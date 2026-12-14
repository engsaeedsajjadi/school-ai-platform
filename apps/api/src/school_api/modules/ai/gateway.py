"""The one door to the models (ADR-0021): routing, fallback, limits, cache and the ledger.

Every model or embedding call goes through `complete` or `embed`, which

1. picks the configured slots the tenant's policy allows (an external provider only with
   `allow_external`), skipping a slot whose circuit breaker is open;
2. refuses before any call when the user is over the per-minute rate, the daily token
   allowance, or the tenant is over its monthly budget;
3. answers an identical earlier request from the tenant's cache;
4. redacts personal data before text leaves for an external provider;
5. tries the primary slot, then the fallback slot;
6. writes one `ai_requests` row for the outcome in its own transaction, so a refusal or a
   failure is counted and kept even when the request that caused it rolls back.

The ledger never holds prompt or answer text.
"""

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError
from school_api.db.context import set_tenant
from school_api.modules.ai.models import AICache, AIPolicy, AIRequest
from school_api.modules.ai.providers import (
    AnthropicClaude,
    ChatMessage,
    ChatProvider,
    Completion,
    EmbeddingProvider,
    OpenAICompatible,
    OpenAIEmbeddings,
    Pricing,
    ProviderError,
)

logger = logging.getLogger("school_api.ai")

Feature = Literal["tutor", "draft", "essay_feedback", "embedding", "ocr", "stt", "tts"]


# --- Slots ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Slots:
    chat: tuple[tuple[str, ChatProvider], ...]  # ("primary" | "fallback", provider)
    embedding: EmbeddingProvider | None


def _chat_slot(settings: Settings, slot: str) -> ChatProvider | None:
    kind = getattr(settings, f"ai_{slot}_kind")
    if kind is None:
        return None
    key = getattr(settings, f"ai_{slot}_api_key")
    secret = key.get_secret_value() if key is not None else None
    pricing = Pricing(
        getattr(settings, f"ai_{slot}_price_input_per_mtok"),
        getattr(settings, f"ai_{slot}_price_output_per_mtok"),
    )
    model = getattr(settings, f"ai_{slot}_model")
    external = getattr(settings, f"ai_{slot}_external")
    base_url = getattr(settings, f"ai_{slot}_base_url")
    if kind == "anthropic":
        return AnthropicClaude(
            api_key=secret or "",
            model=model,
            base_url=base_url,
            external=external,
            timeout=settings.ai_timeout_seconds,
            effort=settings.ai_anthropic_effort,
            server_fallback=settings.ai_anthropic_server_fallback,
            pricing=pricing,
        )
    # "openai" and "gemini" (Google's OpenAI-compatible endpoint, D-110) share one adapter;
    # the kind is kept as the provider name in usage records and logs.
    return OpenAICompatible(
        base_url=base_url,
        model=model,
        api_key=secret,
        external=external,
        timeout=settings.ai_timeout_seconds,
        pricing=pricing,
        name=kind,
    )


_built: dict[int, tuple[Settings, Slots]] = {}


def _slots_cached(settings: Settings) -> Slots:
    known = _built.get(id(settings))
    if known is not None and known[0] is settings:
        return known[1]
    value = _build(settings)
    _built[id(settings)] = (settings, value)
    return value


def _build(settings: Settings) -> Slots:
    chat = tuple(
        (name, provider)
        for name in ("primary", "fallback")
        if (provider := _chat_slot(settings, name)) is not None
    )
    embedding: EmbeddingProvider | None = None
    if settings.ai_embedding_kind in ("openai", "gemini") and settings.ai_embedding_base_url:
        key = settings.ai_embedding_api_key
        embedding = OpenAIEmbeddings(
            base_url=settings.ai_embedding_base_url,
            model=settings.ai_embedding_model or "",
            api_key=key.get_secret_value() if key is not None else None,
            external=settings.ai_embedding_external,
            timeout=settings.ai_timeout_seconds,
            pricing=Pricing(settings.ai_embedding_price_input_per_mtok, Decimal(0)),
            name=settings.ai_embedding_kind,
        )
    return Slots(chat, embedding)


_override: Slots | None = None


def slots(settings: Settings) -> Slots:
    return _override if _override is not None else _slots_cached(settings)


def override_slots(value: Slots | None) -> None:
    """Tests: replace the configured providers (None restores the configuration)."""
    global _override
    _override = value
    breaker.reset()


# --- Circuit breaker (per process) ------------------------------------------------------------


@dataclass
class _BreakerState:
    failures: int = 0
    open_until: float = 0.0


@dataclass
class Breaker:
    """After `failures` transient errors in a row a slot is skipped for `cooldown` seconds.
    It lives in each API process: a second process learns about an outage on its own, which
    costs at most `failures` slow calls per process (documented in docs/operations/AI.md)."""

    states: dict[str, _BreakerState] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)
    clock: Callable[[], float] = time.monotonic

    def is_open(self, key: str) -> bool:
        with self.lock:
            s = self.states.get(key)
            return s is not None and s.open_until > self.clock()

    def success(self, key: str) -> None:
        with self.lock:
            self.states.pop(key, None)

    def failure(self, key: str, threshold: int, cooldown: int) -> None:
        with self.lock:
            s = self.states.setdefault(key, _BreakerState())
            s.failures += 1
            if s.failures >= threshold:
                s.open_until = self.clock() + cooldown
                s.failures = 0

    def reset(self) -> None:
        with self.lock:
            self.states.clear()


breaker = Breaker()


# --- Policy -----------------------------------------------------------------------------------


def policy(db: Session, tenant_id: uuid.UUID) -> AIPolicy:
    """The tenant's AI policy; an unsaved default when the tenant never changed it."""
    row = db.get(AIPolicy, tenant_id)
    if row is not None:
        return row
    return AIPolicy(
        tenant_id=tenant_id,
        enabled=True,
        tutor_enabled=True,
        allow_external=False,
        block_during_exams=True,
        consent_required_under_age=18,
        student_daily_tokens=20_000,
        staff_daily_tokens=200_000,
        monthly_budget_usd=None,
    )


# --- Personal data redaction -------------------------------------------------------------------

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Iranian mobile numbers and other long digit runs (national IDs, phones), in Latin or
# Persian digits, with optional separators.
_LONG_NUMBER = re.compile(r"(?<![\d۰-۹])(?:[+0-9۰-۹][\s-]?){10,}(?![\d۰-۹])")


def redact(text: str, names: tuple[str, ...] = ()) -> tuple[str, bool]:
    """Remove emails, phone and ID numbers, and the given personal names."""
    out = _EMAIL.sub("[ایمیل]", text)
    out = _LONG_NUMBER.sub("[شماره]", out)
    for name in names:
        name = name.strip()
        if len(name) >= 3:
            out = out.replace(name, "[نام]")
    return out, out != text


# --- Ledger -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Caller:
    tenant_id: uuid.UUID
    user_id: uuid.UUID | None
    school_id: uuid.UUID | None
    learner: bool
    # Personal names never sent to an external provider (the learner's own name, ...).
    private_names: tuple[str, ...] = ()


def _write_ledger(row: AIRequest) -> None:
    from school_api.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        set_tenant(db, row.tenant_id)
        db.add(row)
        db.commit()


def _ledger(
    caller: Caller,
    feature: Feature,
    purpose: str,
    status: str,
    *,
    prompt_version: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    error_code: str | None = None,
    fallback_used: bool = False,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost: Decimal = Decimal(0),
    latency_ms: int = 0,
    flags: list[str] | None = None,
) -> uuid.UUID:
    row = AIRequest(
        id=uuid.uuid4(),
        tenant_id=caller.tenant_id,
        school_id=caller.school_id,
        user_id=caller.user_id,
        learner=caller.learner,
        feature=feature,
        purpose=purpose,
        prompt_version=prompt_version,
        provider=provider,
        model=model,
        status=status,
        error_code=error_code,
        fallback_used=fallback_used,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost,
        latency_ms=latency_ms,
        flags=flags or [],
    )
    _write_ledger(row)
    return row.id


def record_blocked(
    caller: Caller, feature: Feature, purpose: str, code: str, flags: list[str] | None = None
) -> uuid.UUID:
    """A request refused by policy or safety before any provider call."""
    return _ledger(caller, feature, purpose, "blocked", error_code=code, flags=flags)


# --- Limits -----------------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _check_plan(db: Session, settings: Settings, caller: Caller, feature: Feature) -> None:
    """The commercial plan (ADR-0024): the assistant must be in it, and this month's tokens
    under its allowance. Indexing content for search (embeddings) is not the assistant and
    still counts toward the tokens."""
    from school_api.modules.billing import entitlements

    try:
        if feature != "embedding":
            entitlements.require_feature(db, caller.tenant_id, "ai_assistant", settings)
        entitlements.check(db, caller.tenant_id, "ai_tokens_monthly", 1, settings)
    except AppError as e:
        _ledger(caller, feature, feature, "limited", error_code=e.code)
        raise


def _check_limits(db: Session, settings: Settings, caller: Caller, feature: Feature) -> None:
    _check_plan(db, settings, caller, feature)
    rule = policy(db, caller.tenant_id)
    now = _now()
    if caller.user_id is not None and feature != "embedding":
        recent = db.scalar(
            select(func.count())
            .select_from(AIRequest)
            .where(
                AIRequest.tenant_id == caller.tenant_id,
                AIRequest.user_id == caller.user_id,
                AIRequest.feature != "embedding",
                AIRequest.status.in_(("ok", "error", "cached")),
                AIRequest.created_at > now - timedelta(minutes=1),
            )
        )
        if (recent or 0) >= settings.ai_requests_per_minute_per_user:
            _ledger(caller, feature, feature, "limited", error_code="rate_limited")
            raise AppError(
                429,
                "ai_rate_limited",
                "Too many requests to the assistant; try again in a minute",
                headers={"Retry-After": "60"},
            )
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        used = db.scalar(
            select(
                func.coalesce(func.sum(AIRequest.input_tokens + AIRequest.output_tokens), 0)
            ).where(
                AIRequest.tenant_id == caller.tenant_id,
                AIRequest.user_id == caller.user_id,
                AIRequest.created_at >= day,
            )
        )
        allowance = rule.student_daily_tokens if caller.learner else rule.staff_daily_tokens
        if int(used or 0) >= allowance:
            _ledger(caller, feature, feature, "limited", error_code="daily_tokens")
            raise AppError(
                429, "ai_daily_limit", "Today's assistant allowance is used up; it renews tomorrow"
            )
    if rule.monthly_budget_usd is not None:
        month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        spent = db.scalar(
            select(func.coalesce(func.sum(AIRequest.cost_usd), 0)).where(
                AIRequest.tenant_id == caller.tenant_id, AIRequest.created_at >= month
            )
        )
        if Decimal(spent or 0) >= rule.monthly_budget_usd:
            _ledger(caller, feature, feature, "limited", error_code="monthly_budget")
            raise AppError(
                429, "ai_budget_exhausted", "This month's AI budget of the organization is used up"
            )


# --- Chat -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Answer:
    text: str
    finish: Literal["stop", "length", "refusal"]
    request_id: uuid.UUID
    provider: str
    model: str
    cached: bool
    fallback_used: bool
    redacted: bool


def _cache_key(model: str, system: str, messages: list[ChatMessage], max_tokens: int) -> str:
    payload = json.dumps(
        [model, system, [[m.role, m.content] for m in messages], max_tokens],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _usable(db: Session, caller: Caller, settings: Settings) -> list[tuple[str, ChatProvider]]:
    rule = policy(db, caller.tenant_id)
    configured = slots(settings).chat
    if not configured:
        raise AppError(503, "ai_unavailable", "No AI model is configured on this server")
    allowed = [(n, p) for n, p in configured if rule.allow_external or not p.external]
    if not allowed:
        raise AppError(
            503,
            "ai_unavailable",
            "The organization allows no external AI provider and no school-hosted model is set",
        )
    return allowed


def complete(
    db: Session,
    settings: Settings,
    caller: Caller,
    feature: Feature,
    purpose: str,
    prompt_version: str,
    system: str,
    messages: list[ChatMessage],
    *,
    max_tokens: int | None = None,
    cache: bool = True,
    flags: list[str] | None = None,
    keep: Callable[[str], bool] | None = None,
    json_output: bool = False,
) -> Answer:
    """`keep` decides whether an answer may be cached: an answer the caller is about to reject
    (bad JSON, a leaked prompt) must not come back from the cache on the next try."""
    rule = policy(db, caller.tenant_id)
    if not rule.enabled:
        record_blocked(caller, feature, purpose, "ai_disabled")
        raise AppError(403, "ai_disabled", "The organization has turned the AI features off")
    candidates = _usable(db, caller, settings)
    _check_limits(db, settings, caller, feature)
    limit = min(max_tokens or settings.ai_max_output_tokens, settings.ai_max_output_tokens)

    failures: list[str] = []
    for index, (slot_name, provider) in enumerate(candidates):
        breaker_key = f"{slot_name}:{provider.name}:{provider.model}"
        if breaker.is_open(breaker_key):
            failures.append("circuit_open")
            continue
        sys_text, msgs, redacted = system, messages, False
        if provider.external:
            sys_text, r1 = redact(system, caller.private_names)
            msgs = []
            r2 = False
            for m in messages:
                content, changed = redact(m.content, caller.private_names)
                r2 = r2 or changed
                msgs.append(ChatMessage(m.role, content))
            redacted = r1 or r2
        key = _cache_key(provider.model, sys_text, msgs, limit)
        if cache and settings.ai_cache_ttl_seconds > 0:
            hit = db.scalar(
                select(AICache).where(
                    AICache.tenant_id == caller.tenant_id,
                    AICache.key == key,
                    AICache.expires_at > _now(),
                )
            )
            if hit is not None:
                rid = _ledger(
                    caller,
                    feature,
                    purpose,
                    "cached",
                    prompt_version=prompt_version,
                    provider=provider.name,
                    model=hit.model,
                    flags=flags,
                )
                return Answer(
                    hit.response, "stop", rid, provider.name, hit.model, True, index > 0, redacted
                )
        started = time.monotonic()
        try:
            out: Completion = provider.complete(sys_text, msgs, limit, json_output=json_output)
        except ProviderError as e:
            if e.transient:
                breaker.failure(
                    breaker_key, settings.ai_breaker_failures, settings.ai_breaker_cooldown_seconds
                )
            logger.warning(
                "ai_provider_failed",
                extra={"slot": slot_name, "provider": provider.name, "code": e.code},
            )
            failures.append(e.code)
            continue
        breaker.success(breaker_key)
        latency = int((time.monotonic() - started) * 1000)
        cost = provider.pricing.cost(out.input_tokens, out.output_tokens)
        rid = _ledger(
            caller,
            feature,
            purpose,
            "ok" if out.finish != "refusal" else "blocked",
            prompt_version=prompt_version,
            provider=provider.name,
            model=out.model,
            error_code="provider_refusal" if out.finish == "refusal" else None,
            fallback_used=index > 0,
            input_tokens=out.input_tokens,
            output_tokens=out.output_tokens,
            cost=cost,
            latency_ms=latency,
            flags=(flags or []) + (["redacted"] if redacted else []),
        )
        if (
            cache
            and settings.ai_cache_ttl_seconds > 0
            and out.finish == "stop"
            and out.text.strip()
            and (keep is None or keep(out.text))
        ):
            # Another request may have stored the same answer meanwhile: keep the first.
            exists = db.scalar(
                select(AICache.id).where(AICache.tenant_id == caller.tenant_id, AICache.key == key)
            )
            if exists is None:
                db.add(
                    AICache(
                        tenant_id=caller.tenant_id,
                        key=key,
                        model=out.model,
                        response=out.text,
                        expires_at=_now() + timedelta(seconds=settings.ai_cache_ttl_seconds),
                    )
                )
        return Answer(
            out.text, out.finish, rid, provider.name, out.model, False, index > 0, redacted
        )

    _ledger(
        caller,
        feature,
        purpose,
        "error",
        prompt_version=prompt_version,
        error_code=(failures[-1] if failures else "unavailable")[:48],
        fallback_used=len(candidates) > 1,
        flags=flags,
    )
    raise AppError(
        503, "ai_unavailable", "The AI assistant is not reachable right now; try again shortly"
    )


@dataclass(frozen=True)
class Piece:
    """A part of an answer while it streams (REM-012)."""

    text: str


def _store_cache(settings: Settings, tenant_id: uuid.UUID, key: str, model: str, text: str) -> None:
    from school_api.db.session import get_sessionmaker

    with get_sessionmaker()() as db:
        set_tenant(db, tenant_id)
        exists = db.scalar(
            select(AICache.id).where(AICache.tenant_id == tenant_id, AICache.key == key)
        )
        if exists is None:
            db.add(
                AICache(
                    tenant_id=tenant_id,
                    key=key,
                    model=model,
                    response=text,
                    expires_at=_now() + timedelta(seconds=settings.ai_cache_ttl_seconds),
                )
            )
            db.commit()


def stream(
    db: Session,
    settings: Settings,
    caller: Caller,
    feature: Feature,
    purpose: str,
    prompt_version: str,
    system: str,
    messages: list[ChatMessage],
    *,
    max_tokens: int | None = None,
    cache: bool = True,
    flags: list[str] | None = None,
    keep: Callable[[str], bool] | None = None,
) -> Iterator[Piece | Answer]:
    """Like `complete`, but the answer arrives in pieces, then one `Answer`.

    Policy, limits and the cache are checked here, before the first piece, so a refusal is a
    normal HTTP error. The returned iterator uses no request session: it may run after the
    request's transaction has been committed. A provider that fails before its first piece
    hands over to the next slot, as in `complete`; one that fails after it ends the stream
    with a `ProviderError` (the learner has already seen part of the answer).
    """
    rule = policy(db, caller.tenant_id)
    if not rule.enabled:
        record_blocked(caller, feature, purpose, "ai_disabled")
        raise AppError(403, "ai_disabled", "The organization has turned the AI features off")
    candidates = _usable(db, caller, settings)
    _check_limits(db, settings, caller, feature)
    limit = min(max_tokens or settings.ai_max_output_tokens, settings.ai_max_output_tokens)
    prepared = []
    for index, (slot_name, provider) in enumerate(candidates):
        sys_text, msgs, redacted = system, messages, False
        if provider.external:
            sys_text, r1 = redact(system, caller.private_names)
            msgs = []
            r2 = False
            for m in messages:
                content, changed = redact(m.content, caller.private_names)
                r2 = r2 or changed
                msgs.append(ChatMessage(m.role, content))
            redacted = r1 or r2
        key = _cache_key(provider.model, sys_text, msgs, limit)
        if index == 0 and cache and settings.ai_cache_ttl_seconds > 0:
            hit = db.scalar(
                select(AICache).where(
                    AICache.tenant_id == caller.tenant_id,
                    AICache.key == key,
                    AICache.expires_at > _now(),
                )
            )
            if hit is not None:
                rid = _ledger(
                    caller,
                    feature,
                    purpose,
                    "cached",
                    prompt_version=prompt_version,
                    provider=provider.name,
                    model=hit.model,
                    flags=flags,
                )
                cached = Answer(
                    hit.response, "stop", rid, provider.name, hit.model, True, False, redacted
                )
                return iter([Piece(hit.response), cached])
        prepared.append((index, slot_name, provider, sys_text, msgs, redacted, key))

    def run() -> Iterator[Piece | Answer]:
        failures: list[str] = []
        for index, slot_name, provider, sys_text, msgs, redacted, key in prepared:
            breaker_key = f"{slot_name}:{provider.name}:{provider.model}"
            if breaker.is_open(breaker_key):
                failures.append("circuit_open")
                continue
            started = time.monotonic()
            sent_any = False
            out: Completion | None = None
            try:
                streamer = getattr(provider, "stream", None)
                items: Iterator[str | Completion] = (
                    streamer(sys_text, msgs, limit)
                    if streamer is not None
                    else iter([provider.complete(sys_text, msgs, limit)])
                )
                for item in items:
                    if isinstance(item, Completion):
                        out = item
                        if streamer is None and item.text:
                            sent_any = True
                            yield Piece(item.text)
                    elif item:
                        sent_any = True
                        yield Piece(item)
                if out is None:
                    raise ProviderError("bad_response", transient=True)
            except ProviderError as e:
                if e.transient:
                    breaker.failure(
                        breaker_key,
                        settings.ai_breaker_failures,
                        settings.ai_breaker_cooldown_seconds,
                    )
                logger.warning(
                    "ai_provider_failed",
                    extra={"slot": slot_name, "provider": provider.name, "code": e.code},
                )
                if sent_any:
                    _ledger(
                        caller,
                        feature,
                        purpose,
                        "error",
                        prompt_version=prompt_version,
                        provider=provider.name,
                        model=provider.model,
                        error_code=f"stream_{e.code}"[:48],
                        fallback_used=index > 0,
                        flags=flags,
                    )
                    raise
                failures.append(e.code)
                continue
            breaker.success(breaker_key)
            latency = int((time.monotonic() - started) * 1000)
            rid = _ledger(
                caller,
                feature,
                purpose,
                "ok" if out.finish != "refusal" else "blocked",
                prompt_version=prompt_version,
                provider=provider.name,
                model=out.model,
                error_code="provider_refusal" if out.finish == "refusal" else None,
                fallback_used=index > 0,
                input_tokens=out.input_tokens,
                output_tokens=out.output_tokens,
                cost=provider.pricing.cost(out.input_tokens, out.output_tokens),
                latency_ms=latency,
                flags=(flags or []) + ["streamed"] + (["redacted"] if redacted else []),
            )
            if (
                cache
                and settings.ai_cache_ttl_seconds > 0
                and out.finish == "stop"
                and out.text.strip()
                and (keep is None or keep(out.text))
            ):
                _store_cache(settings, caller.tenant_id, key, out.model, out.text)
            yield Answer(
                out.text, out.finish, rid, provider.name, out.model, False, index > 0, redacted
            )
            return
        _ledger(
            caller,
            feature,
            purpose,
            "error",
            prompt_version=prompt_version,
            error_code=(failures[-1] if failures else "unavailable")[:48],
            fallback_used=len(prepared) > 1,
            flags=flags,
        )
        raise ProviderError("unavailable", transient=True)

    return run()


# --- Embeddings -------------------------------------------------------------------------------


def embedding_provider(
    db: Session, settings: Settings, tenant_id: uuid.UUID
) -> EmbeddingProvider | None:
    """The embedding slot, if configured and allowed by the tenant's policy."""
    provider = slots(settings).embedding
    if provider is None:
        return None
    if provider.external and not policy(db, tenant_id).allow_external:
        return None
    return provider


def embed(
    db: Session,
    settings: Settings,
    caller: Caller,
    purpose: str,
    texts: list[str],
) -> tuple[list[list[float]], str] | None:
    """Vectors for `texts`, or None when no embedding provider is usable (retrieval then
    falls back to full-text search). Provider failures also return None, recorded."""
    provider = embedding_provider(db, settings, caller.tenant_id)
    if provider is None or not texts:
        return None
    try:
        _check_plan(db, settings, caller, "embedding")
    except AppError:
        return None  # over the plan's tokens: search falls back to full text
    key = f"embedding:{provider.name}:{provider.model}"
    if breaker.is_open(key):
        return None
    if provider.external:
        texts = [redact(t, caller.private_names)[0] for t in texts]
    started = time.monotonic()
    try:
        vectors, tokens = provider.embed(texts)
    except ProviderError as e:
        if e.transient:
            breaker.failure(key, settings.ai_breaker_failures, settings.ai_breaker_cooldown_seconds)
        _ledger(
            caller,
            "embedding",
            purpose,
            "error",
            provider=provider.name,
            model=provider.model,
            error_code=e.code,
        )
        return None
    breaker.success(key)
    _ledger(
        caller,
        "embedding",
        purpose,
        "ok",
        provider=provider.name,
        model=provider.model,
        input_tokens=tokens,
        cost=provider.pricing.cost(tokens, 0),
        latency_ms=int((time.monotonic() - started) * 1000),
    )
    return vectors, provider.model
