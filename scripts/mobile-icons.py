"""Draws the mobile app icons from the web icon's shapes (apps/web/public/icon.svg).

Run: python3 scripts/mobile-icons.py  (needs Pillow). The PNGs it writes are committed.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "apps" / "mobile" / "assets"
BLUE = (29, 78, 216, 255)


def mark(draw: ImageDraw.ImageDraw, size: int, scale: float, color: tuple[int, int, int, int]) -> None:
    ox = oy = (size - 512 * scale) / 2

    def pts(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(ox + x * scale, oy + y * scale) for x, y in points]

    # "M256 112 64 208l192 96 160-80v112h32V208z"
    draw.polygon(pts([(256, 112), (64, 208), (256, 304), (416, 224), (416, 336), (448, 336), (448, 208)]), fill=color)
    # "M144 268v76c0 36 50 64 112 64s112-28 112-64v-76l-112 56z": the curve as a half ellipse
    curve = [(256 - 112 * math.cos(math.pi * i / 32), 344 + 64 * math.sin(math.pi * i / 32)) for i in range(33)]
    faded = (*color[:3], round(color[3] * 0.85))
    draw.polygon(pts([(144, 268), *curve, (368, 268), (256, 324)]), fill=faded)


def icon() -> None:
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, size, size), fill=BLUE)  # the platforms round the corners themselves
    mark(d, size, 2.0, (255, 255, 255, 255))
    img.convert("RGB").save(OUT / "icon.png")


def adaptive() -> None:
    size = 1024  # Android masks the outer third; the mark stays inside the 66% safe zone
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mark(ImageDraw.Draw(img), size, 1.25, (255, 255, 255, 255))
    img.save(OUT / "adaptive-icon.png")


def splash() -> None:
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    mark(ImageDraw.Draw(img), size, 1.2, BLUE)
    img.save(OUT / "splash.png")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    icon()
    adaptive()
    splash()
