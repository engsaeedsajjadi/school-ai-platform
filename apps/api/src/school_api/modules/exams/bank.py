"""Question banks, categories, questions and question images (phase 6b).

A bank belongs to one school. Every teacher of the school (assessment.author) and staff with
assessment.manage may read every bank of the school and build exams from it; the bank's
author and staff edit it. A question's author, the bank's author and staff edit a question.
"""

import uuid
from datetime import datetime
from typing import IO, Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from school_api.core.config import Settings
from school_api.core.errors import AppError, forbidden, not_found
from school_api.modules.academics.models import Subject
from school_api.modules.assignments import service as assignments
from school_api.modules.assignments.schemas import FileOut
from school_api.modules.exams import questions as q
from school_api.modules.exams.models import (
    ExamQuestion,
    Question,
    QuestionBank,
    QuestionCategory,
    QuestionImage,
)
from school_api.modules.exams.schemas import (
    BankCreate,
    BankOut,
    BankUpdate,
    CategoryOut,
    QuestionIn,
    QuestionOut,
    QuestionPage,
    QuestionUpdate,
)
from school_api.modules.grading import service as grading
from school_api.modules.lms import service as lms
from school_api.modules.planning.models import Course, CurriculumUnit

Actor = grading.Actor
invalid = grading.invalid

lms.register_file_kind("qi", QuestionImage)


def _now() -> datetime:
    return grading.now()


def _check_subject(db: Session, act: Actor, subject_id: uuid.UUID | None) -> None:
    if subject_id is None:
        return
    found = db.scalar(
        select(Subject.id).where(
            Subject.tenant_id == act.tenant_id,
            Subject.school_id == act.school.id,
            Subject.id == subject_id,
        )
    )
    if found is None:
        raise invalid("Choose a subject of this school", "subject_id")


def get_bank(db: Session, act: Actor, bank_id: uuid.UUID, *, edit: bool = False) -> QuestionBank:
    bank = db.scalar(
        select(QuestionBank).where(
            QuestionBank.tenant_id == act.tenant_id,
            QuestionBank.school_id == act.school.id,
            QuestionBank.id == bank_id,
        )
    )
    if bank is None:
        raise not_found("question bank")
    if edit and not can_edit_bank(act, bank):
        raise forbidden()
    return bank


def can_edit_bank(act: Actor, bank: QuestionBank) -> bool:
    return act.manager or bank.created_by_user_id == act.user_id


def _can_edit_question(act: Actor, bank: QuestionBank, row: Question) -> bool:
    return can_edit_bank(act, bank) or row.created_by_user_id == act.user_id


def bank_out(db: Session, act: Actor, bank: QuestionBank) -> BankOut:
    counts: dict[uuid.UUID | None, int] = {
        c: n
        for c, n in db.execute(
            select(Question.category_id, func.count())
            .where(Question.bank_id == bank.id, Question.archived.is_(False))
            .group_by(Question.category_id)
        ).all()
    }
    cats = db.scalars(
        select(QuestionCategory)
        .where(QuestionCategory.bank_id == bank.id)
        .order_by(QuestionCategory.name)
    ).all()
    subject = (
        db.scalar(select(Subject.name).where(Subject.id == bank.subject_id))
        if bank.subject_id
        else None
    )
    return BankOut(
        id=bank.id,
        school_id=bank.school_id,
        title=bank.title,
        description=bank.description,
        subject_id=bank.subject_id,
        subject_name=subject,
        archived=bank.archived,
        created_by_user_id=bank.created_by_user_id,
        editable=can_edit_bank(act, bank),
        question_count=sum(counts.values()),
        categories=[
            CategoryOut(id=c.id, name=c.name, question_count=counts.get(c.id, 0)) for c in cats
        ],
        row_version=bank.row_version,
    )


def list_banks(db: Session, act: Actor, *, include_archived: bool = False) -> list[QuestionBank]:
    stmt = select(QuestionBank).where(
        QuestionBank.tenant_id == act.tenant_id, QuestionBank.school_id == act.school.id
    )
    if not include_archived:
        stmt = stmt.where(QuestionBank.archived.is_(False))
    return list(db.scalars(stmt.order_by(QuestionBank.title)).all())


def _title_taken(db: Session, act: Actor, title: str, but: uuid.UUID | None = None) -> None:
    stmt = select(QuestionBank.id).where(
        QuestionBank.school_id == act.school.id, QuestionBank.title == title
    )
    if but is not None:
        stmt = stmt.where(QuestionBank.id != but)
    if db.scalar(stmt) is not None:
        raise AppError(409, "conflict", "A bank with this title exists in this school")


def create_bank(db: Session, act: Actor, body: BankCreate) -> QuestionBank:
    title = body.title.strip()
    _check_subject(db, act, body.subject_id)
    _title_taken(db, act, title)
    bank = QuestionBank(
        tenant_id=act.tenant_id,
        school_id=act.school.id,
        title=title,
        description=body.description,
        subject_id=body.subject_id,
        created_by_user_id=act.user_id,
    )
    db.add(bank)
    db.flush()
    act.audit(db, "question_bank.created", "question_bank", bank.id)
    return bank


def _touch_bank(bank: QuestionBank) -> None:
    bank.updated_at = _now()
    bank.row_version += 1


def update_bank(db: Session, act: Actor, bank_id: uuid.UUID, body: BankUpdate) -> QuestionBank:
    bank = get_bank(db, act, bank_id, edit=True)
    if body.row_version is not None and body.row_version != bank.row_version:
        raise grading.stale()
    fields = body.model_dump(exclude_unset=True, exclude={"row_version"})
    if "title" in fields and fields["title"] is not None:
        title = fields["title"].strip()
        _title_taken(db, act, title, bank.id)
        bank.title = title
    if "description" in fields:
        bank.description = fields["description"]
    if "subject_id" in fields:
        _check_subject(db, act, fields["subject_id"])
        bank.subject_id = fields["subject_id"]
    if fields.get("archived") is not None:
        bank.archived = fields["archived"]
    _touch_bank(bank)
    db.flush()
    return bank


def delete_bank(db: Session, act: Actor, bank_id: uuid.UUID) -> None:
    bank = get_bank(db, act, bank_id, edit=True)
    used = db.scalar(select(func.count()).where(Question.bank_id == bank.id))
    if used:
        raise AppError(409, "bank_in_use", "The bank has questions; archive it instead")
    db.query(QuestionCategory).filter(QuestionCategory.bank_id == bank.id).delete()
    db.query(QuestionImage).filter(QuestionImage.bank_id == bank.id).delete()
    db.delete(bank)
    act.audit(db, "question_bank.deleted", "question_bank", bank.id)
    db.flush()


# --- Categories -----------------------------------------------------------------------------


def add_category(db: Session, act: Actor, bank_id: uuid.UUID, name: str) -> QuestionCategory:
    bank = get_bank(db, act, bank_id, edit=True)
    name = " ".join(name.split())
    if db.scalar(
        select(QuestionCategory.id).where(
            QuestionCategory.bank_id == bank.id, QuestionCategory.name == name
        )
    ):
        raise AppError(409, "conflict", "This category exists in the bank")
    cat = QuestionCategory(
        tenant_id=bank.tenant_id, school_id=bank.school_id, bank_id=bank.id, name=name
    )
    db.add(cat)
    _touch_bank(bank)
    db.flush()
    return cat


def delete_category(db: Session, act: Actor, bank_id: uuid.UUID, category_id: uuid.UUID) -> None:
    bank = get_bank(db, act, bank_id, edit=True)
    cat = db.scalar(
        select(QuestionCategory).where(
            QuestionCategory.bank_id == bank.id, QuestionCategory.id == category_id
        )
    )
    if cat is None:
        raise not_found("category")
    # Its questions stay in the bank, without a category.
    db.execute(update(Question).where(Question.category_id == cat.id).values(category_id=None))
    db.delete(cat)
    _touch_bank(bank)
    db.flush()


def _check_category(db: Session, bank: QuestionBank, category_id: uuid.UUID | None) -> None:
    if category_id is None:
        return
    if (
        db.scalar(
            select(QuestionCategory.id).where(
                QuestionCategory.bank_id == bank.id, QuestionCategory.id == category_id
            )
        )
        is None
    ):
        raise invalid("Choose a category of this bank", "category_id")


# --- Images ---------------------------------------------------------------------------------


def add_image(
    db: Session,
    act: Actor,
    bank_id: uuid.UUID,
    f: IO[bytes],
    file_name: str | None,
    settings: Settings,
) -> QuestionImage:
    bank = get_bank(db, act, bank_id)
    if bank.archived:
        raise AppError(409, "conflict", "The bank is archived")
    up = assignments._store_file(
        settings,
        f,
        file_name,
        "image",
        f"{bank.tenant_id}/{bank.school_id}/questions/{bank.id}",
        assignments._quota(db, bank.tenant_id, settings),
    )
    img = QuestionImage(
        tenant_id=bank.tenant_id,
        school_id=bank.school_id,
        bank_id=bank.id,
        storage_key=up.key,
        file_name=up.name,
        mime_type=up.mime,
        size_bytes=up.size,
        sha256=up.sha256,
        created_by_user_id=act.user_id,
    )
    db.add(img)
    db.flush()
    return img


def check_unit(
    db: Session, school_id: uuid.UUID, subject_id: uuid.UUID | None, unit_id: uuid.UUID | None
) -> None:
    """A unit of this school, and of the subject when the bank or the class has one."""
    if unit_id is None:
        return
    row = db.execute(
        select(CurriculumUnit.id, Course.subject_id)
        .join(Course, Course.id == CurriculumUnit.course_id)
        .where(CurriculumUnit.school_id == school_id, CurriculumUnit.id == unit_id)
    ).first()
    if row is None or (subject_id is not None and row[1] != subject_id):
        raise invalid("Choose a curriculum unit of this school and subject", "unit_id")


def _check_image(db: Session, bank: QuestionBank, image_id: uuid.UUID | None) -> None:
    if image_id is None:
        return
    if (
        db.scalar(
            select(QuestionImage.id).where(
                QuestionImage.bank_id == bank.id, QuestionImage.id == image_id
            )
        )
        is None
    ):
        raise invalid("Upload the image to this bank first", "image_id")


def images_by_id(db: Session, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, FileOut]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    return {
        i.id: FileOut.model_validate(i)
        for i in db.scalars(select(QuestionImage).where(QuestionImage.id.in_(wanted))).all()
    }


# --- Questions ------------------------------------------------------------------------------


def _clean(kind: str, prompt: str, data: dict[str, object]) -> dict[str, object]:
    try:
        return q.clean_data(kind, prompt, data)
    except q.QuestionError as e:
        raise invalid(str(e), e.field) from e


def question_out(
    act: Actor, bank: QuestionBank, row: Question, images: dict[uuid.UUID, FileOut]
) -> QuestionOut:
    return QuestionOut(
        id=row.id,
        bank_id=row.bank_id,
        category_id=row.category_id,
        unit_id=row.unit_id,
        kind=row.kind,
        prompt=row.prompt,
        data=row.data,
        points=row.points,
        difficulty=row.difficulty,
        tags=list(row.tags),
        explanation=row.explanation,
        image=images.get(row.image_id) if row.image_id else None,
        archived=row.archived,
        created_by_user_id=row.created_by_user_id,
        editable=_can_edit_question(act, bank, row),
        row_version=row.row_version,
    )


def questions_filter(
    bank_id: uuid.UUID,
    *,
    category_id: uuid.UUID | None = None,
    difficulty: str | None = None,
    kind: str | None = None,
    tag: str | None = None,
    text: str | None = None,
    unit_id: uuid.UUID | None = None,
    include_archived: bool = False,
) -> list[Any]:
    conds: list[Any] = [Question.bank_id == bank_id]
    if not include_archived:
        conds.append(Question.archived.is_(False))
    if category_id is not None:
        conds.append(Question.category_id == category_id)
    if difficulty is not None:
        conds.append(Question.difficulty == difficulty)
    if unit_id is not None:
        conds.append(Question.unit_id == unit_id)
    if kind is not None:
        conds.append(Question.kind == kind)
    if tag:
        conds.append(Question.tags.contains([" ".join(tag.split())]))
    if text:
        like = f"%{text.strip()}%"
        conds.append(or_(Question.prompt.ilike(like), Question.explanation.ilike(like)))
    return conds


def list_questions(
    db: Session,
    act: Actor,
    bank_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
    **filters: Any,
) -> QuestionPage:
    bank = get_bank(db, act, bank_id)
    conds = questions_filter(bank.id, **filters)
    total = db.scalar(select(func.count()).select_from(Question).where(*conds)) or 0
    rows = db.scalars(
        select(Question)
        .where(*conds)
        .order_by(Question.created_at.desc(), Question.id)
        .limit(limit)
        .offset(offset)
    ).all()
    images = images_by_id(db, {r.image_id for r in rows})
    return QuestionPage(
        items=[question_out(act, bank, r, images) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_question(
    db: Session, act: Actor, bank_id: uuid.UUID, question_id: uuid.UUID
) -> tuple[QuestionBank, Question]:
    bank = get_bank(db, act, bank_id)
    row = db.scalar(select(Question).where(Question.bank_id == bank.id, Question.id == question_id))
    if row is None:
        raise not_found("question")
    return bank, row


def create_question(db: Session, act: Actor, bank_id: uuid.UUID, body: QuestionIn) -> Question:
    bank = get_bank(db, act, bank_id)
    if bank.archived:
        raise AppError(409, "conflict", "The bank is archived")
    _check_category(db, bank, body.category_id)
    check_unit(db, bank.school_id, bank.subject_id, body.unit_id)
    _check_image(db, bank, body.image_id)
    if body.kind == "image" and body.image_id is None:
        raise invalid("An image question needs an image", "image_id")
    row = Question(
        tenant_id=bank.tenant_id,
        school_id=bank.school_id,
        bank_id=bank.id,
        category_id=body.category_id,
        unit_id=body.unit_id,
        kind=body.kind,
        prompt=body.prompt.strip(),
        data=_clean(body.kind, body.prompt, body.data),
        points=body.points,
        difficulty=body.difficulty,
        tags=body.tags,
        explanation=body.explanation,
        image_id=body.image_id,
        created_by_user_id=act.user_id,
    )
    db.add(row)
    db.flush()
    return row


def update_question(
    db: Session, act: Actor, bank_id: uuid.UUID, question_id: uuid.UUID, body: QuestionUpdate
) -> tuple[QuestionBank, Question]:
    bank, row = get_question(db, act, bank_id, question_id)
    if not _can_edit_question(act, bank, row):
        raise forbidden()
    if body.row_version is not None and body.row_version != row.row_version:
        raise grading.stale()
    fields = body.model_dump(exclude_unset=True, exclude={"row_version"})
    for name in ("kind", "prompt", "points", "difficulty", "tags", "archived"):
        if fields.get(name) is not None:
            setattr(row, name, fields[name].strip() if name == "prompt" else fields[name])
    if "explanation" in fields:
        row.explanation = fields["explanation"]
    if "category_id" in fields:
        _check_category(db, bank, fields["category_id"])
        row.category_id = fields["category_id"]
    if "unit_id" in fields:
        check_unit(db, bank.school_id, bank.subject_id, fields["unit_id"])
        row.unit_id = fields["unit_id"]
    if "image_id" in fields:
        _check_image(db, bank, fields["image_id"])
        row.image_id = fields["image_id"]
    if row.kind == "image" and row.image_id is None:
        raise invalid("An image question needs an image", "image_id")
    # The key is always re-checked against the (possibly new) kind and prompt.
    row.data = _clean(row.kind, row.prompt, fields["data"] if fields.get("data") else row.data)
    row.updated_at = _now()
    row.row_version += 1
    db.flush()
    return bank, row


def delete_question(db: Session, act: Actor, bank_id: uuid.UUID, question_id: uuid.UUID) -> None:
    bank, row = get_question(db, act, bank_id, question_id)
    if not _can_edit_question(act, bank, row):
        raise forbidden()
    # Exams keep their own copy; they only forget where it came from.
    db.execute(
        update(ExamQuestion).where(ExamQuestion.question_id == row.id).values(question_id=None)
    )
    db.delete(row)
    act.audit(db, "question.deleted", "question", row.id)
    db.flush()
