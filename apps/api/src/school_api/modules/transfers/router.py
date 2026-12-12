"""Student transfers between schools (REM-011, spec v2 §5.5).

Staff of the student's school ask (`POST /schools/{s}/transfers`); staff of the receiving
school accept or reject (`/transfers/{id}/accept|reject`); the asking school may cancel
(`/transfers/{id}/cancel`). Both sides list what concerns their schools (`GET /transfers`).
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission
from school_api.modules.transfers import service
from school_api.modules.transfers.schemas import (
    TransferAccept,
    TransferCreate,
    TransferOut,
    TransferReject,
)

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["transfers"],
    responses=error_responses(401, 403, 404, 409, 422, 429),
)

STAFF = require_tenant_permission(Permission.STUDENTS_TRANSFER)
DB = Depends(get_db, scope="function")


@router.post("/schools/{school_id}/transfers", response_model=TransferOut, status_code=201)
def request_transfer(
    school_id: uuid.UUID,
    body: TransferCreate,
    access: TenantAccess = Depends(STAFF),
    db: Session = DB,
) -> TransferOut:
    return service.create(db, access, school_id, body)


@router.get("/transfers", response_model=list[TransferOut])
def list_transfers(
    school_id: uuid.UUID | None = None,
    status: Literal["requested", "accepted", "rejected", "cancelled"] | None = None,
    access: TenantAccess = Depends(STAFF),
    db: Session = DB,
) -> list[TransferOut]:
    return service.list_transfers(db, access, school_id, status)


@router.post("/transfers/{transfer_id}/accept", response_model=TransferOut)
def accept_transfer(
    transfer_id: uuid.UUID,
    body: TransferAccept,
    access: TenantAccess = Depends(STAFF),
    db: Session = DB,
) -> TransferOut:
    return service.accept(db, access, transfer_id, body)


@router.post("/transfers/{transfer_id}/reject", response_model=TransferOut)
def reject_transfer(
    transfer_id: uuid.UUID,
    body: TransferReject,
    access: TenantAccess = Depends(STAFF),
    db: Session = DB,
) -> TransferOut:
    return service.reject(db, access, transfer_id, body)


@router.post("/transfers/{transfer_id}/cancel", response_model=TransferOut)
def cancel_transfer(
    transfer_id: uuid.UUID, access: TenantAccess = Depends(STAFF), db: Session = DB
) -> TransferOut:
    return service.cancel(db, access, transfer_id)
