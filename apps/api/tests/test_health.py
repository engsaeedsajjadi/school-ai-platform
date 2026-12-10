from fastapi.testclient import TestClient


def test_liveness(client: TestClient) -> None:
    r = client.get("/api/v1/platform/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_readiness_checks_database_and_redis(client: TestClient) -> None:
    r = client.get("/api/v1/platform/health/ready")
    assert r.status_code == 200
    assert r.json() == {
        "status": "ready",
        "version": "0.1.0",
        "checks": {"database": "ok", "redis": "ok"},
    }


def test_readiness_reports_redis_down(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from redis import Redis

    from school_api.modules.platform import router

    monkeypatch.setattr(
        router,
        "get_redis",
        lambda: Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2),
    )
    r = client.get("/api/v1/platform/health/ready")
    assert r.status_code == 503
    assert r.json()["checks"] == {"database": "ok", "redis": "fail"}


def test_correlation_id_and_security_headers(client: TestClient) -> None:
    r = client.get("/api/v1/platform/health/live", headers={"X-Correlation-Id": "abc12345-test"})
    assert r.headers["x-correlation-id"] == "abc12345-test"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"


def test_invalid_correlation_id_is_replaced(client: TestClient) -> None:
    r = client.get("/api/v1/platform/health/live", headers={"X-Correlation-Id": "bad id\n<x>"})
    assert r.headers["x-correlation-id"] != "bad id\n<x>"
    assert len(r.headers["x-correlation-id"]) == 32


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    body = r.json()["error"]
    assert body["code"] == "not_found"
    assert body["correlation_id"] == r.headers["x-correlation-id"]
