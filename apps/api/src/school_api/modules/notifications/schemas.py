import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from school_api.modules.notifications.models import CATEGORIES, CHANNELS, LOCALES

Category = Literal[CATEGORIES]  # type: ignore[valid-type]
Channel = Literal[CHANNELS]  # type: ignore[valid-type]
PrefChannel = Literal[(*CHANNELS, "in_app")]  # type: ignore[valid-type]
Locale = Literal[LOCALES]  # type: ignore[valid-type]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeliveryState(BaseModel):
    channel: str
    status: str
    sent_at: datetime | None


class NotificationOut(BaseModel):
    id: uuid.UUID
    category: str
    title: str
    body: str
    link: str | None
    created_at: datetime
    read_at: datetime | None
    deliveries: list[DeliveryState]


class UnreadCount(BaseModel):
    count: int


class MarkReadIn(_In):
    # None marks every unread notification as read.
    ids: list[uuid.UUID] | None = Field(default=None, max_length=500)


class MarkReadOut(BaseModel):
    updated: int


class PreferenceRow(BaseModel):
    category: str
    channel: str
    enabled: bool
    default: bool
    # False when the platform has no provider for the channel; the switch is still saved.
    available: bool


class PreferenceIn(_In):
    category: Category
    channel: PrefChannel
    enabled: bool


class PreferencesIn(_In):
    items: list[PreferenceIn] = Field(min_length=1, max_length=200)


class PushConfig(BaseModel):
    enabled: bool
    vapid_public_key: str | None
    # Native push for the mobile app (FCM, ADR-0023).
    native_enabled: bool = False


class PushKeys(_In):
    p256dh: Annotated[str, StringConstraints(min_length=80, max_length=100)]
    auth: Annotated[str, StringConstraints(min_length=16, max_length=32)]


class PushSubscribeIn(_In):
    endpoint: Annotated[str, StringConstraints(min_length=10, max_length=2000)]
    keys: PushKeys
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class PushSubscriptionOut(BaseModel):
    """The endpoint is a capability URL and is never shown back."""

    id: uuid.UUID
    label: str
    created_at: datetime
    last_success_at: datetime | None


class PushDeviceIn(_In):
    platform: Literal["android", "ios"]
    token: Annotated[str, StringConstraints(min_length=20, max_length=4096)]
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    app_version: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = ""


class PushDeviceOut(BaseModel):
    """The device token is a capability and is never shown back."""

    id: uuid.UUID
    platform: str
    label: str
    app_version: str
    created_at: datetime
    last_success_at: datetime | None


class BroadcastCreate(_In):
    audience: Literal["school", "grade_level", "classroom", "teacher_assignment"]
    target_id: uuid.UUID | None = None
    to_students: bool = True
    to_guardians: bool = False
    to_teachers: bool = False
    urgent: bool = False
    title: Title
    body: Body
    scheduled_at: datetime | None = None


class BroadcastOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    sender_user_id: uuid.UUID
    audience: str
    target_id: uuid.UUID | None
    to_students: bool
    to_guardians: bool
    to_teachers: bool
    urgent: bool
    title: str
    body: str
    scheduled_at: datetime
    status: str
    sent_at: datetime | None
    recipient_count: int
    created_at: datetime


class TemplateIn(_In):
    title: Title
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class TemplateRow(BaseModel):
    category: str
    locale: str
    title: str
    body: str
    custom: bool
    placeholders: list[str]
    updated_at: datetime | None


class FailedDelivery(BaseModel):
    id: uuid.UUID
    notification_id: uuid.UUID
    category: str
    title: str
    user_id: uuid.UUID
    display_name: str
    channel: str
    attempts: int
    error_code: str | None
    created_at: datetime
    updated_at: datetime | None


class DeliveryOut(BaseModel):
    id: uuid.UUID
    channel: str
    status: str
    attempts: int
