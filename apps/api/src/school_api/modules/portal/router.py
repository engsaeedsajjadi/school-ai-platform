"""Parent portal (phase 8, ADR-0020).

Guardian side under `/tenants/{t}/my-children/{student}/…`: read-only views of one linked
child, each answered only for a child linked by an active, verified relation (404 otherwise)
and audited. Link requests: a guardian asks (`/my-link-requests`), school staff with
tenant.guardians.manage review them (`/schools/{s}/link-requests`). Conversations between a
guardian and the school or one of the child's teachers (`/conversations`).
"""

import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.errors import error_responses, not_found
from school_api.db.session import get_db
from school_api.modules.assignments.schemas import MyAssignmentRow
from school_api.modules.assignments.service import my_assignments
from school_api.modules.attendance.schemas import RecordOut
from school_api.modules.attendance.service import student_records
from school_api.modules.billing.deps import require_tenant_feature
from school_api.modules.exams.schemas import MyExamRow
from school_api.modules.exams.service import my_exams
from school_api.modules.planning.schemas import MyTimetableEntry
from school_api.modules.planning.service import my_timetable, school_today
from school_api.modules.portal import service
from school_api.modules.portal.schemas import (
    AlertOut,
    ChildLiveRow,
    ChildOverview,
    ConversationCreate,
    ConversationOut,
    GradeRow,
    LinkApprove,
    LinkReject,
    LinkRequestCreate,
    LinkRequestOut,
    LinkRequestReview,
    MessageIn,
    MessageOut,
    ProgressOut,
    ReportCard,
    TeacherOption,
    WeekSummary,
)
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission
from school_api.modules.tenancy.models import School

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["parent portal"],
    responses=error_responses(401, 403, 404, 409, 422, 429),
)

TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
# The guardian's own views need the plan's guardian portal (ADR-0024).
CHILDREN_READ = require_tenant_feature(Permission.GUARDIAN_CHILDREN_READ, "parent_portal")
DB = Depends(get_db, scope="function")
C = "/my-children/{student_user_id}"


# --- One child ------------------------------------------------------------------------------


@router.get(C + "/overview", response_model=ChildOverview)
def overview(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> ChildOverview:
    return service.overview(db, access, service.child(db, access, student_user_id, "overview"))


@router.get(C + "/assignments", response_model=list[MyAssignmentRow])
def child_assignments(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[MyAssignmentRow]:
    service.child(db, access, student_user_id, "assignments")
    return my_assignments(db, access, student_user_id)


@router.get(C + "/exams", response_model=list[MyExamRow])
def child_exams(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[MyExamRow]:
    service.child(db, access, student_user_id, "exams")
    return my_exams(db, access, student_user_id)


@router.get(C + "/attendance", response_model=list[RecordOut])
def child_attendance(
    student_user_id: uuid.UUID,
    days: int = Query(default=60, ge=1, le=366),
    access: TenantAccess = Depends(CHILDREN_READ),
    db: Session = DB,
) -> list[RecordOut]:
    c = service.child(db, access, student_user_id, "attendance")
    school = db.get(School, c.school_ids[0])
    end = school_today(school) if school else date.today()
    return student_records(db, access.tenant.id, student_user_id, end - timedelta(days=days), end)


@router.get(C + "/timetable", response_model=list[MyTimetableEntry])
def child_timetable(
    student_user_id: uuid.UUID,
    on: date | None = None,
    access: TenantAccess = Depends(CHILDREN_READ),
    db: Session = DB,
) -> list[MyTimetableEntry]:
    c = service.child(db, access, student_user_id, "timetable")
    return my_timetable(
        db, access, on, student_user_id=student_user_id, student_school_ids=c.school_ids
    )


@router.get(C + "/live-sessions", response_model=list[ChildLiveRow])
def child_live(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[ChildLiveRow]:
    service.child(db, access, student_user_id, "live")
    return service.live_rows(db, access.tenant.id, student_user_id)


@router.get(C + "/grades", response_model=list[GradeRow])
def child_grades(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[GradeRow]:
    service.child(db, access, student_user_id, "grades")
    return service.grade_rows(db, access, student_user_id)


@router.get(C + "/report-card", response_model=ReportCard)
def child_report_card(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> ReportCard:
    service.child(db, access, student_user_id, "report_card")
    return service.report_card(service.grade_rows(db, access, student_user_id))


@router.get(C + "/progress", response_model=ProgressOut)
def child_progress(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> ProgressOut:
    service.child(db, access, student_user_id, "progress")
    return service.progress(db, access.tenant.id, student_user_id)


@router.get(C + "/week", response_model=WeekSummary)
def child_week(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> WeekSummary:
    c = service.child(db, access, student_user_id, "week")
    school = db.get(School, c.school_ids[0])
    if school is None:
        raise not_found("child")
    return WeekSummary(**service.week_summary(db, school, student_user_id))


@router.get(C + "/alerts", response_model=list[AlertOut])
def child_alerts(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[AlertOut]:
    service.child(db, access, student_user_id, "alerts")
    return service.alerts(db, access, student_user_id)


@router.get(C + "/teachers", response_model=list[TeacherOption])
def child_teachers(
    student_user_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[TeacherOption]:
    service.child(db, access, student_user_id, "teachers")
    return service.child_teachers(db, access.tenant.id, student_user_id)


# --- Link requests --------------------------------------------------------------------------


@router.get("/my-link-requests", response_model=list[LinkRequestOut])
def my_link_requests(
    access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> list[LinkRequestOut]:
    return service.my_link_requests(db, access)


@router.post("/my-link-requests", response_model=LinkRequestOut, status_code=201)
def create_link_request(
    body: LinkRequestCreate, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> LinkRequestOut:
    return service.create_link_request(db, access, body)


@router.post("/my-link-requests/{request_id}/withdraw", response_model=LinkRequestOut)
def withdraw_link_request(
    request_id: uuid.UUID, access: TenantAccess = Depends(CHILDREN_READ), db: Session = DB
) -> LinkRequestOut:
    return service.withdraw_link_request(db, access, request_id)


L = "/schools/{school_id}/link-requests"


@router.get(L, response_model=list[LinkRequestReview])
def link_requests(
    school_id: uuid.UUID,
    status: Literal["pending", "approved", "rejected", "withdrawn"] | None = "pending",
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> list[LinkRequestReview]:
    return service.link_requests(db, access, school_id, status)


@router.post(L + "/{request_id}/approve", response_model=LinkRequestReview)
def approve_link_request(
    school_id: uuid.UUID,
    request_id: uuid.UUID,
    body: LinkApprove,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> LinkRequestReview:
    return service.approve_link_request(db, access, school_id, request_id, body)


@router.post(L + "/{request_id}/reject", response_model=LinkRequestReview)
def reject_link_request(
    school_id: uuid.UUID,
    request_id: uuid.UUID,
    body: LinkReject,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> LinkRequestReview:
    return service.reject_link_request(db, access, school_id, request_id, body.reason)


# --- Conversations -----------------------------------------------------------------------


@router.post(C + "/conversations", response_model=ConversationOut, status_code=201)
def start_conversation(
    student_user_id: uuid.UUID,
    body: ConversationCreate,
    access: TenantAccess = Depends(CHILDREN_READ),
    db: Session = DB,
) -> ConversationOut:
    return service.start_conversation(db, access, student_user_id, body)


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[ConversationOut]:
    return service.my_conversations(db, access)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def messages(
    conversation_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[MessageOut]:
    return service.messages(db, access, conversation_id)


@router.post(
    "/conversations/{conversation_id}/messages", response_model=MessageOut, status_code=201
)
def post_message(
    conversation_id: uuid.UUID,
    body: MessageIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> MessageOut:
    return service.post_message(db, access, conversation_id, body.body)


@router.post("/conversations/{conversation_id}/close", response_model=ConversationOut)
def close_conversation(
    conversation_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> ConversationOut:
    return service.close_conversation(db, access, conversation_id)
