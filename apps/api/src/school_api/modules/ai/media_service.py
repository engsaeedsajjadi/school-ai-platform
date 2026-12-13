"""Who may read an image, transcribe speech or hear text, and the ledger for it (REM-007).

The same gates as the tutor (D-104): the organization's AI switch; for a learner also the
tutor switch, the guardian's consent and no exam in progress. On top of that, a learner's
image or voice never goes to an external engine, whatever the policy allows, and staff use an
external engine only when the policy allows external providers. Each call counts toward the
per-minute rate and is written to `ai_requests` without its content.
"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO, Literal, Protocol

from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError
from school_api.modules.ai import gateway
from school_api.modules.ai.media import OcrProvider, SttProvider, TtsProvider, engines
from school_api.modules.ai.models import AIPolicy
from school_api.modules.ai.providers import ProviderError
from school_api.modules.ai.schemas import MediaStatus, MediaText
from school_api.modules.ai.service import _REASON_TEXT, _learner_gate, _private_names, _who
from school_api.modules.lms import files as filetypes
from school_api.modules.tenancy.deps import TenantAccess

Kind = Literal["ocr", "stt", "tts"]
IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp", "image/tiff"})
LANGUAGES = ("fa", "en")


@dataclass(frozen=True)
class _Ctx:
    caller: gateway.Caller
    rule: AIPolicy


def _context(db: Session, access: TenantAccess) -> _Ctx:
    rule = gateway.policy(db, access.tenant.id)
    if not rule.enabled:
        raise AppError(*_REASON_TEXT["disabled"])
    who = _who(db, access)
    learner = who is not None and who.learner
    if learner:
        if not rule.tutor_enabled:
            raise AppError(*_REASON_TEXT["tutor_disabled"])
        reason = _learner_gate(db, access, rule)
        if reason is not None:
            raise AppError(*_REASON_TEXT[reason])
    caller = gateway.Caller(
        tenant_id=access.tenant.id,
        user_id=access.principal.user.id,
        school_id=who.school_id if who is not None else None,
        learner=learner,
        private_names=_private_names(db, access.principal.user.id),
    )
    return _Ctx(caller, rule)


def _usable(external: bool, ctx: _Ctx) -> bool:
    return not external or (ctx.rule.allow_external and not ctx.caller.learner)


class _Engine(Protocol):
    name: str
    model: str
    external: bool


def _ready[E: _Engine](engine: E | None, ctx: _Ctx) -> E:
    if engine is None or not _usable(engine.external, ctx):
        raise AppError(503, "ai_media_unavailable", "This capability is not set up for you")
    return engine


def status(db: Session, settings: Settings, access: TenantAccess) -> MediaStatus:
    try:
        ctx = _context(db, access)
    except AppError:
        return MediaStatus(
            ocr=False,
            stt=False,
            tts=False,
            max_mb=settings.ai_media_max_mb,
            tts_max_chars=settings.ai_tts_max_chars,
        )
    e = engines(settings)
    on = {
        k: (x := getattr(e, k)) is not None and _usable(x.external, ctx)
        for k in ("ocr", "stt", "tts")
    }
    return MediaStatus(
        **on, max_mb=settings.ai_media_max_mb, tts_max_chars=settings.ai_tts_max_chars
    )


def _read_upload(f: IO[bytes], settings: Settings) -> tuple[bytes, str | None]:
    limit = settings.ai_media_max_mb * 1024 * 1024
    mime = filetypes.sniff(f)
    f.seek(0)
    data = f.read(limit + 1)
    if len(data) > limit:
        raise AppError(413, "file_too_large", f"Files up to {settings.ai_media_max_mb} MB")
    if not data:
        raise AppError(422, "validation_failed", "The file is empty")
    return data, mime


def _call[T](ctx: _Ctx, kind: Kind, engine: _Engine, fn: Callable[[], T]) -> tuple[T, uuid.UUID]:
    start = time.monotonic()
    try:
        out = fn()
    except ProviderError as e:
        gateway._ledger(
            ctx.caller,
            kind,
            kind,
            "error",
            provider=engine.name,
            model=engine.model,
            error_code=e.code,
            latency_ms=int((time.monotonic() - start) * 1000),
        )
        raise AppError(
            503, "ai_media_failed", "The engine could not do this now; try again"
        ) from None
    rid = gateway._ledger(
        ctx.caller,
        kind,
        kind,
        "ok",
        provider=engine.name,
        model=engine.model,
        latency_ms=int((time.monotonic() - start) * 1000),
    )
    return out, rid


def _limits(db: Session, settings: Settings, ctx: _Ctx, kind: Kind) -> None:
    gateway._check_limits(db, settings, ctx.caller, kind)


def ocr(db: Session, settings: Settings, access: TenantAccess, f: IO[bytes]) -> MediaText:
    ctx = _context(db, access)
    engine: OcrProvider = _ready(engines(settings).ocr, ctx)
    data, mime = _read_upload(f, settings)
    if mime not in IMAGE_TYPES:
        raise AppError(415, "unsupported_file_type", "Send a PNG, JPEG, WebP or TIFF image")
    _limits(db, settings, ctx, "ocr")
    text, rid = _call(ctx, "ocr", engine, lambda: engine.read(data))
    return MediaText(text=text, request_id=rid, provider=engine.name)


def transcribe(
    db: Session, settings: Settings, access: TenantAccess, f: IO[bytes], language: str
) -> MediaText:
    ctx = _context(db, access)
    engine: SttProvider = _ready(engines(settings).stt, ctx)
    data, mime = _read_upload(f, settings)
    if mime is not None:
        # First: a browser's recording is WebM or MP4, which by its first bytes is "video".
        mime = filetypes.audio_or_video("audio", mime)
    if mime is None or not filetypes.accepted("audio", mime):
        raise AppError(415, "unsupported_file_type", "Send WAV, MP3, OGG, WebM or M4A audio")
    _limits(db, settings, ctx, "stt")
    text, rid = _call(ctx, "stt", engine, lambda: engine.transcribe(data, mime, language))
    return MediaText(text=text, request_id=rid, provider=engine.name)


def speak(
    db: Session, settings: Settings, access: TenantAccess, text: str, language: str
) -> tuple[bytes, str]:
    ctx = _context(db, access)
    engine: TtsProvider = _ready(engines(settings).tts, ctx)
    if len(text) > settings.ai_tts_max_chars:
        raise AppError(422, "validation_failed", f"Up to {settings.ai_tts_max_chars} characters")
    if engine.external:
        # Staff text to an external engine loses personal data first, as in the chat gateway.
        text, _ = gateway.redact(text, ctx.caller.private_names)
    _limits(db, settings, ctx, "tts")
    (audio, ctype), _ = _call(ctx, "tts", engine, lambda: engine.speak(text, language))
    return audio, ctype
