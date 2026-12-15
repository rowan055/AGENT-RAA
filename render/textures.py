"""Procedural texture library: every surface in the game is generated here."""
import math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont

TEX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'tex')
FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'fonts')
os.makedirs(TEX, exist_ok=True)
S = 512


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _noise(size, scale, octaves=4, seed=0):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        n = max(2, int(size / (scale / (2 ** o))))
        g = rng.random((n, n)).astype(np.float32)
        img = Image.fromarray((g * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC)
        acc += np.asarray(img, np.float32) / 255.0 * amp
        tot += amp; amp *= 0.5
    return acc / tot


def _grain(size, amount=8, seed=1):
    rng = np.random.default_rng(seed)
    return (rng.random((size, size)) - 0.5) * amount


def save(img, name, size=None):
    if size and isinstance(size, int): img = img.resize((size, size), Image.LANCZOS)
    p = os.path.join(TEX, name + '.png'); img.save(p); return p


def tint(base, var, strength=1.0):
    b = np.array(base, np.float32)
    v = var if var.ndim == 2 else var[..., 0]
    f = (0.75 + 0.5 * v)[..., None]
    out = b * (1 - strength) + b * f * strength
    return np.clip(out, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- stone
def stone(name, base, joint=64, seed=3, contrast=18, block_rows=True, size=S):
    n = _noise(size, 90, 4, seed)
    n2 = _noise(size, 18, 3, seed + 7)
    arr = tint(base, n * 0.6 + n2 * 0.4, 1.0).astype(np.float32)
    arr += _grain(size, contrast * 0.4, seed)[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, 'RGBA')
    if joint:
        rows = size // joint
        for r in range(rows):
            y = r * joint
            d.line([(0, y), (size, y)], fill=(0, 0, 0, 38), width=2)
            off = (joint // 2) if (block_rows and r % 2) else 0
            for c in range(size // joint + 1):
                x = c * joint + off
                d.line([(x, y), (x, y + joint)], fill=(0, 0, 0, 30), width=2)
    return save(img, name, size)


def floor_tiles(name, base, tile=128, grout=(0, 0, 0, 55), seed=5, size=S, gloss=0.0):
    n = _noise(size, 60, 4, seed)
    arr = tint(base, n, 0.7).astype(np.float32) + _grain(size, 5, seed)[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, 'RGBA')
    for y in range(0, size, tile):
        for x in range(0, size, tile):
            shade = 1.0 + (random.Random(seed + x + y).random() - 0.5) * 0.07
            d.rectangle([x + 2, y + 2, x + tile - 3, y + tile - 3],
                        fill=(int(255 * (shade - 1) * 4) if shade > 1 else 0, 0, 0, 0) if shade > 1 else (0, 0, 0, 0))
    for y in range(0, size, tile):
        d.line([(0, y), (size, y)], fill=grout, width=3)
        for x in range(0, size, tile):
            d.line([(x, 0), (x, size)], fill=grout, width=3)
    return save(img, name, size)


def marble(name, base=(236, 232, 226), vein=(168, 168, 176), seed=11, size=S, veins=14):
    arr = np.zeros((size, size, 3), np.float32) + np.array(base, np.float32)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, 'RGBA')
    rnd = random.Random(seed)
    for i in range(veins):
        x, y = rnd.uniform(0, size), rnd.uniform(0, size)
        pts = [(x, y)]
        ang = rnd.uniform(0, math.tau)
        for k in range(rnd.randint(8, 22)):
            ang += rnd.uniform(-0.5, 0.5)
            x += math.cos(ang) * rnd.uniform(14, 40); y += math.sin(ang) * rnd.uniform(14, 40)
            pts.append((x, y))
        w = rnd.choice([1, 1, 2, 3])
        d.line(pts, fill=vein + (rnd.randint(60, 130),), width=w, joint='curve')
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    arr = np.asarray(img, np.float32) + _grain(size, 6, seed)[..., None]
    arr = arr * (0.93 + 0.14 * _noise(size, 120, 3, seed + 3))[..., None]
    return save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), name, size)


# ---------------------------------------------------------------- egypt
def hiero_panel(name, base=(206, 168, 112), ink=(120, 86, 48), size=S, cols=3, rows=6, seed=21):
    n = _noise(size, 70, 4, seed)
    arr = tint(base, n, 0.8).astype(np.float32) + _grain(size, 8, seed)[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, 'RGBA')
    cw, ch = size / cols, size / rows
    rnd = random.Random(seed)
    def glyph(cx, cy, s, kind):
        col = ink + (200,)
        hi = (255, 250, 235, 90)
        if kind == 0:  # ankh
            d.ellipse([cx - s * .28, cy - s * .55, cx + s * .28, cy - s * .05], outline=col, width=max(2, int(s * .12)))
            d.line([(cx, cy - s * .05), (cx, cy + s * .55)], fill=col, width=max(2, int(s * .12)))
            d.line([(cx - s * .38, cy + s * .12), (cx + s * .38, cy + s * .12)], fill=col, width=max(2, int(s * .12)))
        elif kind == 1:  # eye
            d.arc([cx - s * .5, cy - s * .3, cx + s * .5, cy + s * .3], 200, 340, fill=col, width=max(2, int(s * .1)))
            d.arc([cx - s * .5, cy - s * .3, cx + s * .5, cy + s * .3], 20, 160, fill=col, width=max(2, int(s * .1)))
            d.ellipse([cx - s * .12, cy - s * .12, cx + s * .12, cy + s * .12], fill=col)
            d.line([(cx + s * .1, cy + s * .18), (cx + s * .2, cy + s * .5)], fill=col, width=max(2, int(s * .08)))
        elif kind == 2:  # water
            for k in range(3):
                y = cy - s * .3 + k * s * .3
                pts = [(cx - s * .45 + i * s * .1, y + (s * .07 if i % 2 else -s * .07)) for i in range(10)]
                d.line(pts, fill=col, width=max(2, int(s * .09)), joint='curve')
        elif kind == 3:  # bird
            d.polygon([(cx - s * .3, cy + s * .4), (cx, cy - s * .35), (cx + s * .32, cy + s * .1)], outline=col)
            d.line([(cx, cy - s * .35), (cx + s * .05, cy + s * .45)], fill=col, width=max(2, int(s * .08)))
        elif kind == 4:  # sun disc
            d.ellipse([cx - s * .28, cy - s * .28, cx + s * .28, cy + s * .28], outline=col, width=max(2, int(s * .11)))
            d.ellipse([cx - s * .09, cy - s * .09, cx + s * .09, cy + s * .09], fill=col)
        elif kind == 5:  # reed / column
            d.line([(cx, cy - s * .45), (cx, cy + s * .45)], fill=col, width=max(3, int(s * .12)))
            d.polygon([(cx - s * .16, cy - s * .3), (cx + s * .16, cy - s * .3), (cx, cy - s * .52)], fill=col)
        else:  # zigzag
            pts = [(cx - s * .4 + i * s * .2, cy + (s * .18 if i % 2 else -s * .18)) for i in range(5)]
            d.line(pts, fill=col, width=max(2, int(s * .1)), joint='curve')
        d.line([(cx - s * .5, cy + s * .05), (cx + s * .5, cy + s * .05)], fill=hi, width=1)
    for r in range(rows):
        for c in range(cols):
            glyph(cw * (c + .5), ch * (r + .5), min(cw, ch) * .8, rnd.randint(0, 6))
    for c in range(1, cols):
        d.line([(cw * c, 0), (cw * c, size)], fill=(90, 64, 36, 90), width=3)
    for r in range(1, rows):
        d.line([(0, ch * r), (size, ch * r)], fill=(90, 64, 36, 70), width=2)
    d.rectangle([0, 0, size - 1, size - 1], outline=(96, 68, 38, 140), width=6)
    return save(img, name, size)


def paint_band(name, size=S, h=None):
    h = h or size
    img = Image.new('RGB', (size, h), (214, 178, 122))
    d = ImageDraw.Draw(img)
    bands = [((178, 62, 48), 0.16), ((226, 196, 132), 0.12), ((42, 78, 140), 0.20),
             ((226, 196, 132), 0.10), ((212, 168, 64), 0.14), ((178, 62, 48), 0.08),
             ((42, 78, 140), 0.20)]
    y = 0
    for col, frac in bands:
        hh = int(h * frac)
        d.rectangle([0, y, size, y + hh], fill=col)
        y += hh
    d.rectangle([0, y, size, h], fill=(214, 178, 122))
    # little repeated motifs on the blue bands
    for i in range(0, size, 32):
        d.rectangle([i + 6, int(h * .40), i + 14, int(h * .52)], fill=(226, 196, 132))
    img = img.filter(ImageFilter.GaussianBlur(0.4))
    return save(img, name, size)


def sand_floor(name, base=(226, 196, 150), size=S):
    n = _noise(size, 40, 4, 31)
    arr = tint(base, n, 0.8).astype(np.float32) + _grain(size, 6, 31)[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, 'RGBA')
    for i in range(0, size, size // 2):
        d.line([(i, 0), (i, size)], fill=(150, 118, 78, 70), width=3)
        d.line([(0, i), (size, i)], fill=(150, 118, 78, 70), width=3)
    return save(img, name, size)


# ---------------------------------------------------------------- greek
def greek_key(name, bg=(238, 236, 230), fg=(52, 86, 168), size=S, band=None):
    band = band or size // 4
    img = Image.new('RGB', (size, size), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, size, band], fill=bg)
    d.rectangle([0, 0, size, 4], fill=fg)
    d.rectangle([0, band - 4, size, band], fill=fg)
    u = band / 4.0
    x = 0
    while x < size:
        pts = [(x + u * .5, band - u * .5), (x + u * .5, u * 1.2), (x + u * 3.2, u * 1.2),
               (x + u * 3.2, band - u * 1.4), (x + u * 1.6, band - u * 1.4), (x + u * 1.6, u * 2.2)]
        d.line(pts, fill=fg, width=max(3, int(u * .55)), joint='curve')
        x += u * 4
    return save(img, name, size)


def banner(name, size=256, bg=(38, 66, 146), gold=(214, 176, 82)):
    img = Image.new('RGBA', (size, size), bg + (255,))
    d = ImageDraw.Draw(img)
    # vertical pleats
    for i in range(0, size, 18):
        d.line([(i, 0), (i, size)], fill=(255, 255, 255, 12), width=3)
        d.line([(i + 9, 0), (i + 9, size)], fill=(0, 0, 0, 22), width=3)
    cx, cy, r = size // 2, size // 2, size * .22
    # laurel wreath
    for sgn in (-1, 1):
        for k in range(9):
            a = math.radians(200 + k * 14) if sgn < 0 else math.radians(-20 - k * 14)
            x, y = cx + r * 1.15 * math.cos(a), cy - r * 1.15 * math.sin(a)
            d.ellipse([x - 13, y - 7, x + 13, y + 7], fill=gold)
    d.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, fill=gold, width=4)
    # a small temple glyph inside
    d.polygon([(cx - 40, cy + 34), (cx, cy - 6), (cx + 40, cy + 34)], outline=gold)
    for i in range(4):
        d.line([(cx - 34 + i * 22, cy + 34), (cx - 34 + i * 22, cy + 62)], fill=gold, width=5)
    d.line([(cx - 44, cy + 66), (cx + 44, cy + 66)], fill=gold, width=6)
    # tail
    d.polygon([(0, size), (size * .18, size - 40), (size * .36, size), (size * .64, size - 40), (size * .82, size), (size, size - 40), (size, size), (0, size)], fill=(20, 36, 84, 255))
    return save(img, name, size)


def marble_floor(name, size=S):
    img = marble(name + '_base', (232, 228, 220), (186, 186, 194), size=size, veins=10)
    im = Image.open(img)
    d = ImageDraw.Draw(im, 'RGBA')
    t = size // 2
    for y in range(0, size, t):
        for x in range(0, size, t):
            d.rectangle([x, y, x + t, y + t], outline=(150, 146, 138, 120), width=3)
    return save(im, name, size)


# ---------------------------------------------------------------- islamic
def islam_tile(name, base=(246, 242, 232), blue=(38, 92, 168), light=(120, 176, 208), size=S, n=4):
    img = Image.new('RGB', (size, size), base)
    d = ImageDraw.Draw(img)
    cell = size / n
    def star8(cx, cy, r, col, w):
        pts = []
        for i in range(16):
            ang = math.pi * 2 * i / 16 - math.pi / 2
            rr = r if i % 2 == 0 else r * 0.44
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(pts, outline=col, width=w)
    for i in range(n):
        for j in range(n):
            cx, cy = cell * (i + .5), cell * (j + .5)
            star8(cx, cy, cell * .40, blue, 5)
            star8(cx, cy, cell * .18, light, 3)
            d.rectangle([cell * i + 6, cell * j + 6, cell * (i + 1) - 6, cell * (j + 1) - 6], outline=light, width=2)
    for k in range(n + 1):
        d.line([(cell * k, 0), (cell * k, size)], fill=(120, 150, 190), width=3)
        d.line([(0, cell * k), (size, cell * k)], fill=(120, 150, 190), width=3)
    arr = np.asarray(img, np.float32) * (0.94 + 0.12 * _noise(size, 100, 3, 41))[..., None]
    return save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), name, size)


def islam_floor(name, base=(226, 236, 242), blue=(48, 104, 176), size=S):
    img = Image.new('RGB', (size, size), base)
    d = ImageDraw.Draw(img)
    cell = size / 2
    for i in range(2):
        for j in range(2):
            cx, cy = cell * (i + .5), cell * (j + .5)
            if (i + j) % 2 == 0:
                d.rectangle([cell * i, cell * j, cell * (i + 1), cell * (j + 1)], fill=(238, 244, 248))
            pts = []
            for k in range(8):
                ang = math.pi * 2 * k / 8 - math.pi / 2
                rr = cell * .34 if k % 2 == 0 else cell * .16
                pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
            d.polygon(pts, fill=blue)
            d.ellipse([cx - cell * .40, cy - cell * .40, cx + cell * .40, cy + cell * .40], outline=blue, width=6)
    for k in range(3):
        d.line([(cell * k, 0), (cell * k, size)], fill=(150, 180, 205), width=4)
        d.line([(0, cell * k), (size, cell * k)], fill=(150, 180, 205), width=4)
    arr = np.asarray(img, np.float32) * (0.95 + 0.1 * _noise(size, 90, 3, 43))[..., None]
    return save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), name, size)


def basalt(name, base=(46, 50, 62), size=S):
    n = _noise(size, 80, 4, 55)
    n2 = _noise(size, 12, 3, 57)
    arr = tint(base, n * .5 + n2 * .5, 1.0).astype(np.float32) + _grain(size, 7, 55)[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img, 'RGBA')
    for i in range(0, size, size // 2):
        d.line([(i, 0), (i, size)], fill=(0, 0, 0, 90), width=4)
        d.line([(0, i), (size, i)], fill=(0, 0, 0, 90), width=4)
    return save(img, name, size)


def glow_hiero(name, size=S, color=(120, 226, 255), dark=(8, 14, 26)):
    img = Image.new('RGB', (size, size), dark)
    d = ImageDraw.Draw(img)
    rnd = random.Random(77)
    cols, rows = 2, 6
    cw, ch = size / cols, size / rows
    for r in range(rows):
        for c in range(cols):
            cx, cy = cw * (c + .5), ch * (r + .5)
            s = min(cw, ch) * .72
            k = rnd.randint(0, 3)
            if k == 0:
                d.line([(cx, cy - s * .45), (cx, cy + s * .45)], fill=color, width=5)
                d.line([(cx - s * .3, cy + s * .1), (cx + s * .3, cy + s * .1)], fill=color, width=5)
                d.ellipse([cx - s * .16, cy - s * .45, cx + s * .16, cy - s * .15], outline=color, width=4)
            elif k == 1:
                d.rectangle([cx - s * .3, cy - s * .3, cx + s * .3, cy + s * .3], outline=color, width=4)
                d.line([(cx - s * .3, cy), (cx + s * .3, cy)], fill=color, width=3)
            elif k == 2:
                d.polygon([(cx, cy - s * .4), (cx + s * .34, cy + s * .3), (cx - s * .34, cy + s * .3)], outline=color, width=4)
            else:
                d.arc([cx - s * .35, cy - s * .35, cx + s * .35, cy + s * .35], 30, 330, fill=color, width=4)
    img = img.filter(ImageFilter.GaussianBlur(0.5))
    glow = img.filter(ImageFilter.GaussianBlur(6))
    out = ImageChops.lighter(img, glow.point(lambda v: int(v * 0.55)))
    return save(out, name, size)


def mirror_glass(name, size=256):
    """Dark polished silver with a diagonal sheen: reads as a mirror, not a white card."""
    import numpy as np
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    # base vertical gradient, deep at the bottom
    base = 0.30 + 0.42 * (1.0 - yy / size)
    # diagonal sheen band
    t = (xx * 0.8 + (size - yy) * 0.55) / size
    sheen = np.exp(-((t - 0.55) ** 2) / 0.010) * 0.75
    sheen += np.exp(-((t - 0.24) ** 2) / 0.0025) * 0.35
    # faint horizon reflection
    sheen += np.exp(-((yy / size - 0.62) ** 2) / 0.0012) * 0.18
    lum = np.clip(base + sheen, 0.0, 1.0)
    tint = np.array([0.62, 0.76, 0.92], np.float32)
    arr = np.clip(lum[..., None] * tint[None, None, :] * 255.0, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, 'RGB')
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, size - 1, size - 1), outline=(150, 176, 200), width=3)
    return save(img, name, size)


def shadow(name, size=256):
    import numpy as np
    yy, xx = np.mgrid[0:size, 0:size]
    cx = cy = size / 2.0
    d = np.sqrt(((xx - cx) / (size * 0.5)) ** 2 + ((yy - cy) / (size * 0.5)) ** 2)
    a = np.clip(1.0 - d, 0, 1) ** 1.6
    arr = np.zeros((size, size, 4), np.uint8)
    arr[..., 3] = (a * 190).astype(np.uint8)
    return save(Image.fromarray(arr, 'RGBA'), name, size)


def wood(name, base=(122, 84, 54), size=S):
    n = _noise(size, 8, 4, 61)
    rows = np.linspace(0, 1, size)[:, None]
    arr = np.zeros((size, size, 3), np.float32) + np.array(base, np.float32)
    arr *= (0.86 + 0.22 * (np.sin(rows * 40 + n * 6) * .5 + .5) + 0.08 * n)[..., None]
    arr += _grain(size, 6, 61)[..., None]
    return save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), name, size)


def water(name, size=256, base=(120, 196, 220), deep=(46, 110, 168)):
    n = _noise(size, 26, 4, 71)
    n2 = _noise(size, 9, 3, 73)
    arr = np.zeros((size, size, 3), np.float32) + np.array(base, np.float32)
    mix = (n * .6 + n2 * .4)[..., None]
    arr = arr * (1 - mix) + np.array(deep, np.float32) * mix
    arr += (np.sin(n * 26) * 10)[..., None]
    return save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), name, size)
