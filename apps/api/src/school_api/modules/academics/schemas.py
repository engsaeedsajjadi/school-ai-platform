import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from school_api.modules.academics.models import CODE_PATTERN

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, pattern=CODE_PATTERN)]


class _Dated(BaseModel):
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def _ordered(self) -> "_Dated":
        if self.ends_on <= self.starts_on:
            raise ValueError("ends_on must be after starts_on")
        return self


class AcademicYearCreate(_Dated):
    model_config = ConfigDict(extra="forbid")
    name: Name


class AcademicYearOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    school_id: uuid.UUID
    name: str
    starts_on: date
    ends_on: date
    status: str


class TermCreate(_Dated):
    model_config = ConfigDict(extra="forbid")
    name: Name


class TermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    academic_year_id: uuid.UUID
    name: str
    starts_on: date
    ends_on: date


class GradeLevelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    level: Annotated[int, Field(ge=1, le=12)]


class GradeLevelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    level: int


class FieldCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    code: Code


class FieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    code: str


class SubjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    code: Code
    grade_level_id: uuid.UUID | None = None


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    code: str
    grade_level_id: uuid.UUID | None


class ClassroomCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_year_id: uuid.UUID
    grade_level_id: uuid.UUID
    field_id: uuid.UUID | None = None
    name: Name
    capacity: Annotated[int, Field(ge=1, le=200)] = 35


class ClassroomOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    academic_year_id: uuid.UUID
    grade_level_id: uuid.UUID
    field_id: uuid.UUID | None
    name: str
    capacity: int
    status: str
    enrolled: int


class EnrollmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_user_id: uuid.UUID


class EnrollmentTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    classroom_id: uuid.UUID


class EnrollmentOut(BaseModel):
    """Roster row: only what staff need to identify the student in this class."""

    id: uuid.UUID
    classroom_id: uuid.UUID
    student_user_id: uuid.UUID
    student_name: str
    status: str
    created_at: datetime
    ended_at: datetime | None


class TeacherAssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    classroom_id: uuid.UUID
    subject_id: uuid.UUID
    teacher_user_id: uuid.UUID


class TeacherAssignmentOut(BaseModel):
    id: uuid.UUID
    classroom_id: uuid.UUID
    classroom_name: str
    subject_id: uuid.UUID
    subject_name: str
    teacher_user_id: uuid.UUID
    teacher_name: str


class MyClassOut(BaseModel):
    """A class the caller teaches (with subject) or attends (subject = None)."""

    role: Literal["teacher", "student"]
    school_id: uuid.UUID
    classroom_id: uuid.UUID
    classroom_name: str
    academic_year_name: str
    subject_id: uuid.UUID | None
    subject_name: str | None
