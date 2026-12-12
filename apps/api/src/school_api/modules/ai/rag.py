"""Retrieval over the school's own learning content (ADR-0021).

Indexing runs on the job queue when content is published or changed: the text of a lesson,
or of its PDF, Word or PowerPoint file, is cleaned, cut into chunks at paragraph and
sentence boundaries, embedded when an embedding provider is usable, and stored with the
content's id. Unchanged content (same fingerprint and model) is not embedded again.

Retrieval never trusts the index for access: it only searches chunks whose content the
asking user may see right now (`lms._visible`), so draft, archived, expired or other-class
content is never used, and RLS keeps every tenant apart. It combines full-text search
(`simple` configuration, after Persian normalization) with vector similarity when vectors
exist, merged by reciprocal rank fusion.
"""

import hashlib
import io
import logging
import re
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from defusedxml import ElementTree
from sqlalchemy import Float, bindparam, cast, delete, func, select
from sqlalchemy.orm import Session

from school_api.core.config import Settings, get_settings
from school_api.modules.ai import gateway
from school_api.modules.ai.models import KnowledgeChunk, KnowledgeSource, Vector
from school_api.modules.exams.questions import normalize
from school_api.modules.jobs import service as jobs
from school_api.modules.lms.models import Content, ContentVersion
from school_api.modules.tenancy.deps import TenantAccess

logger = logging.getLogger("school_api.ai")

INDEX = "ai.index_content"
TEXT_KINDS = ("lesson", "pdf", "slide", "handout")
_PDF = "application/pdf"
_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
_MAX_TEXT = 400_000  # characters kept from one item
_MAX_PAGES = 300
_EMBED_BATCH = 16


def _now() -> datetime:
    return datetime.now(UTC)


# --- Text extraction --------------------------------------------------------------------------


class ExtractionError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("encrypted")
        parts: list[str] = []
        for page in reader.pages[:_MAX_PAGES]:
            parts.append(page.extract_text() or "")
            if sum(len(p) for p in parts) > _MAX_TEXT:
                break
        return "\n\n".join(parts)
    except ExtractionError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError):
        raise ExtractionError("unreadable") from None


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _ooxml_text(data: bytes, mime: str) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if mime == _DOCX:
                parts = ["word/document.xml"]
            else:
                slides = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
                parts = sorted(slides, key=lambda n: int(re.findall(r"\d+", n)[-1]))
            out: list[str] = []
            for name in parts:
                info = z.getinfo(name)
                if info.file_size > 20 * 1024 * 1024:
                    raise ExtractionError("too_large")
                root = ElementTree.fromstring(z.read(name))
                if mime == _DOCX:
                    for para in root.iter(f"{_W}p"):
                        out.append("".join(t.text or "" for t in para.iter(f"{_W}t")))
                else:
                    for para in root.iter(f"{_A}p"):
                        out.append("".join(t.text or "" for t in para.iter(f"{_A}t")))
                    out.append("")
            return "\n".join(out)
    except ExtractionError:
        raise
    except (zipfile.BadZipFile, KeyError, ValueError, ElementTree.ParseError):
        raise ExtractionError("unreadable") from None
    except Exception as e:  # defusedxml refuses entity tricks with its own errors
        if type(e).__module__.startswith("defusedxml"):
            raise ExtractionError("unsafe_file") from None
        raise


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:_MAX_TEXT]


def chunk(text: str, size: int) -> list[str]:
    """Cut text at paragraph, then sentence, boundaries into pieces of at most `size`
    characters (a longer sentence is cut at a space)."""
    pieces: list[str] = []
    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        if len(para) <= size:
            pieces.append(para)
            continue
        for sentence in re.split(r"(?<=[.!?؟؛])\s+", para):
            while len(sentence) > size:
                cut = sentence.rfind(" ", 0, size)
                cut = cut if cut > size // 2 else size
                pieces.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if sentence:
                pieces.append(sentence)
    out: list[str] = []
    for p in pieces:
        if out and len(out[-1]) + 2 + len(p) <= size:
            out[-1] = out[-1] + "\n\n" + p
        else:
            out.append(p)
    return [c for c in out if c]


# --- Indexing ---------------------------------------------------------------------------------


def schedule(db: Session, content: Content) -> None:
    """Queue (re)indexing of one item; called by the LMS when content is published or changed."""
    jobs.enqueue(db, content.tenant_id, INDEX, {"content_id": str(content.id)})


def _source(db: Session, content: Content) -> KnowledgeSource:
    row = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.tenant_id == content.tenant_id,
            KnowledgeSource.content_id == content.id,
        )
    )
    if row is None:
        row = KnowledgeSource(
            tenant_id=content.tenant_id,
            school_id=content.school_id,
            content_id=content.id,
            status="pending",
            chunk_count=0,
            updated_at=_now(),
        )
        db.add(row)
    return row


def _drop(db: Session, content_id: uuid.UUID) -> None:
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.content_id == content_id))


def _text_of(settings: Settings, content: Content, version: ContentVersion | None) -> str:
    parts = [content.title, content.description or ""]
    if content.kind == "lesson":
        parts.append(content.body or "")
    elif version is not None:
        if version.size_bytes > settings.ai_index_max_file_mb * 1024 * 1024:
            raise ExtractionError("too_large")
        from school_api.core.storage import get_store

        stream = get_store(settings).open(version.storage_key)
        data = b"".join(stream.body)
        if version.mime_type == _PDF:
            parts.append(_pdf_text(data))
        elif version.mime_type in (_DOCX, _PPTX):
            parts.append(_ooxml_text(data, version.mime_type))
        else:
            raise ExtractionError("unsupported_type")
    return _clean("\n\n".join(p for p in parts if p))


def content_text(db: Session, settings: Settings, content: Content) -> str:
    """The plain text of a learning item (raises ExtractionError when a file can't be read)."""
    version = (
        db.get(ContentVersion, content.current_version_id) if content.current_version_id else None
    )
    return _text_of(settings, content, version)


def index_content(db: Session, payload: dict[str, Any], settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    content = db.get(Content, uuid.UUID(payload["content_id"]))
    if content is None:
        return  # deleted; its chunks went with it
    source = _source(db, content)
    source.updated_at = _now()
    if content.status != "published" or content.kind not in TEXT_KINDS:
        _drop(db, content.id)
        source.status, source.chunk_count, source.fingerprint = "skipped", 0, None
        source.error_code = None if content.kind in TEXT_KINDS else "unsupported_type"
        return
    version = (
        db.get(ContentVersion, content.current_version_id) if content.current_version_id else None
    )
    provider = gateway.embedding_provider(db, settings, content.tenant_id)
    model = provider.model if provider is not None else None
    marker = "|".join(
        [
            content.title,
            content.description or "",
            content.body or "",
            version.sha256 if version else "",
        ]
    )
    fingerprint = hashlib.sha256(f"{marker}|{settings.ai_chunk_chars}".encode()).hexdigest()
    if (
        source.status == "indexed"
        and source.fingerprint == fingerprint
        and source.embedding_model == model
    ):
        return
    try:
        body = _text_of(settings, content, version)
    except ExtractionError as e:
        _drop(db, content.id)
        source.status, source.error_code, source.chunk_count = "failed", e.code, 0
        return
    pieces = chunk(body, settings.ai_chunk_chars)
    vectors: list[list[float] | None] = [None] * len(pieces)
    used_model: str | None = None
    caller = gateway.Caller(content.tenant_id, None, content.school_id, learner=False)
    for start in range(0, len(pieces), _EMBED_BATCH):
        batch = pieces[start : start + _EMBED_BATCH]
        result = gateway.embed(db, settings, caller, "index", batch)
        if result is None:
            # Retrieval still works by full text; a later change re-embeds.
            vectors = [None] * len(pieces)
            used_model = None
            break
        got, used_model = result
        vectors[start : start + len(batch)] = got
    _drop(db, content.id)
    for i, (piece, vec) in enumerate(zip(pieces, vectors, strict=True)):
        db.add(
            KnowledgeChunk(
                tenant_id=content.tenant_id,
                school_id=content.school_id,
                content_id=content.id,
                ordinal=i,
                body=piece[:4000],
                search_text=normalize(piece),
                embedding=vec,
                embedding_model=used_model if vec is not None else None,
            )
        )
    source.status, source.error_code = "indexed", None
    source.fingerprint = fingerprint if used_model == model else None
    source.chunk_count, source.embedding_model = len(pieces), used_model
    source.indexed_at = _now()


jobs.register(INDEX, jobs.JobHandler(lambda db, payload: index_content(db, payload)))


# --- Retrieval --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    content_id: uuid.UUID
    title: str
    ordinal: int
    body: str


def visible_content_ids(access: TenantAccess) -> Any:
    from school_api.modules.lms import service as lms

    return select(Content.id).where(lms._visible(access, _now()))


def retrieve(
    db: Session,
    settings: Settings,
    access: TenantAccess,
    caller: gateway.Caller,
    query: str,
    *,
    content_id: uuid.UUID | None = None,
    top_k: int | None = None,
) -> list[Source]:
    k = top_k or settings.ai_retrieval_top_k
    allowed = visible_content_ids(access)
    scope = [KnowledgeChunk.tenant_id == access.tenant.id, KnowledgeChunk.content_id.in_(allowed)]
    if content_id is not None:
        scope.append(KnowledgeChunk.content_id == content_id)
    ranked: list[list[uuid.UUID]] = []

    q = normalize(query)
    words = [w for w in re.findall(r"\w+", q) if len(w) > 1][:24]
    if words:
        tsq = func.to_tsquery("simple", " | ".join(words))
        doc = func.to_tsvector("simple", KnowledgeChunk.search_text)
        rows = db.execute(
            select(KnowledgeChunk.id)
            .where(*scope, doc.op("@@")(tsq))
            .order_by(func.ts_rank_cd(doc, tsq).desc(), KnowledgeChunk.ordinal)
            .limit(k * 3)
        ).scalars()
        ranked.append(list(rows))

    vec = gateway.embed(db, settings, caller, "query", [query])
    if vec is not None:
        (qv,), model = vec
        distance = KnowledgeChunk.embedding.op("<=>", return_type=Float)(
            cast(bindparam("query_vector", qv, type_=Vector()), Vector())
        )
        rows = db.execute(
            select(KnowledgeChunk.id)
            .where(
                *scope,
                KnowledgeChunk.embedding_model == model,
                KnowledgeChunk.embedding.is_not(None),
            )
            .order_by(distance)
            .limit(k * 3)
        ).scalars()
        ranked.append(list(rows))

    scores: dict[uuid.UUID, float] = {}
    for ranking in ranked:
        for pos, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (60 + pos)
    best = sorted(scores, key=lambda c: -scores[c])[:k]
    if not best:
        return []
    rows2 = db.execute(
        select(
            KnowledgeChunk.id,
            KnowledgeChunk.content_id,
            KnowledgeChunk.ordinal,
            KnowledgeChunk.body,
            Content.title,
        )
        .join(Content, Content.id == KnowledgeChunk.content_id)
        .where(KnowledgeChunk.id.in_(best))
    ).all()
    by_id = {r[0]: Source(r[1], r[4], r[2], r[3]) for r in rows2}
    return [by_id[c] for c in best if c in by_id]
