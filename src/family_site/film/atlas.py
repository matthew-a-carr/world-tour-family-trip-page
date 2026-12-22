"""The hand-drawn map: country outlines from familymap/geo.json, the route drawn as it is travelled, towns and names."""

import json
import math
import re
from functools import lru_cache

import cv2
import numpy as np
import resvg_py
from PIL import Image, ImageFilter

from family_site.film import look
from family_site.film.look import BOIL, INK, RED, H, W
from family_site.paths import DATA

HEADING = {"plane": -42.0, "aeroplane": -12.0}  # which way each doodle points as drawn (degrees, clockwise)
L0 = 155.0  # the page map's middle longitude (template.html, proj)
SEA, LAND, HERE = (226, 228, 208), (222, 238, 244), (158, 206, 240)  # BGR


def proj(lat: float, lon: float, w: float = 3600.0) -> np.ndarray:
    """The page map's Mercator: latitude and longitude to map units (10 to a degree across)."""
    s = w / (2 * math.pi)
    y = lambda la: -s * math.log(math.tan(math.pi / 4 + la * math.pi / 360))  # noqa: E731
    dl = (lon - L0 + 180) % 360 - 180
    return np.array([w / 2 + s * math.radians(dl), y(lat) - y(70)])


@lru_cache(1)
def countries() -> list[tuple[str, np.ndarray]]:
    res = []
    for c in json.loads((DATA / "geo.json").read_text())["c"]:
        for sub in c[1].split("M")[1:]:
            p = np.array([[float(v) for v in q.split(",")] for q in re.findall(r"-?[\d.]+,-?[\d.]+", sub)])
            if len(p) > 2:
                res.append((c[0], p))
    return res


def outline(cc: str) -> list[np.ndarray]:
    return [p for c, p in countries() if c == cc]


@lru_cache(8)
def sticker(name: str, size: int = 150) -> np.ndarray:
    """One of the page's doodles as a cut-out sticker with a white edge."""
    import io

    svg = (DATA / "doodles" / f"{name}.svg").read_text()
    svg = re.sub(r"var\(--\w+,\s*(#[0-9a-fA-F]+)\)", r"\1", svg)
    im = Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=svg, width=size, height=size))).convert("RGBA")
    big = Image.new("RGBA", (size + 40, size + 40), (255, 255, 255, 0))
    big.alpha_composite(im, (20, 20))
    a = np.array(big.getchannel("A"))
    # close the drawing's gaps, then widen it, so the sticker has one clean edge
    k = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))  # noqa: E731
    a = cv2.dilate(cv2.morphologyEx(a, cv2.MORPH_CLOSE, k(25)), k(17))
    edge = Image.new("RGBA", big.size, (253, 252, 247, 255))
    edge.putalpha(Image.fromarray(a).filter(ImageFilter.GaussianBlur(1)))
    edge.alpha_composite(big)
    return look.shadowed(edge, 6, 4, 90)


class View:
    """What the map shows: a middle point (map units) and a scale (pixels per unit)."""

    def __init__(self, c: np.ndarray, s: float):
        self.c, self.s = np.asarray(c, "f8"), s

    def px(self, p: np.ndarray) -> np.ndarray:
        return (np.asarray(p, "f8") - self.c) * self.s + (W / 2, H / 2)

    def to(self, other: View, u: float) -> View:
        s = math.exp(math.log(self.s) * (1 - u) + math.log(other.s) * u)
        # move in step with the zoom, so the far point does not swing past
        k = u if abs(other.s - self.s) < 1e-6 else (1 / self.s - 1 / s) / (1 / self.s - 1 / other.s)
        return View(self.c * (1 - k) + other.c * k, s)


def fit(pts: list[np.ndarray], pad: float = 0.16, tightest: float = 26.0) -> View:
    p = np.vstack(pts)
    lo, hi = p.min(0), p.max(0)
    d = np.maximum(hi - lo, 1e-3)
    s = min(W * (1 - 2 * pad) / d[0], H * (1 - 2 * pad) / d[1], tightest)
    return View((lo + hi) / 2, s)


def ground(v: View, cc: str, n: int, fill=HERE) -> np.ndarray:
    """Sea, land and the country we are in, in wobbling ink outlines."""
    tone = look.paper()
    img = cv2.multiply(tone, np.full_like(tone, SEA), scale=1 / 240)
    k = n // BOIL % 3
    here = []
    for c, p in countries():
        q = v.px(p)
        if q[:, 0].max() < 0 or q[:, 1].max() < 0 or q[:, 0].min() > W or q[:, 1].min() > H:
            continue
        q = q + np.random.default_rng(len(p) + k).normal(0, 0.9, q.shape)
        if c == cc:
            here.append(q)
            continue
        cv2.fillPoly(img, [look.fixed(q)], LAND, cv2.LINE_AA, 4)
        cv2.polylines(img, [look.fixed(q)], True, (120, 132, 124), 2, cv2.LINE_AA, 4)
    for q in here:
        cv2.fillPoly(img, [look.fixed(q)], fill, cv2.LINE_AA, 4)
        cv2.polylines(img, [look.fixed(q)], True, INK, 4, cv2.LINE_AA, 4)
    return img


def arc(a: np.ndarray, b: np.ndarray, bend: float) -> np.ndarray:
    """A curved line between two towns."""
    d = b - a
    mid = (a + b) / 2 + np.array([d[1], -d[0]]) * bend
    t = np.linspace(0, 1, 90)[:, None]
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * mid + t**2 * b


def dashes(img: np.ndarray, q: np.ndarray, colour=RED, wide: int = 7, dash: float = 26, gap: float = 17) -> None:
    """A dashed line along q (pixels)."""
    step = np.hypot(*np.diff(q, axis=0).T)
    dist = np.concatenate([[0], np.cumsum(step)])
    if dist[-1] < 2:
        return
    x = 0.0
    while x < dist[-1]:
        t = np.linspace(x, min(x + dash, dist[-1]), 7)
        seg = np.stack([np.interp(t, dist, q[:, 0]), np.interp(t, dist, q[:, 1])], 1)
        cv2.polylines(img, [look.fixed(seg)], False, colour, wide, cv2.LINE_AA, 4)
        x += dash + gap


def dot(img: np.ndarray, p: np.ndarray, r: float) -> None:
    c = tuple(int(v * 16) for v in p)
    cv2.circle(img, c, int(r * 16), (250, 252, 254), -1, cv2.LINE_AA, 4)
    cv2.circle(img, c, int(r * 16), INK, 4, cv2.LINE_AA, 4)
    cv2.circle(img, c, int(r * 0.45 * 16), RED, -1, cv2.LINE_AA, 4)


@lru_cache(64)
def name(text: str, size: int = 60, edge: int = 17) -> np.ndarray:
    """A name with a paper-coloured edge, so it reads over any line."""
    t = look.words(text, size)
    a = np.array(t.getchannel("A"))
    halo = cv2.GaussianBlur(cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (edge, edge))), (0, 0), 2)
    im = Image.new("RGBA", t.size, (*look.PAPER[::-1], 0))
    im.putalpha(Image.fromarray(halo))
    im.alpha_composite(t)
    return look.premult(im)
