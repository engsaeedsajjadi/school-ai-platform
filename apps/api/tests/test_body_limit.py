"""The request body ceiling (core/body_limit.py): no unauthenticated memory exhaustion."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from school_api.core.body_limit import MIB, multipart_limit
from school_api.core.config import get_settings
from school_api.main import create_app

LOGIN = "/api/v1/auth/login"


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("SCHOOL_API_MAX_BODY_KB", "64")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as c:
            yield c
    finally:
        get_settings.cache_clear()


def test_a_declared_oversized_json_body_is_refused_before_it_is_read(small: TestClient) -> None:
    big = b'{"email": "a@example.com", "password": "' + b"x" * (65 * 1024) + b'"}'
    r = small.post(LOGIN, content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    body = r.json()["error"]
    assert body["code"] == "payload_too_large"
    assert body["details"]["max_bytes"] == 64 * 1024
    # The outer middleware still runs: correlation id and security headers on the 413.
    assert body["correlation_id"] == r.headers["x-correlation-id"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_a_streamed_body_without_a_length_is_cut_off(small: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        yield b'{"email": "a@example.com", "password": "'
        for _ in range(100):
            yield b"x" * 1024
        yield b'"}'

    r = small.post(LOGIN, content=chunks(), headers={"Content-Type": "application/json"})
    # Refused either by the limiter itself (413) or by FastAPI, which turns the aborted read
    # into a 400; never read whole and never accepted.
    assert r.status_code in (400, 413)


def test_a_body_under_the_ceiling_still_reaches_the_route(small: TestClient) -> None:
    r = small.post(LOGIN, json={"email": "nobody@example.com", "password": "wrong-password-1"})
    assert r.status_code == 401


def test_an_invalid_content_length_is_refused(small: TestClient) -> None:
    r = small.post(
        LOGIN, content=b"{}", headers={"Content-Type": "application/json", "Content-Length": "x"}
    )
    assert r.status_code in (400, 413)


def test_uploads_get_the_upload_ceiling_not_the_json_one(small: TestClient) -> None:
    settings = get_settings()
    assert multipart_limit(settings) >= settings.content_max_upload_mb * MIB
    # A 100 KiB multipart body is over the 64 KiB JSON ceiling but well under the upload one:
    # it reaches routing (401 without a login) instead of a 413.
    r = small.post(
        "/api/v1/tenants/00000000-0000-0000-0000-000000000000/imports",
        files={"file": ("a.xlsx", b"x" * (100 * 1024), "application/octet-stream")},
    )
    assert r.status_code != 413
