"""Draw the legends on the laptop's keys: frontend/public/landing/keyboard.webp.

build_devices.py writes design/3d/keyboard.json, where each key sits on the
keyboard well and what it says. Run this after it, from the repo root, with a
Python that has Pillow (the repo's .venv does):

    .venv/Scripts/python design/3d/keyboard_legends.py

The image spans the well edge to edge, the back row at the top, in the keys'
colour; the page lays it over the keys from above (device-showcase.tsx).
"""

import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LAYOUT = os.path.join(HERE, "keyboard.json")
OUT = os.path.join(ROOT, "frontend", "public", "landing", "keyboard.webp")

WIDTH = 2048
SUPERSAMPLE = 2  # drawn twice as big, then scaled down: smooth arrows
KEY = (0x1A, 0x1B, 0x1F)  # the Keys material in build_devices.py
INK = (0xD8, 0xDB, 0xE2)

TEXT_FONTS = (
    "C:/Windows/Fonts/seguisb.ttf",  # Segoe UI Semibold
    "/System/Library/Fonts/SFNS.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
SYMBOL_FONTS = (
    "C:/Windows/Fonts/seguisym.ttf",  # Segoe UI Symbol
    "/System/Library/Fonts/Apple Symbols.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
SYMBOLS = set("⌘⌥⇧⌃⇪⇥⌫↩")
ARROWS = {"◀": (-1, 0), "▶": (1, 0), "▲": (0, -1), "▼": (0, 1)}

# Sizes as fractions of a letter key's depth.
LETTER = 0.35  # cap height of a single letter
PAIR = 0.23  # cap height of each line on a two-symbol key
WORD = 0.21  # cap height of esc, F1..F12, fn
SYMBOL = 0.34  # height of the ⌘ glyph; the other symbols keep its font size
ARROW = 0.13  # half the length of an arrow's triangle
INSET = 0.15  # a corner legend's distance from the key's edges
# The symbol font is light next to Semibold: an outline thickens it.
SYMBOL_STROKE = 1  # pixels of the final image


def font(paths, size):
    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    raise SystemExit(f"None of these fonts is installed: {', '.join(paths)}")


def sized(paths, glyph, height):
    """The font at the size whose `glyph` is `height` tall."""
    probe = font(paths, 200)
    _, top, _, bottom = probe.getbbox(glyph, anchor="ls")
    return font(paths, max(1, round(200 * height / (bottom - top))))


def main():
    with open(LAYOUT, encoding="utf-8") as f:
        layout = json.load(f)
    well_w, well_h = layout["well"]
    keys = layout["keys"]
    width = WIDTH * SUPERSAMPLE
    height = round(WIDTH * well_h / well_w) * SUPERSAMPLE
    # A letter key's depth, in pixels: the most common one.
    depths = sorted(k["h"] for k in keys)
    unit = depths[len(depths) // 2] * height

    letter = sized(TEXT_FONTS, "H", LETTER * unit)
    pair = sized(TEXT_FONTS, "H", PAIR * unit)
    word = sized(TEXT_FONTS, "H", WORD * unit)
    symbol = sized(SYMBOL_FONTS, "⌘", SYMBOL * unit)

    image = Image.new("RGB", (width, height), KEY)
    draw = ImageDraw.Draw(image)

    def cap(f):
        return -f.getbbox("H", anchor="ls")[1]

    def text(s, f, cx, cy):
        """Centred on (cx, cy) by cap height, so a row's letters line up."""
        draw.text((cx, cy + cap(f) / 2), s, font=f, fill=INK, anchor="ms")

    stroke = SYMBOL_STROKE * SUPERSAMPLE

    def glyph(s, f, box_x, box_y, align):
        """A symbol by its own outline: centred, or tucked into a corner."""
        x0, y0, x1, y1 = f.getbbox(s, anchor="ls", stroke_width=stroke)
        if align == "c":
            ox, oy = box_x - (x0 + x1) / 2, box_y - (y0 + y1) / 2
        elif align == "bl":
            ox, oy = box_x - x0, box_y - y1
        else:  # "br"
            ox, oy = box_x - x1, box_y - y1
        draw.text((ox, oy), s, font=f, fill=INK, anchor="ls", stroke_width=stroke, stroke_fill=INK)

    for k in keys:
        x, y = k["x"] * width, k["y"] * height
        w, h = k["w"] * width, k["h"] * height
        cx, cy = x + w / 2, y + h / 2
        legend = k["legend"]
        if not legend:
            continue
        if isinstance(legend, list):
            top, bottom = legend
            text(top, pair, cx, y + h * 0.31)
            text(bottom, pair, cx, y + h * 0.69)
        elif legend[0] in "<>":
            s = legend[1:]
            inset = INSET * unit
            if legend[0] == "<":
                corner = (x + inset, y + h - inset, "bl")
            else:
                corner = (x + w - inset, y + h - inset, "br")
            glyph(s, symbol if s in SYMBOLS else word, *corner)
        elif legend in ARROWS:
            dx, dy = ARROWS[legend]
            r = ARROW * unit
            tip = (cx + dx * r, cy + dy * r)
            back = (cx - dx * r * 0.8, cy - dy * r * 0.8)
            side = (dy * r * 0.9, dx * r * 0.9)
            draw.polygon(
                [
                    tip,
                    (back[0] + side[0], back[1] + side[1]),
                    (back[0] - side[0], back[1] - side[1]),
                ],
                fill=INK,
            )
        elif legend in SYMBOLS:
            glyph(legend, symbol, cx, cy, "c")
        elif len(legend) == 1:
            text(legend, letter, cx, cy)
        else:
            text(legend, word, cx, cy)

    image = image.resize((width // SUPERSAMPLE, height // SUPERSAMPLE), Image.LANCZOS)
    image.save(OUT, "WEBP", quality=90, method=6)
    print(f"keyboard.webp {image.width}x{image.height}, {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    main()
