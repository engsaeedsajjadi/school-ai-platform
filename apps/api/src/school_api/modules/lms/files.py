"""What an uploaded file really is, by its first bytes, never by its name or the browser's
claim. Only formats a browser shows safely are accepted: no HTML, SVG or script, so a file
served from our origin can never run in it."""

import zipfile
from typing import IO

# Allowed real types for each content kind.
KIND_TYPES: dict[str, frozenset[str]] = {
    "video": frozenset({"video/mp4", "video/webm"}),
    "audio": frozenset({"audio/mpeg", "audio/ogg", "audio/wav", "audio/mp4", "audio/webm"}),
    "pdf": frozenset({"application/pdf"}),
    "slide": frozenset(
        {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        }
    ),
    "handout": frozenset(
        {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
    ),
    "image": frozenset({"image/png", "image/jpeg", "image/webp"}),
}
# Assignment files (phase 6): documents and photos (a photo of handwritten work), plus a
# recorded answer for students.
_DOCS = frozenset(
    {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }
)
KIND_TYPES["assignment"] = _DOCS | KIND_TYPES["image"]
KIND_TYPES["submission"] = _DOCS | KIND_TYPES["image"] | KIND_TYPES["audio"]
# Files shared in a live class (slides, worksheets, a photo of the board).
KIND_TYPES["live"] = _DOCS | KIND_TYPES["image"]

# Shown in the page (video, audio, images, PDF); the rest is a download.
INLINE_TYPES = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/webp"}
    | KIND_TYPES["video"]
    | KIND_TYPES["audio"]
)

_OOXML = {
    "ppt/": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "word/": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_MAX_ZIP_ENTRIES = 5000


def _iso_media(head: bytes) -> str | None:
    """MP4 family: 'ftyp' box at offset 4; audio-only brands are M4A."""
    if len(head) < 12 or head[4:8] != b"ftyp":
        return None
    brand = head[8:12]
    if brand in (b"M4A ", b"M4B "):
        return "audio/mp4"
    return "video/mp4"


def sniff(f: IO[bytes]) -> str | None:
    """The real MIME type of `f`, or None if it is not a format we accept."""
    f.seek(0)
    head = f.read(64)
    f.seek(0)
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "audio/mpeg"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        # Matroska/WebM: the doctype says which; plain Matroska is not accepted.
        return "video/webm" if b"webm" in head else None
    iso = _iso_media(head)
    if iso is not None:
        return iso
    if head.startswith(b"PK\x03\x04"):
        return _ooxml(f)
    return None


def _ooxml(f: IO[bytes]) -> str | None:
    try:
        with zipfile.ZipFile(f) as z:
            names = z.namelist()
    except zipfile.BadZipFile:
        return None
    finally:
        f.seek(0)
    if len(names) > _MAX_ZIP_ENTRIES or "[Content_Types].xml" not in names:
        return None
    for prefix, mime in _OOXML.items():
        if any(n.startswith(prefix) for n in names):
            return mime
    return None


def accepted(kind: str, mime: str | None) -> bool:
    return mime is not None and mime in KIND_TYPES.get(kind, frozenset())


def audio_or_video(kind: str, mime: str) -> str:
    """A WebM or MP4 uploaded as audio is served as audio."""
    if kind == "audio" and mime in ("video/webm", "video/mp4"):
        return mime.replace("video/", "audio/")
    return mime
