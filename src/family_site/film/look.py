"""The film's one look: cream paper, a wobbling ink line in the margin, prints, paper labels and handwriting.

Everything is drawn on 1080x1920 uint8 BGR frames. Photos are only ever moved, scaled and cropped, never recoloured or
drawn on: the line sits in the paper margin and words sit on their own strip of paper.
"""

import math
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
PAPER, INK, RED = (228, 241, 247), (33, 42, 29), (74, 84, 214)  # BGR
CARD = (244, 252, 254)
MARGIN = 26
FONT = Path(__file__).with_name("Mansalva-Regular.ttf")
BOIL = 5  # frames each drawing of the wobbling line stays


def ease(u: float) -> float:
    """Slow start, slow end (0..1)."""
    u = min(1.0, max(0.0, u))
    return u * u * u * (u * (6 * u - 15) + 10)


def out(u: float) -> float:
    """Quick start, soft landing (0..1)."""
    return 1 - (1 - min(1.0, max(0.0, u))) ** 3


@lru_cache(1)
def paper() -> np.ndarray:
    rng = np.random.default_rng(7)
    soft = cv2.GaussianBlur(cv2.resize(rng.normal(0, 5, (240, 135)).astype("f4"), (W, H), interpolation=2), (0, 0), 9)
    grain = rng.normal(0, 1.8, (H, W)).astype("f4")
    return np.clip(np.array(PAPER, "f4") + (soft + grain)[..., None], 0, 255).astype("u1")


def wobble(n: int, seed: int, amount: float) -> np.ndarray:
    """n smooth offsets round a loop, for lines that look drawn by hand."""
    rng = np.random.default_rng(seed)
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    waves = [(k, rng.uniform(-1, 1), rng.uniform(0, 6.3)) for k in (3, 5, 8, 13, 21, 34)]
    return amount * sum(s * np.sin(k * a + p) for k, s, p in waves) / 2


def loop(inset: float, seed: int, amount: float) -> np.ndarray:
    """A rounded rectangle, inset from the frame's edge, walked in small steps with a wobble."""
    r, pts = 34, []
    x0, y0, x1, y1 = inset, inset, W - inset, H - inset
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        turn = [math.radians(a0 + a) for a in range(0, 91, 15)]
        pts += [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in turn]
    p = np.array(pts)
    step = np.vstack([np.linspace(p[i], p[(i + 1) % len(p)], 40, endpoint=False) for i in range(len(p))])
    c = step - np.array([W / 2, H / 2])
    return step + np.sign(c) * np.stack([wobble(len(step), seed, amount), wobble(len(step), seed + 99, amount)], 1)


def fixed(p: np.ndarray) -> np.ndarray:
    """Points for OpenCV's sub-pixel drawing (shift=4)."""
    return np.round(p * 16).astype("i4").reshape(-1, 1, 2)


@lru_cache(1)
def frames() -> list[tuple[np.ndarray, np.ndarray]]:
    """Three drawings of the paper margin with its ink line: (what to add, how much of the picture shows)."""
    res = []
    hole = np.zeros((H, W), "u1")
    cv2.fillPoly(hole, [fixed(loop(MARGIN, 3, 2.2))], 255, cv2.LINE_AA, 4)
    for v in range(3):
        img = paper().copy()
        cv2.polylines(img, [fixed(loop(MARGIN - 11, 20 + v, 2.0))], True, INK, 3, cv2.LINE_AA, 4)
        m = hole.astype("f4") / 255
        res.append((cv2.convertScaleAbs(img * (1 - m[..., None])), m))
    return res


def framed(img: np.ndarray, n: int) -> np.ndarray:
    """A full-frame picture inside the paper margin; n is the frame number (the line redraws itself)."""
    add, m = frames()[n // BOIL % 3]
    zero = np.zeros_like(img)
    return cv2.add(cv2.blendLinear(img, zero, m, 1 - m), add)


def lay(dst: np.ndarray, sprite: np.ndarray, m: np.ndarray, alpha: float = 1.0) -> None:
    """Put a premultiplied BGRA sprite on dst through the 2x3 matrix m, changing only the pixels it covers."""
    h, w = sprite.shape[:2]
    c = m @ np.array([[0, w, w, 0], [0, 0, h, h], [1, 1, 1, 1]], "f8")
    x0, y0 = max(0, int(c[0].min()) - 1), max(0, int(c[1].min()) - 1)
    x1, y1 = min(dst.shape[1], int(c[0].max()) + 2), min(dst.shape[0], int(c[1].max()) + 2)
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    k = m.astype("f8").copy()
    k[:, 2] -= (x0, y0)
    s = cv2.warpAffine(sprite, k, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
    if alpha < 1:
        s = cv2.convertScaleAbs(s, alpha=alpha)
    roi = dst[y0:y1, x0:x1]
    keep = cv2.merge([255 - s[..., 3]] * 3)
    dst[y0:y1, x0:x1] = cv2.add(cv2.multiply(roi, keep, scale=1 / 255), s[..., :3])


def place(sprite: np.ndarray, cx: float, cy: float, scale: float = 1.0, rot: float = 0.0) -> np.ndarray:
    """Matrix that centres a sprite at (cx, cy), scaled and turned (degrees, clockwise)."""
    h, w = sprite.shape[:2]
    a, b = scale * math.cos(math.radians(rot)), scale * math.sin(math.radians(rot))
    return np.array([[a, -b, cx - a * w / 2 + b * h / 2], [b, a, cy - b * w / 2 - a * h / 2]])


def premult(rgba: Image.Image) -> np.ndarray:
    a = np.array(rgba.convert("RGBA")).astype("f4")
    a[..., :3] *= a[..., 3:] / 255
    return a[..., [2, 1, 0, 3]].round().astype("u1")


def shadowed(body: Image.Image, blur: int = 16, drop: int = 10, dark: int = 95) -> np.ndarray:
    """A sprite with a soft shadow under it."""
    pad = blur * 3
    big = Image.new("RGBA", (body.width + 2 * pad, body.height + 2 * pad), (40, 34, 26, 0))
    big.paste(body, (pad, pad), body)
    a = np.array(big.getchannel("A")).astype("f4")
    s = cv2.GaussianBlur(np.roll(a, drop, 0), (0, 0), blur) * dark / 255
    sh = np.zeros((*a.shape, 4), "f4")
    sh[..., 3] = s
    sh[..., :3] = np.array((26, 34, 40), "f4") * s[..., None] / 255
    top = premult(big).astype("f4")
    return (top + sh * (1 - top[..., 3:] / 255)).round().astype("u1")


@lru_cache(64)
def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


def words(text: str, size: int, ink=INK, width: int = 10_000) -> Image.Image:
    """Handwriting on nothing, wrapped to width, centred."""
    f, lines = font(size), []
    for para in text.split("\n"):
        line = ""
        for w in para.split(" "):
            if line and f.getlength(f"{line} {w}") > width:
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        lines.append(line)
    lh = int(size * 1.28)
    im = Image.new("RGBA", (int(max(f.getlength(x) for x in lines)) + 40, lh * len(lines) + size // 2), (*ink[::-1], 0))
    d = ImageDraw.Draw(im)
    for i, x in enumerate(lines):
        d.text((im.width / 2, i * lh + size * 0.2), x, font=f, fill=(*ink[::-1], 255), anchor="ma")
    return im


@lru_cache(64)
def label(text: str) -> np.ndarray:
    """Words on a strip of paper with slightly uneven edges."""
    t = words(text, 62, width=820)
    w, h = t.width + 60, t.height + 34
    im = Image.new("RGBA", (w * 2, h * 2), (*CARD[::-1], 0))
    rng = np.random.default_rng(len(text))
    n = 14
    j = lambda: float(rng.uniform(0, 9))  # noqa: E731
    top = [(i * 2 * w / n, j()) for i in range(n + 1)]
    bottom = [(i * 2 * w / n, 2 * h - 1 - j()) for i in range(n, -1, -1)]
    ImageDraw.Draw(im).polygon(top + bottom, fill=(*CARD[::-1], 255))
    im = im.resize((w, h), Image.LANCZOS)
    im.alpha_composite(t, (30, 17))
    return shadowed(im, 12, 7, 100)


def wipe(sprite: np.ndarray, u: float, lines: int = 1) -> np.ndarray:
    """The first part of some handwriting, line by line, as if it is being written."""
    if u >= 1:
        return sprite
    h, w = sprite.shape[:2]
    m, soft = np.zeros((h, w), "f4"), 60
    for i in range(lines):
        a, b = i * h // lines, (i + 1) * h // lines
        x = (u * lines - i) * (w + soft)
        m[a:b] = np.clip((x - np.arange(w)) / soft, 0, 1)[None]
    return (sprite * m[..., None]).astype("u1")


def print_(photo: np.ndarray, w: int, h: int) -> np.ndarray:
    """A photo (already cropped to w x h) as a white-bordered print with a shadow."""
    b = max(12, w // 26)
    im = Image.new("RGBA", (w + 2 * b, h + b + int(b * 2.6)), (253, 252, 247, 255))
    im.paste(Image.fromarray(photo[..., ::-1]), (b, b))
    return shadowed(im, 15, 10, 105)


def round_(photo: np.ndarray) -> np.ndarray:
    """A photo (already cropped square) cut out as a circle with a paper edge and a shadow."""
    d, b = photo.shape[0], 12
    im = Image.new("RGBA", (d + 2 * b, d + 2 * b), (253, 252, 247, 0))
    disc = lambda n: Image.fromarray(cv2.circle(np.zeros((n, n), "u1"), (n // 2, n // 2), n // 2 - 1, 255, -1, 16))  # noqa: E731
    im.paste((253, 252, 247, 255), (0, 0), disc(d + 2 * b))
    im.paste(Image.fromarray(photo[..., ::-1]), (b, b), disc(d))
    return shadowed(im, 18, 14, 105)


def slide(old: np.ndarray, new: np.ndarray, u: float, up: bool = False) -> np.ndarray:
    """The next page slides over the last one, from the right or from below, and pushes it a little."""
    if up:
        return slide(old.transpose(1, 0, 2), new.transpose(1, 0, 2), u).transpose(1, 0, 2).copy()
    w = old.shape[1]
    e = ease(u) * 0.35 + out(u) * 0.65
    x, back = min(w, max(0, round(w * (1 - e)))), round(w * 0.22 * e)
    img = np.empty_like(old)
    img[:, x:] = new[:, : w - x]
    img[:, :x] = old[:, back : back + x]
    reach = min(x, 60)  # the shadow the new page throws
    if reach:
        dark = (1 - 0.32 * np.linspace(0, 1, reach) ** 2 * (1 - u))[None, :, None]
        img[:, x - reach : x] = (img[:, x - reach : x] * dark).astype("u1")
    return img
