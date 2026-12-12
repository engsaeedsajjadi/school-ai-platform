"""Question banks and exams (phase 6b).

Teaching side under a school (`/tenants/{t}/schools/{s}/question-banks`, `…/exams`); the
learner side under the tenant (`/tenants/{t}/my-exams`). Question images go out through
short-lived links from `/tenants/{t}/question-images/{id}/link`.
"""

import uuid

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import error_responses
from school_api.db.session import get_db
from school_api.modules.assignments.schemas import FileLink, FileOut
from school_api.modules.exams import bank, service
from school_api.modules.exams.schemas import (
    AddQuestionsIn,
    AttemptDetail,
    AttemptRow,
    BankCreate,
    BankOut,
    BankUpdate,
    CategoryIn,
    CategoryOut,
    Difficulty,
    ExamAnalytics,
    ExamCreate,
    ExamOut,
    ExamQuestionOut,
    ExamQuestionUpdate,
    ExamUpdate,
    GradeAttemptIn,
    MyAttemptOut,
    MyExamOut,
    MyExamRow,
    QuestionIn,
    QuestionKind,
    QuestionOut,
    QuestionPage,
    QuestionUpdate,
    RandomQuestionsIn,
    SaveAnswersIn,
    SaveAnswersOut,
    ScoreEventOut,
)
from school_api.modules.grading import service as grading
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["assessment"],
    responses=error_responses(401, 403, 404, 409),
)
B = "/schools/{school_id}/question-banks"
E = "/schools/{school_id}/exams"
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
DB = Depends(get_db, scope="function")


def _actor(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> grading.Actor:
    return grading.actor(db, access, school_id)


ActorDep = Depends(_actor)


# --- Banks ----------------------------------------------------------------------------------


@router.get(B, response_model=list[BankOut])
def list_banks(
    include_archived: bool = False, act: grading.Actor = ActorDep, db: Session = DB
) -> list[BankOut]:
    return [
        bank.bank_out(db, act, b)
        for b in bank.list_banks(db, act, include_archived=include_archived)
    ]


@router.post(B, response_model=BankOut, status_code=201)
def create_bank(body: BankCreate, act: grading.Actor = ActorDep, db: Session = DB) -> BankOut:
    return bank.bank_out(db, act, bank.create_bank(db, act, body))


@router.get(B + "/{bank_id}", response_model=BankOut)
def get_bank(bank_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> BankOut:
    return bank.bank_out(db, act, bank.get_bank(db, act, bank_id))


@router.patch(B + "/{bank_id}", response_model=BankOut)
def update_bank(
    bank_id: uuid.UUID, body: BankUpdate, act: grading.Actor = ActorDep, db: Session = DB
) -> BankOut:
    return bank.bank_out(db, act, bank.update_bank(db, act, bank_id, body))


@router.delete(B + "/{bank_id}", status_code=204)
def delete_bank(bank_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> Response:
    bank.delete_bank(db, act, bank_id)
    return Response(status_code=204)


@router.post(B + "/{bank_id}/categories", response_model=CategoryOut, status_code=201)
def add_category(
    bank_id: uuid.UUID, body: CategoryIn, act: grading.Actor = ActorDep, db: Session = DB
) -> CategoryOut:
    cat = bank.add_category(db, act, bank_id, body.name)
    return CategoryOut(id=cat.id, name=cat.name, question_count=0)


@router.delete(B + "/{bank_id}/categories/{category_id}", status_code=204)
def delete_category(
    bank_id: uuid.UUID, category_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> Response:
    bank.delete_category(db, act, bank_id, category_id)
    return Response(status_code=204)


@router.post(
    B + "/{bank_id}/images",
    response_model=FileOut,
    status_code=201,
    responses=error_responses(413, 415, 503),
)
def add_image(
    bank_id: uuid.UUID,
    file: UploadFile = File(),
    act: grading.Actor = ActorDep,
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> FileOut:
    img = bank.add_image(db, act, bank_id, file.file, file.filename, settings)
    return FileOut.model_validate(img)


@router.get(B + "/{bank_id}/questions", response_model=QuestionPage)
def list_questions(
    bank_id: uuid.UUID,
    category_id: uuid.UUID | None = None,
    difficulty: Difficulty | None = None,
    kind: QuestionKind | None = None,
    tag: str | None = Query(default=None, max_length=50),
    q: str | None = Query(default=None, max_length=100),
    unit_id: uuid.UUID | None = None,
    include_archived: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    act: grading.Actor = ActorDep,
    db: Session = DB,
) -> QuestionPage:
    return bank.list_questions(
        db,
        act,
        bank_id,
        limit=limit,
        offset=offset,
        category_id=category_id,
        difficulty=difficulty,
        kind=kind,
        unit_id=unit_id,
        tag=tag,
        text=q,
        include_archived=include_archived,
    )


@router.post(B + "/{bank_id}/questions", response_model=QuestionOut, status_code=201)
def create_question(
    bank_id: uuid.UUID, body: QuestionIn, act: grading.Actor = ActorDep, db: Session = DB
) -> QuestionOut:
    row = bank.create_question(db, act, bank_id, body)
    b = bank.get_bank(db, act, bank_id)
    return bank.question_out(act, b, row, bank.images_by_id(db, {row.image_id}))


@router.patch(B + "/{bank_id}/questions/{question_id}", response_model=QuestionOut)
def update_question(
    bank_id: uuid.UUID,
    question_id: uuid.UUID,
    body: QuestionUpdate,
    act: grading.Actor = ActorDep,
    db: Session = DB,
) -> QuestionOut:
    b, row = bank.update_question(db, act, bank_id, question_id, body)
    return bank.question_out(act, b, row, bank.images_by_id(db, {row.image_id}))


@router.delete(B + "/{bank_id}/questions/{question_id}", status_code=204)
def delete_question(
    bank_id: uuid.UUID, question_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> Response:
    bank.delete_question(db, act, bank_id, question_id)
    return Response(status_code=204)


# --- Exams ----------------------------------------------------------------------------------


@router.get(E, response_model=list[ExamOut])
def list_exams(
    classroom_id: uuid.UUID | None = None, act: grading.Actor = ActorDep, db: Session = DB
) -> list[ExamOut]:
    return [service.exam_out(db, e) for e in service.list_exams(db, act, classroom_id)]


@router.post(E, response_model=ExamOut, status_code=201)
def create_exam(body: ExamCreate, act: grading.Actor = ActorDep, db: Session = DB) -> ExamOut:
    return service.exam_out(db, service.create_exam(db, act, body))


@router.get(E + "/{exam_id}", response_model=ExamOut)
def get_exam(exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> ExamOut:
    return service.exam_out(db, service.get_exam(db, act, exam_id))


@router.patch(E + "/{exam_id}", response_model=ExamOut)
def update_exam(
    exam_id: uuid.UUID, body: ExamUpdate, act: grading.Actor = ActorDep, db: Session = DB
) -> ExamOut:
    e = service.update_exam(db, act, exam_id, body)
    act.audit(db, "exam.updated", "exam", e.id)
    return service.exam_out(db, e)


@router.delete(E + "/{exam_id}", status_code=204)
def delete_exam(exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> Response:
    service.delete_exam(db, act, exam_id)
    return Response(status_code=204)


@router.post(E + "/{exam_id}/publish", response_model=ExamOut)
def publish_exam(exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> ExamOut:
    return service.exam_out(db, service.publish(db, act, exam_id))


@router.post(E + "/{exam_id}/close", response_model=ExamOut)
def close_exam(exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> ExamOut:
    return service.exam_out(db, service.close(db, act, exam_id))


@router.get(E + "/{exam_id}/questions", response_model=list[ExamQuestionOut])
def exam_questions(
    exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> list[ExamQuestionOut]:
    return service.exam_questions_out(db, service.get_exam(db, act, exam_id))


@router.post(E + "/{exam_id}/questions", response_model=list[ExamQuestionOut])
def add_questions(
    exam_id: uuid.UUID, body: AddQuestionsIn, act: grading.Actor = ActorDep, db: Session = DB
) -> list[ExamQuestionOut]:
    service.add_questions(db, act, exam_id, body)
    return service.exam_questions_out(db, service.get_exam(db, act, exam_id))


@router.post(E + "/{exam_id}/questions/random", response_model=list[ExamQuestionOut])
def add_random_questions(
    exam_id: uuid.UUID, body: RandomQuestionsIn, act: grading.Actor = ActorDep, db: Session = DB
) -> list[ExamQuestionOut]:
    service.add_random(db, act, exam_id, body)
    return service.exam_questions_out(db, service.get_exam(db, act, exam_id))


@router.patch(E + "/{exam_id}/questions/{exam_question_id}", response_model=list[ExamQuestionOut])
def update_exam_question(
    exam_id: uuid.UUID,
    exam_question_id: uuid.UUID,
    body: ExamQuestionUpdate,
    act: grading.Actor = ActorDep,
    db: Session = DB,
) -> list[ExamQuestionOut]:
    service.update_exam_question(db, act, exam_id, exam_question_id, body)
    return service.exam_questions_out(db, service.get_exam(db, act, exam_id))


@router.delete(E + "/{exam_id}/questions/{exam_question_id}", status_code=204)
def remove_exam_question(
    exam_id: uuid.UUID,
    exam_question_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = DB,
) -> Response:
    service.remove_exam_question(db, act, exam_id, exam_question_id)
    return Response(status_code=204)


@router.get(E + "/{exam_id}/results", response_model=list[AttemptRow])
def exam_results(
    exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> list[AttemptRow]:
    return service.results(db, act, exam_id)


@router.get(E + "/{exam_id}/analytics", response_model=ExamAnalytics)
def exam_analytics(
    exam_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> ExamAnalytics:
    return service.analytics(db, act, exam_id)


@router.get(E + "/{exam_id}/attempts/{attempt_id}", response_model=AttemptDetail)
def attempt_detail(
    exam_id: uuid.UUID, attempt_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> AttemptDetail:
    return service.attempt_detail(db, act, exam_id, attempt_id)


@router.post(E + "/{exam_id}/attempts/{attempt_id}/grade", response_model=AttemptDetail)
def grade_attempt(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    body: GradeAttemptIn,
    act: grading.Actor = ActorDep,
    db: Session = DB,
) -> AttemptDetail:
    return service.grade_attempt(db, act, exam_id, attempt_id, body)


@router.get(
    E + "/{exam_id}/attempts/{attempt_id}/score-history", response_model=list[ScoreEventOut]
)
def score_history(
    exam_id: uuid.UUID, attempt_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB
) -> list[ScoreEventOut]:
    return service.score_history(db, act, exam_id, attempt_id)


# --- Learner --------------------------------------------------------------------------------


@router.get("/my-exams", response_model=list[MyExamRow])
def my_exams(access: TenantAccess = Depends(TENANT_READ), db: Session = DB) -> list[MyExamRow]:
    return service.my_exams(db, access)


@router.get("/my-exams/{exam_id}", response_model=MyExamOut)
def my_exam(
    exam_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> MyExamOut:
    return service.my_exam(db, access, exam_id)


@router.post("/my-exams/{exam_id}/attempts", response_model=MyAttemptOut, status_code=201)
def start_attempt(
    exam_id: uuid.UUID,
    response: Response,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> MyAttemptOut:
    """201 with a new attempt; 200 with the attempt already open (a repeat is harmless)."""
    out, created = service.start(db, access, exam_id, settings)
    if not created:
        response.status_code = 200
    return out


@router.get("/my-exams/{exam_id}/attempts/{attempt_id}", response_model=MyAttemptOut)
def my_attempt(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> MyAttemptOut:
    return service.my_attempt(db, access, exam_id, attempt_id, settings)


@router.put("/my-exams/{exam_id}/attempts/{attempt_id}/answers", response_model=SaveAnswersOut)
def save_answers(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    body: SaveAnswersIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> SaveAnswersOut:
    return service.save_answers(db, access, exam_id, attempt_id, body, settings)


@router.post("/my-exams/{exam_id}/attempts/{attempt_id}/finish", response_model=MyAttemptOut)
def finish_attempt(
    exam_id: uuid.UUID,
    attempt_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> MyAttemptOut:
    return service.finish(db, access, exam_id, attempt_id)


@router.post("/question-images/{image_id}/link", response_model=FileLink)
def image_link(
    image_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = Depends(get_settings),
) -> FileLink:
    return service.image_link(db, access, image_id, settings)
