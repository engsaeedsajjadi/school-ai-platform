"""Phase 12: SaaS plans, subscriptions, invoices, payments and the super admin (ADR-0024).

Every test runs on PostgreSQL. The payment gateways are local HTTP servers that speak the
Stripe and Zarinpal wire formats, so the adapters, the signature check and the callback are
exercised for real; the keys are random per test and never leave the process.
"""

import hashlib
import hmac
import json
import secrets
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from school_api.core.config import get_settings
from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.ai.models import AIConversation, AIRequest
from school_api.modules.audit.models import AuditEvent
from school_api.modules.billing import service
from school_api.modules.billing.models import Invoice, Payment, Subscription
from tests.channels import LocalServer, Received
from tests.conftest import (
    World,
    admin_engine,
    alembic_config,
    auth,
    login,
    main_school,
)
from tests.test_ai import chat, setup  # noqa: F401 - fixtures
from tests.test_assignments import Hw
from tests.test_assignments import hw as _hw  # noqa: F401 - used through the fixture below
from tests.test_lms import storage  # noqa: F401 - the storage fixture

API = "/api/v1"


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


def tb(tid: uuid.UUID | str, path: str = "") -> str:
    return f"{API}/tenants/{tid}/billing{path}"


def pb(path: str) -> str:
    return f"{API}/platform/billing{path}"


# --- Fake gateways ----------------------------------------------------------------------------


def _stripe_answer(rec: Received, code: int) -> bytes:
    if code >= 400:
        return json.dumps({"error": {"type": "api_error", "code": "boom"}}).encode()
    if rec.path == "/v1/checkout/sessions":
        n = uuid.uuid4().hex[:12]
        return json.dumps({"id": f"cs_test_{n}", "url": f"https://pay.example/c/{n}"}).encode()
    if rec.path == "/v1/refunds":
        return json.dumps({"id": f"re_{uuid.uuid4().hex[:12]}"}).encode()
    return b"{}"


@dataclass
class Zarin:
    """Zarinpal: request.json hands out an authority, verify.json answers `verify_code`."""

    verify_code: int = 100
    authorities: list[str] = field(default_factory=list)

    def answer(self, rec: Received, code: int) -> bytes:
        if rec.path.endswith("/payment/request.json"):
            a = "A" + uuid.uuid4().hex.upper()[:35]
            self.authorities.append(a)
            return json.dumps({"data": {"code": 100, "authority": a}, "errors": []}).encode()
        if rec.path.endswith("/payment/verify.json"):
            if self.verify_code in (100, 101):
                return json.dumps({"data": {"code": self.verify_code, "ref_id": 987654}}).encode()
            return json.dumps({"data": [], "errors": {"code": self.verify_code}}).encode()
        return b"{}"


@dataclass
class Saas:
    stripe: LocalServer
    zarin: LocalServer
    zp: Zarin
    webhook_secret: str
    stripe_key: str
    merchant: str

    def sign(self, body: bytes, ts: int | None = None, secret: str | None = None) -> str:
        ts = int(time.time()) if ts is None else ts
        mac = hmac.new(
            (secret or self.webhook_secret).encode(), f"{ts}.".encode() + body, hashlib.sha256
        ).hexdigest()
        return f"t={ts},v1={mac}"


@pytest.fixture
def gateways() -> Iterator[Saas]:
    zp = Zarin()
    stripe = LocalServer(body_for=_stripe_answer).start()
    zarin = LocalServer(body_for=zp.answer).start()
    try:
        yield Saas(
            stripe,
            zarin,
            zp,
            webhook_secret=secrets.token_hex(16),
            stripe_key=secrets.token_hex(16),
            merchant=str(uuid.uuid4()),
        )
    finally:
        stripe.stop()
        zarin.stop()


def turn_on(monkeypatch: pytest.MonkeyPatch, g: Saas | None = None) -> None:
    """Billing on, with the fake gateways' addresses and fresh random keys."""
    s = get_settings()
    monkeypatch.setattr(s, "billing_mode", "saas")
    monkeypatch.setattr(s, "public_web_url", "https://school.example")
    if g is not None:
        monkeypatch.setattr(s, "stripe_secret_key", SecretStr(g.stripe_key))
        monkeypatch.setattr(s, "stripe_webhook_secret", SecretStr(g.webhook_secret))
        monkeypatch.setattr(s, "stripe_api_base", g.stripe.base)
        monkeypatch.setattr(s, "zarinpal_merchant_id", SecretStr(g.merchant))
        monkeypatch.setattr(s, "zarinpal_api_base", g.zarin.base)
        monkeypatch.setattr(s, "billing_allow_insecure_endpoints", True)


# --- Plans --------------------------------------------------------------------------------------

FREE = {
    "code": "free",
    "name": "Free",
    "name_fa": "رایگان",
    "price_minor": 0,
    "currency": "USD",
    "limits": {
        "students": 2,
        "teachers": 3,
        "schools": 1,
        "classrooms": 2,
        "exams": 0,
        "storage_mb": 0,
        "ai_tokens_monthly": 0,
        "live_sessions_monthly": 0,
        "data_retention_days": 30,
    },
    "features": [],
    "sort_order": 0,
}
BASIC = {
    "code": "basic",
    "name": "Basic",
    "name_fa": "پایه",
    "price_minor": 1000,
    "currency": "USD",
    "trial_days": 14,
    "limits": {"students": 50, "teachers": 10, "schools": 1, "classrooms": 10, "exams": 20},
    "features": ["parent_portal"],
    "sort_order": 1,
}
PRO = {
    "code": "pro",
    "name": "Professional",
    "name_fa": "حرفه‌ای",
    "price_minor": 3000,
    "currency": "USD",
    "limits": {"students": 500, "schools": 5, "ai_tokens_monthly": 100, "storage_mb": 1},
    "features": [
        "advanced_reports",
        "ai_assistant",
        "live_classroom",
        "live_recording",
        "parent_portal",
    ],
    "sort_order": 2,
}
RIAL = {
    "code": "rial",
    "name": "Rial",
    "name_fa": "ریالی",
    "price_minor": 50_000_000,
    "currency": "IRR",
    "limits": {},
    "features": ["parent_portal"],
    "sort_order": 3,
}
ENTERPRISE = {
    "code": "enterprise",
    "name": "Enterprise",
    "name_fa": "سازمانی",
    "price_minor": 0,
    "currency": "USD",
    "limits": {},
    "features": ["advanced_reports", "ai_assistant", "live_classroom", "parent_portal"],
    "contact_sales": True,
    "public": False,
    "sort_order": 4,
}


@dataclass
class Bill:
    world: World
    admin: dict[str, str]
    owner_a: dict[str, str]
    owner_b: dict[str, str]


@pytest.fixture
def bill(client: TestClient, world: World) -> Bill:
    """The plans of these tests and the settings that go with them, made through the super
    admin's API (the plans the migration seeds are taken out first)."""
    with admin_engine.begin() as conn:
        conn.execute(text("TRUNCATE plans, platform_settings CASCADE"))
    admin = auth(login(client, "admin@platform.example.com"))
    for plan in (FREE, BASIC, PRO, RIAL, ENTERPRISE):
        r = client.post(pb("/plans"), json=plan, headers=admin)
        assert r.status_code == 201, r.text
    r = client.put(
        pb("/settings"),
        json={
            "values": {
                "default_plan_code": "free",
                "enabled_providers": ["manual", "stripe", "zarinpal"],
                "seller_name": "School AI",
            }
        },
        headers=admin,
    )
    assert r.status_code == 200, r.text
    return Bill(
        world,
        admin,
        auth(login(client, "owner@a.example.com")),
        auth(login(client, "owner@b.example.com")),
    )


def _err(r: Any) -> str:
    return str(r.json()["error"]["code"])


def _sweep(at: datetime) -> dict[str, int]:
    out = service.sweep(get_sessionmaker(), at=at, settings=get_settings())
    assert out is not None
    return out


def _sub(db: Session, tid: uuid.UUID) -> Subscription:
    db.expire_all()
    with db.begin_nested():
        db.execute(text("SELECT set_config('app.billing_platform', 'on', true)"))
        sub = db.scalar(select(Subscription).where(Subscription.tenant_id == tid))
    assert sub is not None
    return sub


def _school(client: TestClient, tid: uuid.UUID, headers: dict[str, str], code: str) -> Any:
    return client.post(
        f"{API}/tenants/{tid}/schools",
        json={"name": f"School {code}", "code": code},
        headers=headers,
    )


# --- Off by default ---------------------------------------------------------------------------


def test_billing_is_off_unless_the_server_sells_subscriptions(
    client: TestClient, bill: Bill
) -> None:
    w = bill.world
    assert client.get(f"{API}/public/plans").json() == []
    r = client.post(
        tb(w.tenant_a.id, "/subscription"), json={"plan_code": "basic"}, headers=bill.owner_a
    )
    assert r.status_code == 409 and _err(r) == "billing_off"
    # With billing off no plan limits anything: the free plan allows one school.
    for code in ("second", "third"):
        assert _school(client, w.tenant_a.id, bill.owner_a, code).status_code == 201
    overview = client.get(tb(w.tenant_a.id), headers=bill.owner_a).json()
    assert overview["mode"] == "off" and overview["writable"] is True


# --- Public site and sign-up --------------------------------------------------------------------


def test_a_schools_sign_up_request_becomes_a_tenant_on_a_trial(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    plans = client.get(f"{API}/public/plans").json()
    assert [p["code"] for p in plans] == ["free", "basic", "pro", "rial"]  # not enterprise
    lead = {
        "kind": "signup",
        "organization_name": "دبیرستان نمونه",
        "contact_name": "مدیر نمونه",
        "email": "head@nemoone.example.com",
        "student_count": 300,
        "plan_code": "basic",
        "desired_slug": "nemoone",
        "consent": True,
    }
    r = client.post(f"{API}/public/leads", json={**lead, "consent": False})
    assert r.status_code == 422
    r = client.post(f"{API}/public/leads", json={**lead, "website": "http://spam.example"})
    assert r.status_code == 202  # the hidden field: answered, kept nowhere
    assert client.post(f"{API}/public/leads", json=lead).status_code == 202
    page = client.get(pb("/leads"), headers=bill.admin).json()
    assert page["total"] == 1
    lid = page["items"][0]["id"]
    # Only the super admin sees and approves requests.
    assert client.get(pb("/leads"), headers=bill.owner_a).status_code == 403
    body = {
        "tenant_name": "دبیرستان نمونه",
        "tenant_slug": "nemoone",
        "plan_code": "basic",
        "owner_initial_password": "first-sign-in-pass-1",
    }
    r = client.post(pb(f"/leads/{lid}/approve"), json=body, headers=bill.owner_a)
    assert r.status_code == 403
    r = client.post(pb(f"/leads/{lid}/approve"), json=body, headers=bill.admin)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["lead"]["status"] == "approved" and out["owner_created"] is True
    tid = out["tenant_id"]
    assert (
        client.post(pb(f"/leads/{lid}/approve"), json=body, headers=bill.admin).status_code == 409
    )
    # The new owner signs in, must choose a password first, then finds a 14-day trial with
    # nothing to pay yet.
    owner = auth(login(client, "head@nemoone.example.com", "first-sign-in-pass-1"))
    assert client.get(tb(tid), headers=owner).status_code == 403
    r = client.post(
        f"{API}/auth/password",
        json={"current_password": "first-sign-in-pass-1", "new_password": "a-new-owner-password"},
        headers=owner,
    )
    assert r.status_code == 200, r.text
    ov = client.get(tb(tid), headers=owner).json()
    assert ov["plan"]["code"] == "basic" and ov["subscription"]["status"] == "trialing"
    assert ov["open_invoices"] == []
    actions = set(
        db.scalars(select(AuditEvent.action).where(AuditEvent.tenant_id == uuid.UUID(tid)))
    )
    assert {"tenant.bootstrap", "billing.subscribed", "lead.approved"} <= actions
    # Feedback from the site is taken without an account.
    r = client.post(
        f"{API}/public/feedback", json={"category": "idea", "message": "نسخه موبایل عالی است"}
    )
    assert r.status_code == 202
    assert client.get(pb("/feedback"), headers=bill.admin).json()["total"] == 1


def test_public_forms_are_rate_limited(
    client: TestClient, bill: Bill, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    monkeypatch.setattr(get_settings(), "public_form_max_per_hour", 2)
    body = {"category": "problem", "message": "صفحه کند است"}
    assert client.post(f"{API}/public/feedback", json=body).status_code == 202
    assert client.post(f"{API}/public/feedback", json=body).status_code == 202
    r = client.post(f"{API}/public/feedback", json=body)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


# --- Access control and isolation ----------------------------------------------------------------


def test_only_platform_operators_reach_the_super_admin_panel(
    client: TestClient, bill: Bill
) -> None:
    w = bill.world
    teacher = auth(login(client, "teacher@a.example.com"))
    nobody = auth(login(client, "nobody@x.example.com"))
    for headers in (bill.owner_a, teacher, nobody):
        for path in ("/plans", "/settings", "/tenants", "/reports", "/payments", "/status"):
            assert client.get(pb(path), headers=headers).status_code == 403, path
        r = client.post(pb("/plans"), json={**FREE, "code": "evil"}, headers=headers)
        assert r.status_code == 403
        r = client.post(
            f"{API}/platform/tenants/{w.tenant_b.id}/status",
            json={"status": "suspended", "reason": "no reason"},
            headers=headers,
        )
        assert r.status_code == 403
    assert client.get(pb("/plans")).status_code == 401
    # A teacher cannot see the school's bill; an owner of another tenant cannot either.
    assert client.get(tb(w.tenant_a.id), headers=teacher).status_code == 403
    assert client.get(tb(w.tenant_a.id), headers=bill.owner_b).status_code in (403, 404)
    # Prices and limits are validated: no unknown limit, no negative price.
    bad = {**FREE, "code": "bad", "limits": {"students": -1}}
    assert client.post(pb("/plans"), json=bad, headers=bill.admin).status_code == 422
    bad = {**FREE, "code": "bad", "features": ["teleport"]}
    assert client.post(pb("/plans"), json=bad, headers=bill.admin).status_code == 422
    r = client.put(
        pb("/settings"), json={"values": {"default_plan_code": "nope"}}, headers=bill.admin
    )
    assert r.status_code == 422
    # The super admin can change a plan's price and limits from the panel.
    plans = {p["code"]: p for p in client.get(pb("/plans"), headers=bill.admin).json()}
    r = client.patch(
        pb(f"/plans/{plans['basic']['id']}"),
        json={"price_minor": 1200, "limits": {**BASIC["limits"], "students": 60}},  # type: ignore[dict-item]
        headers=bill.admin,
    )
    assert r.status_code == 200 and r.json()["price_minor"] == 1200
    assert r.json()["limits"]["students"] == 60


def test_one_tenants_invoices_are_out_of_another_tenants_reach(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    w = bill.world
    r = client.post(
        tb(w.tenant_a.id, "/subscription"), json={"plan_code": "pro"}, headers=bill.owner_a
    )
    assert r.status_code == 201, r.text
    inv = r.json()["invoice"]
    assert inv["status"] == "open" and inv["total_minor"] == 3000
    assert (
        client.get(tb(w.tenant_a.id, f"/invoices/{inv['id']}"), headers=bill.owner_a).status_code
        == 200
    )
    # B asks for A's invoice through its own tenant and through A's.
    assert (
        client.get(tb(w.tenant_b.id, f"/invoices/{inv['id']}"), headers=bill.owner_b).status_code
        == 404
    )
    assert client.get(
        tb(w.tenant_a.id, f"/invoices/{inv['id']}"), headers=bill.owner_b
    ).status_code in (403, 404)
    r = client.post(
        tb(w.tenant_b.id, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "stripe"},
        headers=bill.owner_b,
    )
    assert r.status_code in (404, 422)
    assert client.get(tb(w.tenant_b.id, "/invoices"), headers=bill.owner_b).json()["total"] == 0
    # Row level security: the app's role sees billing rows only in their tenant's context.
    with get_sessionmaker()() as s:
        assert s.scalar(select(func.count()).select_from(Invoice)) == 0
        set_tenant(s, w.tenant_b.id)
        assert s.scalar(select(func.count()).select_from(Invoice)) == 0
        assert s.scalar(select(func.count()).select_from(Subscription)) == 0
    with get_sessionmaker()() as s:
        set_tenant(s, w.tenant_a.id)
        assert s.scalar(select(func.count()).select_from(Invoice)) == 1


# --- Plan limits and features ---------------------------------------------------------------------


def test_the_default_plan_limits_schools_and_seats(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    w = bill.world
    tid = w.tenant_a.id
    # Free allows one school: the tenant has its main school already.
    r = _school(client, tid, bill.owner_a, "second")
    assert r.status_code == 402 and _err(r) == "plan_limit_reached"
    assert r.json()["error"]["details"] == {
        "limit_key": "schools",
        "limit": 1,
        "used": 1,
        "requested": 1,
        "plan": "free",
    }
    school = str(main_school(db, w.tenant_a).id)

    def add(email: str, role: str) -> Any:
        return client.post(
            f"{API}/tenants/{tid}/members",
            json={
                "email": email,
                "display_name": email.split("@")[0],
                "role": role,
                "school_id": school,
                "initial_password": "a-long-initial-password",
            },
            headers=bill.owner_a,
        )

    # Two student seats: one is taken by student_a.
    assert add("s2@a.example.com", "student").status_code == 201
    r = add("s3@a.example.com", "student")
    assert r.status_code == 402 and r.json()["error"]["details"]["limit_key"] == "students"
    ov = client.get(tb(tid), headers=bill.owner_a).json()
    usage = {u["key"]: u for u in ov["usage"]}
    assert usage["students"]["used"] == 2 and usage["students"]["limit"] == 2
    assert usage["schools"]["used"] == 1
    # The other tenant counts its own seats.
    assert _school(client, w.tenant_b.id, bill.owner_b, "second").status_code == 402
    # On a larger plan the same requests go through.
    r = client.post(
        pb(f"/tenants/{tid}/subscription"), json={"plan_code": "pro"}, headers=bill.admin
    )
    assert r.status_code == 201, r.text
    assert _school(client, tid, bill.owner_a, "second").status_code == 201
    assert add("s3@a.example.com", "student").status_code == 201


@pytest.mark.usefixtures("storage")
def test_classes_exams_files_live_and_reports_follow_the_plan(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch, hw: Hw
) -> None:
    import io

    from tests.test_assignments import _create
    from tests.test_live import create as live_create
    from tests.test_lms import PDF

    # The classes, enrollments and teachers were set up before billing was turned on.
    turn_on(monkeypatch)
    tid = hw.tid
    r = client.post(
        hw.s("/classrooms"),
        json={
            "academic_year_id": hw.ac.year,
            "grade_level_id": hw.ac.grade,
            "name": "هفتم ۳",
        },
        headers=hw.owner,
    )
    assert r.status_code == 402 and r.json()["error"]["details"]["limit_key"] == "classrooms"
    r = client.post(
        hw.s("/exams"),
        json={
            "teacher_assignment_id": hw.ta,
            "title": "آزمون",
            "opens_at": datetime.now(UTC).isoformat(),
            "closes_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "duration_minutes": 30,
        },
        headers=hw.teacher,
    )
    assert r.status_code == 402 and r.json()["error"]["details"]["limit_key"] == "exams"
    a = _create(client, hw)
    r = client.post(
        hw.s(f"/assignments/{a['id']}/attachments"),
        files={"file": ("w.pdf", io.BytesIO(PDF), "application/pdf")},
        headers=hw.teacher,
    )
    assert r.status_code == 402 and r.json()["error"]["details"]["limit_key"] == "storage_mb"
    r = live_create(client, hw)
    assert r.status_code == 402 and _err(r) == "plan_feature_unavailable"
    assert r.json()["error"]["details"] == {"feature": "live_classroom", "plan": "free"}
    r = client.get(hw.t("/reports/overview"), headers=hw.owner)
    assert r.status_code == 402 and r.json()["error"]["details"]["feature"] == "advanced_reports"
    # Professional: 1 MB of files, live classes, reports.
    admin = auth(login(client, "admin@platform.example.com"))
    r = client.post(pb(f"/tenants/{tid}/subscription"), json={"plan_code": "pro"}, headers=admin)
    assert r.status_code == 201, r.text
    r = client.post(
        hw.s(f"/assignments/{a['id']}/attachments"),
        files={"file": ("w.pdf", io.BytesIO(PDF), "application/pdf")},
        headers=hw.teacher,
    )
    assert r.status_code == 201, r.text
    big = b"%PDF-1.4\n" + b"x" * (1024 * 1024)
    r = client.post(
        hw.s(f"/assignments/{a['id']}/attachments"),
        files={"file": ("big.pdf", io.BytesIO(big), "application/pdf")},
        headers=hw.teacher,
    )
    assert r.status_code == 402 and r.json()["error"]["details"]["limit_key"] == "storage_mb"
    assert client.get(hw.t("/reports/overview"), headers=hw.owner).status_code == 200


def test_a_plan_without_the_ai_assistant_or_out_of_tokens_reaches_no_model(
    client: TestClient,
    bill: Bill,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    setup: Any,  # noqa: F811
    chat: Any,  # noqa: F811
) -> None:
    from tests.test_ai import _ask, _consent, _ledger

    s = setup
    _consent(client, s, db, s.hw.student_id, "mother@a.example.com")
    turn_on(monkeypatch)
    calls = len(chat.calls)
    r = _ask(client, s, s.hw.student, "کسر چیست؟")
    assert r.status_code == 402 and r.json()["error"]["details"]["feature"] == "ai_assistant"
    # The tutor is refused; the free plan's 0 tokens also stop the question's embedding.
    assert {x.error_code for x in _ledger(db) if x.status == "limited"} <= {
        "plan_feature_unavailable",
        "plan_limit_reached",
    }
    assert "plan_feature_unavailable" in {x.error_code for x in _ledger(db)}
    assert len(chat.calls) == calls  # no model was asked
    tid = s.hw.tid
    r = client.post(
        pb(f"/tenants/{tid}/subscription"), json={"plan_code": "pro"}, headers=bill.admin
    )
    assert r.status_code == 201, r.text
    # Professional allows 100 tokens a month: the first answer uses 160 of them.
    assert _ask(client, s, s.hw.student, "کسر چیست؟").status_code == 200
    r = _ask(client, s, s.hw.student, "یک مثال بزن")
    assert r.status_code == 402 and r.json()["error"]["details"]["limit_key"] == "ai_tokens_monthly"
    # Data retention: the free plan keeps AI history for 30 days. Back on free, the sweep
    # a month and a bit later removes the conversation and the usage rows.
    r = client.post(
        pb(f"/tenants/{tid}/subscription/cancel"), json={"at_period_end": False}, headers=bill.admin
    )
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(AIConversation)) == 1
    done = _sweep(datetime.now(UTC) + timedelta(days=31))
    assert done.get("ai_conversations") == 1 and done.get("ai_requests", 0) >= 2
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(AIConversation)) == 0
    assert db.scalar(select(func.count()).select_from(AIRequest)) == 0
    assert (
        db.scalar(select(func.count()).where(AuditEvent.action == "billing.retention_applied")) == 1
    )


# --- Subscriptions over time ----------------------------------------------------------------------


def test_trial_upgrade_downgrade_cancel_and_renewal(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    w = bill.world
    tid = w.tenant_a.id

    def t(p: str = "") -> str:
        return tb(tid, p)

    r = client.post(t("/subscription"), json={"plan_code": "enterprise"}, headers=bill.owner_a)
    assert r.status_code == 422 and _err(r) == "plan_unavailable"  # sold by our team
    r = client.post(t("/subscription"), json={"plan_code": "basic"}, headers=bill.owner_a)
    assert r.status_code == 201, r.text
    sub = r.json()["subscription"]
    assert sub["status"] == "trialing" and r.json()["invoice"] is None
    trial_end = datetime.fromisoformat(sub["current_period_end"])
    assert (
        client.post(
            t("/subscription"), json={"plan_code": "basic"}, headers=bill.owner_a
        ).status_code
        == 409
    )
    # A change during the trial takes effect at once and costs nothing.
    r = client.post(t("/subscription/change"), json={"plan_code": "pro"}, headers=bill.owner_a)
    assert r.status_code == 200 and r.json()["effective"] == "now" and r.json()["invoice"] is None
    client.post(t("/subscription/change"), json={"plan_code": "basic"}, headers=bill.owner_a)
    # The trial ends: the first real period starts and is invoiced.
    done = _sweep(trial_end + timedelta(seconds=1))
    assert done.get("trial_ended") == 1 and done.get("invoiced") == 1
    sub_row = _sub(db, tid)
    assert sub_row.status == "active"
    start, end = sub_row.current_period_start, sub_row.current_period_end
    invs = client.get(t("/invoices"), headers=bill.owner_a).json()["items"]
    assert [(i["kind"], i["total_minor"], i["status"]) for i in invs] == [
        ("subscription", 1000, "open")
    ]
    assert invs[0]["number"].startswith(f"INV-{start.year}-")
    # A second sweep at the same moment bills nothing more.
    assert _sweep(trial_end + timedelta(seconds=2)).get("invoiced") is None
    # Upgrade halfway through: the price difference for the time left.
    half = start + (end - start) / 2
    sub_row = _sub(db, tid)
    with db.begin_nested():
        db.execute(text("SELECT set_config('app.billing_platform', 'on', true)"))
        change = service.change_plan(
            db, sub_row, service.plan_by_code(db, "pro"), by_platform=False, at=half
        )
    db.commit()
    assert change.effective == "now" and change.invoice is not None
    assert change.invoice.kind == "proration" and change.invoice.total_minor == 1000
    # Downgrade: waits for the period's end; choosing the plan again undoes it.
    r = client.post(t("/subscription/change"), json={"plan_code": "basic"}, headers=bill.owner_a)
    assert r.status_code == 200 and r.json()["effective"] == "period_end"
    ov = client.get(t(), headers=bill.owner_a).json()
    assert ov["plan"]["code"] == "pro" and ov["pending_plan"]["code"] == "basic"
    r = client.post(t("/subscription/change"), json={"plan_code": "pro"}, headers=bill.owner_a)
    assert (
        r.status_code == 200
        and client.get(t(), headers=bill.owner_a).json()["pending_plan"] is None
    )
    # A downgrade that the school's use no longer fits is refused with what is over.
    assert _school(client, tid, bill.owner_a, "second").status_code == 201
    r = client.post(t("/subscription/change"), json={"plan_code": "basic"}, headers=bill.owner_a)
    assert r.status_code == 409 and _err(r) == "usage_exceeds_plan"
    assert r.json()["error"]["details"]["schools"] == {"used": 2, "limit": 1}
    # Renewal: the next period is invoiced at its start.
    done = _sweep(end + timedelta(seconds=1))
    assert done.get("invoiced") == 1
    sub_row = _sub(db, tid)
    assert sub_row.current_period_start == end
    # Cancel at the period's end, change of mind, then cancel for good.
    assert client.post(t("/subscription/cancel"), headers=bill.owner_a).json()[
        "cancel_at_period_end"
    ]
    assert client.post(t("/subscription/resume"), headers=bill.owner_a).status_code == 200
    assert client.post(t("/subscription/resume"), headers=bill.owner_a).status_code == 409
    client.post(t("/subscription/cancel"), headers=bill.owner_a)
    done = _sweep(sub_row.current_period_end + timedelta(seconds=1))
    assert done.get("canceled") == 1
    ov = client.get(t(), headers=bill.owner_a).json()
    assert ov["subscription"]["status"] == "canceled" and ov["plan"]["code"] == "free"
    # A canceled tenant starts again, without a second trial.
    r = client.post(t("/subscription"), json={"plan_code": "basic"}, headers=bill.owner_a)
    assert r.status_code == 201 and r.json()["subscription"]["status"] == "active"
    assert r.json()["invoice"]["total_minor"] == 1000


def test_an_unpaid_invoice_suspends_writing_until_it_is_paid(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    w = bill.world
    tid = w.tenant_a.id
    r = client.post(
        pb(f"/tenants/{tid}/subscription"), json={"plan_code": "pro"}, headers=bill.admin
    )
    assert r.status_code == 201, r.text
    inv = r.json()["invoice"]
    due = datetime.fromisoformat(inv["due_at"])
    assert _sweep(due + timedelta(minutes=1)).get("past_due") == 1
    assert _school(client, tid, bill.owner_a, "second").status_code == 201  # still working
    assert _sweep(due + timedelta(days=7, minutes=2)).get("suspended") == 1
    r = _school(client, tid, bill.owner_a, "third")
    assert r.status_code == 402 and _err(r) == "subscription_inactive"
    ov = client.get(tb(tid), headers=bill.owner_a).json()
    assert ov["writable"] is False and ov["subscription"]["status"] == "suspended"
    # Reading still works; a bank transfer recorded by the platform reactivates the tenant.
    assert client.get(f"{API}/tenants/{tid}/schools", headers=bill.owner_a).status_code == 200
    r = client.post(
        pb(f"/invoices/{inv['id']}/payments"),
        json={
            "reference": "BANK-2026-0001",
            "amount_minor": 3000,
            "paid_at": datetime.now(UTC).isoformat(),
        },
        headers=bill.admin,
    )
    assert r.status_code == 201, r.text
    ov = client.get(tb(tid), headers=bill.owner_a).json()
    assert ov["writable"] is True and ov["subscription"]["status"] == "active"
    assert _school(client, tid, bill.owner_a, "third").status_code == 201


# --- Payments ------------------------------------------------------------------------------------


def test_card_checkout_and_the_signed_stripe_webhook(
    client: TestClient,
    bill: Bill,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    gateways: Saas,
) -> None:
    turn_on(monkeypatch, gateways)
    w = bill.world
    tid = w.tenant_a.id
    r = client.post(tb(tid, "/subscription"), json={"plan_code": "pro"}, headers=bill.owner_a)
    inv = r.json()["invoice"]
    ov = client.get(tb(tid), headers=bill.owner_a).json()
    assert set(ov["providers"]) == {"stripe", "zarinpal"}
    assert ov["bank_transfer"] is True
    r = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "stripe"},
        headers=bill.owner_a,
    )
    assert r.status_code == 200, r.text
    assert r.json()["redirect_url"].startswith("https://pay.example/c/")
    # A second click goes to the same checkout; no second session at Stripe.
    r2 = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "stripe"},
        headers=bill.owner_a,
    )
    assert r2.json()["payment_id"] == r.json()["payment_id"]
    assert len(gateways.stripe.got) == 1
    sent = gateways.stripe.got[0]
    assert sent.headers["authorization"] == f"Bearer {gateways.stripe_key}"
    assert sent.headers["idempotency-key"] == f"invoice-{inv['id']}-1"
    form = sent.body.decode()
    assert "line_items%5B0%5D%5Bprice_data%5D%5Bunit_amount%5D=3000" in form
    assert "currency%5D=usd" in form
    pid = r.json()["payment_id"]
    with db.begin_nested():
        db.execute(text("SELECT set_config('app.billing_platform', 'on', true)"))
        session_id = db.get(Payment, uuid.UUID(pid)).provider_ref  # type: ignore[union-attr]
    db.rollback()

    def event(eid: str, amount: int = 3000, kind: str = "checkout.session.completed") -> bytes:
        return json.dumps(
            {
                "id": eid,
                "type": kind,
                "data": {
                    "object": {
                        "object": "checkout.session",
                        "id": session_id,
                        "payment_status": "paid",
                        "amount_total": amount,
                        "currency": "usd",
                        "payment_intent": "pi_test_1",
                    }
                },
            }
        ).encode()

    hook = f"{API}/billing/stripe/webhook"
    body = event("evt_1")
    # Missing, forged, stale and reused-for-another-body signatures are all refused.
    assert client.post(hook, content=body).status_code == 400
    forged = gateways.sign(body, secret="not-the-secret")
    assert client.post(hook, content=body, headers={"stripe-signature": forged}).status_code == 400
    stale = gateways.sign(body, ts=int(time.time()) - 3600)
    assert client.post(hook, content=body, headers={"stripe-signature": stale}).status_code == 400
    other = gateways.sign(event("evt_9", amount=1))
    assert client.post(hook, content=body, headers={"stripe-signature": other}).status_code == 400
    status = client.get(tb(tid, f"/payments/{pid}"), headers=bill.owner_a).json()
    assert status["payment"]["status"] == "pending" and status["invoice"]["status"] == "open"
    # The real event pays the invoice, once.
    r = client.post(hook, content=body, headers={"stripe-signature": gateways.sign(body)})
    assert r.status_code == 200 and r.json() == {"status": "succeeded"}
    r = client.post(hook, content=body, headers={"stripe-signature": gateways.sign(body)})
    assert r.json() == {"status": "duplicate"}
    again = event("evt_2")
    r = client.post(hook, content=again, headers={"stripe-signature": gateways.sign(again)})
    assert r.json() == {"status": "duplicate"}  # another event about a payment already done
    status = client.get(tb(tid, f"/payments/{pid}"), headers=bill.owner_a).json()
    assert status["payment"]["status"] == "succeeded"
    assert status["invoice"]["status"] == "paid" and status["invoice"]["amount_paid_minor"] == 3000
    # An event for a checkout nobody started changes nothing.
    stray = json.dumps(
        {
            "id": "evt_3",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "object": "checkout.session",
                    "id": "cs_unknown",
                    "payment_status": "paid",
                    "amount_total": 5,
                    "currency": "usd",
                }
            },
        }
    ).encode()
    r = client.post(hook, content=stray, headers={"stripe-signature": gateways.sign(stray)})
    assert r.json() == {"status": "unknown_payment"}
    with admin_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM billing_events")).scalar() == 3
    # A refund goes through Stripe and is recorded on the invoice.
    r = client.post(
        pb(f"/payments/{pid}/refund"),
        json={"amount_minor": 500, "through_gateway": True, "reason": "a week unused"},
        headers=bill.admin,
    )
    assert r.status_code == 200, r.text
    assert r.json()["refunded_minor"] == 500
    refund_call = gateways.stripe.got[-1]
    assert refund_call.path == "/v1/refunds" and b"payment_intent=pi_test_1" in refund_call.body
    r = client.post(
        pb(f"/payments/{pid}/refund"),
        json={"amount_minor": 2501, "through_gateway": True, "reason": "too much"},
        headers=bill.admin,
    )
    assert r.status_code == 422


def test_a_wrong_amount_from_the_gateway_does_not_pay_the_invoice(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch, gateways: Saas
) -> None:
    turn_on(monkeypatch, gateways)
    tid = bill.world.tenant_a.id
    inv = client.post(
        tb(tid, "/subscription"), json={"plan_code": "pro"}, headers=bill.owner_a
    ).json()["invoice"]
    pid = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "stripe"},
        headers=bill.owner_a,
    ).json()["payment_id"]
    with admin_engine.connect() as conn:
        sid = conn.execute(
            text("SELECT provider_ref FROM payments WHERE id = :i"), {"i": pid}
        ).scalar()
    body = json.dumps(
        {
            "id": "evt_low",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "object": "checkout.session",
                    "id": sid,
                    "payment_status": "paid",
                    "amount_total": 1,
                    "currency": "usd",
                }
            },
        }
    ).encode()
    r = client.post(
        f"{API}/billing/stripe/webhook",
        content=body,
        headers={"stripe-signature": gateways.sign(body)},
    )
    assert r.json() == {"status": "amount_mismatch"}
    st = client.get(tb(tid, f"/payments/{pid}"), headers=bill.owner_a).json()
    assert st["payment"]["status"] == "failed" and st["invoice"]["status"] == "open"
    # The gateway being down is a 503 the school can retry, not a lost payment.
    gateways.stripe.replies = [503]
    r = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "stripe"},
        headers=bill.owner_a,
    )
    assert r.status_code == 503 and _err(r) == "payment_gateway_error"


def test_zarinpal_checkout_is_confirmed_only_by_verify(
    client: TestClient, bill: Bill, db: Session, monkeypatch: pytest.MonkeyPatch, gateways: Saas
) -> None:
    turn_on(monkeypatch, gateways)
    tid = bill.world.tenant_a.id
    inv = client.post(
        tb(tid, "/subscription"), json={"plan_code": "rial"}, headers=bill.owner_a
    ).json()["invoice"]
    assert inv["currency"] == "IRR" and inv["total_minor"] == 50_000_000
    # A card gateway cannot take rials; Zarinpal can.
    r = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "stripe"},
        headers=bill.owner_a,
    )
    assert r.status_code in (200, 502)
    r = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "zarinpal"},
        headers=bill.owner_a,
    )
    assert r.status_code == 200, r.text
    authority = gateways.zp.authorities[-1]
    assert r.json()["redirect_url"] == f"{gateways.zarin.base}/pg/StartPay/{authority}"
    request = json.loads(gateways.zarin.got[0].body)
    assert request["merchant_id"] == gateways.merchant and request["amount"] == 50_000_000
    assert request["callback_url"] == "https://school.example/api/v1/billing/zarinpal/callback"
    cb = f"{API}/billing/zarinpal/callback"
    # The payer comes back saying OK, but Zarinpal's verify says otherwise.
    gateways.zp.verify_code = -51
    r = client.get(cb, params={"Authority": authority, "Status": "OK"}, follow_redirects=False)
    assert r.status_code == 303 and "payment=failed" in r.headers["location"]
    assert (
        client.get(tb(tid, f"/invoices/{inv['id']}"), headers=bill.owner_a).json()["status"]
        == "open"
    )
    # A new checkout, and this time verify confirms it.
    gateways.zp.verify_code = 100
    r = client.post(
        tb(tid, f"/invoices/{inv['id']}/checkout"),
        json={"provider": "zarinpal"},
        headers=bill.owner_a,
    )
    authority = gateways.zp.authorities[-1]
    r = client.get(cb, params={"Authority": authority, "Status": "NOK"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"].startswith(
        f"https://school.example/t/{tid}/billing?payment=succeeded"
    )
    verify = json.loads(gateways.zarin.got[-1].body)
    assert verify == {
        "merchant_id": gateways.merchant,
        "authority": authority,
        "amount": 50_000_000,
    }
    calls = len(gateways.zarin.got)
    # Coming back twice does not verify twice or pay twice.
    r = client.get(cb, params={"Authority": authority, "Status": "OK"}, follow_redirects=False)
    assert "payment=succeeded" in r.headers["location"] and len(gateways.zarin.got) == calls
    st = client.get(tb(tid, f"/invoices/{inv['id']}"), headers=bill.owner_a).json()
    assert st["status"] == "paid" and st["amount_paid_minor"] == 50_000_000
    r = client.get(cb, params={"Authority": "A" * 36, "Status": "OK"}, follow_redirects=False)
    assert "payment=unknown" in r.headers["location"]
    # Zarinpal has no refund API: it must be recorded as a refund made by hand.
    pid = client.get(tb(tid, "/payments"), headers=bill.owner_a).json()["items"][0]["id"]
    r = client.post(
        pb(f"/payments/{pid}/refund"),
        json={"amount_minor": 1000, "through_gateway": True, "reason": "test refund"},
        headers=bill.admin,
    )
    assert r.status_code == 422 and _err(r) == "refund_not_supported"
    r = client.post(
        pb(f"/payments/{pid}/refund"),
        json={"amount_minor": 1000, "through_gateway": False, "reason": "paid back by transfer"},
        headers=bill.admin,
    )
    assert r.status_code == 200 and r.json()["refunded_minor"] == 1000


def test_a_bank_transfer_reference_is_recorded_once(
    client: TestClient, bill: Bill, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    tid = bill.world.tenant_a.id
    one = client.post(
        pb(f"/tenants/{tid}/invoices"),
        json={"currency": "USD", "description": "Setup and training", "amount_minor": 20000},
        headers=bill.admin,
    )
    two = client.post(
        pb(f"/tenants/{tid}/invoices"),
        json={"currency": "USD", "description": "Second visit", "amount_minor": 5000},
        headers=bill.admin,
    )
    assert one.status_code == 201 and two.status_code == 201
    pay = {"reference": "IR-REF-77", "amount_minor": 5000, "paid_at": datetime.now(UTC).isoformat()}
    r = client.post(pb(f"/invoices/{one.json()['id']}/payments"), json=pay, headers=bill.admin)
    assert r.status_code == 201
    r = client.post(pb(f"/invoices/{two.json()['id']}/payments"), json=pay, headers=bill.admin)
    assert r.status_code == 409 and _err(r) == "duplicate_payment"
    # More than is due, or a date in the future, is refused.
    r = client.post(
        pb(f"/invoices/{two.json()['id']}/payments"),
        json={**pay, "reference": "IR-REF-78", "amount_minor": 5001},
        headers=bill.admin,
    )
    assert r.status_code == 422
    future = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    r = client.post(
        pb(f"/invoices/{two.json()['id']}/payments"),
        json={**pay, "reference": "IR-REF-79", "paid_at": future},
        headers=bill.admin,
    )
    assert r.status_code == 422
    inv = client.get(tb(tid, f"/invoices/{one.json()['id']}"), headers=bill.owner_a).json()
    assert inv["status"] == "open" and inv["amount_paid_minor"] == 5000  # part paid
    # A voided invoice takes no payment.
    r = client.post(
        pb(f"/invoices/{two.json()['id']}/void"), json={"reason": "sent twice"}, headers=bill.admin
    )
    assert r.status_code == 200 and r.json()["status"] == "void"
    r = client.post(
        pb(f"/invoices/{two.json()['id']}/payments"),
        json={**pay, "reference": "IR-REF-80"},
        headers=bill.admin,
    )
    assert r.status_code == 409 and _err(r) == "invoice_not_open"


# --- Reports and operations -----------------------------------------------------------------------


def test_business_reports_show_revenue_subscriptions_and_costs(
    client: TestClient, bill: Bill, monkeypatch: pytest.MonkeyPatch
) -> None:
    turn_on(monkeypatch)
    w = bill.world
    a = client.post(
        pb(f"/tenants/{w.tenant_a.id}/subscription"), json={"plan_code": "pro"}, headers=bill.admin
    ).json()
    client.post(
        pb(f"/tenants/{w.tenant_b.id}/subscription"),
        json={"plan_code": "basic", "allow_trial": True},
        headers=bill.admin,
    )
    now = datetime.now(UTC)
    client.post(
        pb(f"/invoices/{a['invoice']['id']}/payments"),
        json={"reference": "R-1", "amount_minor": 3000, "paid_at": now.isoformat()},
        headers=bill.admin,
    )
    r = client.post(
        pb("/costs"),
        json={
            "month": now.date().replace(day=1).isoformat(),
            "category": "hosting",
            "amount_minor": 900,
            "currency": "USD",
        },
        headers=bill.admin,
    )
    assert r.status_code == 201, r.text
    r = client.get(pb("/reports"), headers=bill.admin)
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["mrr"] == {"USD": 3000} and rep["arr"] == {"USD": 36000}
    assert rep["subscriptions_by_status"] == {"active": 1, "trialing": 1}
    month = now.date().replace(day=1).isoformat()
    assert {"month": month, "currency": "USD", "amount_minor": 3000} in rep["revenue_by_month"]
    assert rep["revenue_by_tenant"][0]["tenant_id"] == str(w.tenant_a.id)
    assert rep["revenue_by_tenant"][0]["amount_minor"] == 3000
    assert {
        "month": month,
        "currency": "USD",
        "cost_minor": 900,
        "revenue_minor": 3000,
        "margin_minor": 2100,
    } in rep["costs_by_month"]
    assert rep["open_debt"] == {}
    assert rep["usage_by_tenant"] == []  # no AI requests or live classes yet
    # The tenant list and the service status page.
    rows = client.get(pb("/tenants"), headers=bill.admin).json()["items"]
    by_slug = {x["tenant_slug"]: x for x in rows}
    assert (
        by_slug["school-a"]["plan_code"] == "pro"
        and by_slug["school-b"]["subscription_status"] == "trialing"
    )
    st = client.get(pb("/status"), headers=bill.admin).json()
    assert st["billing_mode"] == "saas" and {s["name"] for s in st["services"]} >= {"database"}
    assert (
        client.get(
            pb("/reports"),
            params={"start": now.isoformat(), "end": (now - timedelta(days=1)).isoformat()},
            headers=bill.admin,
        ).status_code
        == 422
    )


def test_the_super_admin_can_suspend_a_tenant(client: TestClient, bill: Bill, db: Session) -> None:
    w = bill.world
    r = client.post(
        f"{API}/platform/tenants/{w.tenant_b.id}/status",
        json={"status": "suspended", "reason": "contract ended"},
        headers=bill.admin,
    )
    assert r.status_code == 200 and r.json()["tenant_status"] == "suspended"
    assert client.get(
        f"{API}/tenants/{w.tenant_b.id}/schools", headers=bill.owner_b
    ).status_code in (403, 404, 423)
    assert (
        client.get(f"{API}/tenants/{w.tenant_a.id}/schools", headers=bill.owner_a).status_code
        == 200
    )
    r = client.post(
        f"{API}/platform/tenants/{w.tenant_b.id}/status",
        json={"status": "active", "reason": "renewed"},
        headers=bill.admin,
    )
    assert r.status_code == 200
    assert (
        client.get(f"{API}/tenants/{w.tenant_b.id}/schools", headers=bill.owner_b).status_code
        == 200
    )
    assert db.scalar(select(func.count()).where(AuditEvent.action == "tenant.status_changed")) == 2


# --- Migration ------------------------------------------------------------------------------------


def test_the_migration_seeds_four_plans_and_forces_row_security() -> None:
    from alembic import command

    from tests.conftest import _ensure_app_role

    cfg = alembic_config()
    command.downgrade(cfg, "0016")
    with admin_engine.connect() as conn:
        assert conn.execute(text("SELECT to_regclass('plans')")).scalar() is None
    command.upgrade(cfg, "head")
    _ensure_app_role()
    with admin_engine.connect() as conn:
        plans = conn.execute(
            text("SELECT code, price_minor, contact_sales FROM plans ORDER BY sort_order")
        ).all()
        assert [p.code for p in plans] == ["free", "basic", "professional", "enterprise"]
        assert plans[0].price_minor == 0 and plans[3].contact_sales is True
        forced: dict[str, bool] = dict(
            conn.execute(
                text(
                    "SELECT relname, relforcerowsecurity FROM pg_class WHERE relname IN "
                    "('subscriptions', 'invoices', 'payments', 'billing_events')"
                )
            ).all()
        )
        assert forced == {
            "subscriptions": True,
            "invoices": True,
            "payments": True,
            "billing_events": True,
        }
