"""Safeguarding (spec v2 §21.4 and §4.1 Counselor).

Any member files a safety report about something at one of their schools (`/safety-reports`)
and follows its status (`/my-safety-reports`); the school's safeguarding staff read the queue
and record what was done (`/schools/{s}/safety-reports`). Counselors keep private, encrypted
notes about the students of their school (`/schools/{s}/students/{u}/counseling-notes`).
Every read of the queue or of notes is audited; audit rows never hold the text.
"""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.safeguarding import service
from school_api.modules.safeguarding.schemas import (
    MyReportOut,
    NoteCreate,
    NoteOut,
    ReportCreate,
    ReportDecision,
    ReportOut,
)
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["safeguarding"],
    responses=error_responses(401, 403, 404, 409, 422, 429),
)

TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
STAFF = require_tenant_permission(Permission.SAFEGUARDING_MANAGE)
COUNSELOR = require_tenant_permission(Permission.COUNSELING_NOTES)
DB = Depends(get_db, scope="function")


@router.post("/safety-reports", response_model=MyReportOut, status_code=201)
def file_report(
    body: ReportCreate, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> MyReportOut:
    return service.create_report(db, access, body)


@router.get("/my-safety-reports", response_model=list[MyReportOut])
def my_reports(access: TenantAccess = Depends(TENANT_READ), db: Session = DB) -> list[MyReportOut]:
    return service.my_reports(db, access)


@router.get("/schools/{school_id}/safety-reports", response_model=list[ReportOut])
def school_reports(
    school_id: uuid.UUID,
    status: Literal["open", "in_review", "resolved", "dismissed"] | None = None,
    access: TenantAccess = Depends(STAFF),
    db: Session = DB,
) -> list[ReportOut]:
    return service.school_reports(db, access, school_id, status)


@router.post("/schools/{school_id}/safety-reports/{report_id}/decision", response_model=ReportOut)
def decide(
    school_id: uuid.UUID,
    report_id: uuid.UUID,
    body: ReportDecision,
    access: TenantAccess = Depends(STAFF),
    db: Session = DB,
) -> ReportOut:
    return service.decide(db, access, school_id, report_id, body)


N = "/schools/{school_id}/students/{student_user_id}/counseling-notes"


@router.get(N, response_model=list[NoteOut])
def list_notes(
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
    access: TenantAccess = Depends(COUNSELOR),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> list[NoteOut]:
    return service.list_notes(db, settings, access, school_id, student_user_id)


@router.post(N, response_model=NoteOut, status_code=201)
def add_note(
    school_id: uuid.UUID,
    student_user_id: uuid.UUID,
    body: NoteCreate,
    access: TenantAccess = Depends(COUNSELOR),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> NoteOut:
    return service.add_note(db, settings, access, school_id, student_user_id, body)
