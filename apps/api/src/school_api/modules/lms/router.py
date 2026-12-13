"""Learning content and offline sync (phase 5).

Management lives under a school (`/tenants/{t}/schools/{s}/contents`, `/learning-paths`);
learning lives under the tenant (`/tenants/{t}/learning/...`, `/sync`), because a learner's
classes decide what they see. Files are served by `/files/{token}`: the token is a short-lived
signed URL handed out by the download endpoint after its checks, so a <video> or <img> tag
can load it without an Authorization header.
"""

import re
import uuid
from collections.abc import Iterator
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses, not_found
from school_api.core.storage import get_store
from school_api.db.context import set_tenant
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.lms import files, service
from school_api.modules.lms.schemas import (
    ChangesOut,
    ContentCreate,
    ContentOut,
    ContentUpdate,
    DownloadOut,
    DownloadRequest,
    LearnerContent,
    LearnerPath,
    PathCreate,
    PathOut,
    PathUpdate,
    ProgressIn,
    ProgressOp,
    ProgressOut,
    ProgressReportRow,
    SyncRequest,
    SyncResponse,
    SyncResult,
    VersionOut,
)
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["lms"],
    responses=error_responses(401, 403, 404, 409),
)
files_router = APIRouter(tags=["lms"], responses=error_responses(404, 416))

S = "/schools/{school_id}"
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _actor(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> service.Actor:
    return service.actor(db, access, school_id)


ActorDep = Depends(_actor)


def _audit(
    db: Session,
    act: service.Actor,
    action: str,
    target_type: str,
    target_id: uuid.UUID,
    **kw: object,
) -> None:
    audit.record(
        db,
        action,
        "success",
        actor_user_id=act.user_id,
        tenant_id=act.school.tenant_id,
        target_type=target_type,
        target_id=target_id,
        details={"school_id": str(act.school.id), **{k: str(v) for k, v in kw.items()}},
    )


# --- Content management ---------------------------------------------------------------------


@router.get(S + "/contents", response_model=list[ContentOut])
def list_contents(
    course_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    kind: str | None = Query(default=None, max_length=16),
    status: str | None = Query(default=None, max_length=16),
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[ContentOut]:
    rows = service.list_contents(
        db, act, course_id=course_id, unit_id=unit_id, kind=kind, status=status
    )
    return service.content_out(db, act, rows)


@router.post(S + "/contents", response_model=ContentOut, status_code=201)
def create_content(
    body: ContentCreate,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> ContentOut:
    row = service.create_content(db, act, body)
    _audit(db, act, "content.created", "content", row.id, kind=row.kind)
    return service.content_out(db, act, [row])[0]


@router.get(S + "/contents/{content_id}", response_model=ContentOut)
def get_content(
    content_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> ContentOut:
    return service.content_out(db, act, [service.get_content(db, act, content_id)])[0]


@router.patch(S + "/contents/{content_id}", response_model=ContentOut)
def update_content(
    content_id: uuid.UUID,
    body: ContentUpdate,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> ContentOut:
    row = service.update_content(db, act, content_id, body)
    _audit(db, act, "content.updated", "content", row.id, status=row.status)
    return service.content_out(db, act, [row])[0]


@router.delete(S + "/contents/{content_id}", status_code=204)
def delete_content(
    content_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    row = service.delete_content(db, act, content_id)
    _audit(db, act, "content.deleted", "content", row.id)
    return Response(status_code=204)


@router.get(S + "/contents/{content_id}/versions", response_model=list[VersionOut])
def list_versions(
    content_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[VersionOut]:
    return [VersionOut.model_validate(v) for v in service.list_versions(db, act, content_id)]


@router.post(
    S + "/contents/{content_id}/versions",
    response_model=VersionOut,
    status_code=201,
    responses=error_responses(413, 415, 503),
)
def upload_version(
    content_id: uuid.UUID,
    file: UploadFile = File(),
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> VersionOut:
    version = service.upload_version(db, act, content_id, file.file, file.filename, settings)
    _audit(
        db,
        act,
        "content.version_uploaded",
        "content",
        content_id,
        version=version.version,
        bytes=version.size_bytes,
        mime=version.mime_type,
    )
    return VersionOut.model_validate(version)


@router.get(S + "/contents/{content_id}/progress-report", response_model=list[ProgressReportRow])
def progress_report(
    content_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[ProgressReportRow]:
    return service.progress_report(db, act, content_id)


# --- Learning paths (management) ------------------------------------------------------------


@router.get(S + "/learning-paths", response_model=list[PathOut])
def list_paths(
    act: service.Actor = ActorDep, db: Session = Depends(get_db, scope="function")
) -> list[PathOut]:
    return service.path_out(db, act, service.list_paths(db, act))


@router.post(S + "/learning-paths", response_model=PathOut, status_code=201)
def create_path(
    body: PathCreate, act: service.Actor = ActorDep, db: Session = Depends(get_db, scope="function")
) -> PathOut:
    row = service.create_path(db, act, body)
    _audit(db, act, "learning_path.created", "learning_path", row.id)
    return service.path_out(db, act, [row])[0]


@router.get(S + "/learning-paths/{path_id}", response_model=PathOut)
def get_path(
    path_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> PathOut:
    return service.path_out(db, act, [service.get_path(db, act, path_id)])[0]


@router.patch(S + "/learning-paths/{path_id}", response_model=PathOut)
def update_path(
    path_id: uuid.UUID,
    body: PathUpdate,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> PathOut:
    row = service.update_path(db, act, path_id, body)
    _audit(db, act, "learning_path.updated", "learning_path", row.id, status=row.status)
    return service.path_out(db, act, [row])[0]


@router.delete(S + "/learning-paths/{path_id}", status_code=204)
def delete_path(
    path_id: uuid.UUID,
    act: service.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    row = service.delete_path(db, act, path_id)
    _audit(db, act, "learning_path.deleted", "learning_path", row.id)
    return Response(status_code=204)


# --- Learning -------------------------------------------------------------------------------


@router.get("/learning/contents", response_model=list[LearnerContent])
def learner_contents(
    access: TenantAccess = Depends(TENANT_READ), db: Session = Depends(get_db, scope="function")
) -> list[LearnerContent]:
    return service.learner_out(db, service.visible_contents(db, access))


@router.get("/learning/contents/{content_id}", response_model=LearnerContent)
def learner_content(
    content_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> LearnerContent:
    return service.learner_out(db, [service.visible_content(db, access, content_id)])[0]


@router.post("/learning/contents/{content_id}/download", response_model=DownloadOut)
def download(
    content_id: uuid.UUID,
    body: DownloadRequest,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> DownloadOut:
    return service.issue_download(db, access, content_id, body.purpose, settings)


@router.post("/learning/contents/{content_id}/progress", response_model=SyncResult)
def record_progress(
    content_id: uuid.UUID,
    body: ProgressIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> SyncResult:
    op = ProgressOp(content_id=content_id, **body.model_dump(exclude={"client_id"}))
    result = service.apply_operations(db, access, body.client_id, [op])[0]
    if result.status == "rejected" and result.error == "not_found":
        raise not_found("content")
    return result


@router.get("/learning/paths", response_model=list[LearnerPath])
def learner_paths(
    access: TenantAccess = Depends(TENANT_READ), db: Session = Depends(get_db, scope="function")
) -> list[LearnerPath]:
    return service.learner_paths(db, access)


@router.get("/learning-progress", response_model=list[ProgressOut])
def learning_progress(
    access: TenantAccess = Depends(TENANT_READ), db: Session = Depends(get_db, scope="function")
) -> list[ProgressOut]:
    return [ProgressOut.model_validate(p) for p in service.my_progress(db, access)]


@router.post("/sync", response_model=SyncResponse)
def sync(
    body: SyncRequest,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> SyncResponse:
    results = service.apply_operations(db, access, body.client_id, body.operations)
    return SyncResponse(results=results, server_time=service._now())


@router.get("/sync/changes", response_model=ChangesOut)
def sync_changes(
    cursor: str | None = Query(default=None, max_length=20),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> ChangesOut:
    return service.changes(db, access, cursor)


# --- Files ----------------------------------------------------------------------------------


FILE_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'"
# A recording or video opened in its own tab: the browser's player loads the file's URL once
# more, and from a sandbox without an origin that load is refused, so nothing plays. Keeping
# the origin gives the document nothing else: without allow-scripts no script runs.
MEDIA_CSP = (
    "sandbox allow-same-origin; default-src 'none'; media-src 'self'; style-src 'unsafe-inline'"
)


def _parse_range(header: str | None, total: int) -> tuple[int, int] | None:
    """One "bytes=" range as an inclusive (start, end) within total; None = whole file."""
    if not header:
        return None
    match = _RANGE.match(header.strip())
    if match is None:
        return None  # several ranges or another unit: answer with the whole file
    first, last = match.groups()
    if first == "" and last == "":
        return None
    if first == "":
        length = int(last)
        if length == 0:
            raise AppError(416, "range_not_satisfiable", "Requested range is not valid")
        return max(total - length, 0), total - 1
    start = int(first)
    end = min(int(last), total - 1) if last else total - 1
    if start >= total or end < start:
        raise AppError(
            416,
            "range_not_satisfiable",
            "Requested range is not valid",
            headers={"Content-Range": f"bytes */{total}"},
        )
    return start, end


@files_router.get("/files/{token}", response_class=StreamingResponse)
def serve_file(
    token: str,
    range_header: str | None = Header(default=None, alias="Range"),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> Response:
    claims = service.decode_file_token(settings, token)
    if claims is None:
        raise not_found("file")
    set_tenant(db, claims.tenant_id)
    model = service.FILE_KINDS[claims.kind]
    version = db.scalar(select(model).where(model.id == claims.file_id))
    if version is None:
        raise not_found("file")
    span = _parse_range(range_header, version.size_bytes)
    stream = get_store(settings).open(version.storage_key, span)
    disposition = "inline" if version.mime_type in files.INLINE_TYPES else "attachment"
    headers = {
        "Content-Length": str(stream.size),
        "Accept-Ranges": "bytes",
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(version.file_name)}",
        # Files never change under a version id; the URL itself expires.
        "Cache-Control": "private, max-age=3600, immutable",
        "ETag": f'"{version.sha256}"',
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if version.mime_type != "application/pdf":
        # Nothing served here may run script on our origin (PDF keeps the browser viewer). The
        # browser's own image and media viewers style the page inline, so inline style is allowed;
        # the sandbox still blocks every script.
        media = version.mime_type.startswith(("video/", "audio/"))
        headers["Content-Security-Policy"] = MEDIA_CSP if media else FILE_CSP
    if stream.content_range:
        headers["Content-Range"] = stream.content_range

    def body() -> Iterator[bytes]:
        yield from stream.body

    return StreamingResponse(
        body(), status_code=stream.status, media_type=version.mime_type, headers=headers
    )
