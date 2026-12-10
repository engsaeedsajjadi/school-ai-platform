import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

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


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: str
    status: str


class MemberPage(BaseModel):
    items: list[MemberOut]
    total: int
    limit: int
    offset: int
