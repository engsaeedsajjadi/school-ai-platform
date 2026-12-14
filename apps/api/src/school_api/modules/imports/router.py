import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses
from school_api.db.session import get_db
from school_api.modules.audit import service as audit
from school_api.modules.imports import service
from school_api.modules.imports.models import ImportBatch, ImportRow
from school_api.modules.imports.schemas import (
    ImportBatchDetail,
    ImportBatchOut,
    ImportKind,
    ImportRowOut,
)
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}/imports",
    tags=["imports"],
    responses=error_responses(401, 403, 404, 409),
)
MANAGE = require_tenant_permission(Permission.TENANT_MEMBERS_MANAGE)


def _out(batch: ImportBatch, access: TenantAccess) -> ImportBatchOut:
    mine = batch.created_by_user_id == access.principal.user.id
    available = (
        batch.credentials_enc is not None
        and batch.credentials_expires_at is not None
        and batch.credentials_expires_at > datetime.now(UTC)
    )
    return ImportBatchOut(
        id=batch.id,
        school_id=batch.school_id,
        kind=batch.kind,
        status=batch.status,
        file_name=batch.file_name,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        invalid_rows=batch.invalid_rows,
        created_accounts=batch.created_accounts,
        linked_accounts=batch.linked_accounts,
        error=batch.error,
        credentials_available=available and mine,
        created_by_me=mine,
        created_at=batch.created_at,
        sheets=(batch.options or {}).get("sheets") if batch.kind == "school_setup" else None,
        summary=batch.summary,
    )


def _row(r: ImportRow) -> ImportRowOut:
    return ImportRowOut(
        sheet=r.sheet,
        row_number=r.row_number,
        display_name=r.display_name,
        email=r.email,
        phone=r.phone,
        status=r.status,
        issues=[str(i) for i in r.issues],
        data=r.data,
    )


@router.get(
    "/template",
    response_class=Response,
    responses={200: {"content": {service.XLSX_MEDIA_TYPE: {}}}},
)
def template(
    kind: ImportKind = Query(),
    sample: bool = Query(
        default=False, description="school_setup only: fill the sheets with a small example school"
    ),
    access: TenantAccess = Depends(MANAGE),
) -> Response:
    name = {
        "students": "students-template.xlsx",
        "teachers": "teachers-template.xlsx",
        "school_setup": "school-setup-sample.xlsx" if sample else "school-setup-template.xlsx",
    }[kind]
    return Response(
        service.template_workbook(kind, sample=sample),
        media_type=service.XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("", status_code=202, response_model=ImportBatchOut)
def upload(
    file: Annotated[UploadFile, File()],
    kind: Annotated[ImportKind, Form()],
    school_id: Annotated[uuid.UUID, Form()],
    access: TenantAccess = Depends(MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> ImportBatchOut:
    # Sync endpoint (runs in the threadpool): the database session is synchronous.
    data = file.file.read(service.MAX_FILE_BYTES + 1)
    if len(data) > service.MAX_FILE_BYTES:
        raise AppError(413, "file_too_large", "The file is larger than 2 MB")
    batch = service.create_batch(db, access, kind, school_id, file.filename or "", data)
    audit.record(
        db,
        "import.uploaded",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="import_batch",
        target_id=batch.id,
        details={"kind": kind, "bytes": len(data)},
    )
    return _out(batch, access)


@router.get("", response_model=list[ImportBatchOut])
def list_batches(
    access: TenantAccess = Depends(MANAGE), db: Session = Depends(get_db, scope="function")
) -> list[ImportBatchOut]:
    return [_out(b, access) for b in service.list_batches(db, access)]


@router.get("/{batch_id}", response_model=ImportBatchDetail)
def get_batch(
    batch_id: uuid.UUID,
    access: TenantAccess = Depends(MANAGE),
    db: Session = Depends(get_db, scope="function"),
) -> ImportBatchDetail:
    batch, rows = service.get_batch(db, access, batch_id)
    return ImportBatchDetail(**_out(batch, access).model_dump(), rows=[_row(r) for r in rows])


@router.post("/{batch_id}/commit", status_code=202, response_model=ImportBatchOut)
def commit(
    batch_id: uuid.UUID,
    access: TenantAccess = Depends(MANAGE),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> ImportBatchOut:
    batch = service.request_commit(db, settings, access, batch_id)
    audit.record(
        db,
        "import.commit_requested",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="import_batch",
        target_id=batch.id,
    )
    return _out(batch, access)


@router.post(
    "/{batch_id}/credentials",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}, 410: {"description": "Already taken"}},
)
def take_credentials(
    batch_id: uuid.UUID,
    access: TenantAccess = Depends(MANAGE),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> Response:
    """POST, not GET: reading erases the passwords, so it must not be prefetched or cached."""
    try:
        content = service.take_credentials(db, settings, access, batch_id)
    except AppError as err:
        if err.status_code == 410:
            db.commit()  # the expired ciphertext is erased even though the answer is an error
        raise
    audit.record(
        db,
        "import.credentials_taken",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=access.tenant.id,
        target_type="import_batch",
        target_id=batch_id,
    )
    return Response(
        "﻿" + content,  # BOM: Excel opens UTF-8 CSV with Persian text correctly
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="temporary-passwords.csv"',
            "Cache-Control": "no-store",
        },
    )
