"""Glowing door emblems drawn as emissive quads."""
import os
from PIL import Image, ImageDraw, ImageFilter
from . import textures as T

EMB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'tex')


def _glow(img, radius=18, boost=1.0):
    glow = img.filter(ImageFilter.GaussianBlur(radius))
    from PIL import ImageChops
    return ImageChops.lighter(img, glow.point(lambda v: int(v * boost)))


def _ankh(d, cx, cy, s, col, w):
    d.ellipse([cx - s * .30, cy - s * .62, cx + s * .30, cy - s * .02], outline=col, width=w)
    d.line([(cx, cy - s * .02), (cx, cy + s * .68)], fill=col, width=w)
    d.line([(cx - s * .42, cy + s * .16), (cx + s * .42, cy + s * .16)], fill=col, width=w)


def _laurel(d, cx, cy, s, col, w):
    for sgn in (-1, 1):
        for k in range(10):
            a = 3.6 + k * 0.20 if sgn < 0 else -0.45 - k * 0.20
            x, y = cx + s * 1.05 * __import__('math').cos(a), cy - s * 1.05 * __import__('math').sin(a)
            d.ellipse([x - s * .13, y - s * .07, x + s * .13, y + s * .07], fill=col)
    d.arc([cx - s, cy - s, cx + s, cy + s], 0, 360, fill=col, width=w)


def _star8(d, cx, cy, s, col, w):
    import math
    pts = []
    for i in range(16):
        a = math.pi * 2 * i / 16 - math.pi / 2
        r = s if i % 2 == 0 else s * 0.46
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, outline=col, width=w)


def _triangle(d, cx, cy, s, col, w):
    d.polygon([(cx, cy - s), (cx + s * .92, cy + s * .72), (cx - s * .92, cy + s * .72)], outline=col, width=w)
    d.polygon([(cx, cy - s * .30), (cx + s * .40, cy + s * .46), (cx - s * .40, cy + s * .46)], outline=col, width=w)


def make(name, kind, color, size=512):
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = color + (255,)
    s = size * 0.30
    if kind == 'ankh': _ankh(d, size / 2, size / 2, s, col, 16)
    elif kind == 'laurel': _laurel(d, size / 2, size / 2, s, col, 14)
    elif kind == 'star8': _star8(d, size / 2, size / 2, s, col, 16)
    elif kind == 'triangle': _triangle(d, size / 2, size / 2, s, col, 16)
    out = _glow(img, 22, 0.7)
    out.save(os.path.join(EMB, 'emb_%s.png' % name))
    return name


def place(sc, name, x, y, z, w, h, color=(1, 1, 1)):
    """Emissive emblem quad facing -Y."""
    p = sc.part('emb_' + name)
    p.quad((x - w / 2, y, z - h / 2), (x + w / 2, y, z - h / 2), (x + w / 2, y, z + h / 2), (x - w / 2, y, z + h / 2),
           (0, -1, 0), ((0, 1), (1, 1), (1, 0), (0, 0)))


def ankh(sc, x, y, z, w, h): place(sc, 'ankh', x, y, z, w, h)
def laurel(sc, x, y, z, w, h): place(sc, 'laurel', x, y, z, w, h)
def star8(sc, x, y, z, w, h): place(sc, 'star8', x, y, z, w, h)
def triangle(sc, x, y, z, w, h): place(sc, 'triangle', x, y, z, w, h)
