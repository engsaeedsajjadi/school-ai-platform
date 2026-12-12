"""Outside channels behind one small interface (ADR-0020): email over SMTP, SMS through a
provider adapter, Web Push (RFC 8030 delivery, RFC 8291 message encryption, RFC 8292 VAPID),
and native push for the mobile app through FCM HTTP v1 (ADR-0023). Every sender raises
`TransientSendError` (try again later) or `PermanentSendError` (give up) with a short code;
nothing a sender raises or logs carries a recipient address, a key or a body.
"""

import base64
import email.policy
import hashlib
import json
import os
import smtplib
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Any, Protocol

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from school_api.core.config import Settings


class SendError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class TransientSendError(SendError):
    """The channel may work later: network, timeout, provider 5xx, throttling."""


class PermanentSendError(SendError):
    """Trying again will not help: rejected address, bad credentials, gone subscription."""


@dataclass(frozen=True)
class Sent:
    provider: str
    message_id: str | None = None


# --- Email --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    unsubscribe_url: str | None = None
    # Optional HTML alternative (a branded header); the plain text stays the first part.
    html: str | None = None


class EmailSender(Protocol):
    def send(self, msg: Email) -> Sent: ...


class SmtpSender:
    def __init__(self, settings: Settings) -> None:
        if not settings.smtp_host or not settings.smtp_from:
            raise ValueError("SMTP is not configured")
        self.s = settings

    def _build(self, msg: Email) -> EmailMessage:
        # RFC 5322 allows 998 characters a line. The default (78) would fold the long
        # List-Unsubscribe URL into RFC 2047 encoded words, which mail clients then ignore.
        m = EmailMessage(policy=email.policy.default.clone(max_line_length=998))
        m["From"] = self.s.smtp_from
        m["To"] = msg.to
        m["Subject"] = msg.subject
        domain = (self.s.smtp_from or "").rsplit("@", 1)[-1].strip("> ") or None
        m["Message-ID"] = make_msgid(domain=domain)
        m["Auto-Submitted"] = "auto-generated"  # RFC 3834: no auto-replies to this
        if msg.unsubscribe_url:
            # RFC 2369 and RFC 8058 one-click: mail clients show an unsubscribe button.
            m["List-Unsubscribe"] = f"<{msg.unsubscribe_url}>"
            m["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        m.set_content(msg.text)
        if msg.html:
            m.add_alternative(msg.html, subtype="html")
        return m

    def send(self, msg: Email) -> Sent:
        m = self._build(msg)
        s = self.s
        ctx = ssl.create_default_context()
        try:
            if s.smtp_security == "ssl":
                client: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_host or "", s.smtp_port, timeout=s.smtp_timeout_seconds, context=ctx
                )
            else:
                client = smtplib.SMTP(
                    s.smtp_host or "", s.smtp_port, timeout=s.smtp_timeout_seconds
                )
            with client:
                if s.smtp_security == "starttls":
                    client.starttls(context=ctx)
                if s.smtp_username and s.smtp_password:
                    client.login(s.smtp_username, s.smtp_password.get_secret_value())
                refused = client.send_message(m)
        except smtplib.SMTPAuthenticationError:
            raise PermanentSendError("smtp_auth") from None
        except smtplib.SMTPRecipientsRefused:
            raise PermanentSendError("smtp_rejected") from None
        except smtplib.SMTPResponseException as exc:
            raise (PermanentSendError if 500 <= exc.smtp_code < 600 else TransientSendError)(
                f"smtp_{exc.smtp_code}"
            ) from None
        except (smtplib.SMTPException, OSError):
            raise TransientSendError("smtp_unavailable") from None
        if refused:
            raise PermanentSendError("smtp_rejected")
        return Sent("smtp", str(m["Message-ID"]))


# --- SMS ----------------------------------------------------------------------------------


class SmsSender(Protocol):
    def send(self, phone: str, text: str) -> Sent: ...


def _post_form(url: str, data: dict[str, str], timeout: float) -> tuple[int, bytes]:
    if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
        raise PermanentSendError("provider_url")
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(  # noqa: S310 - scheme checked above
        url, data=body, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return r.status, r.read(64 * 1024)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(64 * 1024)
    except (urllib.error.URLError, OSError, TimeoutError):
        raise TransientSendError("provider_unavailable") from None


class KavenegarSms:
    """Kavenegar's REST API (https://kavenegar.com/rest.html). The API key is part of the
    URL path by the provider's design, so the URL is never logged or stored."""

    name = "kavenegar"

    def __init__(self, settings: Settings, base_url: str = "https://api.kavenegar.com") -> None:
        if settings.sms_api_key is None:
            raise ValueError("SMS is not configured")
        self.key = settings.sms_api_key.get_secret_value()
        self.sender = settings.sms_sender
        self.timeout = settings.sms_timeout_seconds
        self.base = base_url.rstrip("/")

    def send(self, phone: str, text: str) -> Sent:
        data = {"receptor": phone, "message": text}
        if self.sender:
            data["sender"] = self.sender
        key = urllib.parse.quote(self.key, safe="")
        status, raw = _post_form(f"{self.base}/v1/{key}/sms/send.json", data, self.timeout)
        try:
            doc: dict[str, Any] = json.loads(raw or b"{}")
        except ValueError:
            doc = {}
        code = int((doc.get("return") or {}).get("status") or status)
        if code == 200:
            entries = doc.get("entries") or [{}]
            return Sent(self.name, str(entries[0].get("messageid") or "") or None)
        # 401-403: key or account problem; 411-418: bad receptor or message; 5xx: try later.
        if code >= 500 or code == 429:
            raise TransientSendError(f"sms_{code}")
        raise PermanentSendError(f"sms_{code}")


def sms_sender(settings: Settings) -> SmsSender | None:
    if not settings.sms_configured:
        return None
    if settings.sms_provider == "kavenegar":
        return KavenegarSms(settings, settings.sms_api_base_url)
    return None


# --- Web Push -----------------------------------------------------------------------------


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def vapid_private_key(settings: Settings) -> ec.EllipticCurvePrivateKey:
    if settings.webpush_vapid_private_key is None:
        raise ValueError("Web Push is not configured")
    key = serialization.load_pem_private_key(
        settings.webpush_vapid_private_key.get_secret_value().encode(), password=None
    )
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != "secp256r1":
        raise ValueError("SCHOOL_WEBPUSH_VAPID_PRIVATE_KEY must be a P-256 key")
    return key


def vapid_public_key(settings: Settings) -> str:
    """The applicationServerKey a browser subscribes with (uncompressed point, base64url)."""
    pub = vapid_private_key(settings).public_key()
    return _b64u(
        pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )


def encrypt_payload(plaintext: bytes, p256dh: str, auth: str) -> bytes:
    """RFC 8291 message encryption with the aes128gcm content coding (RFC 8188), one record."""
    ua_public = _unb64u(p256dh)
    auth_secret = _unb64u(auth)
    if len(ua_public) != 65 or len(auth_secret) != 16:
        raise PermanentSendError("push_bad_keys")
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    as_private = ec.generate_private_key(ec.SECP256R1())
    as_public = as_private.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    shared = as_private.exchange(ec.ECDH(), ua_key)
    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=b"WebPush: info\x00" + ua_public + as_public,
    ).derive(shared)
    salt = os.urandom(16)
    cek = HKDF(
        algorithm=hashes.SHA256(), length=16, salt=salt, info=b"Content-Encoding: aes128gcm\x00"
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(), length=12, salt=salt, info=b"Content-Encoding: nonce\x00"
    ).derive(ikm)
    record_size = 4096
    if len(plaintext) > record_size - 17 - 86:
        raise PermanentSendError("push_payload_too_large")
    ciphertext = AESGCM(cek).encrypt(nonce, plaintext + b"\x02", None)  # \x02: last record
    header = salt + record_size.to_bytes(4, "big") + bytes([len(as_public)]) + as_public
    return header + ciphertext


def vapid_header(settings: Settings, endpoint: str, now: int | None = None) -> str:
    parts = urllib.parse.urlsplit(endpoint)
    audience = f"{parts.scheme}://{parts.netloc}"
    claims = {
        "aud": audience,
        "exp": (now or int(time.time())) + 12 * 3600,  # RFC 8292: at most 24 hours
        "sub": settings.webpush_subject,
    }
    token = jwt.encode(claims, vapid_private_key(settings), algorithm="ES256")
    return f"vapid t={token}, k={vapid_public_key(settings)}"


def endpoint_allowed(settings: Settings, endpoint: str) -> bool:
    """Only the browsers' push services: the endpoint comes from a client, and posting to an
    arbitrary URL from the server would be a request forgery (SSRF)."""
    parts = urllib.parse.urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https":
        return settings.webpush_allow_insecure_endpoints and host == "127.0.0.1"
    if parts.username or parts.password or (parts.port not in (None, 443)):
        return False
    return any(host == h or host.endswith("." + h) for h in settings.webpush_allowed_hosts)


@dataclass(frozen=True)
class PushTarget:
    endpoint: str
    p256dh: str
    auth: str


class WebPushSender:
    name = "webpush"

    def __init__(self, settings: Settings) -> None:
        if not settings.push_configured:
            raise ValueError("Web Push is not configured")
        self.s = settings

    def send(self, target: PushTarget, payload: dict[str, Any], urgent: bool = False) -> Sent:
        if not endpoint_allowed(self.s, target.endpoint):
            raise PermanentSendError("push_endpoint_not_allowed")
        body = encrypt_payload(
            json.dumps(payload, ensure_ascii=False).encode(), target.p256dh, target.auth
        )
        req = urllib.request.Request(  # noqa: S310 - endpoint checked against the allowlist
            target.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": str(self.s.webpush_ttl_seconds),
                "Urgency": "high" if urgent else "normal",
                "Authorization": vapid_header(self.s, target.endpoint),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.s.webpush_timeout_seconds) as r:  # noqa: S310
                return Sent(self.name, r.headers.get("Location"))
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410):
                raise PermanentSendError("push_gone") from None
            if exc.code == 429 or exc.code >= 500:
                raise TransientSendError(f"push_{exc.code}") from None
            raise PermanentSendError(f"push_{exc.code}") from None
        except (urllib.error.URLError, OSError, TimeoutError):
            raise TransientSendError("push_unavailable") from None


def endpoint_hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


# --- Native push: Firebase Cloud Messaging HTTP v1 (ADR-0023) ------------------------------

FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
FCM_HOST = "fcm.googleapis.com"
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105 - a URL, not a secret


def _fcm_url_allowed(settings: Settings, url: str, https_url: str) -> bool:
    """Only Google's own endpoints, or a loopback receiver when tests allow it."""
    parts = urllib.parse.urlsplit(url)
    if url.rstrip("/") == https_url.rstrip("/") or url.startswith(https_url.rstrip("/") + "/"):
        return parts.scheme == "https"
    return (
        settings.fcm_allow_insecure_endpoints
        and parts.scheme == "http"
        and parts.hostname == "127.0.0.1"
    )


@dataclass(frozen=True)
class ServiceAccount:
    client_email: str
    private_key: Any
    token_uri: str


def fcm_service_account(settings: Settings) -> ServiceAccount:
    if settings.fcm_service_account_json is None:
        raise PermanentSendError("channel_off")
    try:
        info = json.loads(settings.fcm_service_account_json.get_secret_value())
        key = serialization.load_pem_private_key(info["private_key"].encode(), password=None)
        account = ServiceAccount(
            str(info["client_email"]), key, str(info.get("token_uri") or GOOGLE_TOKEN_URI)
        )
    except (ValueError, KeyError, TypeError):
        raise PermanentSendError("fcm_bad_credentials") from None
    if not _fcm_url_allowed(settings, account.token_uri, GOOGLE_TOKEN_URI):
        raise PermanentSendError("fcm_bad_credentials")
    return account


@dataclass
class _CachedToken:
    value: str
    expires_at: float


_fcm_tokens: dict[str, _CachedToken] = {}


def fcm_access_token(settings: Settings, now: float | None = None) -> str:
    """An OAuth access token for FCM from a signed service-account assertion (RFC 7523),
    cached until a minute before it expires."""
    account = fcm_service_account(settings)
    at = time.time() if now is None else now
    cached = _fcm_tokens.get(account.client_email)
    if cached is not None and cached.expires_at - 60 > at:
        return cached.value
    assertion = jwt.encode(
        {
            "iss": account.client_email,
            "scope": FCM_SCOPE,
            "aud": account.token_uri,
            "iat": int(at),
            "exp": int(at) + 3600,
        },
        account.private_key,
        algorithm="RS256",
    )
    try:
        status, body = _post_form(
            account.token_uri,
            {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
            settings.fcm_timeout_seconds,
        )
    except (urllib.error.URLError, OSError, TimeoutError):
        raise TransientSendError("fcm_unavailable") from None
    if status != 200:
        if status == 429 or status >= 500:
            raise TransientSendError(f"fcm_token_{status}")
        raise PermanentSendError("fcm_bad_credentials")
    try:
        data = json.loads(body)
        token = str(data["access_token"])
        ttl = int(data.get("expires_in", 3600))
    except (ValueError, KeyError, TypeError):
        raise TransientSendError("fcm_token_bad_response") from None
    _fcm_tokens[account.client_email] = _CachedToken(token, at + ttl)
    return token


class FcmSender:
    """Sends one message to one device registration token."""

    name = "fcm"

    def __init__(self, settings: Settings) -> None:
        if not settings.fcm_configured:
            raise ValueError("FCM is not configured")
        if not _fcm_url_allowed(settings, settings.fcm_endpoint, f"https://{FCM_HOST}"):
            raise ValueError("SCHOOL_FCM_ENDPOINT must be Google's FCM endpoint")
        self.s = settings

    def send(self, token: str, payload: dict[str, Any], urgent: bool = False) -> Sent:
        access = fcm_access_token(self.s)
        message = {
            "message": {
                "token": token,
                "notification": {"title": payload["title"], "body": payload["body"]},
                # Data values must be strings; the app opens `link` when the user taps.
                "data": {"id": str(payload["id"]), "link": str(payload.get("link") or "/")},
                "android": {"priority": "HIGH" if urgent else "NORMAL"},
                "apns": {"headers": {"apns-priority": "10" if urgent else "5"}},
            }
        }
        url = f"{self.s.fcm_endpoint.rstrip('/')}/v1/projects/{self.s.fcm_project_id}/messages:send"
        req = urllib.request.Request(  # noqa: S310 - endpoint checked in __init__
            url,
            data=json.dumps(message, ensure_ascii=False).encode(),
            method="POST",
            headers={"Authorization": f"Bearer {access}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.s.fcm_timeout_seconds) as r:  # noqa: S310
                name = json.loads(r.read() or b"{}").get("name")
                return Sent(self.name, name if isinstance(name, str) else None)
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:2000].decode(errors="replace")
            if exc.code == 404 or (exc.code == 400 and "UNREGISTERED" in detail):
                raise PermanentSendError("push_gone") from None
            if exc.code == 400:
                raise PermanentSendError("push_bad_token") from None
            if exc.code in (401, 403):
                # A stale or revoked access token: forget it so the retry signs a new one.
                _fcm_tokens.clear()
                raise TransientSendError(f"fcm_{exc.code}") from None
            if exc.code == 429 or exc.code >= 500:
                raise TransientSendError(f"fcm_{exc.code}") from None
            raise PermanentSendError(f"fcm_{exc.code}") from None
        except (urllib.error.URLError, OSError, TimeoutError):
            raise TransientSendError("fcm_unavailable") from None


def device_token_hash(token: str) -> str:
    return hashlib.sha256(b"fcm:" + token.encode()).hexdigest()
