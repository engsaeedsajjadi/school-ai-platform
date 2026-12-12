"""Real outside channels for the notification tests (phase 8).

- Email goes over SMTP to Mailpit (a real SMTP server in the dev stack and in CI); the test
  reads what arrived from Mailpit's HTTP API.
- Web Push goes to a local HTTP receiver on 127.0.0.1 that checks the VAPID JWT and decrypts
  the body with the independent `http_ece` library, as a browser's push service would.
- SMS goes to a local server that speaks Kavenegar's REST contract (the real provider needs a
  paid account; a live send is recorded as BLOCKED in EXECUTION_STATUS.md).

Every key here is made at test time; nothing is a real credential.
"""

import base64
import json
import os
import secrets
import threading
import urllib.parse
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import http_ece
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from school_api.core.config import get_settings

MAILPIT_URL = os.environ.get("SCHOOL_TEST_MAILPIT_URL", "http://localhost:8025")
SMTP_HOST = os.environ.get("SCHOOL_TEST_SMTP_HOST", "localhost")
SMTP_PORT = os.environ.get("SCHOOL_TEST_SMTP_PORT", "1025")


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


@dataclass
class Received:
    path: str
    headers: dict[str, str]
    body: bytes


@dataclass
class LocalServer:
    """An HTTP server on 127.0.0.1 that records each POST and answers from a queue of status
    codes (200 once the queue is empty)."""

    replies: list[int] = field(default_factory=list)
    got: list[Received] = field(default_factory=list)
    body_for: Any = None  # callable(Received) -> bytes for a 200 answer
    server: ThreadingHTTPServer | None = None

    def start(self) -> "LocalServer":
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                rec = Received(
                    self.path,
                    {k.lower(): v for k, v in self.headers.items()},
                    self.rfile.read(size),
                )
                outer.got.append(rec)
                code = outer.replies.pop(0) if outer.replies else 200
                payload = outer.body_for(rec, code) if outer.body_for else b""
                self.send_response(code)
                self.send_header("Content-Length", str(len(payload)))
                if code == 201:
                    self.send_header("Location", f"{self.path}/msg/{len(outer.got)}")
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: object) -> None:  # keep test output clean
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    @property
    def base(self) -> str:
        assert self.server is not None
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()


@dataclass
class Browser:
    """One browser's push subscription: its own P-256 key pair and auth secret."""

    endpoint: str
    private_key: ec.EllipticCurvePrivateKey
    auth: bytes

    @property
    def keys(self) -> dict[str, str]:
        pub = self.private_key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        return {"p256dh": b64u(pub), "auth": b64u(self.auth)}

    def decrypt(self, body: bytes) -> dict[str, Any]:
        plain = http_ece.decrypt(
            body, private_key=self.private_key, auth_secret=self.auth, version="aes128gcm"
        )
        return dict(json.loads(plain))


@dataclass
class Channels:
    push: LocalServer
    sms: LocalServer
    sms_key: str
    vapid_public: str

    def browser(self, name: str) -> Browser:
        return Browser(
            f"{self.push.base}/push/{name}",
            ec.generate_private_key(ec.SECP256R1()),
            secrets.token_bytes(16),
        )

    def check_vapid(self, rec: Received) -> dict[str, Any]:
        """The Authorization header a push service checks (RFC 8292)."""
        scheme, _, rest = rec.headers["authorization"].partition(" ")
        assert scheme == "vapid"
        parts = dict(p.strip().split("=", 1) for p in rest.split(","))
        assert parts["k"] == self.vapid_public
        pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(parts["k"]))
        claims: dict[str, Any] = jwt.decode(
            parts["t"], pub, algorithms=["ES256"], audience=self.push.base
        )
        assert claims["sub"] == "mailto:ops@school.example"
        return claims

    def sms_sent(self) -> list[dict[str, str]]:
        out = []
        for rec in self.sms.got:
            assert rec.path == f"/v1/{self.sms_key}/sms/send.json"
            form = urllib.parse.parse_qs(rec.body.decode())
            out.append({k: v[0] for k, v in form.items()})
        return out


def mailpit(path: str, method: str = "GET") -> Any:
    req = urllib.request.Request(f"{MAILPIT_URL}/api/v1{path}", method=method)  # noqa: S310
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - local test server
        raw = r.read()
        kind = r.headers.get("Content-Type", "")
    return json.loads(raw) if raw and "json" in kind else raw.decode()


def mails_to(address: str) -> list[dict[str, Any]]:
    """Every message Mailpit holds for `address`, oldest first, with headers and text."""
    found = mailpit(f"/search?query={urllib.parse.quote('to:' + address)}")
    out = []
    for m in reversed(found["messages"]):
        full = mailpit(f"/message/{m['ID']}")
        full["Headers"] = mailpit(f"/message/{m['ID']}/headers")
        out.append(full)
    return out


def _kavenegar_reply(rec: Received, code: int) -> bytes:
    ok = code == 200
    doc = {
        "return": {"status": code, "message": "تایید شد" if ok else "خطا"},
        "entries": [{"messageid": 8792343 + len(rec.body)}] if ok else [],
    }
    return json.dumps(doc).encode()


@pytest.fixture
def channels(monkeypatch: pytest.MonkeyPatch) -> Iterator[Channels]:
    """Turn on email, SMS and Web Push for the app under test, against local servers."""
    try:
        mailpit("/messages", method="DELETE")
    except OSError as exc:  # pragma: no cover - the dev stack is missing Mailpit
        pytest.fail(f"Mailpit is not running at {MAILPIT_URL}: {exc}")
    vapid = ec.generate_private_key(ec.SECP256R1())
    pem = vapid.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    push = LocalServer(body_for=lambda rec, code: b"").start()
    sms = LocalServer(body_for=_kavenegar_reply).start()
    sms_key = "test-" + secrets.token_hex(12)
    env = {
        "SCHOOL_PUBLIC_WEB_URL": "http://school.localhost:3000",
        "SCHOOL_SMTP_HOST": SMTP_HOST,
        "SCHOOL_SMTP_PORT": SMTP_PORT,
        "SCHOOL_SMTP_SECURITY": "none",
        "SCHOOL_SMTP_FROM": "School <no-reply@school.example>",
        "SCHOOL_SMS_PROVIDER": "kavenegar",
        "SCHOOL_SMS_API_KEY": sms_key,
        "SCHOOL_SMS_SENDER": "10004346",
        "SCHOOL_SMS_API_BASE_URL": sms.base,
        "SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY": pem,
        "SCHOOL_WEBPUSH_SUBJECT": "mailto:ops@school.example",
        "SCHOOL_WEBPUSH_ALLOW_INSECURE_ENDPOINTS": "true",
        "SCHOOL_NOTIFY_MAX_ATTEMPTS": "3",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    pub = vapid.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    yield Channels(push, sms, sms_key, b64u(pub))
    push.stop()
    sms.stop()
    monkeypatch.undo()
    get_settings.cache_clear()
