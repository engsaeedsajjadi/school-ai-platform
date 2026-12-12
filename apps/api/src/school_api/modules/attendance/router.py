"""Class attendance (phase 8): `/tenants/{t}/schools/{s}/attendance`.

GET the sheet of one lesson on one day, PUT the marks (only the students listed change), and
a per-student summary of a class over a date range. Students and guardians read their own
marks through `/my-attendance` and the parent portal.
"""

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.attendance import service
from school_api.modules.attendance.schemas import RecordOut, SheetIn, SheetOut, SummaryRow
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["attendance"],
    responses=error_responses(401, 403, 404, 409, 422),
)
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
DB = Depends(get_db, scope="function")
S = "/schools/{school_id}/attendance"


def _recorder(
    school_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> service.Recorder:
    return service.recorder(db, access, school_id)


Rec = Depends(_recorder)


@router.get(S, response_model=SheetOut)
def get_sheet(
    teacher_assignment_id: uuid.UUID,
    on_date: date,
    rec: service.Recorder = Rec,
    db: Session = DB,
) -> SheetOut:
    return service.sheet(db, rec, teacher_assignment_id, on_date)


@router.put(S, response_model=SheetOut)
def put_sheet(body: SheetIn, rec: service.Recorder = Rec, db: Session = DB) -> SheetOut:
    return service.record_sheet(db, rec, body.teacher_assignment_id, body.on_date, body.marks)


@router.get(S + "/summary", response_model=list[SummaryRow])
def get_summary(
    classroom_id: uuid.UUID,
    start: date,
    end: date,
    rec: service.Recorder = Rec,
    db: Session = DB,
) -> list[SummaryRow]:
    return service.summary(db, rec, classroom_id, start, end)


@router.get("/my-attendance", response_model=list[RecordOut])
def my_attendance(
    days: int = Query(default=60, ge=1, le=366),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> list[RecordOut]:
    # Schools east of UTC are already on the next day; a mark is never ahead of its school's
    # date, so ending the range one UTC day ahead includes today everywhere.
    end = datetime.now(UTC).date() + timedelta(days=1)
    return service.student_records(
        db, access.tenant.id, access.principal.user.id, end - timedelta(days=days + 1), end
    )
