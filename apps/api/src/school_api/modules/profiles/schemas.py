import uuid
from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

Code = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=32, pattern=r"^[0-9A-Za-z۰-۹\-/]+$"
    ),
]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class StudentProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_number: Code | None = None
    birth_date: date | None = None


class TeacherProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_number: Code | None = None
    specialty: Text200 | None = None
    qualification: Text200 | None = None


class StudentProfileOut(BaseModel):
    student_number: str | None
    birth_date: date | None


class TeacherProfileOut(BaseModel):
    employee_number: str | None
    specialty: str | None
    qualification: str | None


class PersonProfile(BaseModel):
    user_id: uuid.UUID
    display_name: str
    email: str
    phone: str | None
    roles: list[str]
    # Present when the person holds that role here (null = no profile saved yet).
    student: StudentProfileOut | None
    teacher: TeacherProfileOut | None
    can_edit: bool
