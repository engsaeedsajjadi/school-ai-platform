"""How well the OCR engine reads Persian, with the application's own adapter.

Run by tests/test_ai_media.py with the engine of the machine, and by CI inside the production
image (no pytest there):  python ocr_quality.py DATA_DIR

The pages are our own text in four common fonts, some made to look photographed (tilted,
blurred, noisy, unevenly lit). Scans of real print score lower and handwriting is not read at
all, which is why the feature is off by default and marked experimental.
"""

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from school_api.modules.ai.media import TesseractOcr

# The version in the production image (apps/api/Dockerfile) and on CI's Ubuntu. Change both
# together: 5.5.0 dropped whole Persian lines on these pages.
VERSION = "5.3.4"
MIN_PAGE = 0.8  # share of a page's words found
MIN_MEAN = 0.9


def _words(text: str) -> "Counter[str]":
    text = text.replace("\u200c", "").replace("\u064a", "\u06cc").replace("\u0643", "\u06a9")
    return Counter(re.findall(r"\w+", text))


def recall(expected: str, got: str) -> float:
    want = _words(expected)
    return sum((want & _words(got)).values()) / sum(want.values())


def version(command: str = "tesseract") -> str:
    out = subprocess.run(  # noqa: S603 - fixed argv
        [command, "--version"], capture_output=True, text=True, check=True
    )
    return (out.stdout or out.stderr).split()[1]


def measure(data: Path, command: str = "tesseract") -> dict[str, float]:
    ocr = TesseractOcr(command, "fas+eng", 120)
    pages = json.loads((data / "expected.json").read_text("utf-8"))
    return {
        name: recall(text, ocr.read((data / name).read_bytes())) for name, text in pages.items()
    }


def problems(scores: dict[str, float]) -> list[str]:
    bad = [f"{n}: {s:.0%} of the words" for n, s in scores.items() if s < MIN_PAGE]
    mean = sum(scores.values()) / len(scores)
    if mean < MIN_MEAN:
        bad.append(f"all pages: {mean:.0%} of the words")
    return bad


if __name__ == "__main__":
    found = version()
    scores = measure(Path(sys.argv[1]))
    print(f"tesseract {found}")
    for page, score in scores.items():
        print(f"{score:6.0%}  {page}")
    bad = problems(scores)
    if found != VERSION:
        bad.append(f"tesseract {found}, expected {VERSION}")
    if bad:
        sys.exit("OCR quality: " + "; ".join(bad))
