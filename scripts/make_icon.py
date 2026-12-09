"""Draw the integration icon: a white airplane over a blue map pin. Needs Pillow.

    python scripts/make_icon.py

Writes custom_components/in_flight/brand/icon.png (256 px), icon@2x.png (512 px) and assets/icon@2x.png.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCALE = 4  # draw large, then shrink for smooth edges

# Airplane seen from above, nose up, in a box from -1 to 1.
PLANE = [
    (0, -1.0), (0.09, -0.72), (0.1, -0.15), (0.95, 0.35), (0.95, 0.52), (0.1, 0.3), (0.08, 0.7),
    (0.36, 0.88), (0.36, 1.0), (0, 0.92), (-0.36, 1.0), (-0.36, 0.88), (-0.08, 0.7), (-0.1, 0.3),
    (-0.95, 0.52), (-0.95, 0.35), (-0.1, -0.15), (-0.09, -0.72),
]


def draw(size: int) -> Image.Image:
    big = size * SCALE
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy, r = big / 2, big * 0.40, big * 0.34
    tip = (cx, big * 0.95)
    # The pin: a circle and a triangle that runs down to the tip.
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(25, 118, 210, 255))
    angle = math.radians(35)
    left = (cx - r * math.cos(angle), cy + r * math.sin(angle))
    right = (cx + r * math.cos(angle), cy + r * math.sin(angle))
    d.polygon([left, tip, right], fill=(25, 118, 210, 255))
    # A lighter ring inside the head, then the plane turned 45 degrees to the upper right.
    ring = r * 0.8
    d.ellipse((cx - ring, cy - ring, cx + ring, cy + ring), fill=(66, 165, 245, 255))
    turn = math.radians(45)
    scale = r * 0.58
    points = [
        (cx + scale * (x * math.cos(turn) - y * math.sin(turn)), cy + scale * (x * math.sin(turn) + y * math.cos(turn)))
        for x, y in PLANE
    ]
    d.polygon(points, fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    brand = ROOT / "custom_components" / "in_flight" / "brand"
    brand.mkdir(parents=True, exist_ok=True)
    (ROOT / "assets").mkdir(exist_ok=True)
    draw(256).save(brand / "icon.png", optimize=True)
    draw(512).save(brand / "icon@2x.png", optimize=True)
    draw(512).save(ROOT / "assets" / "icon@2x.png", optimize=True)


if __name__ == "__main__":
    main()
