"""What a plan can limit and switch on (ADR-0024). Values live in `plans`, never here.

A limit is a non-negative integer or null (unlimited). A key missing from a plan's limits is
unlimited too, so a new key added later never locks existing tenants out.
"""

from typing import Any

# key -> what it counts (shown in the panels and in the 402 answer)
LIMIT_KEYS: dict[str, str] = {
    "students": "active student memberships",
    "teachers": "active teacher memberships",
    "schools": "schools",
    "classrooms": "classes",
    "exams": "exams",
    "storage_mb": "stored files, in megabytes",
    "ai_tokens_monthly": "AI tokens this calendar month (UTC)",
    "live_sessions_monthly": "live classes scheduled this calendar month (UTC)",
    "data_retention_days": "days class recordings and AI usage history are kept",
}
# Limits that are a quota on something being created; data_retention_days is a setting.
COUNTED_KEYS = tuple(k for k in LIMIT_KEYS if k != "data_retention_days")

FEATURE_KEYS: dict[str, str] = {
    "live_classroom": "live classes",
    "live_recording": "recording live classes",
    "ai_assistant": "the AI tutor and teacher assistant",
    "advanced_reports": "school, region and organization reports, and learning insights",
    "parent_portal": "the guardian portal",
}

MAX_LIMIT = 10**12


def validate_limits(value: Any) -> dict[str, int | None]:
    if not isinstance(value, dict):
        raise ValueError("limits must be an object")
    out: dict[str, int | None] = {}
    for k, v in value.items():
        if k not in LIMIT_KEYS:
            raise ValueError(f"unknown limit: {k}")
        if v is None:
            out[k] = None
            continue
        if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > MAX_LIMIT:
            raise ValueError(f"limit {k} must be a whole number from 0 or null")
        out[k] = v
    return out


def validate_features(value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(f, str) for f in value):
        raise ValueError("features must be a list of names")
    unknown = sorted(set(value) - set(FEATURE_KEYS))
    if unknown:
        raise ValueError(f"unknown features: {', '.join(unknown)}")
    return sorted(set(value))
