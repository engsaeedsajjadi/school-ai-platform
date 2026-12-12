"""The AI tutor, the teacher assistant, the policy and the usage report (phase 9, ADR-0021).

Every model call goes through `gateway.complete`, which enforces the policy, the limits and
the ledger. This module decides who may ask, what material goes with the question, and what
happens to the answer:

- The tutor answers a learner (or a teacher trying it) from the learning content that the
  caller can already see. Sources are numbered; the answer's [n] markers become citations.
- A message that suggests the learner may be in danger is never sent to a model and never
  stored; the learner gets a fixed reply that points to people who can help.
- Teacher drafts run on the job queue and stay drafts: nothing reaches a learner, a bank or a
  grade until the teacher accepts it (D-44).
"""

import itertools
import json
import re
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, cast, delete, func, select
from sqlalchemy.orm import Session

from school_api.core.authz import Permission
from school_api.core.config import Settings, get_settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.db.context import set_tenant, set_user
from school_api.modules.academics.models import (
    Classroom,
    Enrollment,
    GradeLevel,
    TeacherAssignment,
)
from school_api.modules.ai import gateway, prompts, rag, safety
from school_api.modules.ai.models import (
    AIConversation,
    AIDraft,
    AIMessage,
    AIPolicy,
    AIRequest,
    KnowledgeSource,
)
from school_api.modules.ai.providers import ChatMessage, ProviderError
from school_api.modules.ai.schemas import (
    AcceptQuestionsIn,
    Citation,
    ConversationDetail,
    ConversationOut,
    DraftCreate,
    DraftOut,
    EssayFeedbackIn,
    KnowledgeOut,
    MessageOut,
    PolicyOut,
    PolicyUpdate,
    ProviderOut,
    StatusOut,
    TutorAsk,
    TutorReply,
    UsageOut,
    UsageRow,
)
from school_api.modules.audit import service as audit
from school_api.modules.exams import bank, questions
from school_api.modules.exams import service as exams
from school_api.modules.exams.models import ExamAnswer, ExamAttempt, ExamQuestion
from school_api.modules.exams.schemas import QuestionIn
from school_api.modules.grading.service import Actor, invalid
from school_api.modules.identity.models import User
from school_api.modules.jobs import service as jobs
from school_api.modules.lms import service as lms
from school_api.modules.lms.models import Content
from school_api.modules.profiles.models import StudentProfile
from school_api.modules.tenancy import service as tenancy
from school_api.modules.tenancy.deps import TenantAccess

RUN_DRAFT = "ai.run_draft"
_HISTORY = 8  # earlier messages of the conversation sent with a question
_WITHHELD_QUESTION = "(این پیام برای حفظ حریم خصوصی ذخیره نشد.)"
_MARKDOWN_KINDS = (
    "lesson_plan",
    "activities",
    "exam_outline",
    "summary",
    "key_points",
    "remedial_plan",
    "class_report",
)
_DATA_KINDS = ("remedial_plan", "class_report")


def _now() -> datetime:
    return datetime.now(UTC)


# --- Policy and status ------------------------------------------------------------------------


def policy_out(row: AIPolicy) -> PolicyOut:
    return PolicyOut(
        enabled=row.enabled,
        tutor_enabled=row.tutor_enabled,
        allow_external=row.allow_external,
        block_during_exams=row.block_during_exams,
        consent_required_under_age=row.consent_required_under_age,
        student_daily_tokens=row.student_daily_tokens,
        staff_daily_tokens=row.staff_daily_tokens,
        monthly_budget_usd=row.monthly_budget_usd,
        updated_at=row.updated_at,
    )


def update_policy(db: Session, access: TenantAccess, body: PolicyUpdate) -> AIPolicy:
    tid = access.tenant.id
    row = db.get(AIPolicy, tid, with_for_update=True)
    if row is None:
        row = gateway.policy(db, tid)
        db.add(row)
    changes: dict[str, Any] = {}
    for field in (
        "enabled",
        "tutor_enabled",
        "allow_external",
        "block_during_exams",
        "consent_required_under_age",
        "student_daily_tokens",
        "staff_daily_tokens",
        "monthly_budget_usd",
    ):
        value = getattr(body, field)
        if value is not None and getattr(row, field) != value:
            changes[field] = value
            setattr(row, field, value)
    if body.clear_budget and row.monthly_budget_usd is not None:
        changes["monthly_budget_usd"] = None
        row.monthly_budget_usd = None
    row.updated_at = _now()
    row.updated_by_user_id = access.principal.user.id
    db.flush()
    if changes:
        audit.record(
            db,
            "ai.policy_changed",
            "success",
            actor_user_id=access.principal.user.id,
            tenant_id=tid,
            target_type="ai_policy",
            target_id=tid,
            details={k: str(v) for k, v in changes.items()},
        )
    return row


def _providers(settings: Settings, rule: AIPolicy) -> list[ProviderOut]:
    out: list[ProviderOut] = []
    configured = gateway.slots(settings)
    for name, p in configured.chat:
        out.append(
            ProviderOut(
                slot="primary" if name == "primary" else "fallback",
                provider=p.name,
                model=p.model,
                external=p.external,
                usable=rule.allow_external or not p.external,
            )
        )
    if configured.embedding is not None:
        e = configured.embedding
        out.append(
            ProviderOut(
                slot="embedding",
                provider=e.name,
                model=e.model,
                external=e.external,
                usable=rule.allow_external or not e.external,
            )
        )
    return out


@dataclass(frozen=True)
class _Who:
    """Who is asking the tutor, as the tutor needs it."""

    learner: bool
    school_id: uuid.UUID
    grade: str | None


def _who(db: Session, access: TenantAccess) -> _Who | None:
    uid, tid = access.principal.user.id, access.tenant.id
    row = db.execute(
        select(Classroom.school_id, GradeLevel.name)
        .join(Enrollment, Enrollment.classroom_id == Classroom.id)
        .join(GradeLevel, GradeLevel.id == Classroom.grade_level_id)
        .where(
            Enrollment.tenant_id == tid,
            Enrollment.student_user_id == uid,
            Enrollment.status == "active",
        )
        .order_by(Enrollment.created_at.desc())
        .limit(1)
    ).first()
    if row is not None:
        return _Who(True, row[0], row[1])
    school = db.scalar(
        select(TeacherAssignment.school_id)
        .where(TeacherAssignment.tenant_id == tid, TeacherAssignment.teacher_user_id == uid)
        .limit(1)
    )
    return _Who(False, school, None) if school is not None else None


def _age(birth: date, today: date) -> int:
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def _learner_gate(db: Session, access: TenantAccess, rule: AIPolicy) -> str | None:
    """Why this learner may not use the tutor now, or None."""
    tid, uid = access.tenant.id, access.principal.user.id
    birth = db.scalar(
        select(StudentProfile.birth_date).where(
            StudentProfile.tenant_id == tid, StudentProfile.user_id == uid
        )
    )
    # An unknown age is treated as a child's: the guardian decides.
    if (birth is None or _age(birth, _now().date()) < rule.consent_required_under_age) and (
        not tenancy.has_consent(db, tid, uid, "ai_tutoring")
    ):
        return "consent_required"
    if rule.block_during_exams:
        busy = db.scalar(
            select(ExamAttempt.id)
            .where(
                ExamAttempt.tenant_id == tid,
                ExamAttempt.student_user_id == uid,
                ExamAttempt.status == "in_progress",
                ExamAttempt.deadline_at > _now(),
            )
            .limit(1)
        )
        if busy is not None:
            return "exam_in_progress"
    return None


def _tutor_reason(
    db: Session, settings: Settings, access: TenantAccess, rule: AIPolicy
) -> tuple[str | None, _Who | None]:
    if not rule.enabled:
        return "disabled", None
    if not any(p.usable for p in _providers(settings, rule) if p.slot != "embedding"):
        return "not_configured", None
    if not rule.tutor_enabled:
        return "tutor_disabled", None
    who = _who(db, access)
    if who is None:
        return "not_a_learner", None
    if who.learner:
        reason = _learner_gate(db, access, rule)
        if reason is not None:
            return reason, who
    return None, who


def status(db: Session, access: TenantAccess, settings: Settings) -> StatusOut:
    rule = gateway.policy(db, access.tenant.id)
    providers = _providers(settings, rule)
    configured = any(p.usable for p in providers if p.slot != "embedding")
    reason, _ = _tutor_reason(db, settings, access, rule)
    perms = access.permissions
    staff = Permission.ASSESSMENT_MANAGE in perms or Permission.ASSESSMENT_AUTHOR in perms
    return StatusOut(
        enabled=rule.enabled,
        configured=configured,
        providers=providers,
        tutor_available=reason is None,
        reason=reason,
        assistant_available=rule.enabled and configured and staff,
        streaming=settings.ai_stream_enabled,
    )


_REASON_TEXT = {
    "disabled": (403, "ai_disabled", "AI features are turned off for this organization"),
    "not_configured": (503, "ai_unavailable", "No usable AI model is configured"),
    "tutor_disabled": (403, "ai_tutor_disabled", "The tutor is turned off for this organization"),
    "not_a_learner": (403, "ai_tutor_not_for_role", "The tutor is for learners and teachers"),
    "consent_required": (
        403,
        "ai_consent_required",
        "A guardian has to allow AI tutoring before the tutor can be used",
    ),
    "exam_in_progress": (409, "ai_exam_in_progress", "The tutor is closed during an exam"),
}


# --- Tutor ------------------------------------------------------------------------------------


def _private_names(db: Session, user_id: uuid.UUID) -> tuple[str, ...]:
    name = db.scalar(select(User.display_name).where(User.id == user_id)) or ""
    parts = [p for p in re.split(r"\s+", name.strip()) if len(p) >= 3]
    return tuple(dict.fromkeys([name.strip(), *parts])) if name.strip() else ()


def _conversation(db: Session, access: TenantAccess, conversation_id: uuid.UUID) -> AIConversation:
    row = db.scalar(
        select(AIConversation).where(
            AIConversation.tenant_id == access.tenant.id,
            AIConversation.id == conversation_id,
            AIConversation.user_id == access.principal.user.id,
        )
    )
    if row is None:
        raise not_found("conversation")
    return row


def _citations(text: str, sources: Sequence[rag.Source]) -> list[dict[str, Any]]:
    used: list[dict[str, Any]] = []
    seen: set[int] = set()
    for m in re.finditer(r"\[(\d{1,2})\]", text):
        n = int(m.group(1))
        if 1 <= n <= len(sources) and n not in seen:
            seen.add(n)
            s = sources[n - 1]
            used.append({"n": n, "content_id": str(s.content_id), "title": s.title})
    return sorted(used, key=lambda c: c["n"])


def message_out(row: AIMessage) -> MessageOut:
    return MessageOut(
        id=row.id,
        role=row.role,
        mode=row.mode,
        content=row.content,
        citations=[Citation.model_validate(c) for c in row.citations],
        grounded=row.grounded,
        helpful=row.helpful,
        created_at=row.created_at,
    )


def _material(sources: Sequence[rag.Source]) -> str:
    if not sources:
        return prompts.wrap("material", "(no school material matched this question)")
    blocks = [f"[{i}] {s.title}\n{s.body}" for i, s in enumerate(sources, start=1)]
    return prompts.wrap("material", "\n\n".join(blocks))


@dataclass
class _Turn:
    """A tutor question ready for the model: everything `ask` and `ask_stream` share."""

    conv: AIConversation
    caller: gateway.Caller
    body: TutorAsk
    system: str
    messages: list[ChatMessage]
    sources: Sequence[rag.Source]
    flags: list[str]
    first: bool  # no earlier messages: the answer may come from the cache
    max_tokens: int


def _prepare(
    db: Session, settings: Settings, access: TenantAccess, body: TutorAsk
) -> _Turn | TutorReply:
    """Checks, the conversation and the prompt; a TutorReply when no model is asked."""
    rule = gateway.policy(db, access.tenant.id)
    reason, who = _tutor_reason(db, settings, access, rule)
    if reason is not None or who is None:
        code = _REASON_TEXT[reason or "not_a_learner"]
        raise AppError(code[0], code[1], code[2])
    uid, tid = access.principal.user.id, access.tenant.id
    if body.content_id is not None:
        lms.visible_content(db, access, body.content_id)
    now = _now()
    if body.conversation_id is not None:
        conv = _conversation(db, access, body.conversation_id)
    else:
        title = re.sub(r"\s+", " ", body.message).strip()[:60] or "گفتگو"
        conv = AIConversation(
            tenant_id=tid,
            school_id=who.school_id,
            user_id=uid,
            title=title,
            subject_id=body.subject_id,
            updated_at=now,
        )
        db.add(conv)
        db.flush()
    caller = gateway.Caller(
        tenant_id=tid,
        user_id=uid,
        school_id=who.school_id,
        learner=who.learner,
        private_names=_private_names(db, uid),
    )

    if safety.wellbeing_concern(body.message):
        # Not sent to any model and not kept: the learner is pointed to people who can help.
        gateway.record_blocked(caller, "tutor", body.mode, "wellbeing", flags=["wellbeing"])
        q = AIMessage(
            tenant_id=tid,
            conversation_id=conv.id,
            role="user",
            mode=body.mode,
            content=_WITHHELD_QUESTION,
        )
        a = AIMessage(
            tenant_id=tid,
            conversation_id=conv.id,
            role="assistant",
            mode=body.mode,
            content=safety.WELLBEING_REPLY,
        )
        db.add_all([q, a])
        conv.updated_at = now
        db.flush()
        return TutorReply(conversation_id=conv.id, question=message_out(q), answer=message_out(a))

    flags = safety.injection_signals(body.message)
    sources = rag.retrieve(db, settings, access, caller, body.message, content_id=body.content_id)
    history = list(
        db.scalars(
            select(AIMessage)
            .where(AIMessage.conversation_id == conv.id)
            .order_by(AIMessage.created_at.desc())
            .limit(_HISTORY)
        ).all()
    )[::-1]
    msgs: list[ChatMessage] = []
    for h in history:
        if h.role == "user":
            msgs.append(ChatMessage("user", prompts.wrap("learner", h.content)))
        else:
            msgs.append(ChatMessage("assistant", h.content))
    msgs.append(
        ChatMessage("user", _material(sources) + "\n\n" + prompts.wrap("learner", body.message))
    )
    return _Turn(
        conv=conv,
        caller=caller,
        body=body,
        system=prompts.tutor_system(body.mode, who.grade),
        messages=msgs,
        sources=sources,
        flags=flags,
        first=not history,
        max_tokens=min(settings.ai_max_output_tokens, 1500),
    )


def _finish(db: Session, turn: _Turn, answer: gateway.Answer) -> TutorReply:
    """Check the whole answer, keep both messages, and mark a withheld answer in the ledger."""
    tid, body = turn.caller.tenant_id, turn.body
    text = answer.text.strip()
    withheld = "provider_refusal" if answer.finish == "refusal" or not text else None
    withheld = withheld or safety.withheld_output(text)
    citations: list[dict[str, Any]] = []
    if withheld is not None:
        ledger = db.get(AIRequest, answer.request_id)
        if ledger is not None:
            ledger.status = "blocked"
            ledger.error_code = withheld
        text = safety.WITHHELD_REPLY
    else:
        citations = _citations(text, turn.sources)
    q = AIMessage(
        tenant_id=tid,
        conversation_id=turn.conv.id,
        role="user",
        mode=body.mode,
        content=body.message,
        request_id=answer.request_id,
    )
    a = AIMessage(
        tenant_id=tid,
        conversation_id=turn.conv.id,
        role="assistant",
        mode=body.mode,
        content=text[:20_000],
        citations=citations,
        grounded=bool(citations),
        request_id=answer.request_id,
    )
    db.add(q)
    db.flush()
    db.add(a)
    conv = db.get(AIConversation, turn.conv.id)
    if conv is not None:
        conv.updated_at = _now()
    db.flush()
    return TutorReply(conversation_id=turn.conv.id, question=message_out(q), answer=message_out(a))


def ask(db: Session, settings: Settings, access: TenantAccess, body: TutorAsk) -> TutorReply:
    turn = _prepare(db, settings, access, body)
    if isinstance(turn, TutorReply):
        return turn
    answer = gateway.complete(
        db,
        settings,
        turn.caller,
        "tutor",
        body.mode,
        prompts.TUTOR_VERSION,
        turn.system,
        turn.messages,
        max_tokens=turn.max_tokens,
        cache=turn.first,
        flags=turn.flags,
        keep=lambda t: safety.withheld_output(t) is None,
    )
    return _finish(db, turn, answer)


# Characters held back while an answer streams, so that a phrase the output check refuses is
# caught before the learner sees it whole (D-107). Longer than any pattern and the canary.
STREAM_HOLDBACK = max(80, len(prompts.CANARY) + 16)


def ask_stream(
    db: Session, settings: Settings, access: TenantAccess, body: TutorAsk
) -> Iterator[dict[str, Any]]:
    """The tutor's answer as events: `start`, `delta`..., then `done` (or `withheld`/`error`).

    The same checks as `ask` run first (an HTTP error, nothing streamed). While the answer
    streams, the output check runs on everything received, and the last STREAM_HOLDBACK
    characters are held back; an answer the check refuses is replaced, as in `ask`. The
    question and answer are saved together at the end, in a session of the stream's own.
    """
    turn = _prepare(db, settings, access, body)
    if isinstance(turn, TutorReply):
        reply = turn
        return iter(
            [
                {"event": "start", "conversation_id": str(reply.conversation_id)},
                {"event": "done", "reply": reply.model_dump(mode="json")},
            ]
        )
    pieces = gateway.stream(
        db,
        settings,
        turn.caller,
        "tutor",
        body.mode,
        prompts.TUTOR_VERSION,
        turn.system,
        turn.messages,
        max_tokens=turn.max_tokens,
        cache=turn.first,
        flags=turn.flags,
        keep=lambda t: safety.withheld_output(t) is None,
    )
    # Pull the first piece now: a model that is down for every slot is a plain 503.
    try:
        first = next(pieces)
    except ProviderError:
        raise AppError(
            503, "ai_unavailable", "The AI assistant is not reachable right now; try again shortly"
        ) from None
    conv_id = turn.conv.id
    tenant_id, user_id = turn.caller.tenant_id, turn.caller.user_id

    def events() -> Iterator[dict[str, Any]]:
        yield {"event": "start", "conversation_id": str(conv_id)}
        received, shown = "", 0
        answer: gateway.Answer | None = None
        try:
            for item in itertools.chain([first], pieces):
                if isinstance(item, gateway.Answer):
                    answer = item
                    break
                received += item.text
                if safety.withheld_output(received) is not None:
                    continue  # nothing more is shown; the final check replaces the answer
                safe_end = max(shown, len(received) - STREAM_HOLDBACK)
                if safe_end > shown:
                    yield {"event": "delta", "text": received[shown:safe_end]}
                    shown = safe_end
        except ProviderError:
            yield {"event": "error", "code": "ai_unavailable"}
            return
        if answer is None:
            yield {"event": "error", "code": "ai_unavailable"}
            return
        from school_api.db.session import get_sessionmaker

        with get_sessionmaker()() as s:
            set_tenant(s, tenant_id)
            if user_id is not None:
                set_user(s, user_id)
            reply = _finish(s, turn, answer)
            s.commit()
        withheld = reply.answer.content == safety.WITHHELD_REPLY
        if not withheld and len(reply.answer.content) > shown:
            yield {"event": "delta", "text": reply.answer.content[shown:]}
        yield {"event": "withheld" if withheld else "done", "reply": reply.model_dump(mode="json")}

    return events()


def conversations(db: Session, access: TenantAccess) -> list[ConversationOut]:
    rows = db.scalars(
        select(AIConversation)
        .where(
            AIConversation.tenant_id == access.tenant.id,
            AIConversation.user_id == access.principal.user.id,
        )
        .order_by(AIConversation.updated_at.desc())
        .limit(100)
    ).all()
    return [
        ConversationOut(id=r.id, title=r.title, subject_id=r.subject_id, updated_at=r.updated_at)
        for r in rows
    ]


def conversation_detail(
    db: Session, access: TenantAccess, conversation_id: uuid.UUID
) -> ConversationDetail:
    conv = _conversation(db, access, conversation_id)
    rows = db.scalars(
        select(AIMessage)
        .where(AIMessage.conversation_id == conv.id)
        .order_by(AIMessage.created_at, AIMessage.role.desc())
    ).all()
    return ConversationDetail(
        id=conv.id,
        title=conv.title,
        subject_id=conv.subject_id,
        updated_at=conv.updated_at,
        messages=[message_out(m) for m in rows],
    )


def delete_conversation(db: Session, access: TenantAccess, conversation_id: uuid.UUID) -> None:
    conv = _conversation(db, access, conversation_id)
    db.execute(delete(AIMessage).where(AIMessage.conversation_id == conv.id))
    db.delete(conv)
    db.flush()


def feedback(
    db: Session, access: TenantAccess, message_id: uuid.UUID, helpful: bool | None
) -> MessageOut:
    row = db.scalar(
        select(AIMessage)
        .join(AIConversation, AIConversation.id == AIMessage.conversation_id)
        .where(
            AIMessage.tenant_id == access.tenant.id,
            AIMessage.id == message_id,
            AIMessage.role == "assistant",
            AIConversation.user_id == access.principal.user.id,
        )
    )
    if row is None:
        raise not_found("message")
    row.helpful = helpful
    db.flush()
    return message_out(row)


# --- Teacher assistant ------------------------------------------------------------------------


def _ensure_usable(db: Session, settings: Settings, tenant_id: uuid.UUID) -> None:
    rule = gateway.policy(db, tenant_id)
    if not rule.enabled:
        raise AppError(403, "ai_disabled", "AI features are turned off for this organization")
    if not any(p.usable for p in _providers(settings, rule) if p.slot != "embedding"):
        raise AppError(503, "ai_unavailable", "No usable AI model is configured")


_HIDDEN_INPUT = ("material", "data", "answer", "question")


def draft_out(row: AIDraft) -> DraftOut:
    return DraftOut(
        id=row.id,
        kind=row.kind,
        status=row.status,
        title=row.title,
        input={k: v for k, v in row.input.items() if k not in _HIDDEN_INPUT},
        output=row.output,
        error_code=row.error_code,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _content_for(db: Session, settings: Settings, act: Actor, content_id: uuid.UUID) -> str:
    row = db.scalar(
        select(Content).where(
            Content.tenant_id == act.tenant_id,
            Content.school_id == act.school.id,
            Content.id == content_id,
        )
    )
    if row is None:
        raise not_found("content")
    if not act.manager and row.created_by_user_id != act.user_id:
        visible = db.scalar(
            select(Content.id).where(Content.id == row.id, lms._visible(act.access, _now()))
        )
        if visible is None:
            raise not_found("content")
    try:
        return rag.content_text(db, settings, row)[:20_000]
    except rag.ExtractionError as e:
        raise AppError(
            422, "content_unreadable", "The item's text can't be read", {"code": e.code}
        ) from e


def _exam_data(db: Session, act: Actor, exam_id: uuid.UUID) -> str:
    """Aggregate results of one exam, with no learner names or ids."""
    a = exams.analytics(db, act, exam_id)
    data = {
        "students": a.students,
        "finished": a.finished,
        "max_score": str(a.max_score),
        "average": None if a.average is None else str(a.average),
        "median": None if a.median is None else str(a.median),
        "lowest": None if a.lowest is None else str(a.lowest),
        "highest": None if a.highest is None else str(a.highest),
        "questions": [
            {
                "position": q.position,
                "kind": q.kind,
                "prompt": q.prompt,
                "points": str(q.points),
                "answered": q.answered,
                "average_points": None if q.average_points is None else str(q.average_points),
                "correct_rate": q.correct_rate,
            }
            for q in a.questions
        ],
    }
    return json.dumps(data, ensure_ascii=False)


def create_draft(
    db: Session, settings: Settings, act: Actor, body: DraftCreate, *, run_after: datetime | None
) -> AIDraft:
    _ensure_usable(db, settings, act.tenant_id)
    if body.kind in _DATA_KINDS and body.exam_id is None:
        raise invalid("Choose the exam whose results the report is about", "exam_id")
    grade: str | None = None
    if body.grade_level_id is not None:
        grade = db.scalar(
            select(GradeLevel.name).where(
                GradeLevel.tenant_id == act.tenant_id,
                GradeLevel.school_id == act.school.id,
                GradeLevel.id == body.grade_level_id,
            )
        )
        if grade is None:
            raise not_found("grade_level")
    material = body.material or ""
    if body.content_id is not None:
        material = (material + "\n\n" + _content_for(db, settings, act, body.content_id)).strip()
    data = _exam_data(db, act, body.exam_id) if body.kind in _DATA_KINDS and body.exam_id else ""
    spec = prompts.DRAFTS[body.kind]
    now = _now()
    row = AIDraft(
        tenant_id=act.tenant_id,
        school_id=act.school.id,
        created_by_user_id=act.user_id,
        kind=body.kind,
        status="pending",
        title=f"{spec.title_fa}: {body.topic}"[:200],
        input={
            "topic": body.topic,
            "grade": grade,
            "count": body.count if body.kind == "questions" else None,
            "question_kind": body.question_kind,
            "content_id": None if body.content_id is None else str(body.content_id),
            "exam_id": None if body.exam_id is None else str(body.exam_id),
            "notes": body.notes,
            "material": material,
            "data": data,
        },
        updated_at=now,
    )
    db.add(row)
    db.flush()
    jobs.enqueue(db, act.tenant_id, RUN_DRAFT, {"draft_id": str(row.id)}, run_after=run_after)
    act.audit(db, "ai.draft_requested", "ai_draft", row.id, kind=body.kind)
    return row


def _get_draft(db: Session, act: Actor, draft_id: uuid.UUID, *, lock: bool = False) -> AIDraft:
    stmt = select(AIDraft).where(
        AIDraft.tenant_id == act.tenant_id,
        AIDraft.school_id == act.school.id,
        AIDraft.id == draft_id,
        AIDraft.created_by_user_id == act.user_id,
    )
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise not_found("draft")
    return row


def get_draft(db: Session, act: Actor, draft_id: uuid.UUID) -> AIDraft:
    return _get_draft(db, act, draft_id)


def list_drafts(db: Session, act: Actor) -> list[AIDraft]:
    return list(
        db.scalars(
            select(AIDraft)
            .where(
                AIDraft.tenant_id == act.tenant_id,
                AIDraft.school_id == act.school.id,
                AIDraft.created_by_user_id == act.user_id,
                AIDraft.status != "discarded",
            )
            .order_by(AIDraft.created_at.desc())
            .limit(100)
        ).all()
    )


def retry_draft(db: Session, settings: Settings, act: Actor, draft_id: uuid.UUID) -> AIDraft:
    row = _get_draft(db, act, draft_id, lock=True)
    if row.status != "failed":
        raise AppError(409, "conflict", "Only a failed draft can be tried again")
    _ensure_usable(db, settings, act.tenant_id)
    row.status, row.error_code, row.updated_at = "pending", None, _now()
    db.flush()
    jobs.enqueue(db, act.tenant_id, RUN_DRAFT, {"draft_id": str(row.id)})
    return row


def discard_draft(db: Session, act: Actor, draft_id: uuid.UUID) -> AIDraft:
    row = _get_draft(db, act, draft_id, lock=True)
    if row.status == "accepted":
        raise AppError(409, "conflict", "An accepted draft can't be discarded")
    row.status, row.updated_at = "discarded", _now()
    db.flush()
    act.audit(db, "ai.draft_discarded", "ai_draft", row.id)
    return row


def _json_object(text: str) -> dict[str, Any] | None:
    body = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", body, re.DOTALL)
    if fence:
        body = fence.group(1)
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(body[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


_LETTERS = "abcdefgh"
_DIFFICULTY = {"easy", "medium", "hard"}


def bank_question(item: Any) -> dict[str, Any] | None:
    """One model-written question in the bank's own shape, or None when it is not usable."""
    if not isinstance(item, dict):
        return None
    kind = item.get("kind")
    prompt = item.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    prompt = prompt.strip()[: questions.MAX_TEXT]
    data: dict[str, Any]
    if kind in ("single_choice", "multi_choice"):
        options = item.get("options")
        correct = item.get("correct")
        if isinstance(correct, int):
            correct = [correct]
        if not isinstance(options, list) or not isinstance(correct, list):
            return None
        options = [str(o).strip()[: questions.MAX_TEXT] for o in options][: len(_LETTERS)]
        ids = list(_LETTERS[: len(options)])
        try:
            right = sorted({ids[int(i)] for i in correct})
        except (IndexError, ValueError, TypeError):
            return None
        if kind == "single_choice" and len(right) != 1:
            kind = "multi_choice" if right else None
        if kind is None:
            return None
        opts = [{"id": i, "text": t} for i, t in zip(ids, options, strict=True)]
        data = (
            {"options": opts, "correct": right[0]}
            if kind == "single_choice"
            else {"options": opts, "correct": right, "partial": False}
        )
    elif kind == "true_false":
        answer = item.get("answer")
        if not isinstance(answer, bool):
            return None
        data = {"correct": answer}
    elif kind == "short_answer":
        accepted = item.get("accepted")
        if not isinstance(accepted, list):
            return None
        data = {"accepted": [str(a).strip()[: questions.MAX_TEXT] for a in accepted]}
    elif kind == "essay":
        data = {"max_words": None}
    else:
        return None
    try:
        data = questions.clean_data(kind, prompt, data)
    except questions.QuestionError:
        return None
    difficulty = item.get("difficulty")
    explanation = item.get("explanation")
    return {
        "kind": kind,
        "prompt": prompt,
        "data": data,
        "difficulty": difficulty if difficulty in _DIFFICULTY else "medium",
        "explanation": explanation.strip()[: questions.MAX_TEXT]
        if isinstance(explanation, str) and explanation.strip()
        else None,
    }


def _parse(kind: str, value: dict[str, Any]) -> dict[str, Any] | None:
    if kind in _MARKDOWN_KINDS:
        text = value.get("markdown")
        return (
            {"markdown": text.strip()[:30_000]} if isinstance(text, str) and text.strip() else None
        )
    if kind == "flashcards":
        cards = value.get("cards")
        if not isinstance(cards, list):
            return None
        good = [
            {"front": c["front"].strip()[:300], "back": c["back"].strip()[:600]}
            for c in cards[:40]
            if isinstance(c, dict)
            and isinstance(c.get("front"), str)
            and isinstance(c.get("back"), str)
            and c["front"].strip()
            and c["back"].strip()
        ]
        return {"cards": good} if good else None
    if kind == "classify":
        topics = value.get("topics")
        prereq = value.get("prerequisites")
        difficulty = value.get("difficulty")
        return {
            "subject": str(value.get("subject", ""))[:100],
            "grade_band": str(value.get("grade_band", ""))[:100],
            "topics": [str(t)[:100] for t in topics[:20]] if isinstance(topics, list) else [],
            "difficulty": difficulty
            if isinstance(difficulty, int) and 1 <= difficulty <= 5
            else None,
            "prerequisites": [str(t)[:100] for t in prereq[:20]]
            if isinstance(prereq, list)
            else [],
        }
    if kind == "questions":
        raw = value.get("questions")
        if not isinstance(raw, list):
            return None
        good = [q for q in (bank_question(i) for i in raw[:40]) if q is not None]
        return {"questions": good, "rejected": len(raw[:40]) - len(good)} if good else None
    if kind == "essay_feedback":
        points = value.get("suggested_points")
        if not isinstance(points, int | float):
            return None
        return {
            "suggested_points": points,
            "strengths": [str(s)[:500] for s in value.get("strengths") or []][:8],
            "improvements": [str(s)[:500] for s in value.get("improvements") or []][:8],
            "feedback_for_student": str(value.get("feedback_for_student") or "")[:2000],
        }
    return None


def _draft_messages(row: AIDraft) -> list[ChatMessage]:
    i = row.input
    lines = [f"Topic: {i.get('topic')}"]
    if i.get("count"):
        lines.append(f"Number of questions: {i['count']}")
    if i.get("question_kind"):
        lines.append(f"Only this kind: {i['question_kind']}")
    parts = ["\n".join(lines)]
    if i.get("notes"):
        parts.append(prompts.wrap("teacher_notes", str(i["notes"])))
    if i.get("material"):
        parts.append(prompts.wrap("material", str(i["material"])))
    if i.get("data"):
        parts.append(prompts.wrap("data", str(i["data"])))
    return [ChatMessage("user", "\n\n".join(parts))]


def _usable_output(kind: str, text: str) -> bool:
    if safety.withheld_output(text) is not None:
        return False
    value = _json_object(text)
    return value is not None and _parse(kind, value) is not None


def _finish_draft(
    db: Session,
    settings: Settings,
    row: AIDraft,
    system: str,
    msgs: list[ChatMessage],
    version: str,
    private_names: tuple[str, ...] = (),
) -> None:
    caller = gateway.Caller(
        tenant_id=row.tenant_id,
        user_id=row.created_by_user_id,
        school_id=row.school_id,
        learner=False,
        private_names=private_names,
    )
    feature: gateway.Feature = "essay_feedback" if row.kind == "essay_feedback" else "draft"
    flags = safety.injection_signals(*(m.content for m in msgs))
    try:
        answer = gateway.complete(
            db,
            settings,
            caller,
            feature,
            row.kind,
            version,
            system,
            msgs,
            flags=flags,
            keep=lambda t: _usable_output(row.kind, t),
            json_output=True,
        )
    except AppError as e:
        row.status, row.error_code, row.updated_at = "failed", e.code, _now()
        db.flush()
        return
    row.request_id = answer.request_id
    withheld = safety.withheld_output(answer.text)
    value = None if withheld else _json_object(answer.text)
    parsed = _parse(row.kind, value) if value is not None else None
    if parsed is None:
        row.status = "failed"
        row.error_code = withheld or (
            "provider_refusal" if answer.finish == "refusal" else "bad_output"
        )
    else:
        row.status, row.output, row.error_code = "ready", parsed, None
    row.updated_at = _now()
    db.flush()


def run_draft(db: Session, payload: dict[str, Any], settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    row = db.scalar(
        select(AIDraft).where(AIDraft.id == uuid.UUID(payload["draft_id"])).with_for_update()
    )
    if row is None or row.status != "pending":
        return
    system = prompts.draft_system(row.kind, row.input.get("grade"))
    _finish_draft(db, settings, row, system, _draft_messages(row), prompts.DRAFT_VERSION)


def _run_draft_job(db: Session, payload: dict[str, Any]) -> None:
    run_draft(db, payload)


def _draft_job_failed(db: Session, payload: dict[str, Any]) -> None:
    row = db.get(AIDraft, uuid.UUID(payload["draft_id"]))
    if row is not None and row.status == "pending":
        row.status, row.error_code, row.updated_at = "failed", "internal_error", _now()
        db.flush()


jobs.register(RUN_DRAFT, jobs.JobHandler(run=_run_draft_job, on_final_failure=_draft_job_failed))


def accept_questions(
    db: Session, act: Actor, draft_id: uuid.UUID, body: AcceptQuestionsIn
) -> list[uuid.UUID]:
    row = _get_draft(db, act, draft_id, lock=True)
    if row.kind != "questions" or row.status != "ready" or row.output is None:
        raise AppError(409, "conflict", "Only a ready question draft can be added to a bank")
    items: list[dict[str, Any]] = row.output.get("questions", [])
    picks = list(range(len(items))) if body.indexes is None else body.indexes
    if not picks or any(not 0 <= i < len(items) for i in picks) or len(set(picks)) != len(picks):
        raise invalid("Choose questions from this draft", "indexes")
    created: list[uuid.UUID] = []
    for i in picks:
        item = items[i]
        q = bank.create_question(
            db,
            act,
            body.bank_id,
            QuestionIn(
                kind=item["kind"],
                prompt=item["prompt"],
                data=item["data"],
                points=body.points,
                difficulty=item["difficulty"],
                tags=["ai"],
                category_id=body.category_id,
                explanation=item.get("explanation"),
            ),
        )
        created.append(q.id)
    row.status, row.updated_at = "accepted", _now()
    row.output = {**row.output, "accepted": picks, "bank_id": str(body.bank_id)}
    db.flush()
    act.audit(db, "ai.draft_accepted", "ai_draft", row.id, bank_id=body.bank_id, count=len(created))
    return created


def essay_feedback(
    db: Session, settings: Settings, act: Actor, exam_id: uuid.UUID, body: EssayFeedbackIn
) -> AIDraft:
    """A suggested mark and feedback for one essay answer. The teacher still sets the score."""
    _ensure_usable(db, settings, act.tenant_id)
    e, att = exams._staff_attempt(db, act, exam_id, body.attempt_id)
    eq = db.scalar(
        select(ExamQuestion).where(
            ExamQuestion.exam_id == e.id, ExamQuestion.id == body.exam_question_id
        )
    )
    if eq is None or eq.kind != "essay":
        raise not_found("exam_question")
    ans = db.scalar(
        select(ExamAnswer).where(
            ExamAnswer.attempt_id == att.id, ExamAnswer.exam_question_id == eq.id
        )
    )
    text = (ans.response or {}).get("text") if ans is not None else None
    if not isinstance(text, str) or not text.strip():
        raise AppError(409, "conflict", "This answer is empty")
    now = _now()
    row = AIDraft(
        tenant_id=act.tenant_id,
        school_id=act.school.id,
        created_by_user_id=act.user_id,
        kind="essay_feedback",
        status="pending",
        title=f"بازخورد پاسخ تشریحی: {eq.prompt}"[:200],
        input={
            "exam_id": str(e.id),
            "attempt_id": str(att.id),
            "exam_question_id": str(eq.id),
            "max_points": str(eq.points),
        },
        updated_at=now,
    )
    db.add(row)
    db.flush()
    parts = [
        prompts.wrap("material", f"Question: {eq.prompt}\nMaximum points: {eq.points}"),
    ]
    if body.rubric:
        parts.append(prompts.wrap("rubric", body.rubric))
    parts.append(prompts.wrap("learner", text[:12_000]))
    _finish_draft(
        db,
        settings,
        row,
        prompts.ESSAY_SYSTEM,
        [ChatMessage("user", "\n\n".join(parts))],
        prompts.ESSAY_VERSION,
        private_names=_private_names(db, att.student_user_id),
    )
    if row.status == "ready" and row.output is not None:
        top = float(eq.points)
        row.output["suggested_points"] = max(0.0, min(top, float(row.output["suggested_points"])))
    act.audit(db, "ai.essay_feedback", "exam_attempt", att.id, exam_question_id=eq.id)
    return row


# --- Usage and knowledge ----------------------------------------------------------------------


def usage(db: Session, access: TenantAccess, days: int) -> UsageOut:
    tid = access.tenant.id
    until = _now()
    since = (until - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day = cast(func.timezone("UTC", AIRequest.created_at), Date)
    base = [AIRequest.tenant_id == tid, AIRequest.created_at >= since]
    grouped = db.execute(
        select(
            day,
            AIRequest.feature,
            AIRequest.status,
            func.count(),
            func.coalesce(func.sum(AIRequest.input_tokens), 0),
            func.coalesce(func.sum(AIRequest.output_tokens), 0),
            func.coalesce(func.sum(AIRequest.cost_usd), 0),
        )
        .where(*base)
        .group_by(day, AIRequest.feature, AIRequest.status)
        .order_by(day, AIRequest.feature, AIRequest.status)
    ).all()
    rows = [
        UsageRow(
            day=r[0],
            feature=r[1],
            status=r[2],
            requests=r[3],
            input_tokens=r[4],
            output_tokens=r[5],
            cost_usd=Decimal(r[6]),
        )
        for r in grouped
    ]
    people = db.execute(
        select(
            func.count(func.distinct(AIRequest.user_id)).filter(AIRequest.learner.is_(True)),
            func.count(func.distinct(AIRequest.user_id)).filter(AIRequest.learner.is_(False)),
            func.count().filter(AIRequest.fallback_used.is_(True)),
            func.count().filter(func.jsonb_array_length(AIRequest.flags) > 0),
        ).where(*base)
    ).one()
    month_start = until.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_cost = db.scalar(
        select(func.coalesce(func.sum(AIRequest.cost_usd), 0)).where(
            AIRequest.tenant_id == tid, AIRequest.created_at >= month_start
        )
    )
    return UsageOut(
        since=since.date(),
        until=until.date(),
        requests=sum(r.requests for r in rows),
        learners=people[0],
        staff=people[1],
        input_tokens=sum(r.input_tokens for r in rows),
        output_tokens=sum(r.output_tokens for r in rows),
        cost_usd=sum((r.cost_usd for r in rows), Decimal(0)),
        month_cost_usd=Decimal(month_cost or 0),
        monthly_budget_usd=gateway.policy(db, tid).monthly_budget_usd,
        fallback_requests=people[2],
        flagged_requests=people[3],
        rows=rows,
    )


def _content_manager(db: Session, access: TenantAccess, school_id: uuid.UUID) -> None:
    if Permission.LMS_CONTENT_MANAGE not in access.permissions:
        raise forbidden()
    if not access.has_in_school(Permission.LMS_CONTENT_MANAGE, school_id):
        raise not_found("school")


def knowledge(db: Session, access: TenantAccess, school_id: uuid.UUID) -> list[KnowledgeOut]:
    _content_manager(db, access, school_id)
    rows = db.execute(
        select(Content, KnowledgeSource)
        .outerjoin(
            KnowledgeSource,
            (KnowledgeSource.content_id == Content.id)
            & (KnowledgeSource.tenant_id == Content.tenant_id),
        )
        .where(
            Content.tenant_id == access.tenant.id,
            Content.school_id == school_id,
            Content.kind.in_(rag.TEXT_KINDS),
        )
        .order_by(Content.title)
    ).all()
    return [
        KnowledgeOut(
            content_id=c.id,
            title=c.title,
            kind=c.kind,
            status=None if s is None else s.status,
            chunk_count=0 if s is None else s.chunk_count,
            embedding_model=None if s is None else s.embedding_model,
            error_code=None if s is None else s.error_code,
            indexed_at=None if s is None else s.indexed_at,
        )
        for c, s in rows
    ]


def reindex(db: Session, access: TenantAccess, school_id: uuid.UUID, content_id: uuid.UUID) -> None:
    _content_manager(db, access, school_id)
    row = db.scalar(
        select(Content).where(
            Content.tenant_id == access.tenant.id,
            Content.school_id == school_id,
            Content.id == content_id,
        )
    )
    if row is None:
        raise not_found("content")
    source = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.tenant_id == row.tenant_id, KnowledgeSource.content_id == row.id
        )
    )
    if source is not None:
        source.fingerprint = None
        source.status = "pending"
    rag.schedule(db, row)
    audit.record(
        db,
        "ai.reindex_requested",
        "success",
        actor_user_id=access.principal.user.id,
        tenant_id=row.tenant_id,
        target_type="content",
        target_id=row.id,
        details={"school_id": str(school_id)},
    )
