#!/usr/bin/env python3
"""Draw the Finder background for the PyBasicGDIC disk image.

Writes packaging/dmg-background.png and packaging/dmg-background@2x.png.
Run from the repository root:

    python3 packaging/make_dmg_background.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dmg_layout import APPLICATIONS_ICON, APP_ICON, WINDOW_SIZE  # noqa: E402

SPLASH = ROOT / "src" / "basicgdic" / "data" / "splash.png"
OUT_DIR = Path(__file__).resolve().parent
HELVETICA = "/System/Library/Fonts/Helvetica.ttc"

INK = (28, 42, 64)
ARROW = (36, 72, 118)
CAPTION = (70, 86, 108)
CIRCLE = (186, 198, 214)


def _plot() -> Image.Image:
    splash = Image.open(SPLASH).convert("RGBA")
    # The file is the surface plot above and the "Basic GDIC" wordmark below.
    plot = splash.crop((0, 16, splash.width, 230))
    pixels = plot.load()
    for y in range(plot.height):
        for x in range(plot.width):
            r, g, b, a = pixels[x, y]
            if r > 246 and g > 246 and b > 246:
                pixels[x, y] = (r, g, b, 0)
    bbox = plot.getbbox()
    if bbox:
        plot = plot.crop(bbox)
    return plot


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(HELVETICA, size)
    except OSError:
        return ImageFont.load_default()


def _gradient(size: tuple[int, int]) -> Image.Image:
    width, height = size
    top = (248, 250, 253)
    bottom = (226, 234, 244)
    column = Image.new("RGB", (1, height))
    px = column.load()
    for y in range(height):
        t = y / max(height - 1, 1)
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return column.resize(size, Image.Resampling.BILINEAR)


def _arrow(draw: ImageDraw.ImageDraw, scale: int) -> None:
    x0 = (APP_ICON[0] + 78) * scale
    x1 = (APPLICATIONS_ICON[0] - 86) * scale
    y = APP_ICON[1] * scale
    thickness = 5 * scale
    draw.line((x0, y, x1 - 16 * scale, y), fill=ARROW, width=thickness)
    head = 16 * scale
    draw.polygon(
        [
            (x1, y),
            (x1 - head, y - head * 0.62),
            (x1 - head, y + head * 0.62),
        ],
        fill=ARROW,
    )


def _circle(base: Image.Image, center: tuple[int, int], scale: int) -> None:
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    radius = 86 * scale
    x, y = center[0] * scale, center[1] * scale
    draw.ellipse(
        (x - radius, y - radius, x + radius, y + radius),
        outline=CIRCLE + (255,),
        width=max(2, 2 * scale),
    )
    base.alpha_composite(overlay)


def render(scale: int) -> Image.Image:
    size = (WINDOW_SIZE[0] * scale, WINDOW_SIZE[1] * scale)
    image = _gradient(size).convert("RGBA")
    plot = _plot()
    target_w = 390 * scale
    target_h = round(plot.height * (target_w / plot.width))
    plot = plot.resize((target_w, target_h), Image.Resampling.LANCZOS)
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    sx = (size[0] - target_w) // 2
    sy = 28 * scale
    ImageDraw.Draw(shadow).ellipse(
        (
            sx + 30 * scale,
            sy + target_h - 18 * scale,
            sx + target_w - 30 * scale,
            sy + target_h + 22 * scale,
        ),
        fill=(40, 60, 90, 40),
    )
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8 * scale)))
    image.alpha_composite(plot, (sx, sy))

    _circle(image, APP_ICON, scale)
    _circle(image, APPLICATIONS_ICON, scale)

    draw = ImageDraw.Draw(image)
    _arrow(draw, scale)

    caption = "Drag to Applications"
    font = _font(15 * scale)
    box = draw.textbbox((0, 0), caption, font=font)
    text_w = box[2] - box[0]
    text_x = (size[0] - text_w) // 2
    text_y = (APP_ICON[1] + 78) * scale
    draw.text((text_x, text_y), caption, font=font, fill=CAPTION)
    return image.convert("RGB")


def main() -> None:
    render(1).save(OUT_DIR / "dmg-background.png", "PNG")
    render(2).save(OUT_DIR / "dmg-background@2x.png", "PNG")
    print(f"wrote {OUT_DIR / 'dmg-background.png'}")


if __name__ == "__main__":
    main()
