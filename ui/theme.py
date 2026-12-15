"""Design tokens and generated art for the interface (INTERFACE.md section 3).

Every colour, type size and spacing value in the game's interface comes from this
module, so a change here changes the whole interface consistently. Panel and button
art is generated with Pillow at the exact pixel size needed and cached, which gives
the inlaid-stone look without shipping image files.
"""
from __future__ import annotations

import math
import os
from typing import Dict, Tuple

from PIL import Image, ImageDraw, ImageFilter

TEX_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "assets", "tex")
FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "assets", "ui", "fonts")

# --------------------------------------------------------------------------- palette
COLORS: Dict[str, Tuple[int, int, int]] = {
    "bg_obsidian": (0x10, 0x13, 0x1C),
    "bg_raised": (0x18, 0x1C, 0x27),
    "bg_sunken": (0x0B, 0x0D, 0x14),
    "accent_gold": (0xD6, 0xA8, 0x4B),
    "accent_gold_dim": (0x8E, 0x6F, 0x32),
    "text_sandstone": (0xC8, 0xAD, 0x7F),
    "text_ivory": (0xF1, 0xE8, 0xD5),
    "accent_teal": (0x2C, 0x9C, 0x95),
    "accent_teal_dim": (0x1D, 0x6A, 0x66),
    "border_bronze": (0x60, 0x47, 0x2D),
    "state_amber": (0xE6, 0xA2, 0x3C),
    "state_green": (0x55, 0xA8, 0x79),
    "state_red": (0xD8, 0x5C, 0x55),
}

# --------------------------------------------------------------------------- type scale
_form_cache: Dict[tuple, Image.Image] = {}

TYPE_SCALE = {
    "display_xl": 64,
    "display_l": 48,
    "heading_m": 28,
    "heading_s": 20,
    "body_m": 17,
    "body_s": 15,
    "label": 13,
    "hud_value": 16,
    "metric": 18,
    "micro": 12,
}

FONTS = {
    "display": "Cinzel.ttf",
    "body": "Lato.ttf",
    "body_bold": "LatoBold.ttf",
    "mono": "DejaVuSansMono.ttf",
}

REFERENCE = (1920, 1080)


def rgba(name: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    """Colour as 0-255 integers, for Pillow."""
    r, g, b = COLORS[name]
    return (r, g, b, alpha)


def pcol(name: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    """Colour as 0-1 floats, which is what Panda3D's text and frame colours take."""
    r, g, b = COLORS[name]
    return (r / 255.0, g / 255.0, b / 255.0, alpha)


def font_path(kind: str) -> str:
    return os.path.join(FONT_DIR, FONTS[kind])


# --------------------------------------------------------------------------- art cache
_panel_cache: Dict[tuple, Image.Image] = {}
_button_cache: Dict[tuple, Image.Image] = {}


def _inlaid_panel(w: int, h: int, fill=(0x18, 0x1C, 0x27, 236), border=None,
                  corner_marks: bool = False, radius: int = 4) -> Image.Image:
    border = border or rgba("border_bronze")
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=fill, outline=border, width=1)
    # inner inlay line, 3px in, at low opacity: this is what reads as carved stone
    if w > 8 and h > 8:
        inner = (border[0], border[1], border[2], 62)
        d.rounded_rectangle((3, 3, w - 4, h - 4), radius=max(1, radius - 1), outline=inner, width=1)
    if corner_marks:
        c = rgba("accent_gold", 220)
        for (cx, cy, sx, sy) in ((6, 6, 1, 1), (w - 7, 6, -1, 1), (6, h - 7, 1, -1), (w - 7, h - 7, -1, -1)):
            d.line((cx, cy, cx + 8 * sx, cy), fill=c, width=1)
            d.line((cx, cy, cx, cy + 8 * sy), fill=c, width=1)
    return img


def panel_image(w: int, h: int, style: str = "raised", accent: str = "border_bronze",
                corner_marks: bool = False) -> Image.Image:
    key = (w, h, style, accent, corner_marks)
    if key in _panel_cache:
        return _panel_cache[key]
    if style == "raised":
        img = _inlaid_panel(w, h, fill=rgba("bg_raised", 236), border=rgba(accent), corner_marks=corner_marks)
    elif style == "sunken":
        img = _inlaid_panel(w, h, fill=rgba("bg_sunken", 226), border=rgba(accent), corner_marks=corner_marks)
    elif style == "scrim":
        img = Image.new("RGBA", (w, h), rgba("bg_obsidian", 210))
    elif style == "solid":
        # a backing nothing can show through: the ending sits on this
        img = Image.new("RGBA", (w, h), rgba("bg_obsidian", 255))
    else:
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    _panel_cache[key] = img
    return img


def button_image(w: int, h: int, state: str = "normal", kind: str = "secondary",
                 label_px: int = 17) -> Image.Image:
    key = (w, h, state, kind, label_px)
    if key in _button_cache:
        return _button_cache[key]
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if kind == "primary":
        fill = rgba("accent_gold", 255) if state in ("normal", "hover", "selected") else rgba("accent_gold_dim", 255)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=4, fill=fill)
        if state == "selected":
            d.rectangle((0, 0, 3, h - 1), fill=rgba("text_ivory"))
    else:
        border = rgba("border_bronze")
        fill = (0, 0, 0, 0)
        if state == "hover":
            border = rgba("accent_gold_dim")
        elif state == "pressed":
            fill = rgba("accent_gold", 36)
            border = rgba("accent_gold")
        elif state == "selected":
            border = rgba("accent_gold")
            fill = rgba("accent_gold", 26)
        elif state == "disabled":
            border = rgba("border_bronze", 70)
            fill = rgba("bg_sunken", 150)
        if kind == "destructive":
            border = rgba("state_red", 150)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=4, fill=fill, outline=border, width=1)
        if state == "selected":
            d.rectangle((0, 0, 3, h - 1), fill=rgba("accent_gold"))
        if state == "hover":
            d.rectangle((12, h - 6, min(w - 12, 12 + int(w * 0.35)), h - 4), fill=rgba("accent_gold_dim"))
    _button_cache[key] = img
    return img


def pips_image(count: int, filled: int, current: int, size: int = 10, gap: int = 6) -> Image.Image:
    w = count * size + (count - 1) * gap
    img = Image.new("RGBA", (max(1, w), size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i in range(count):
        x = i * (size + gap)
        if i < filled:
            d.rectangle((x, 0, x + size - 1, size - 1), fill=rgba("state_green"))
        elif i == current:
            d.rectangle((x, 0, x + size - 1, size - 1), outline=rgba("accent_teal"), width=2)
        else:
            d.rectangle((x, 0, x + size - 1, size - 1), outline=rgba("border_bronze"), width=1)
    return img


def era_thumb(era_id: int, w: int, h: int):
    """A real render of the era's hall, used as the card thumbnail."""
    path = os.path.join(TEX_DIR, "thumb_era%d.png" % era_id)
    if not os.path.exists(path):
        return None
    img = Image.open(path).convert("RGBA")
    if img.size != (w, h):
        img = img.resize((w, h), Image.LANCZOS)
    return img


# --------------------------------------------------------------------------- A.I.R.I.S. forms
def airis_form(era: int, size: int = 56) -> Image.Image:
    """The assistance intelligence wears a different face in each era.

    Era I: the nemes headdress with the uraeus cobra. Era II: laurel and toga fold.
    Era III: astrolabe rings with a turquoise inlay. Its unformed state is a basalt
    shell with glowing seams.
    """
    key = ("airis_form", int(era), int(size))
    if key in _form_cache:
        return _form_cache[key]
    s = int(size)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if era == 1:
        gold = rgba("accent_gold")
        d.polygon([(s * 0.5, s * 0.10), (s * 0.80, s * 0.26), (s * 0.80, s * 0.60),
                   (s * 0.5, s * 0.74), (s * 0.20, s * 0.60), (s * 0.20, s * 0.26)],
                  outline=gold, width=max(2, s // 28))
        d.line((s * 0.34, s * 0.30, s * 0.34, s * 0.62), fill=gold, width=max(2, s // 34))
        d.line((s * 0.66, s * 0.30, s * 0.66, s * 0.62), fill=gold, width=max(2, s // 34))
        d.arc((s * 0.30, s * 0.36, s * 0.70, s * 0.60), 200, 340, fill=gold, width=max(2, s // 34))
        # uraeus cobra at the brow
        d.arc((s * 0.44, s * 0.12, s * 0.58, s * 0.26), 210, 30, fill=rgba("state_green"),
              width=max(2, s // 30))
    elif era == 2:
        bronze = rgba("accent_gold")
        d.arc((s * 0.16, s * 0.18, s * 0.84, s * 0.90), 200, 340, fill=bronze, width=max(2, s // 26))
        for i in range(7):
            a = 200 + i * 20
            r = s * 0.36
            cx, cy = s * 0.5, s * 0.56
            x0 = cx + r * math.cos(math.radians(a))
            y0 = cy + r * math.sin(math.radians(a))
            d.ellipse((x0 - s * 0.05, y0 - s * 0.05, x0 + s * 0.05, y0 + s * 0.05),
                      outline=bronze, width=max(1, s // 40))
        d.line((s * 0.34, s * 0.58, s * 0.40, s * 0.86), fill=rgba("text_sandstone"), width=max(1, s // 40))
        d.line((s * 0.50, s * 0.58, s * 0.50, s * 0.88), fill=rgba("text_sandstone"), width=max(1, s // 40))
    elif era == 3:
        teal = rgba("accent_teal")
        for r in (0.36, 0.26, 0.15):
            d.ellipse((s * (0.5 - r), s * (0.5 - r), s * (0.5 + r), s * (0.5 + r)),
                      outline=teal, width=max(2, s // 30))
        d.line((s * 0.5, s * 0.06, s * 0.5, s * 0.94), fill=teal, width=max(1, s // 44))
        d.line((s * 0.06, s * 0.5, s * 0.94, s * 0.5), fill=teal, width=max(1, s // 44))
        d.ellipse((s * 0.44, s * 0.44, s * 0.56, s * 0.56), fill=rgba("accent_gold"))
    else:
        stone = rgba("text_sandstone")
        d.polygon([(s * 0.5, s * 0.06), (s * 0.88, s * 0.32), (s * 0.88, s * 0.70),
                   (s * 0.5, s * 0.94), (s * 0.12, s * 0.70), (s * 0.12, s * 0.32)],
                  outline=stone, width=max(2, s // 28))
        for a in (30, 90, 150, 210, 270, 330):
            x0 = s * 0.5 + s * 0.30 * math.cos(math.radians(a))
            y0 = s * 0.5 + s * 0.30 * math.sin(math.radians(a))
            x1 = s * 0.5 + s * 0.14 * math.cos(math.radians(a))
            y1 = s * 0.5 + s * 0.14 * math.sin(math.radians(a))
            d.line((x0, y0, x1, y1), fill=rgba("accent_teal"), width=max(1, s // 40))
    _form_cache[key] = img
    return img


def icon_image(kind: str, size: int = 24, colour: str = "text_sandstone") -> Image.Image:
    """Line icons with one meaning each (INTERFACE 3.4)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = rgba(colour)
    s = size
    if kind == "ankh":
        d.ellipse((s * 0.34, s * 0.06, s * 0.66, s * 0.42), outline=c, width=2)
        d.line((s * 0.5, s * 0.42, s * 0.5, s * 0.94), fill=c, width=2)
        d.line((s * 0.24, s * 0.56, s * 0.76, s * 0.56), fill=c, width=2)
    elif kind == "cat":
        d.line((s * 0.22, s * 0.78, s * 0.28, s * 0.28), fill=c, width=2)
        d.line((s * 0.28, s * 0.28, s * 0.42, s * 0.46), fill=c, width=2)
        d.line((s * 0.42, s * 0.46, s * 0.58, s * 0.46), fill=c, width=2)
        d.line((s * 0.58, s * 0.46, s * 0.72, s * 0.28), fill=c, width=2)
        d.line((s * 0.72, s * 0.28, s * 0.78, s * 0.78), fill=c, width=2)
        d.ellipse((s * 0.44, s * 0.56, s * 0.56, s * 0.68), outline=c, width=2)
    elif kind == "scarab":
        d.ellipse((s * 0.34, s * 0.24, s * 0.66, s * 0.78), outline=c, width=2)
        d.line((s * 0.5, s * 0.24, s * 0.5, s * 0.78), fill=c, width=1)
        for dy in (0.34, 0.5, 0.66):
            d.line((s * 0.34, s * dy, s * 0.18, s * (dy - 0.08)), fill=c, width=1)
            d.line((s * 0.66, s * dy, s * 0.82, s * (dy - 0.08)), fill=c, width=1)
    elif kind == "mirror":
        d.line((s * 0.2, s * 0.8, s * 0.8, s * 0.2), fill=c, width=2)
        d.line((s * 0.62, s * 0.2, s * 0.8, s * 0.38), fill=c, width=2)
    elif kind == "sun":
        d.ellipse((s * 0.32, s * 0.32, s * 0.68, s * 0.68), outline=c, width=2)
        for i in range(8):
            a = i * math.pi / 4.0
            d.line((s * 0.5 + math.cos(a) * s * 0.24, s * 0.5 + math.sin(a) * s * 0.24,
                    s * 0.5 + math.cos(a) * s * 0.40, s * 0.5 + math.sin(a) * s * 0.40), fill=c, width=1)
    elif kind == "door":
        d.rectangle((s * 0.26, s * 0.14, s * 0.74, s * 0.86), outline=c, width=2)
        d.line((s * 0.5, s * 0.14, s * 0.5, s * 0.86), fill=c, width=1)
        d.ellipse((s * 0.58, s * 0.48, s * 0.64, s * 0.54), outline=c, width=1)
    elif kind == "chevron":
        d.line((s * 0.36, s * 0.28, s * 0.62, s * 0.5), fill=c, width=2)
        d.line((s * 0.62, s * 0.5, s * 0.36, s * 0.72), fill=c, width=2)
    elif kind == "eye":
        d.arc((s * 0.16, s * 0.3, s * 0.84, s * 0.7), 0, 180, fill=c, width=2)
        d.ellipse((s * 0.42, s * 0.42, s * 0.58, s * 0.58), outline=c, width=2)
    return img


def scrim_image(w: int, h: int, alpha: int = 190) -> Image.Image:
    return Image.new("RGBA", (w, h), rgba("bg_obsidian", alpha))
