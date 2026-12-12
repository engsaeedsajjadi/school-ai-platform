import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$", to_lower=True)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class BrandingIn(BaseModel):
    """Only the fields sent change; null clears a field (the organization's value shows)."""

    model_config = ConfigDict(extra="forbid")
    display_name: Name | None = None
    primary_color: Color | None = None


class BrandingRow(BaseModel):
    """What this level (organization or one school) sets itself."""

    display_name: str | None
    primary_color: str | None
    logo_url: str | None


class BrandingOut(BaseModel):
    """What members see: the school's own values, else the organization's, else defaults."""

    tenant_id: uuid.UUID
    school_id: uuid.UUID | None
    display_name: str
    primary_color: str | None
    on_primary: str | None = Field(description="Text color on the primary color")
    logo_url: str | None
    own: BrandingRow  # this level's own values, for the editor
