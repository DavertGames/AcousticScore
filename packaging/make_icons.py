# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Generate the application icons (PNG, Windows ICO, macOS ICNS) with Pillow.

    python packaging/make_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "icons"
SIZE = 1024


def _gradient(size: int) -> Image.Image:
    """Diagonal cyan -> blue -> violet gradient."""
    stops = [(0.0, (34, 211, 238)), (0.55, (79, 140, 255)), (1.0, (139, 92, 246))]
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2.0 * (size - 1))
            for (t0, c0), (t1, c1) in zip(stops, stops[1:], strict=False):
                if t <= t1:
                    k = (t - t0) / (t1 - t0)
                    px[x, y] = tuple(round(a + (b - a) * k) for a, b in zip(c0, c1, strict=True))
                    break
    return img


def build(size: int = SIZE) -> Image.Image:
    scale = size / 64.0
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    background = ImageDraw.Draw(base)
    background.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(15 * scale), fill=(11, 18, 38, 255))
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    for x, y0, y1 in [(9, 34, 48), (17, 24, 48), (25, 14, 48), (33, 20, 48), (41, 29, 48), (49, 37, 48)]:
        box = (x * scale, y0 * scale, (x + 5) * scale, y1 * scale)
        draw.rounded_rectangle(box, radius=2.5 * scale, fill=255)
    base.paste(_gradient(size), (0, 0), mask)
    return base


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    master = build(SIZE)
    master.save(OUT / "icon.png")
    ico_sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    master.save(OUT / "icon.ico", sizes=ico_sizes)
    try:
        master.save(OUT / "icon.icns")
    except (OSError, ValueError, KeyError) as exc:  # very old Pillow builds cannot write ICNS
        print(f"warning: could not write icon.icns ({exc}); on macOS run: iconutil -c icns")
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
