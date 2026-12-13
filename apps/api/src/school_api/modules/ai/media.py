"""Reading images, speech to text and text to speech (REM-007, ADR-0021, D-104).

Each capability talks to its engine only through a small protocol, so an engine is swapped
by configuration:

- OCR: `TesseractOcr` runs the Tesseract command on this server (Persian and English language
  data, `SCHOOL_AI_OCR_LANGUAGES`). Another engine (PaddleOCR, a cloud API) is a new adapter.
- Speech to text: `OpenAISpeechToText` speaks the /audio/transcriptions protocol that
  self-hosted Whisper servers (faster-whisper / Speaches, whisper.cpp with
  `--inference-path /v1/audio/transcriptions`, LocalAI) and hosted APIs expose.
- Text to speech: `EspeakTts` runs eSpeak NG on this server (it has a Persian voice);
  `OpenAITextToSpeech` speaks /audio/speech (Piper behind Speaches or openedai-speech,
  LocalAI, hosted APIs) for more natural voices.

Nothing is stored: the image, the audio and the text live only for the request. The ledger
row (`ai_requests`, features ocr / stt / tts) holds who, which engine, how long and the
outcome, never the content. Engine errors become `ProviderError` codes; their output is not
passed on.
"""

import json
import os
import secrets
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from school_api.core.config import Settings
from school_api.modules.ai.providers import ProviderError, _http_error


class OcrProvider(Protocol):
    name: str
    model: str
    external: bool

    def read(self, data: bytes) -> str: ...


class SttProvider(Protocol):
    name: str
    model: str
    external: bool

    def transcribe(self, data: bytes, mime: str, language: str) -> str: ...


class TtsProvider(Protocol):
    name: str
    model: str
    external: bool

    def speak(self, text: str, language: str) -> tuple[bytes, str]:
        """The audio and its media type."""
        ...


def _run(cmd: list[str], data: bytes, timeout: float, env: dict[str, str] | None = None) -> bytes:
    try:
        done = subprocess.run(  # noqa: S603 - fixed argv from operator configuration, no shell
            cmd,
            input=data,
            capture_output=True,
            timeout=timeout,
            check=False,
            env={**os.environ, **env} if env else None,
        )
    except FileNotFoundError:
        raise ProviderError("engine_missing", transient=False) from None
    except subprocess.TimeoutExpired:
        raise ProviderError("timeout", transient=True) from None
    if done.returncode != 0:
        raise ProviderError("engine_failed", transient=False)
    return done.stdout


@dataclass
class TesseractOcr:
    command: str
    model: str  # the Tesseract languages, e.g. "fas+eng"
    timeout: float
    name: str = "tesseract"
    external: bool = False

    def read(self, data: bytes) -> str:
        # Neither way of telling ink from paper is right for every page: the global threshold
        # (0) loses whole lines under a shadow or uneven light, and the local one (2, Sauvola)
        # now and then misreads a word of a clean page. Read with both and keep the reading
        # Tesseract is surer of (tests/ocr_quality.py measures the result).
        return max((self._read(data, method) for method in ("0", "2")), key=lambda r: r[0])[1]

    def _read(self, data: bytes, threshold: str) -> tuple[float, str]:
        """The words found, weighed by Tesseract's confidence in each, and the text."""
        # Page segmentation 3 (automatic) suits a photographed page or worksheet. One thread:
        # on a busy server Tesseract's own threads wait for each other, and a page that takes
        # a second takes minutes.
        out = _run(
            [
                *(self.command, "stdin", "stdout", "-l", self.model, "--psm", "3"),
                *("-c", f"thresholding_method={threshold}", "tsv"),
            ],
            data,
            self.timeout,
            {"OMP_THREAD_LIMIT": "1"},
        )
        # One row for each word: level, page, block, paragraph, line, word, a box of four,
        # confidence, text. Tesseract wraps mixed-direction words in LRM/RLM marks; the text
        # needs none of them (the Persian half-space, ZWNJ, stays).
        sure = 0.0
        paragraphs: dict[tuple[str, ...], dict[str, list[str]]] = {}
        for row in out.decode("utf-8", errors="replace").splitlines()[1:]:
            cells = row.split("\t")
            word = cells[-1].replace("\u200e", "").replace("\u200f", "").strip()
            if len(cells) != 12 or cells[0] != "5" or not word:
                continue
            sure += float(cells[10]) * len(word)
            lines = paragraphs.setdefault(tuple(cells[1:4]), {})
            lines.setdefault(cells[4], []).append(word)
        text = "\n\n".join(
            "\n".join(" ".join(words) for words in lines.values()) for lines in paragraphs.values()
        )
        return sure, text


@dataclass
class EspeakTts:
    command: str
    model: str  # the eSpeak voice, e.g. "fa"
    timeout: float
    name: str = "espeak"
    external: bool = False

    def speak(self, text: str, language: str) -> tuple[bytes, str]:
        # The text goes on stdin, never on the command line.
        out = _run(
            [self.command, "-v", self.model, "--stdin", "--stdout"], text.encode(), self.timeout
        )
        if not out.startswith(b"RIFF"):
            raise ProviderError("bad_response", transient=False)
        return out, "audio/wav"


def _request(req: urllib.request.Request, timeout: float) -> tuple[bytes, str]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - operator URL
            return resp.read(), resp.headers.get_content_type()
    except urllib.error.HTTPError as e:
        raise _http_error(e.code) from None
    except TimeoutError:
        raise ProviderError("timeout", transient=True) from None
    except (urllib.error.URLError, ConnectionError, OSError):
        raise ProviderError("unreachable", transient=True) from None


_EXT = {
    "audio/wav": "wav",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
    "audio/webm": "webm",
    "audio/mp4": "m4a",
}


@dataclass
class OpenAISpeechToText:
    base_url: str
    model: str
    api_key: str | None
    external: bool
    timeout: float
    name: str = "openai"

    def transcribe(self, data: bytes, mime: str, language: str) -> str:
        boundary = f"----school{secrets.token_hex(12)}"
        fields = {"model": self.model, "language": language, "response_format": "json"}
        parts: list[bytes] = []
        for k, v in fields.items():
            head = f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'
            parts.append(f"{head}{v}\r\n".encode())
        parts.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="audio.{_EXT.get(mime, "bin")}"\r\nContent-Type: {mime}\r\n\r\n'
            ).encode()
            + data
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        headers = {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(  # noqa: S310 - operator URL, http(s) only
            self.base_url.rstrip("/") + "/audio/transcriptions",
            data=b"".join(parts),
            headers=headers,
            method="POST",
        )
        raw, _ = _request(req, self.timeout)
        try:
            body = json.loads(raw)
        except ValueError:
            raise ProviderError("bad_response", transient=True) from None
        text = body.get("text") if isinstance(body, dict) else None
        if not isinstance(text, str):
            raise ProviderError("bad_response", transient=True)
        return text.strip()


@dataclass
class OpenAITextToSpeech:
    base_url: str
    model: str
    voice: str
    api_key: str | None
    external: bool
    timeout: float
    name: str = "openai"

    def speak(self, text: str, language: str) -> tuple[bytes, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {"model": self.model, "input": text, "voice": self.voice, "response_format": "mp3"}
        req = urllib.request.Request(  # noqa: S310 - operator URL, http(s) only
            self.base_url.rstrip("/") + "/audio/speech",
            data=json.dumps(body).encode(),
            headers=headers,
            method="POST",
        )
        raw, ctype = _request(req, self.timeout)
        if not ctype.startswith("audio/") or not raw:
            raise ProviderError("bad_response", transient=True)
        return raw, ctype


@dataclass(frozen=True)
class Engines:
    ocr: OcrProvider | None
    stt: SttProvider | None
    tts: TtsProvider | None


def _secret(settings: Settings, name: str) -> str | None:
    key = getattr(settings, name)
    return key.get_secret_value() if key is not None else None


def build(settings: Settings) -> Engines:
    t = settings.ai_timeout_seconds
    ocr: OcrProvider | None = None
    if settings.ai_ocr_kind == "tesseract":
        ocr = TesseractOcr(settings.ai_ocr_command, settings.ai_ocr_languages, t)
    stt: SttProvider | None = None
    if settings.ai_stt_kind == "openai" and settings.ai_stt_base_url and settings.ai_stt_model:
        stt = OpenAISpeechToText(
            settings.ai_stt_base_url,
            settings.ai_stt_model,
            _secret(settings, "ai_stt_api_key"),
            settings.ai_stt_external,
            t,
        )
    tts: TtsProvider | None = None
    if settings.ai_tts_kind == "espeak":
        tts = EspeakTts(settings.ai_tts_command, settings.ai_tts_voice, t)
    elif settings.ai_tts_kind == "openai" and settings.ai_tts_base_url and settings.ai_tts_model:
        tts = OpenAITextToSpeech(
            settings.ai_tts_base_url,
            settings.ai_tts_model,
            settings.ai_tts_voice,
            _secret(settings, "ai_tts_api_key"),
            settings.ai_tts_external,
            t,
        )
    return Engines(ocr, stt, tts)


_override: Engines | None = None


def engines(settings: Settings) -> Engines:
    return _override if _override is not None else build(settings)


def override_engines(value: Engines | None) -> None:
    """Tests: replace the configured engines (None restores the configuration)."""
    global _override
    _override = value
