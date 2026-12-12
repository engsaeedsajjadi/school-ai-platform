import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from school_api.modules.grading.schemas import CriterionOut, CriterionScoreIn, GradeOut, ScoreOut

AssignmentKind = Literal["individual", "group"]
Audience = Literal["class", "selected"]
AssignmentStatus = Literal["draft", "published", "closed"]
# "not_submitted" is not a stored state: nothing has been sent yet.
WorkStatus = Literal["not_submitted", "submitted", "returned", "graded"]

MAX_TEXT = 50_000
MAX_STUDENTS = 200
MAX_GROUPS = 100


class Person(BaseModel):
    user_id: uuid.UUID
    display_name: str


class StudentIn(BaseModel):
    student_user_id: uuid.UUID
    # Shown only to this student.
    note: str | None = Field(default=None, max_length=2000)


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    student_user_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_STUDENTS)


def _late_ok(due: datetime | None, accept_late: bool | None, late_until: datetime | None) -> None:
    if late_until is not None and due is not None and late_until <= due:
        raise ValueError("late_until must be after due_at")
    if late_until is not None and accept_late is False:
        raise ValueError("late_until needs accept_late")


class AssignmentCreate(BaseModel):
    teacher_assignment_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=MAX_TEXT)
    kind: AssignmentKind = "individual"
    audience: Audience = "class"
    due_at: datetime
    accept_late: bool = False
    late_until: datetime | None = None
    # With a rubric the maximum is the rubric's total.
    max_score: Decimal | None = Field(default=None, gt=0, le=1000, max_digits=7, decimal_places=2)
    rubric_id: uuid.UUID | None = None
    # The curriculum unit (سرفصل) the work practises; feeds adaptive learning (phase 10).
    unit_id: uuid.UUID | None = None
    students: list[StudentIn] = Field(default_factory=list, max_length=MAX_STUDENTS)
    groups: list[GroupIn] = Field(default_factory=list, max_length=MAX_GROUPS)

    @model_validator(mode="after")
    def _check(self) -> "AssignmentCreate":
        _late_ok(self.due_at, self.accept_late, self.late_until)
        if self.max_score is None and self.rubric_id is None:
            raise ValueError("give max_score or a rubric")
        if self.kind == "individual" and self.groups:
            raise ValueError("only a group assignment has groups")
        return self


class AssignmentUpdate(BaseModel):
    """Only the fields sent change. Send null to clear an optional field."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    instructions: str | None = Field(default=None, max_length=MAX_TEXT)
    audience: Audience | None = None
    due_at: datetime | None = None
    accept_late: bool | None = None
    late_until: datetime | None = None
    max_score: Decimal | None = Field(default=None, gt=0, le=1000, max_digits=7, decimal_places=2)
    rubric_id: uuid.UUID | None = None
    unit_id: uuid.UUID | None = None
    students: list[StudentIn] | None = Field(default=None, max_length=MAX_STUDENTS)
    groups: list[GroupIn] | None = Field(default=None, max_length=MAX_GROUPS)
    row_version: int | None = None

    @model_validator(mode="after")
    def _check(self) -> "AssignmentUpdate":
        _late_ok(self.due_at, self.accept_late, self.late_until)
        return self


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_name: str
    mime_type: str
    size_bytes: int


class StudentOut(BaseModel):
    student_user_id: uuid.UUID
    display_name: str
    note: str | None


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    members: list[Person]


class Counts(BaseModel):
    recipients: int
    submitted: int
    late: int
    missing: int
    graded: int


class AssignmentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    teacher_assignment_id: uuid.UUID
    classroom_id: uuid.UUID
    classroom_name: str
    subject_id: uuid.UUID
    subject_name: str
    teacher_user_id: uuid.UUID
    teacher_name: str
    title: str
    instructions: str | None
    kind: AssignmentKind
    audience: Audience
    status: AssignmentStatus
    due_at: datetime
    accept_late: bool
    late_until: datetime | None
    max_score: ScoreOut
    rubric_id: uuid.UUID | None
    unit_id: uuid.UUID | None
    published_at: datetime | None
    created_by_user_id: uuid.UUID | None
    attachments: list[FileOut]
    students: list[StudentOut]
    groups: list[GroupOut]
    counts: Counts
    row_version: int


class VersionOut(BaseModel):
    id: uuid.UUID
    version: int
    body: str | None
    submitted_by_user_id: uuid.UUID
    submitted_by_name: str
    created_at: datetime
    late: bool
    files: list[FileOut]


class WorkRow(BaseModel):
    """One recipient (a student, or a group) of an assignment and where their work stands."""

    submission_id: uuid.UUID | None
    student_user_id: uuid.UUID | None
    group_id: uuid.UUID | None
    name: str
    members: list[Person]
    status: WorkStatus
    late: bool
    versions: int
    last_submitted_at: datetime | None
    score: ScoreOut | None


class SubmissionOut(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    student_user_id: uuid.UUID | None
    group_id: uuid.UUID | None
    name: str
    members: list[Person]
    status: WorkStatus
    late: bool
    current_version: int
    first_submitted_at: datetime
    last_submitted_at: datetime
    returned_note: str | None
    returned_at: datetime | None
    resubmit_until: datetime | None
    versions: list[VersionOut]
    grades: list[GradeOut]
    row_version: int


class ReturnIn(BaseModel):
    note: str = Field(min_length=1, max_length=5000)
    # Until when the learner may send a corrected version; empty: until it is graded.
    resubmit_until: datetime | None = None
    row_version: int | None = None


class GradeIn(BaseModel):
    """A score, or a rubric's criterion points (the score is then their sum)."""

    score: Decimal | None = Field(default=None, ge=0, le=1000, max_digits=7, decimal_places=2)
    criteria: list[CriterionScoreIn] = Field(default_factory=list, max_length=30)
    feedback: str | None = Field(default=None, max_length=MAX_TEXT)
    # Required when an existing grade changes; kept in the grade's history.
    reason: str | None = Field(default=None, min_length=3, max_length=2000)
    row_version: int | None = None


class ReportRow(BaseModel):
    id: uuid.UUID
    title: str
    classroom_name: str
    subject_name: str
    teacher_name: str
    status: AssignmentStatus
    due_at: datetime
    counts: Counts


class MyAssignmentRow(BaseModel):
    id: uuid.UUID
    title: str
    classroom_name: str
    subject_name: str
    teacher_name: str
    kind: AssignmentKind
    status: AssignmentStatus
    due_at: datetime
    accept_late: bool
    late_until: datetime | None
    max_score: ScoreOut
    work_status: WorkStatus
    late: bool
    score: ScoreOut | None
    can_submit: bool


class MyGroup(BaseModel):
    id: uuid.UUID
    name: str
    members: list[Person]


class MySubmission(BaseModel):
    id: uuid.UUID
    status: WorkStatus
    late: bool
    returned_note: str | None
    returned_at: datetime | None
    resubmit_until: datetime | None
    versions: list[VersionOut]
    row_version: int


class MyAssignmentOut(MyAssignmentRow):
    instructions: str | None
    note: str | None
    attachments: list[FileOut]
    rubric: list[CriterionOut]
    group: MyGroup | None
    submission: MySubmission | None
    grade: GradeOut | None
    submit_until: datetime | None


class FileLinkIn(BaseModel):
    kind: Literal["attachment", "submission"]


class FileLink(BaseModel):
    url: str
    expires_at: datetime
    file: FileOut
