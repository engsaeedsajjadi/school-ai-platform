# ruff: noqa: F811 - pytest fixtures imported from tests.test_ai are used as parameters
"""Reading images, speech to text and text to speech (REM-007, D-104).

Tesseract and eSpeak NG run for real when installed (CI installs them; set
SCHOOL_TEST_REQUIRE_MEDIA=1 to fail instead of skip). The speech-to-text adapter is checked
on the wire against a local stand-in, and against a real Whisper server when
SCHOOL_TEST_STT_URL is set (CI starts whisper.cpp).
"""

import io
import json
import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from school_api.core.config import get_settings
from school_api.modules.ai import media
from school_api.modules.ai.media import (
    EspeakTts,
    OpenAISpeechToText,
    OpenAITextToSpeech,
    TesseractOcr,
)
from school_api.modules.ai.providers import ProviderError
from tests import ocr_quality
from tests.test_ai import Setup, _consent, _ledger, chat, hw  # noqa: F401 - fixtures
from tests.test_ai import setup as _setup  # noqa: F401 - fixture
from tests.test_assignments import hw as _hw  # noqa: F401 - fixture under test_ai's hw
from tests.test_exams import _bank, _exam, _question, _start

REQUIRE = os.environ.get("SCHOOL_TEST_REQUIRE_MEDIA") == "1"
FONT_FA = Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf")
FONT_EN = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _need(*commands: str) -> None:
    missing = [c for c in commands if shutil.which(c) is None]
    if missing:
        if REQUIRE:
            pytest.fail(f"not installed: {missing}")
        pytest.skip(f"not installed: {missing}")


def _page(lines: list[tuple[str, bool]]) -> bytes:
    """A PNG with each (text, is_persian) line, like a photographed worksheet."""
    from PIL import Image, ImageDraw, ImageFont

    if not FONT_FA.exists() or not FONT_EN.exists():
        (pytest.fail if REQUIRE else pytest.skip)("fonts-noto-core / fonts-dejavu missing")
    img = Image.new("L", (900, 110 * len(lines) + 20), 255)
    d = ImageDraw.Draw(img)
    for i, (text, fa) in enumerate(lines):
        y = 30 + 110 * i
        if fa:
            font = ImageFont.truetype(str(FONT_FA), 44)
            d.text((860, y), text, font=font, fill=0, anchor="ra", direction="rtl")
        else:
            d.text((40, y), text, font=ImageFont.truetype(str(FONT_EN), 40), fill=0)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _wav(text: str, voice: str = "fa") -> bytes:
    return subprocess.run(  # noqa: S603 - fixed argv, test only
        ["espeak-ng", "-v", voice, "--stdin", "--stdout"],  # noqa: S607
        input=text.encode(),
        capture_output=True,
        check=True,
    ).stdout


# --- Engines for the endpoint tests -----------------------------------------------------------


@dataclass
class FakeStt:
    name: str = "openai"
    model: str = "whisper-test"
    external: bool = False
    calls: list[tuple[int, str, str]] = field(default_factory=list)

    def transcribe(self, data: bytes, mime: str, language: str) -> str:
        self.calls.append((len(data), mime, language))
        return "متن گفته‌شده"


@dataclass
class FakeTts:
    name: str = "openai"
    model: str = "tts-test"
    external: bool = False
    texts: list[str] = field(default_factory=list)

    def speak(self, text: str, language: str) -> tuple[bytes, str]:
        self.texts.append(text)
        return b"ID3fake-mp3", "audio/mpeg"


@dataclass
class FakeOcr:
    name: str = "tesseract"
    model: str = "fas+eng"
    external: bool = False
    fail: bool = False

    def read(self, data: bytes) -> str:
        if self.fail:
            raise ProviderError("engine_failed", transient=False)
        return "متن تصویر"


@dataclass
class Engines:
    ocr: FakeOcr
    stt: FakeStt
    tts: FakeTts


@pytest.fixture
def eng() -> Iterator[Engines]:
    e = Engines(FakeOcr(), FakeStt(), FakeTts())
    media.override_engines(media.Engines(e.ocr, e.stt, e.tts))
    yield e
    media.override_engines(None)


@pytest.fixture
def setup(_setup: Setup) -> Setup:
    return _setup


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _ocr(client: TestClient, s: Setup, headers: dict[str, str], data: bytes = PNG) -> Any:
    return client.post(s.hw.t("/ai/ocr"), files={"file": ("page.png", data)}, headers=headers)


def _stt(client: TestClient, s: Setup, headers: dict[str, str], data: bytes) -> Any:
    return client.post(
        s.hw.t("/ai/transcribe"),
        files={"file": ("voice.wav", data)},
        data={"language": "fa"},
        headers=headers,
    )


def _tts(client: TestClient, s: Setup, headers: dict[str, str], text: str = "سلام") -> Any:
    return client.post(s.hw.t("/ai/speech"), json={"text": text}, headers=headers)


# --- Real engines -----------------------------------------------------------------------------


def test_tesseract_reads_persian_and_english_from_a_page() -> None:
    _need("tesseract")
    ocr = TesseractOcr("tesseract", "fas+eng", 60)
    text = ocr.read(_page([("کتاب ریاضی مدرسه", True), ("School library 2026", False)]))
    assert "کتاب ریاضی مدرسه" in text
    assert "School library 2026" in text
    assert "‎" not in text and "‏" not in text


def test_persian_pages_are_read_well_enough() -> None:
    """Whole pages, some as if photographed; see tests/ocr_quality.py."""
    _need("tesseract")
    scores = ocr_quality.measure(Path(__file__).parent / "data" / "ocr")
    assert not ocr_quality.problems(scores), scores


def test_tesseract_is_the_version_the_production_image_ships() -> None:
    _need("tesseract")
    if not REQUIRE:
        pytest.skip("only CI and the production image promise the version")
    assert ocr_quality.version() == ocr_quality.VERSION
    dockerfile = (Path(__file__).parents[1] / "Dockerfile").read_text("utf-8")
    assert f"tesseract-ocr={ocr_quality.VERSION}*" in dockerfile


def test_tesseract_failure_is_an_engine_error() -> None:
    _need("tesseract")
    with pytest.raises(ProviderError) as e:
        TesseractOcr("tesseract", "fas+eng", 60).read(b"not an image")
    assert e.value.code == "engine_failed"
    with pytest.raises(ProviderError) as e:
        TesseractOcr("/nonexistent/tesseract", "fas", 5).read(PNG)
    assert e.value.code == "engine_missing"


def test_espeak_speaks_persian_as_wav() -> None:
    _need("espeak-ng")
    audio, ctype = EspeakTts("espeak-ng", "fa", 30).speak("سلام، امروز درس علوم داریم.", "fa")
    assert ctype == "audio/wav" and audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"
    # More than a second of 22 kHz 16-bit audio: it really spoke.
    assert len(audio) > 44_000


# --- OpenAI-compatible speech adapters on the wire --------------------------------------------


class _Speech(BaseHTTPRequestHandler):
    seen: ClassVar[list[tuple[str, dict[str, str], dict[str, Any]]]] = []
    status = 200

    def log_message(self, *_: Any) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers["Content-Length"])
        headers = {k.lower(): v for k, v in self.headers.items()}
        if self.path.endswith("/audio/transcriptions"):
            raw = self.rfile.read(length)
            msg = BytesParser(policy=HTTP).parsebytes(
                f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode() + raw
            )
            body: dict[str, Any] = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                payload = part.get_payload(decode=True)
                assert isinstance(payload, bytes)
                if name == "file":
                    body["file"] = (part.get_filename(), part.get_content_type(), len(payload))
                else:
                    body[str(name)] = payload.decode()
            _Speech.seen.append((self.path, headers, body))
            out, ctype = json.dumps({"text": " سلام دنیا "}).encode(), "application/json"
        else:
            _Speech.seen.append((self.path, headers, json.loads(self.rfile.read(length))))
            out, ctype = b"ID3\x03fake", "audio/mpeg"
        self.send_response(_Speech.status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


@pytest.fixture
def speech_wire() -> Iterator[str]:
    _Speech.seen, _Speech.status = [], 200
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Speech)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()


def test_openai_speech_adapters_speak_the_wire_format(speech_wire: str) -> None:
    stt = OpenAISpeechToText(speech_wire, "whisper-1", "k-test", False, 5)  # gitleaks:allow
    assert stt.transcribe(b"RIFF....WAVEdata", "audio/wav", "fa") == "سلام دنیا"
    path, headers, body = _Speech.seen[-1]
    assert path == "/v1/audio/transcriptions" and headers["authorization"] == "Bearer k-test"
    assert body["model"] == "whisper-1" and body["language"] == "fa"
    assert body["response_format"] == "json"
    assert body["file"] == ("audio.wav", "audio/wav", 16)
    tts = OpenAITextToSpeech(speech_wire, "tts-1", "fa_IR-amir", None, False, 5)
    audio, ctype = tts.speak("سلام", "fa")
    assert (audio, ctype) == (b"ID3\x03fake", "audio/mpeg")
    path, headers, body = _Speech.seen[-1]
    assert path == "/v1/audio/speech" and "authorization" not in headers
    assert body == {
        "model": "tts-1",
        "input": "سلام",
        "voice": "fa_IR-amir",
        "response_format": "mp3",
    }
    _Speech.status = 500
    with pytest.raises(ProviderError) as e:
        stt.transcribe(b"x", "audio/wav", "fa")
    assert e.value.code == "http_500" and e.value.transient


@pytest.mark.skipif(not os.environ.get("SCHOOL_TEST_STT_URL"), reason="SCHOOL_TEST_STT_URL not set")
def test_a_real_whisper_server_transcribes_spoken_audio() -> None:
    _need("espeak-ng")
    stt = OpenAISpeechToText(
        os.environ["SCHOOL_TEST_STT_URL"],
        os.environ.get("SCHOOL_TEST_STT_MODEL", "whisper-1"),
        None,
        False,
        120,
    )
    text = stt.transcribe(_wav("Hello students, open your books.", "en-us"), "audio/wav", "en")
    assert "hello" in text.lower() and "book" in text.lower()


# --- The endpoints ------------------------------------------------------------------------------


def test_nothing_is_offered_until_an_engine_is_set(client: TestClient, setup: Setup) -> None:
    s = setup
    media.override_engines(media.Engines(None, None, None))
    try:
        st = client.get(s.hw.t("/ai/media"), headers=s.hw.teacher).json()
        assert (st["ocr"], st["stt"], st["tts"]) == (False, False, False)
        r = _ocr(client, s, s.hw.teacher)
        assert r.status_code == 503 and r.json()["error"]["code"] == "ai_media_unavailable"
    finally:
        media.override_engines(None)


def test_a_browser_recording_is_accepted_as_audio(
    client: TestClient, setup: Setup, eng: Engines
) -> None:
    # MediaRecorder: Chrome, Edge and Firefox send WebM, Safari sends fragmented MP4.
    s = setup
    webm = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\x82\x84webm" + b"\x00" * 48
    mp4 = b"\x00\x00\x00\x1cftypiso5\x00\x00\x00\x01iso5hlsf" + b"\x00" * 36
    for data in (webm, mp4):
        r = _stt(client, s, s.hw.teacher, data)
        assert r.status_code == 200, r.text
    assert [c[1] for c in eng.stt.calls] == ["audio/webm", "audio/mp4"]


def test_staff_read_images_transcribe_and_listen_and_the_ledger_keeps_no_content(
    client: TestClient, setup: Setup, db: Session, eng: Engines
) -> None:
    s = setup
    st = client.get(s.hw.t("/ai/media"), headers=s.hw.teacher).json()
    assert (st["ocr"], st["stt"], st["tts"]) == (True, True, True)
    r = _ocr(client, s, s.hw.teacher)
    assert r.status_code == 200, r.text
    assert r.json()["text"] == "متن تصویر" and r.json()["provider"] == "tesseract"
    r = _stt(client, s, s.hw.teacher, b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\x00" * 32)
    assert r.status_code == 200, r.text
    assert eng.stt.calls == [(48, "audio/wav", "fa")]
    r = _tts(client, s, s.hw.teacher, "درس امروز")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert r.content == b"ID3fake-mp3" and r.headers["cache-control"] == "no-store"
    rows = [x for x in _ledger(db) if x.feature in ("ocr", "stt", "tts")]
    assert sorted(x.feature for x in rows) == ["ocr", "stt", "tts"]
    assert all(x.status == "ok" and x.input_tokens == 0 for x in rows)


def test_uploads_are_checked(
    client: TestClient, setup: Setup, eng: Engines, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = setup
    r = _ocr(client, s, s.hw.teacher, b"%PDF-1.4 not an image")
    assert r.status_code == 415
    r = _stt(client, s, s.hw.teacher, PNG)
    assert r.status_code == 415
    monkeypatch.setattr(get_settings(), "ai_media_max_mb", 1)
    r = _ocr(client, s, s.hw.teacher, PNG + b"\x00" * (1024 * 1024))
    assert r.status_code == 413
    r = _tts(client, s, s.hw.teacher, "ا" * (get_settings().ai_tts_max_chars + 1))
    assert r.status_code == 422
    eng.ocr.fail = True
    r = _ocr(client, s, s.hw.teacher)
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_media_failed"


def test_a_learner_needs_consent_and_no_exam_like_the_tutor(
    client: TestClient, setup: Setup, db: Session, eng: Engines
) -> None:
    s = setup
    st = client.get(s.hw.t("/ai/media"), headers=s.hw.student).json()
    assert (st["ocr"], st["stt"], st["tts"]) == (False, False, False)
    r = _tts(client, s, s.hw.student)
    assert r.status_code == 403 and r.json()["error"]["code"] == "ai_consent_required"
    _consent(client, s, db, s.hw.student_id, "mother@a.example.com")
    assert _tts(client, s, s.hw.student).status_code == 200
    b = _bank(client, s.hw)
    exam = _exam(client, s.hw, [_question(client, s.hw, b["id"])["id"]])
    assert _start(client, s.hw, exam["id"], s.hw.student).status_code in (200, 201)
    r = _ocr(client, s, s.hw.student)
    assert r.status_code == 409 and r.json()["error"]["code"] == "ai_exam_in_progress"
    assert eng.tts.texts == ["سلام"]


def test_a_learners_image_or_voice_never_goes_to_an_external_engine(
    client: TestClient, setup: Setup, db: Session, eng: Engines
) -> None:
    s = setup
    _consent(client, s, db, s.hw.student_id, "mother@a.example.com")
    eng.stt.external = eng.tts.external = True
    # Staff: only when the policy allows external providers.
    assert client.get(s.hw.t("/ai/media"), headers=s.hw.teacher).json()["stt"] is False
    assert _tts(client, s, s.hw.teacher).status_code == 503
    r = client.patch(s.hw.t("/ai/policy"), json={"allow_external": True}, headers=s.hw.owner)
    assert r.status_code == 200
    assert client.get(s.hw.t("/ai/media"), headers=s.hw.teacher).json()["stt"] is True
    # Personal details leave the text first.
    assert _tts(client, s, s.hw.teacher, "تماس: ali@example.com").status_code == 200
    assert eng.tts.texts[-1] == "تماس: [ایمیل]"
    # Learners: never, whatever the policy says; the school-hosted OCR still works.
    st = client.get(s.hw.t("/ai/media"), headers=s.hw.student).json()
    assert (st["ocr"], st["stt"], st["tts"]) == (True, False, False)
    assert _tts(client, s, s.hw.student).status_code == 503
    assert _stt(client, s, s.hw.student, _riff()).status_code == 503
    assert _ocr(client, s, s.hw.student).status_code == 200
    assert eng.stt.calls == []


def _riff() -> bytes:
    return b"RIFF\x00\x00\x00\x00WAVEfmt " + b"\x00" * 32


def test_media_calls_count_toward_the_rate_limit(
    client: TestClient, setup: Setup, db: Session, eng: Engines, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = setup
    monkeypatch.setattr(get_settings(), "ai_requests_per_minute_per_user", 2)
    assert _tts(client, s, s.hw.teacher).status_code == 200
    assert _ocr(client, s, s.hw.teacher).status_code == 200
    r = _stt(client, s, s.hw.teacher, _riff())
    assert r.status_code == 429 and r.json()["error"]["code"] == "ai_rate_limited"
    assert eng.stt.calls == []
    assert [x.error_code for x in _ledger(db) if x.status == "limited"] == ["rate_limited"]


def test_a_real_round_trip_through_the_api(client: TestClient, setup: Setup) -> None:
    """Tesseract and eSpeak configured as on a school server, no stand-ins."""
    _need("tesseract", "espeak-ng")
    s = setup
    settings = get_settings()
    media.override_engines(
        media.Engines(
            TesseractOcr("tesseract", settings.ai_ocr_languages, 60),
            None,
            EspeakTts("espeak-ng", "fa", 30),
        )
    )
    try:
        page = _page([("کتاب ریاضی مدرسه", True), ("School library 2026", False)])
        r = _ocr(client, s, s.hw.teacher, page)
        assert r.status_code == 200 and "کتاب ریاضی مدرسه" in r.json()["text"]
        r = _tts(client, s, s.hw.teacher, r.json()["text"])
        assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
        assert r.content[:4] == b"RIFF"
    finally:
        media.override_engines(None)
