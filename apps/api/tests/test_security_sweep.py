"""Phase 13 security sweep: every route the API serves, called the way an attacker would.

New routes are covered automatically. A route that is meant to answer without a login must be
named in PUBLIC below, so making something public is always a reviewed change.
"""

import re
import uuid

from fastapi.testclient import TestClient

from school_api.main import create_app
from tests.conftest import World, auth, login

PREFIX = "/api/v1"

# (method, path template) that answer without a login, and why.
PUBLIC: dict[tuple[str, str], str] = {
    ("GET", "/platform/health/live"): "liveness probe",
    ("GET", "/platform/health/ready"): "readiness probe",
    ("GET", "/platform/health/media"): "live-class media server probe",
    ("POST", "/auth/login"): "sign in",
    ("POST", "/auth/mfa/verify"): "second sign-in step (needs the challenge from login)",
    ("POST", "/auth/refresh"): "uses the refresh cookie",
    ("POST", "/auth/native/refresh"): "uses the native refresh token",
    ("POST", "/auth/logout"): "ends the cookie session if there is one",
    ("POST", "/auth/password-reset"): (
        "asks for a reset link; the same answer for every address, rate limited "
        "(tests/test_password_reset.py)"
    ),
    ("POST", "/auth/password-reset/confirm"): (
        "needs the one-time token from the e-mail (tests/test_password_reset.py)"
    ),
    ("POST", "/client-reports"): "crash reports may come before sign-in; rate limited",
    ("GET", "/public/plans"): "pricing page",
    ("POST", "/public/leads"): "demo and sign-up requests; rate limited",
    ("POST", "/public/feedback"): "feedback form; rate limited",
    ("POST", "/billing/stripe/webhook"): "trusted only with a valid Stripe signature",
    ("GET", "/billing/zarinpal/callback"): "trusted only after the server's own verify call",
    ("POST", "/live/webhooks/livekit"): "trusted only with a valid LiveKit signature",
    ("GET", "/files/{token}"): "short-lived signed file link (tests/test_lms.py: expired, forged)",
    ("GET", "/branding/{tenant_id}/{branding_id}/logo/{version}"): (
        "a school's logo, public by design for e-mails; needs both ids and the content hash "
        "(tests/test_branding.py)"
    ),
    ("POST", "/live-guest/requests"): (
        "a guest asks to enter with an invite link; admits nobody, rate limited "
        "(tests/test_live_rem008.py)"
    ),
}
# Routes kept out of the OpenAPI document; the sweep checks them too.
HIDDEN: dict[tuple[str, str], str] = {
    (
        "GET",
        "/notifications/unsubscribe",
    ): "one-click unsubscribe page; trusted only with a signed token",
    (
        "POST",
        "/notifications/unsubscribe",
    ): "one-click unsubscribe (RFC 8058); trusted only with a signed token",
}

PARAM = re.compile(r"{([^}]+)}")


def _routes() -> list[tuple[str, str]]:
    # The OpenAPI document lists every route the app serves except the HIDDEN ones.
    paths = create_app().openapi()["paths"]
    out = {
        (m.upper(), path[len(PREFIX) :])
        for path, ops in paths.items()
        for m in ops
        if m in {"get", "post", "put", "patch", "delete"}
    }
    return sorted(out | set(HIDDEN))


def _fill(template: str, tenant_id: str | None = None) -> str:
    def one(m: re.Match[str]) -> str:
        if m.group(1) == "tenant_id" and tenant_id:
            return tenant_id
        return str(uuid.uuid4())

    return PREFIX + PARAM.sub(one, template)


def _call(client: TestClient, method: str, url: str, headers: dict[str, str] | None = None) -> int:
    kw: dict[str, object] = {"headers": headers or {}}
    if method in {"POST", "PUT", "PATCH"}:
        kw["json"] = {}
    return client.request(method, url, **kw).status_code  # type: ignore[arg-type]


def test_hidden_routes_still_exist_and_refuse_a_bad_token(client: TestClient) -> None:
    for method, path in HIDDEN:
        r = client.request(method, f"{PREFIX}{path}", params={"token": "not-a-signed-token"})
        # 400 with the page's own HTML, not the router's 404: the route is there and refuses.
        assert r.status_code == 400, (method, path, r.status_code)
        assert r.headers["content-type"].startswith("text/html")


def test_every_route_is_either_listed_public_or_needs_a_login(client: TestClient) -> None:
    routes = _routes()
    assert len(routes) > 200  # the sweep really sees the whole API
    stale = set(PUBLIC) - set(routes)
    assert not stale, f"PUBLIC names routes that no longer exist: {sorted(stale)}"
    open_routes = []
    for method, path in routes:
        if (method, path) in PUBLIC or (method, path) in HIDDEN:
            continue
        status = _call(client, method, _fill(path))
        if status != 401:
            open_routes.append((method, path, status))
    assert not open_routes, f"answered without a login: {open_routes}"


def test_a_forged_or_expired_token_is_refused_everywhere(client: TestClient) -> None:
    forged = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJl"}
    bad = []
    for method, path in _routes():
        if (method, path) in PUBLIC or (method, path) in HIDDEN:
            continue
        status = _call(client, method, _fill(path), forged)
        if status != 401:
            bad.append((method, path, status))
    assert not bad, f"a forged token got past: {bad}"


def test_no_tenant_route_lets_another_tenants_owner_in(client: TestClient, world: World) -> None:
    """The owner of tenant B, with a valid login and full rights at home, aims every tenant
    route at tenant A. Each must refuse before reading a body or touching data."""
    token = auth(login(client, world.owner_b.email))
    target = str(world.tenant_a.id)
    tenant_routes = [(m, p) for m, p in _routes() if "{tenant_id}" in p]
    assert len(tenant_routes) > 150
    leaks = []
    for method, path in tenant_routes:
        status = _call(client, method, _fill(path, target), token)
        if status not in {403, 404}:
            leaks.append((method, path, status))
    assert not leaks, f"reached across tenants: {leaks}"


def test_platform_routes_refuse_a_tenant_owner(client: TestClient, world: World) -> None:
    token = auth(login(client, world.owner_a.email))
    platform = [(m, p) for m, p in _routes() if p.startswith("/platform/") and (m, p) not in PUBLIC]
    assert platform
    bad = []
    for method, path in platform:
        status = _call(client, method, _fill(path), token)
        if status != 403:
            bad.append((method, path, status))
    assert not bad, f"a tenant owner reached the platform: {bad}"
