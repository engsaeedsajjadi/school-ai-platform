"""AI tutor, teacher assistant, policy and usage (phase 9, ADR-0021).

The tutor and the caller's own conversations live under the tenant (`/tenants/{t}/ai/...`):
a learner's classes decide what material it may use. The teacher assistant lives under a
school, where the assessment permissions are scoped. The policy and the usage report need
`ai.manage`; usage never contains a prompt or an answer.
"""

import json
import uuid
from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, error_responses
from school_api.db.session import get_db
from school_api.modules.ai import gateway, media_service, service
from school_api.modules.ai.schemas import (
    AcceptedOut,
    AcceptQuestionsIn,
    ConversationDetail,
    ConversationOut,
    DraftCreate,
    DraftOut,
    EssayFeedbackIn,
    FeedbackIn,
    KnowledgeOut,
    MediaStatus,
    MediaText,
    MessageOut,
    PolicyOut,
    PolicyUpdate,
    SpeechIn,
    StatusOut,
    TutorAsk,
    TutorReply,
    UsageOut,
)
from school_api.modules.grading import service as grading
from school_api.modules.tenancy.deps import TenantAccess, require_tenant_permission

router = APIRouter(
    prefix="/tenants/{tenant_id}",
    tags=["ai"],
    responses=error_responses(401, 403, 404, 409, 429, 503),
)
TENANT_READ = require_tenant_permission(Permission.TENANT_READ)
AI_MANAGE = require_tenant_permission(Permission.AI_MANAGE)
DB = Depends(get_db, scope="function")
SETTINGS = Depends(get_settings)
D = "/schools/{school_id}/ai/drafts"


def _actor(
    school_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> grading.Actor:
    return grading.actor(db, access, school_id)


ActorDep = Depends(_actor)


# --- Status, policy, usage --------------------------------------------------------------------


@router.get("/ai/status", response_model=StatusOut)
def ai_status(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB, settings: Settings = SETTINGS
) -> StatusOut:
    return service.status(db, access, settings)


@router.get("/ai/policy", response_model=PolicyOut)
def get_policy(access: TenantAccess = Depends(AI_MANAGE), db: Session = DB) -> PolicyOut:
    return service.policy_out(gateway.policy(db, access.tenant.id))


@router.patch("/ai/policy", response_model=PolicyOut)
def update_policy(
    body: PolicyUpdate, access: TenantAccess = Depends(AI_MANAGE), db: Session = DB
) -> PolicyOut:
    return service.policy_out(service.update_policy(db, access, body))


@router.get("/ai/usage", response_model=UsageOut)
def ai_usage(
    days: int = Query(default=30, ge=1, le=366),
    access: TenantAccess = Depends(AI_MANAGE),
    db: Session = DB,
) -> UsageOut:
    return service.usage(db, access, days)


# --- Tutor ------------------------------------------------------------------------------------


@router.post("/ai/tutor", response_model=TutorReply)
def tutor_ask(
    body: TutorAsk,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> TutorReply:
    return service.ask(db, settings, access, body)


@router.post(
    "/ai/tutor/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "Server-sent events: start, delta..., then done, withheld or error",
        },
        **error_responses(503),
    },
)
def tutor_stream(
    body: TutorAsk,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> StreamingResponse:
    """The tutor's answer while it is written (REM-012). Same rules as `POST /ai/tutor`."""
    if not settings.ai_stream_enabled:
        raise AppError(404, "not_found", "Streaming answers are turned off on this server")
    events = service.ask_stream(db, settings, access, body)

    def sse() -> Iterator[bytes]:
        for e in events:
            name = e.pop("event")
            data = json.dumps(e, ensure_ascii=False, separators=(",", ":"))
            yield f"event: {name}\ndata: {data}\n\n".encode()

    return StreamingResponse(
        sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store, no-transform",
            "X-Accel-Buffering": "no",  # proxies must pass each event on at once
        },
    )


@router.get("/ai/conversations", response_model=list[ConversationOut])
def list_conversations(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[ConversationOut]:
    return service.conversations(db, access)


@router.get("/ai/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> ConversationDetail:
    return service.conversation_detail(db, access, conversation_id)


@router.delete("/ai/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> Response:
    service.delete_conversation(db, access, conversation_id)
    return Response(status_code=204)


@router.put("/ai/messages/{message_id}/feedback", response_model=MessageOut)
def message_feedback(
    message_id: uuid.UUID,
    body: FeedbackIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> MessageOut:
    return service.feedback(db, access, message_id, body.helpful)


# --- Teacher assistant ------------------------------------------------------------------------


@router.get(D, response_model=list[DraftOut])
def list_drafts(act: grading.Actor = ActorDep, db: Session = DB) -> list[DraftOut]:
    return [service.draft_out(r) for r in service.list_drafts(db, act)]


@router.post(D, response_model=DraftOut, status_code=202)
def create_draft(
    body: DraftCreate,
    act: grading.Actor = ActorDep,
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> DraftOut:
    return service.draft_out(service.create_draft(db, settings, act, body, run_after=None))


@router.get(D + "/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> DraftOut:
    return service.draft_out(service.get_draft(db, act, draft_id))


@router.post(D + "/{draft_id}/retry", response_model=DraftOut, status_code=202)
def retry_draft(
    draft_id: uuid.UUID,
    act: grading.Actor = ActorDep,
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> DraftOut:
    return service.draft_out(service.retry_draft(db, settings, act, draft_id))


@router.post(D + "/{draft_id}/discard", response_model=DraftOut)
def discard_draft(draft_id: uuid.UUID, act: grading.Actor = ActorDep, db: Session = DB) -> DraftOut:
    return service.draft_out(service.discard_draft(db, act, draft_id))


@router.post(D + "/{draft_id}/accept-questions", response_model=AcceptedOut, status_code=201)
def accept_questions(
    draft_id: uuid.UUID,
    body: AcceptQuestionsIn,
    act: grading.Actor = ActorDep,
    db: Session = DB,
) -> AcceptedOut:
    return AcceptedOut(question_ids=service.accept_questions(db, act, draft_id, body))


@router.post("/schools/{school_id}/exams/{exam_id}/ai/essay-feedback", response_model=DraftOut)
def essay_feedback(
    exam_id: uuid.UUID,
    body: EssayFeedbackIn,
    act: grading.Actor = ActorDep,
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> DraftOut:
    return service.draft_out(service.essay_feedback(db, settings, act, exam_id, body))


# --- Knowledge index --------------------------------------------------------------------------


@router.get("/schools/{school_id}/ai/knowledge", response_model=list[KnowledgeOut])
def knowledge(
    school_id: uuid.UUID, access: TenantAccess = Depends(TENANT_READ), db: Session = DB
) -> list[KnowledgeOut]:
    return service.knowledge(db, access, school_id)


@router.post("/schools/{school_id}/ai/knowledge/{content_id}/reindex", status_code=202)
def reindex(
    school_id: uuid.UUID,
    content_id: uuid.UUID,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
) -> Response:
    service.reindex(db, access, school_id, content_id)
    return Response(status_code=202)


# --- Images and speech (REM-007) ---------------------------------------------------------------


@router.get("/ai/media", response_model=MediaStatus)
def media_status(
    access: TenantAccess = Depends(TENANT_READ), db: Session = DB, settings: Settings = SETTINGS
) -> MediaStatus:
    return media_service.status(db, settings, access)


@router.post("/ai/ocr", response_model=MediaText, responses=error_responses(413, 415))
def read_image(
    file: UploadFile = File(),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> MediaText:
    return media_service.ocr(db, settings, access, file.file)


@router.post("/ai/transcribe", response_model=MediaText, responses=error_responses(413, 415))
def transcribe(
    file: UploadFile = File(),
    language: Literal["fa", "en"] = Form("fa"),
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> MediaText:
    return media_service.transcribe(db, settings, access, file.file, language)


@router.post(
    "/ai/speech",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {}, "audio/mpeg": {}}}},
)
def speech(
    body: SpeechIn,
    access: TenantAccess = Depends(TENANT_READ),
    db: Session = DB,
    settings: Settings = SETTINGS,
) -> Response:
    audio, ctype = media_service.speak(db, settings, access, body.text, body.language)
    return Response(audio, media_type=ctype, headers={"Cache-Control": "no-store"})
