import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
Room = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
# 24-hour wall-clock time of the school, "HH:MM". 24:00 is allowed as an end time.
Clock = Annotated[str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$|^24:00$")]
Weekday = Annotated[int, Field(ge=0, le=6, description="0 = شنبه (Saturday) ... 6 = جمعه")]
ScheduleStatus = Literal["draft", "active", "archived"]
HolidayKind = Literal["official", "school"]


def to_minutes(clock: str) -> int:
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def to_clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


# --- Schedules ------------------------------------------------------------------------------


class ScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_year_id: uuid.UUID
    term_id: uuid.UUID | None = None
    name: Name


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    status: ScheduleStatus | None = None


class ScheduleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    school_id: uuid.UUID
    academic_year_id: uuid.UUID
    term_id: uuid.UUID | None
    name: str
    status: str


class EntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    teacher_assignment_id: uuid.UUID
    weekday: Weekday
    starts_at: Clock
    ends_at: Clock
    room: Room | None = None

    @model_validator(mode="after")
    def _ordered(self) -> "EntryCreate":
        if to_minutes(self.ends_at) <= to_minutes(self.starts_at):
            raise ValueError("ends_at must be after starts_at")
        return self


class EntryOut(BaseModel):
    id: uuid.UUID
    schedule_id: uuid.UUID
    teacher_assignment_id: uuid.UUID
    weekday: int
    starts_at: str
    ends_at: str
    room: str | None
    classroom_id: uuid.UUID
    classroom_name: str
    subject_id: uuid.UUID
    subject_name: str
    teacher_user_id: uuid.UUID
    teacher_name: str


class Conflict(BaseModel):
    """Why a slot was refused: the existing entry it collides with, and on what."""

    kind: Literal["classroom", "teacher", "room"]
    entry: EntryOut


class MyTimetableEntry(EntryOut):
    role: Literal["teacher", "student"]
    school_id: uuid.UUID
    schedule_name: str


# --- Holidays -------------------------------------------------------------------------------


class HolidayCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    kind: HolidayKind = "school"
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def _span(self) -> "HolidayCreate":
        if self.ends_on < self.starts_on:
            raise ValueError("ends_on must not be before starts_on")
        if (self.ends_on - self.starts_on).days >= 62:
            raise ValueError("a holiday spans at most 62 days")
        return self


class HolidayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    school_id: uuid.UUID | None
    name: str
    kind: str
    starts_on: date
    ends_on: date


# --- Calendar -------------------------------------------------------------------------------


class CalendarDay(BaseModel):
    date: date
    weekday: int
    weekend: bool
    holidays: list[str]
    term_name: str | None
    # A school day: inside a term, not a weekend, not a holiday.
    school_day: bool


# --- Courses and curriculum -----------------------------------------------------------------


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    academic_year_id: uuid.UUID
    subject_id: uuid.UUID
    grade_level_id: uuid.UUID
    title: Title
    description: LongText | None = None


class CourseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title | None = None
    description: LongText | None = None


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    school_id: uuid.UUID
    academic_year_id: uuid.UUID
    subject_id: uuid.UUID
    grade_level_id: uuid.UUID
    title: str
    description: str | None


class UnitCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title
    objectives: LongText | None = None
    planned_sessions: Annotated[int, Field(ge=1, le=200)] | None = None


class UnitUpdate(UnitCreate):
    title: Title | None = None  # type: ignore[assignment]


class UnitOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=200)]


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    course_id: uuid.UUID
    position: int
    title: str
    objectives: str | None
    planned_sessions: int | None
