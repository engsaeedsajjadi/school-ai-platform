"""Files shared in a live class (REM-008).

Staff (host, moderators) may share files whenever the session is open; students only while
the class runs and only when the teacher turned `students_can_share_files` on. Guests never.
A file is checked by its first bytes (lms.files: documents and images, nothing that can run
script), counted against the plan's storage, and served through the shared signed file route
(lms.router.serve_file) to people who may take part in the session.
"""

import hashlib
import uuid
from collections.abc import Sequence
from typing import IO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.core.storage import get_store
from school_api.modules.audit import service as audit
from school_api.modules.jobs import service as jobs
from school_api.modules.live.models import LiveFile, LiveParticipant, LiveSession
from school_api.modules.live.provider import LiveProvider
from school_api.modules.live.schemas import LiveFileLink, LiveFileOut
from school_api.modules.live.service import (
    STAFF_ROLES,
    Member,
    _ensure_participant,
    _names,
    _require_allowed,
    conflict,
    invalid,
    member,
    signal,
)
from school_api.modules.lms import files as filetypes
from school_api.modules.lms import service as lms
from school_api.modules.tenancy.deps import TenantAccess

FILE_KIND = "lf"
lms.register_file_kind(FILE_KIND, LiveFile)


def _uploader(db: Session, m: Member) -> LiveParticipant:
    s = m.session
    if s.status in ("ended", "cancelled"):
        raise conflict("live_session_closed", "This live class is over")
    p = _require_allowed(m) if m.participant else _ensure_participant(db, m)
    if m.can_moderate:
        return p
    if s.status != "live":
        raise conflict("live_not_started", "The class is not running")
    if not s.students_can_share_files:
        raise conflict("live_files_disabled", "The teacher has not allowed students to share files")
    return p


def upload(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    settings: Settings,
    session_id: uuid.UUID,
    f: IO[bytes],
    file_name: str | None,
) -> LiveFileOut:
    m = member(db, access, session_id, lock=True)
    s = m.session
    p = _uploader(db, m)
    count = db.scalar(select(func.count()).where(LiveFile.session_id == s.id)) or 0
    if count >= settings.live_max_files:
        raise invalid(f"At most {settings.live_max_files} files in one class", "file")
    limit = settings.live_file_max_mb * 2**20
    f.seek(0)
    digest, size = hashlib.sha256(), 0
    while chunk := f.read(1024 * 1024):
        size += len(chunk)
        if size > limit:
            raise AppError(413, "content_too_large", f"A file is larger than {limit // 2**20} MB")
        digest.update(chunk)
    f.seek(0)
    if size == 0:
        raise invalid("The file is empty", "file")
    mime = filetypes.sniff(f)
    if not filetypes.accepted("live", mime):
        raise AppError(
            415,
            "unsupported_file_type",
            "This file type is not accepted",
            {"file": lms._safe_name(file_name), "allowed": sorted(filetypes.KIND_TYPES["live"])},
        )
    assert mime is not None  # noqa: S101 - accepted() is False for None
    from school_api.modules.billing import entitlements

    entitlements.check_storage(db, s.tenant_id, size, settings)
    key = f"{s.tenant_id}/{s.school_id}/live/{s.id}/{uuid.uuid4()}"
    get_store(settings).put(key, f, mime)
    row = LiveFile(
        tenant_id=s.tenant_id,
        school_id=s.school_id,
        session_id=s.id,
        uploader_participant_id=p.id,
        storage_key=key,
        file_name=lms._safe_name(file_name),
        mime_type=mime,
        size_bytes=size,
        sha256=digest.hexdigest(),
    )
    db.add(row)
    db.flush()
    audit.record(
        db,
        "live.file_shared",
        "success",
        actor_user_id=m.user_id,
        tenant_id=s.tenant_id,
        target_type="live_file",
        target_id=row.id,
        details={"session_id": str(s.id), "role": p.role, "bytes": size, "mime": mime},
    )
    signal(db, provider, s, "files")
    return file_outs(db, m, [row])[0]


def _files(db: Session, s: LiveSession) -> list[LiveFile]:
    return list(
        db.scalars(
            select(LiveFile).where(LiveFile.session_id == s.id).order_by(LiveFile.created_at)
        )
    )


def file_outs(db: Session, m: Member, rows: Sequence[LiveFile]) -> list[LiveFileOut]:
    people = {
        p.id: p
        for p in db.scalars(
            select(LiveParticipant).where(
                LiveParticipant.id.in_({r.uploader_participant_id for r in rows})
            )
        )
    }
    names = _names(db, [p.user_id for p in people.values()])
    mine = m.participant.id if m.participant else None
    out = []
    for r in rows:
        up = people.get(r.uploader_participant_id)
        out.append(
            LiveFileOut(
                id=r.id,
                file_name=r.file_name,
                mime_type=r.mime_type,
                size_bytes=r.size_bytes,
                uploader_participant_id=r.uploader_participant_id,
                uploader_name=names.get(up.user_id, "") if up else "",
                uploader_role=up.role if up else "student",
                created_at=r.created_at,
                can_delete=m.can_moderate or r.uploader_participant_id == mine,
            )
        )
    return out


def list_files(db: Session, access: TenantAccess, session_id: uuid.UUID) -> list[LiveFileOut]:
    m = member(db, access, session_id)
    return file_outs(db, m, _files(db, m.session))


def state_files(db: Session, m: Member) -> list[LiveFileOut]:
    return file_outs(db, m, _files(db, m.session))


def _file(db: Session, s: LiveSession, file_id: uuid.UUID) -> LiveFile:
    row = db.scalar(select(LiveFile).where(LiveFile.id == file_id, LiveFile.session_id == s.id))
    if row is None:
        raise not_found("file")
    return row


def link(
    db: Session, access: TenantAccess, settings: Settings, session_id: uuid.UUID, file_id: uuid.UUID
) -> LiveFileLink:
    m = member(db, access, session_id)
    if m.participant is not None and m.participant.status == "removed":
        raise AppError(403, "live_removed", "You were removed from this class")
    row = _file(db, m.session, file_id)
    token, expires = lms.file_token(
        settings, user_id=m.user_id, tenant_id=row.tenant_id, kind=FILE_KIND, file_id=row.id
    )
    audit.record(
        db,
        "live.file_link_issued",
        "success",
        actor_user_id=m.user_id,
        tenant_id=row.tenant_id,
        target_type="live_file",
        target_id=row.id,
        details={"session_id": str(m.session.id)},
    )
    return LiveFileLink(url=f"/api/v1/files/{token}", expires_at=expires)


def delete(
    db: Session,
    access: TenantAccess,
    provider: LiveProvider | None,
    session_id: uuid.UUID,
    file_id: uuid.UUID,
) -> None:
    m = member(db, access, session_id)
    row = _file(db, m.session, file_id)
    mine = m.participant.id if m.participant else None
    if not m.can_moderate and row.uploader_participant_id != mine:
        raise forbidden()
    db.delete(row)
    db.flush()
    jobs.enqueue(db, row.tenant_id, "lms.delete_objects", {"keys": [row.storage_key]})
    audit.record(
        db,
        "live.file_deleted",
        "success",
        actor_user_id=m.user_id,
        tenant_id=row.tenant_id,
        target_type="live_file",
        target_id=row.id,
        details={"session_id": str(m.session.id), "by_staff": m.can_moderate},
    )
    signal(db, provider, m.session, "files")


__all__ = ["STAFF_ROLES", "delete", "link", "list_files", "state_files", "upload"]
