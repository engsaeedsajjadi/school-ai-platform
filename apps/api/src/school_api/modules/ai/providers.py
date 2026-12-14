"""Model provider adapters (ADR-0021).

The engine talks to models only through `ChatProvider` and `EmbeddingProvider`. Two chat
adapters ship: `OpenAICompatible` speaks the de-facto /chat/completions protocol that
self-hosted servers (Ollama, vLLM, llama.cpp, LocalAI) and most gateways expose;
`AnthropicClaude` uses the official Anthropic SDK. Google Gemini is served by
`OpenAICompatible` through Google's OpenAI-compatible endpoint (D-110). A new vendor is a new
adapter, nothing else changes.

Every failure becomes a `ProviderError` with a short code and whether a retry elsewhere can
help. Provider error bodies are never passed on: they can echo the request.
"""

import json
import logging
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

import anthropic

logger = logging.getLogger("school_api.ai")

Finish = Literal["stop", "length", "refusal"]


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    finish: Finish
    input_tokens: int
    output_tokens: int
    model: str


class ProviderError(Exception):
    def __init__(self, code: str, *, transient: bool) -> None:
        super().__init__(code)
        self.code = code
        self.transient = transient


@dataclass(frozen=True)
class Pricing:
    input_per_mtok: Decimal = Decimal(0)
    output_per_mtok: Decimal = Decimal(0)

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        m = Decimal(1_000_000)
        return (
            Decimal(input_tokens) * self.input_per_mtok / m
            + Decimal(output_tokens) * self.output_per_mtok / m
        ).quantize(Decimal("0.000001"))


class ChatProvider(Protocol):
    name: str  # adapter kind, e.g. "openai"
    model: str
    external: bool
    pricing: Pricing

    def complete(
        self,
        system: str,
        messages: list[ChatMessage],
        max_tokens: int,
        *,
        json_output: bool = False,
    ) -> Completion:
        """`json_output` asks for one JSON object where the provider can enforce it."""
        ...


# A provider may also offer `stream(system, messages, max_tokens) -> Iterator[str | Completion]`:
# text pieces as the model writes them, then one Completion with the whole text and usage. The
# gateway uses it when present and falls back to `complete` (one piece) otherwise (REM-012).
StreamItem = str | Completion


class EmbeddingProvider(Protocol):
    name: str
    model: str
    external: bool
    pricing: Pricing

    def embed(self, texts: list[str]) -> tuple[list[list[float]], int]: ...


def _http_error(status: int) -> ProviderError:
    if status == 429:
        return ProviderError("rate_limited", transient=True)
    if status >= 500:
        return ProviderError(f"http_{status}", transient=True)
    if status in (401, 403):
        return ProviderError("auth_failed", transient=False)
    if status == 404:
        return ProviderError("model_not_found", transient=False)
    return ProviderError(f"http_{status}", transient=False)


def _post_json(
    url: str, body: dict[str, Any], api_key: str | None, timeout: float
) -> dict[str, Any]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(  # noqa: S310 - the URL is operator configuration, http(s) only
        url, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise _http_error(e.code) from None
    except TimeoutError:
        raise ProviderError("timeout", transient=True) from None
    except (urllib.error.URLError, ConnectionError, OSError):
        raise ProviderError("unreachable", transient=True) from None
    try:
        data = json.loads(raw)
    except ValueError:
        raise ProviderError("bad_response", transient=True) from None
    if not isinstance(data, dict):
        raise ProviderError("bad_response", transient=True)
    return data


@dataclass
class OpenAICompatible:
    base_url: str
    model: str
    api_key: str | None = None
    external: bool = True
    timeout: float = 60.0
    pricing: Pricing = field(default_factory=Pricing)
    name: str = "openai"

    def complete(
        self,
        system: str,
        messages: list[ChatMessage],
        max_tokens: int,
        *,
        json_output: bool = False,
    ) -> Completion:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": 0.3,
            "stream": False,
        }
        url = self.base_url.rstrip("/") + "/chat/completions"
        if json_output:
            # JSON mode keeps small local models to the asked shape. A server that does not know
            # the field answers 400; the same request is then sent once without it.
            try:
                data = _post_json(
                    url,
                    {**body, "response_format": {"type": "json_object"}},
                    self.api_key,
                    self.timeout,
                )
            except ProviderError as e:
                if e.code != "http_400":
                    raise
                data = _post_json(url, body, self.api_key, self.timeout)
        else:
            data = _post_json(url, body, self.api_key, self.timeout)
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
            reason = choice.get("finish_reason")
            usage = data.get("usage") or {}
            tokens_in = int(usage.get("prompt_tokens") or 0)
            tokens_out = int(usage.get("completion_tokens") or 0)
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("bad_response", transient=True) from None
        finish: Finish = (
            "length" if reason == "length" else "refusal" if reason == "content_filter" else "stop"
        )
        return Completion(
            str(text), finish, tokens_in, tokens_out, str(data.get("model") or self.model)
        )

    def stream(
        self, system: str, messages: list[ChatMessage], max_tokens: int
    ) -> Iterator[StreamItem]:
        """`/chat/completions` with `stream: true` (server-sent events)."""
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": 0.3,
            "stream": True,
            # Token counts in the last chunk; a server that does not know the field answers
            # 400 and the request is sent once more without it.
            "stream_options": {"include_usage": True},
        }
        url = self.base_url.rstrip("/") + "/chat/completions"
        try:
            resp = _open_stream(url, body, self.api_key, self.timeout)
        except ProviderError as e:
            if e.code != "http_400":
                raise
            body.pop("stream_options")
            resp = _open_stream(url, body, self.api_key, self.timeout)
        parts: list[str] = []
        reason: str | None = None
        tokens_in = tokens_out = 0
        model = self.model
        try:
            with resp:
                for data in _sse_data(resp):
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        raise ProviderError("bad_response", transient=True) from None
                    if not isinstance(chunk, dict):
                        continue
                    model = str(chunk.get("model") or model)
                    usage = chunk.get("usage") or {}
                    if usage:
                        tokens_in = int(usage.get("prompt_tokens") or 0)
                        tokens_out = int(usage.get("completion_tokens") or 0)
                    for choice in chunk.get("choices") or []:
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            parts.append(str(piece))
                            yield str(piece)
                        reason = choice.get("finish_reason") or reason
        except TimeoutError:
            raise ProviderError("timeout", transient=True) from None
        except (ConnectionError, OSError):
            raise ProviderError("unreachable", transient=True) from None
        finish: Finish = (
            "length" if reason == "length" else "refusal" if reason == "content_filter" else "stop"
        )
        yield Completion("".join(parts), finish, tokens_in, tokens_out, model)


def _open_stream(url: str, body: dict[str, Any], api_key: str | None, timeout: float) -> Any:
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(  # noqa: S310 - operator-configured http(s) URL
        url, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310
    except urllib.error.HTTPError as e:
        raise _http_error(e.code) from None
    except TimeoutError:
        raise ProviderError("timeout", transient=True) from None
    except (urllib.error.URLError, ConnectionError, OSError):
        raise ProviderError("unreachable", transient=True) from None


def _sse_data(resp: Any) -> Iterator[str]:
    """The `data:` payloads of a server-sent event stream, one event at a time."""
    lines: list[str] = []
    for raw in resp:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if not line:
            if lines:
                yield "\n".join(lines)
                lines = []
            continue
        if line.startswith("data:"):
            lines.append(line[5:].lstrip(" "))
    if lines:
        yield "\n".join(lines)


@dataclass
class OpenAIEmbeddings:
    base_url: str
    model: str
    api_key: str | None = None
    external: bool = True
    timeout: float = 60.0
    pricing: Pricing = field(default_factory=Pricing)
    name: str = "openai"

    def embed(self, texts: list[str]) -> tuple[list[list[float]], int]:
        data = _post_json(
            self.base_url.rstrip("/") + "/embeddings",
            {"model": self.model, "input": texts},
            self.api_key,
            self.timeout,
        )
        try:
            rows = sorted(data["data"], key=lambda r: int(r["index"]))
            vectors = [[float(x) for x in r["embedding"]] for r in rows]
            tokens = int((data.get("usage") or {}).get("prompt_tokens") or 0)
        except (KeyError, TypeError, ValueError):
            raise ProviderError("bad_response", transient=True) from None
        if len(vectors) != len(texts) or any(not v for v in vectors):
            raise ProviderError("bad_response", transient=True)
        return vectors, tokens


# Claude models that accept the server-side refusal fallback (beta).
_SERVER_FALLBACK_MODELS = (
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
)
_SERVER_FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class AnthropicClaude:
    api_key: str
    model: str
    base_url: str | None = None
    external: bool = True
    timeout: float = 60.0
    effort: Literal["low", "medium", "high"] = "medium"
    server_fallback: bool = True
    pricing: Pricing = field(default_factory=Pricing)
    name: str = "anthropic"
    _client: anthropic.Anthropic | None = field(default=None, init=False, repr=False)

    def _api(self) -> anthropic.Anthropic:
        if self._client is None:
            # One SDK retry for a dropped connection; the gateway moves on to the fallback
            # slot after that rather than keep a learner waiting.
            self._client = anthropic.Anthropic(
                api_key=self.api_key, base_url=self.base_url, timeout=self.timeout, max_retries=1
            )
        return self._client

    def complete(
        self,
        system: str,
        messages: list[ChatMessage],
        max_tokens: int,
        *,
        json_output: bool = False,
    ) -> Completion:
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "output_config": {"effort": self.effort},
        }
        try:
            if self.server_fallback and self.model in _SERVER_FALLBACK_MODELS:
                msg: Any = self._api().beta.messages.create(
                    **params, betas=[_SERVER_FALLBACK_BETA], fallbacks="default"
                )
            else:
                msg = self._api().messages.create(**params)
        except anthropic.RateLimitError:
            raise ProviderError("rate_limited", transient=True) from None
        except anthropic.AuthenticationError:
            raise ProviderError("auth_failed", transient=False) from None
        except anthropic.PermissionDeniedError:
            raise ProviderError("auth_failed", transient=False) from None
        except anthropic.NotFoundError:
            raise ProviderError("model_not_found", transient=False) from None
        except anthropic.BadRequestError:
            raise ProviderError("bad_request", transient=False) from None
        except anthropic.APITimeoutError:
            raise ProviderError("timeout", transient=True) from None
        except anthropic.APIConnectionError:
            raise ProviderError("unreachable", transient=True) from None
        except anthropic.APIStatusError as e:
            raise _http_error(e.status_code) from None
        except anthropic.APIError:
            raise ProviderError("bad_response", transient=True) from None
        return self._completion(msg)

    @staticmethod
    def _completion(msg: Any) -> Completion:
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        reason = msg.stop_reason
        finish: Finish = (
            "refusal" if reason == "refusal" else "length" if reason == "max_tokens" else "stop"
        )
        usage = msg.usage
        tokens_in = (
            int(usage.input_tokens or 0)
            + int(getattr(usage, "cache_read_input_tokens", 0) or 0)
            + int(getattr(usage, "cache_creation_input_tokens", 0) or 0)
        )
        return Completion(text, finish, tokens_in, int(usage.output_tokens or 0), msg.model)

    def stream(
        self, system: str, messages: list[ChatMessage], max_tokens: int
    ) -> Iterator[StreamItem]:
        """The Messages API stream: text deltas, then the final message for usage."""
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "output_config": {"effort": self.effort},
        }
        try:
            if self.server_fallback and self.model in _SERVER_FALLBACK_MODELS:
                manager: Any = self._api().beta.messages.stream(
                    **params, betas=[_SERVER_FALLBACK_BETA], fallbacks="default"
                )
            else:
                manager = self._api().messages.stream(**params)
            with manager as stream:
                yield from stream.text_stream
                msg = stream.get_final_message()
        except anthropic.RateLimitError:
            raise ProviderError("rate_limited", transient=True) from None
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            raise ProviderError("auth_failed", transient=False) from None
        except anthropic.NotFoundError:
            raise ProviderError("model_not_found", transient=False) from None
        except anthropic.BadRequestError:
            raise ProviderError("bad_request", transient=False) from None
        except anthropic.APITimeoutError:
            raise ProviderError("timeout", transient=True) from None
        except anthropic.APIConnectionError:
            raise ProviderError("unreachable", transient=True) from None
        except anthropic.APIStatusError as e:
            raise _http_error(e.status_code) from None
        except anthropic.APIError:
            raise ProviderError("bad_response", transient=True) from None
        yield self._completion(msg)
