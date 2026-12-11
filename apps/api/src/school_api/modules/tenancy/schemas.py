import uuid
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from school_api.core.security import MIN_PASSWORD_LENGTH
from school_api.modules.tenancy.models import SLUG_PATTERN

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class TenantBootstrapRequest(BaseModel):
    """Create organization + tenant + its first owner in one transaction."""

    model_config = ConfigDict(extra="forbid")
    organization_name: Name
    tenant_name: Name
    tenant_slug: Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
    owner_email: Annotated[EmailStr, Field(max_length=320)]
    owner_display_name: Name
    # Required only when the owner is a new user; ignored (never overwritten) otherwise.
    owner_initial_password: Annotated[
        str | None, Field(default=None, min_length=MIN_PASSWORD_LENGTH, max_length=1024)
    ] = None


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    status: str
    created_at: datetime


class TenantBootstrapResponse(BaseModel):
    tenant: TenantOut
    owner_user_id: uuid.UUID
    owner_created: bool


class TenantPage(BaseModel):
    items: list[TenantOut]
    total: int
    limit: int
    offset: int


# --- Phase C ------------------------------------------------------------------------------

Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
TenantRole = Literal[
    "organization_owner",
    "organization_admin",
    "school_admin",
    "principal",
    "academic_deputy",
    "regional_admin",
    "teacher",
    "student",
    "parent_guardian",
    "counselor",
    "content_manager",
    "auditor",
]


class TenantAccessOut(BaseModel):
    """What the caller may do in this tenant; the UI uses it only to decide what to show."""

    tenant: "TenantOut"
    roles: list[str]
    permissions: list[str]
    school_ids: list[uuid.UUID]
    region_ids: list[uuid.UUID]
    # Schools where the caller may add or change members; null = every school in the tenant.
    # Derived from the effective permission scope, not from which memberships carry a school.
    member_school_ids: list[uuid.UUID] | None
    via_support_grant: bool


class SchoolCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name
    code: Slug
    region_id: uuid.UUID | None = None
    timezone: Annotated[str, StringConstraints(min_length=3, max_length=64)] = "Asia/Tehran"

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        if v not in available_timezones():
            raise ValueError("unknown IANA time zone")
        return v


class SchoolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    region_id: uuid.UUID | None
    name: str
    code: str
    timezone: str
    status: str
    created_at: datetime


class MemberCreate(BaseModel):
    """Add a person to the tenant. Creates the user if the email is new."""

    model_config = ConfigDict(extra="forbid")
    email: Annotated[EmailStr, Field(max_length=320)]
    display_name: Name
    role: TenantRole
    school_id: uuid.UUID | None = None
    region_id: uuid.UUID | None = None
    initial_password: Annotated[
        str | None, Field(default=None, min_length=MIN_PASSWORD_LENGTH, max_length=1024)
    ] = None


class MemberStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "suspended"]


class MemberOut(BaseModel):
    membership_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    display_name: str
    role: str
    school_id: uuid.UUID | None
    region_id: uuid.UUID | None
    status: str


class MemberPage(BaseModel):
    items: list[MemberOut]
    total: int
    limit: int
    offset: int


class MemberCreated(BaseModel):
    member: MemberOut
    user_created: bool


class GuardianRelationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    guardian_user_id: uuid.UUID
    student_user_id: uuid.UUID
    relationship: Literal["mother", "father", "legal_guardian", "other"]


class GuardianRelationOut(BaseModel):
    id: uuid.UUID
    guardian_user_id: uuid.UUID
    guardian_name: str
    student_user_id: uuid.UUID
    student_name: str
    relationship: str
    status: Literal["pending", "active", "revoked"]
    created_at: datetime
    verified_at: datetime | None
    verification_method: str | None


VerificationMethod = Literal["in_person_documents", "school_records", "official_letter"]
ConsentType = Literal["data_processing", "class_recording", "ai_tutoring", "media_publication"]


class GuardianRelationVerify(BaseModel):
    """Staff confirm the relation after checking evidence; how is recorded, not the documents."""

    model_config = ConfigDict(extra="forbid")
    method: VerificationMethod
    note: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ] = None


class ConsentDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent_type: ConsentType
    decision: Literal["granted", "withdrawn"]
    # The policy version the guardian was shown; a stale page cannot record consent.
    policy_version: Annotated[str, StringConstraints(min_length=1, max_length=32)]


class ConsentStateOut(BaseModel):
    consent_type: ConsentType
    # "none": no guardian has decided yet; features treat it like withdrawn.
    state: Literal["granted", "withdrawn", "none"]
    decided_at: datetime | None
    decided_by_me: bool


class ChildConsentsOut(BaseModel):
    student_user_id: uuid.UUID
    policy_version: str
    consents: list[ConsentStateOut]


class ConsentRecordOut(BaseModel):
    id: uuid.UUID
    student_user_id: uuid.UUID
    student_name: str
    guardian_user_id: uuid.UUID
    guardian_name: str
    consent_type: ConsentType
    decision: Literal["granted", "withdrawn"]
    policy_version: str
    created_at: datetime


class ChildOut(BaseModel):
    """What a guardian sees about a child at this stage: identity and school only."""

    student_user_id: uuid.UUID
    display_name: str
    relationship: str
    school_ids: list[uuid.UUID]


class SupportGrantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    support_user_email: Annotated[EmailStr, Field(max_length=320)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)]
    duration_hours: Annotated[int, Field(ge=1, le=720)]


class SupportGrantOut(BaseModel):
    id: uuid.UUID
    support_user_id: uuid.UUID
    support_user_email: str
    reason: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    active: bool


# --- Phase 3: regions ---------------------------------------------------------------------


class RegionCreate(BaseModel):
    """Province > region > district. The parent's kind must be the one above `kind`."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["province", "region", "district"]
    name: Name
    code: Slug
    parent_id: uuid.UUID | None = None


class RegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: str
    name: str
    code: str
    created_at: datetime


class SchoolRegionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region_id: uuid.UUID | None
