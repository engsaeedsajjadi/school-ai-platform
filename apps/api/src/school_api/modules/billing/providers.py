"""Payment gateway adapters (ADR-0024). Each one turns an invoice into a checkout, and turns
the gateway's answer into a `Confirmation` the service applies. Nothing above this module
knows a gateway's wire format.

- manual: bank transfer or cash. The super admin records the reference; no outside call.
- stripe: Checkout Sessions. The money is confirmed only by a signed webhook
  (HMAC-SHA256 over the raw body, 5-minute tolerance), never by the browser's return.
- zarinpal (v4): a payment request returns an Authority; the buyer comes back to our callback,
  and the payment counts only after our server's own `verify` call succeeds.

Keys come from the environment (SCHOOL_STRIPE_SECRET_KEY, SCHOOL_STRIPE_WEBHOOK_SECRET,
SCHOOL_ZARINPAL_MERCHANT_ID) and never reach a log, an error or an API answer.
"""

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

from school_api.core.config import Settings
from school_api.core.errors import AppError


class GatewayError(Exception):
    """The gateway could not be reached or refused the request. `code` is safe to show."""

    def __init__(self, code: str, transient: bool) -> None:
        super().__init__(code)
        self.code = code
        self.transient = transient


@dataclass(frozen=True)
class CheckoutStart:
    provider_ref: str
    redirect_url: str


@dataclass(frozen=True)
class Confirmation:
    """What the gateway says happened to one checkout."""

    provider_ref: str
    succeeded: bool
    amount_minor: int | None
    currency: str | None
    provider_payment_id: str | None = None
    failure_code: str | None = None
    # True when the gateway says it had already confirmed this payment before.
    already_confirmed: bool = False


class Provider(Protocol):
    name: str
    supports_refund: bool

    def start(
        self,
        *,
        invoice_number: str,
        amount_minor: int,
        currency: str,
        description: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> CheckoutStart: ...

    def refund(
        self, *, provider_payment_id: str, amount_minor: int, idempotency_key: str
    ) -> str: ...


def _check_endpoint(settings: Settings, url: str) -> None:
    if not url.startswith("https://") and not settings.billing_allow_insecure_endpoints:
        raise GatewayError("insecure_endpoint", transient=False)


def _request(
    settings: Settings,
    url: str,
    *,
    data: bytes,
    headers: dict[str, str],
) -> tuple[int, dict[str, Any]]:
    _check_endpoint(settings, url)
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")  # noqa: S310
    try:
        with urllib.request.urlopen(  # noqa: S310 - scheme checked above
            req, timeout=settings.billing_timeout_seconds
        ) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except TimeoutError:
        raise GatewayError("timeout", transient=True) from None
    except (urllib.error.URLError, ConnectionError, OSError):
        raise GatewayError("unreachable", transient=True) from None
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        raise GatewayError("bad_response", transient=status >= 500) from None
    if not isinstance(body, dict):
        raise GatewayError("bad_response", transient=False)
    return status, body


# --- Stripe ----------------------------------------------------------------------------------


def _form(prefix: str, value: Any, out: list[tuple[str, str]]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            _form(f"{prefix}[{k}]", v, out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _form(f"{prefix}[{i}]", v, out)
    else:
        out.append((prefix, str(value)))


def stripe_form(params: dict[str, Any]) -> bytes:
    """Stripe's form encoding: nested keys as a[b][0][c]=v."""
    out: list[tuple[str, str]] = []
    for k, v in params.items():
        _form(k, v, out)
    return urllib.parse.urlencode(out).encode()


@dataclass
class Stripe:
    settings: Settings
    name: str = "stripe"
    supports_refund: bool = True

    def _key(self) -> str:
        if self.settings.stripe_secret_key is None:
            raise GatewayError("not_configured", transient=False)
        return self.settings.stripe_secret_key.get_secret_value()

    def _post(self, path: str, params: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        status, body = _request(
            self.settings,
            self.settings.stripe_api_base.rstrip("/") + path,
            data=stripe_form(params),
            headers={
                "Authorization": f"Bearer {self._key()}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Idempotency-Key": idempotency_key,
                "Accept": "application/json",
            },
        )
        if status >= 400:
            err = body.get("error") if isinstance(body.get("error"), dict) else {}
            code = str((err or {}).get("code") or (err or {}).get("type") or f"http_{status}")
            raise GatewayError(code[:64], transient=status == 429 or status >= 500)
        return body

    def start(
        self,
        *,
        invoice_number: str,
        amount_minor: int,
        currency: str,
        description: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> CheckoutStart:
        body = self._post(
            "/v1/checkout/sessions",
            {
                "mode": "payment",
                "success_url": success_url,
                "cancel_url": cancel_url,
                "client_reference_id": invoice_number,
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {
                            "currency": currency.lower(),
                            "unit_amount": amount_minor,
                            "product_data": {"name": description[:250]},
                        },
                    }
                ],
                "metadata": metadata,
                "payment_intent_data": {"metadata": metadata},
            },
            idempotency_key,
        )
        sid, url = body.get("id"), body.get("url")
        if not isinstance(sid, str) or not isinstance(url, str) or not url.startswith("https://"):
            raise GatewayError("bad_response", transient=False)
        return CheckoutStart(provider_ref=sid, redirect_url=url)

    def refund(self, *, provider_payment_id: str, amount_minor: int, idempotency_key: str) -> str:
        body = self._post(
            "/v1/refunds",
            {"payment_intent": provider_payment_id, "amount": amount_minor},
            idempotency_key,
        )
        rid = body.get("id")
        if not isinstance(rid, str):
            raise GatewayError("bad_response", transient=False)
        return rid


@dataclass(frozen=True)
class StripeEvent:
    event_id: str
    event_type: str
    confirmation: Confirmation | None


def stripe_verify(
    settings: Settings, raw_body: bytes, signature_header: str | None, now: float | None = None
) -> dict[str, Any]:
    """Check the Stripe-Signature header the way Stripe documents it: t=<ts>,v1=<sig>[,...];
    the signed text is "<ts>.<raw body>", HMAC-SHA256 with the endpoint secret, hex."""
    if settings.stripe_webhook_secret is None:
        raise AppError(503, "billing_unavailable", "Card payments are not configured")
    if not signature_header:
        raise AppError(400, "invalid_signature", "The webhook signature is missing")
    ts: int | None = None
    signatures: list[str] = []
    for part in signature_header.split(","):
        k, _, v = part.strip().partition("=")
        if k == "t" and v.isdigit():
            ts = int(v)
        elif k == "v1" and v:
            signatures.append(v)
    if ts is None or not signatures:
        raise AppError(400, "invalid_signature", "The webhook signature is malformed")
    now = time.time() if now is None else now
    if abs(now - ts) > settings.stripe_webhook_tolerance_seconds:
        raise AppError(400, "invalid_signature", "The webhook signature is too old")
    secret = settings.stripe_webhook_secret.get_secret_value().encode()
    expected = hmac.new(secret, f"{ts}.".encode() + raw_body, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in signatures):
        raise AppError(400, "invalid_signature", "The webhook signature does not match")
    try:
        event = json.loads(raw_body)
    except ValueError:
        raise AppError(400, "invalid_payload", "The webhook body is not JSON") from None
    if not isinstance(event, dict):
        raise AppError(400, "invalid_payload", "The webhook body is not an event")
    return event


_STRIPE_PAID = ("checkout.session.completed", "checkout.session.async_payment_succeeded")
_STRIPE_FAILED = ("checkout.session.async_payment_failed", "checkout.session.expired")


def stripe_event(event: dict[str, Any]) -> StripeEvent:
    event_id, event_type = event.get("id"), event.get("type")
    if not isinstance(event_id, str) or not isinstance(event_type, str):
        raise AppError(400, "invalid_payload", "The event has no id or type")
    obj = (event.get("data") or {}).get("object") if isinstance(event.get("data"), dict) else None
    if not isinstance(obj, dict) or obj.get("object") != "checkout.session":
        return StripeEvent(event_id, event_type, None)
    sid = obj.get("id")
    if not isinstance(sid, str):
        return StripeEvent(event_id, event_type, None)
    amount = obj.get("amount_total")
    currency = obj.get("currency")
    pi = obj.get("payment_intent")
    conf: Confirmation | None = None
    if event_type in _STRIPE_PAID and obj.get("payment_status") == "paid":
        conf = Confirmation(
            provider_ref=sid,
            succeeded=True,
            amount_minor=amount if isinstance(amount, int) else None,
            currency=currency.upper() if isinstance(currency, str) else None,
            provider_payment_id=pi if isinstance(pi, str) else None,
        )
    elif event_type in _STRIPE_FAILED:
        conf = Confirmation(
            provider_ref=sid,
            succeeded=False,
            amount_minor=None,
            currency=None,
            failure_code="expired" if event_type.endswith("expired") else "payment_failed",
        )
    return StripeEvent(event_id, event_type, conf)


# --- Zarinpal ---------------------------------------------------------------------------------


@dataclass
class Zarinpal:
    settings: Settings
    name: str = "zarinpal"
    # Zarinpal has no refund API for ordinary merchants: refunds are recorded by hand.
    supports_refund: bool = False

    def _merchant(self) -> str:
        if self.settings.zarinpal_merchant_id is None:
            raise GatewayError("not_configured", transient=False)
        return self.settings.zarinpal_merchant_id.get_secret_value()

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        status, answer = _request(
            self.settings,
            self.settings.zarinpal_api_base.rstrip("/") + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        if status >= 500:
            raise GatewayError(f"http_{status}", transient=True)
        return answer

    @staticmethod
    def _error_code(answer: dict[str, Any]) -> str:
        errors = answer.get("errors")
        if isinstance(errors, dict) and "code" in errors:
            return f"zarinpal_{errors['code']}"
        return "bad_response"

    def start(
        self,
        *,
        invoice_number: str,
        amount_minor: int,
        currency: str,
        description: str,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
        metadata: dict[str, str],
    ) -> CheckoutStart:
        if currency != "IRR":
            raise GatewayError("currency_not_supported", transient=False)
        answer = self._post(
            "/pg/v4/payment/request.json",
            {
                "merchant_id": self._merchant(),
                "amount": amount_minor,
                "currency": "IRR",
                "callback_url": success_url,
                "description": description[:255],
                "metadata": {"order_id": invoice_number},
            },
        )
        data = answer.get("data")
        if not isinstance(data, dict) or data.get("code") != 100:
            raise GatewayError(self._error_code(answer), transient=False)
        authority = data.get("authority")
        if not isinstance(authority, str) or not authority:
            raise GatewayError("bad_response", transient=False)
        url = self.settings.zarinpal_api_base.rstrip("/") + "/pg/StartPay/" + authority
        return CheckoutStart(provider_ref=authority, redirect_url=url)

    def verify(self, *, authority: str, amount_minor: int) -> Confirmation:
        answer = self._post(
            "/pg/v4/payment/verify.json",
            {"merchant_id": self._merchant(), "authority": authority, "amount": amount_minor},
        )
        data = answer.get("data")
        code = data.get("code") if isinstance(data, dict) else None
        if isinstance(data, dict) and code in (100, 101):
            ref = data.get("ref_id")
            return Confirmation(
                provider_ref=authority,
                succeeded=True,
                # Zarinpal checks the amount we send against the one it charged.
                amount_minor=amount_minor,
                currency="IRR",
                provider_payment_id=str(ref) if ref is not None else None,
                already_confirmed=code == 101,
            )
        return Confirmation(
            provider_ref=authority,
            succeeded=False,
            amount_minor=None,
            currency=None,
            failure_code=self._error_code(answer),
        )

    def refund(self, *, provider_payment_id: str, amount_minor: int, idempotency_key: str) -> str:
        raise GatewayError("refund_not_supported", transient=False)


@dataclass
class Manual:
    name: str = "manual"
    supports_refund: bool = False

    def start(self, **_: Any) -> CheckoutStart:
        raise GatewayError("manual_has_no_checkout", transient=False)

    def refund(self, *, provider_payment_id: str, amount_minor: int, idempotency_key: str) -> str:
        raise GatewayError("refund_not_supported", transient=False)


def configured(settings: Settings, name: str) -> bool:
    if name == "manual":
        return True
    if name == "stripe":
        return settings.stripe_secret_key is not None and settings.stripe_webhook_secret is not None
    if name == "zarinpal":
        return settings.zarinpal_merchant_id is not None
    return False


def get(settings: Settings, name: str) -> Stripe | Zarinpal | Manual:
    if name == "stripe":
        return Stripe(settings)
    if name == "zarinpal":
        return Zarinpal(settings)
    if name == "manual":
        return Manual()
    raise KeyError(name)
