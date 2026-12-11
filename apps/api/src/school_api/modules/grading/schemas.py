import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# Scores always go out with two decimals ("17.50"), however they were stored or given.
ScoreOut = Annotated[Decimal, PlainSerializer(lambda d: f"{d:.2f}", return_type=str)]

MAX_CRITERIA = 30


class CriterionIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    max_points: Decimal = Field(gt=0, le=1000, max_digits=7, decimal_places=2)


class RubricCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=MAX_CRITERIA)


class RubricUpdate(BaseModel):
    """Criteria can change only while no grade uses the rubric."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    criteria: list[CriterionIn] | None = Field(default=None, min_length=1, max_length=MAX_CRITERIA)
    archived: bool | None = None
    row_version: int | None = None


class CriterionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    title: str
    description: str | None
    max_points: ScoreOut


class RubricOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    title: str
    description: str | None
    archived: bool
    created_by_user_id: uuid.UUID | None
    in_use: bool
    max_points: ScoreOut
    criteria: list[CriterionOut]
    row_version: int


class CriterionScoreIn(BaseModel):
    criterion_id: uuid.UUID
    points: Decimal = Field(ge=0, le=1000, max_digits=7, decimal_places=2)
    comment: str | None = Field(default=None, max_length=2000)


class CriterionScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    criterion_id: uuid.UUID
    points: ScoreOut
    comment: str | None


class GradeOut(BaseModel):
    id: uuid.UUID
    student_user_id: uuid.UUID
    score: ScoreOut
    max_score: ScoreOut
    feedback: str | None
    graded_by_user_id: uuid.UUID
    graded_at: datetime
    criteria: list[CriterionScoreOut]
    row_version: int


class GradeEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    grade_id: uuid.UUID
    changed_by_user_id: uuid.UUID
    created_at: datetime
    old_score: ScoreOut | None
    new_score: ScoreOut
    old_feedback: str | None
    new_feedback: str | None
    reason: str | None
