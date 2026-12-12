import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from school_api.core.security import MIN_PASSWORD_LENGTH

Email = Annotated[EmailStr, Field(max_length=320)]
Locale = Literal["fa", "en"]
Theme = Literal["system", "light", "dark"]


ClientKind = Literal["web", "native"]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    # "native": the mobile or desktop app. The refresh token comes back in the body (for the
    # OS keystore) instead of a cookie, and refreshes only at /auth/native/refresh.
    client: ClientKind = "web"


class MembershipOut(BaseModel):
    tenant_id: uuid.UUID
    tenant_name: str
    tenant_slug: str
    role: str
    school_id: uuid.UUID | None


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    phone: str | None
    platform_role: str | None
    permissions: list[str]
    memberships: list[MembershipOut]
    mfa_enabled: bool
    must_change_password: bool
    locale: Locale
    theme: Theme


class UserUpdate(BaseModel):
    """Self-service: the name shown to others and the mobile number (null removes it)."""

    model_config = ConfigDict(extra="forbid")
    display_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
        | None
    ) = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] | None = None
    locale: Locale | None = None
    theme: Theme | None = None


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    new_password: Annotated[str, StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=1024)]


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email


class PasswordResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: Annotated[str, StringConstraints(min_length=20, max_length=200)]
    new_password: Annotated[str, StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=1024)]


class PasswordResetAccepted(BaseModel):
    """The same answer whether or not the address has an account."""

    status: Literal["sent_if_registered"] = "sent_if_registered"
    expires_in_minutes: int


class PasswordResetDone(BaseModel):
    status: Literal["password_set"] = "password_set"
    mfa_required: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105  # OAuth token type, not a secret
    expires_in: int
    user: UserOut
    # Native clients only; web clients get it as an httpOnly cookie.
    refresh_token: str | None = None
    refresh_expires_in: int | None = None


class NativeRefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: Annotated[str, StringConstraints(min_length=1, max_length=512)]


class MfaChallenge(BaseModel):
    """Password was right; a TOTP code is still needed. No session exists yet."""

    mfa_required: bool = True
    mfa_token: str
    expires_in: int


class MfaVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mfa_token: Annotated[str, StringConstraints(min_length=1, max_length=2048)]
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]
    client: ClientKind = "web"


class TotpConfirm(BaseModel):
    """Changing a factor needs fresh proof of both: the account password and a current code.
    A stolen session alone cannot enrol an attacker's authenticator or remove the user's."""

    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]
    password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class TotpSetup(BaseModel):
    secret: str
    otpauth_uri: str
