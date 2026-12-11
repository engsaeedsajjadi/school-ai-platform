"""Assignments and submissions (phase 6a).

Teaching side under a school (`/tenants/{t}/schools/{s}/assignments`); the learner side under
the tenant (`/tenants/{t}/my-assignments`), because a learner's classes decide what they see.
Files go out through short-lived links from `/tenants/{t}/assignment-files/{id}/link`.
"""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.assignments import service
from school_api.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentOut,
    AssignmentStatus,
    AssignmentUpdate,
    FileLink,
    FileLinkIn,
    FileOut,
    GradeIn,
    MyAssignmentOut,
    MyAssignmentRow,
    ReportRow,
    ReturnIn,
    SubmissionOut,
    WorkRow,
)
from school_api.modules.grading import service as grading
from school_api.modules.grading.schemas import GradeEventOut
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["assessment"],
    responses=error_responses(401, 403, 404, 409),
)
S = "/schools/{school_id}/assignments"
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)


def _actor(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> grading.Actor:
    return grading.actor(db, access, school_id)


ActorDep = Depends(_actor)


# --- Teaching side --------------------------------------------------------------------------


@router.get(S, response_model=list[AssignmentOut])
def list_assignments(
    classroom_id: uuid.UUID | None = None,
    status: AssignmentStatus | None = Query(default=None),
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[AssignmentOut]:
    rows = service.list_assignments(db, act, classroom_id, status)
    return [service.assignment_out(db, r) for r in rows]


@router.post(S, response_model=AssignmentOut, status_code=201)
def create_assignment(
    body: AssignmentCreate,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> AssignmentOut:
    row = service.create_assignment(db, act, body)
    act.audit(db, "assignment.created", "assignment", row.id, kind=row.kind)
    return service.assignment_out(db, row)


@router.get("/schools/{school_id}/assignment-report", response_model=list[ReportRow])
def assignment_report(
    classroom_id: uuid.UUID | None = None,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[ReportRow]:
    return service.report(db, act, classroom_id)


@router.get(S + "/{assignment_id}", response_model=AssignmentOut)
def get_assignment(
    assignment_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> AssignmentOut:
    return service.assignment_out(db, service.get_assignment(db, act, assignment_id))


@router.patch(S + "/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: uuid.UUID,
    body: AssignmentUpdate,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> AssignmentOut:
    row = service.update_assignment(db, act, assignment_id, body)
    act.audit(db, "assignment.updated", "assignment", row.id)
    return service.assignment_out(db, row)


@router.delete(S + "/{assignment_id}", status_code=204)
def delete_assignment(
    assignment_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    row = service.delete_assignment(db, act, assignment_id)
    act.audit(db, "assignment.deleted", "assignment", row.id)
    return Response(status_code=204)


@router.post(S + "/{assignment_id}/publish", response_model=AssignmentOut)
def publish_assignment(
    assignment_id: uuid.UUID,
    row_version: int | None = None,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> AssignmentOut:
    row = service.publish(db, act, assignment_id, row_version)
    act.audit(db, "assignment.published", "assignment", row.id)
    return service.assignment_out(db, row)


@router.post(S + "/{assignment_id}/close", response_model=AssignmentOut)
def close_assignment(
    assignment_id: uuid.UUID,
    row_version: int | None = None,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> AssignmentOut:
    row = service.close(db, act, assignment_id, row_version)
    act.audit(db, "assignment.closed", "assignment", row.id)
    return service.assignment_out(db, row)


@router.post(
    S + "/{assignment_id}/attachments",
    response_model=FileOut,
    status_code=201,
    responses=error_responses(413, 415, 503),
)
def add_attachment(
    assignment_id: uuid.UUID,
    file: UploadFile = File(),
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> FileOut:
    att = service.add_attachment(db, act, assignment_id, file.file, file.filename, settings)
    act.audit(db, "assignment.file_added", "assignment", assignment_id, bytes=att.size_bytes)
    return FileOut.model_validate(att)


@router.delete(S + "/{assignment_id}/attachments/{attachment_id}", status_code=204)
def delete_attachment(
    assignment_id: uuid.UUID,
    attachment_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> Response:
    service.delete_attachment(db, act, assignment_id, attachment_id)
    act.audit(db, "assignment.file_removed", "assignment", assignment_id)
    return Response(status_code=204)


@router.get(S + "/{assignment_id}/work", response_model=list[WorkRow])
def work(
    assignment_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[WorkRow]:
    return service.work(db, act, assignment_id)


@router.get(S + "/{assignment_id}/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(
    assignment_id: uuid.UUID,
    submission_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> SubmissionOut:
    return service.get_submission(db, act, assignment_id, submission_id)


@router.post(
    S + "/{assignment_id}/submissions/{submission_id}/return", response_model=SubmissionOut
)
def return_work(
    assignment_id: uuid.UUID,
    submission_id: uuid.UUID,
    body: ReturnIn,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> SubmissionOut:
    return service.return_work(db, act, assignment_id, submission_id, body)


@router.post(S + "/{assignment_id}/submissions/{submission_id}/grade", response_model=SubmissionOut)
def grade_work(
    assignment_id: uuid.UUID,
    submission_id: uuid.UUID,
    body: GradeIn,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> SubmissionOut:
    return service.grade_work(db, act, assignment_id, submission_id, body)


@router.get(
    S + "/{assignment_id}/submissions/{submission_id}/grade-history",
    response_model=list[GradeEventOut],
)
def grade_history(
    assignment_id: uuid.UUID,
    submission_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = Depends(get_db, scope="function"),
) -> list[GradeEventOut]:
    return [
        GradeEventOut.model_validate(e)
        for e in service.grade_history(db, act, assignment_id, submission_id)
    ]


# --- Learner side ---------------------------------------------------------------------------


@router.get("/my-assignments", response_model=list[MyAssignmentRow])
def my_assignments(
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> list[MyAssignmentRow]:
    return service.my_assignments(db, access)


@router.get("/my-assignments/{assignment_id}", response_model=MyAssignmentOut)
def my_assignment(
    assignment_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
) -> MyAssignmentOut:
    return service.my_assignment(db, access, assignment_id)


@router.post(
    "/my-assignments/{assignment_id}/submissions",
    response_model=MyAssignmentOut,
    status_code=201,
    responses=error_responses(413, 415, 503),
)
def submit(
    assignment_id: uuid.UUID,
    response: Response,
    client_op_id: uuid.UUID = Form(),
    body: str | None = Form(default=None, max_length=50_000),
    files: list[UploadFile] = File(default_factory=list),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> MyAssignmentOut:
    uploads = [(f.file, f.filename) for f in files if f.filename or f.size]
    out, created = service.submit(db, access, assignment_id, client_op_id, body, uploads, settings)
    if not created:
        response.status_code = 200
    return out


@router.post("/assignment-files/{file_id}/link", response_model=FileLink)
def file_link(
    file_id: uuid.UUID,
    body: FileLinkIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = Depends(get_db, scope="function"),
    settings: Settings = Depends(get_settings),
) -> FileLink:
    return service.file_link(db, access, file_id, body.kind, settings)
