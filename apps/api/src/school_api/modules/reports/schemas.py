import uuid
from datetime import datetime

from pydantic import BaseModel


class Counts(BaseModel):
    """Aggregates only: no names, no identifiers of people."""

    students: int = 0
    teachers: int = 0
    classrooms: int = 0
    enrollments: int = 0
    unenrolled_students: int = 0
    classrooms_without_teacher: int = 0
    guardians_verified: int = 0
    guardians_pending: int = 0

    def add(self, other: "Counts") -> None:
        for name in type(self).model_fields:
            setattr(self, name, getattr(self, name) + getattr(other, name))


class SchoolReport(BaseModel):
    school_id: uuid.UUID
    name: str
    code: str
    region_id: uuid.UUID | None
    has_active_year: bool
    counts: Counts


class RegionReport(BaseModel):
    region_id: uuid.UUID
    name: str
    kind: str
    parent_id: uuid.UUID | None
    school_count: int
    counts: Counts


class Overview(BaseModel):
    generated_at: datetime
    # True when the caller sees the whole tenant; otherwise totals cover their schools only.
    tenant_wide: bool
    totals: Counts
    regions: list[RegionReport]
    schools: list[SchoolReport]
