"""The way we really went: roads from OpenStreetMap, railways from Natural Earth, flights through a few points.

`film <country> --ways` looks up every leg of the story's map scenes and keeps the lines in familymap/film-ways.json,
so making the film needs no map service.
"""

import json
import math
import urllib.request
import zipfile
from collections import defaultdict
from functools import lru_cache
from heapq import heappop, heappush

import numpy as np

from family_site.film import media
from family_site.paths import DATA

FILE = DATA / "film-ways.json"
SHAPES = DATA / "film-shapes.json"  # detailed islands and rivers for close-up maps
ROADS = "https://router.project-osrm.org/route/v1/driving/{}?overview=full&geometries=geojson"
RAILS = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_railroads.zip"
KIND = {"plane": "air", "aeroplane": "air", "train": "rail", "boat": "river", "cablecar": "wire"}  # the rest: road


@lru_cache(1)
def saved() -> dict[str, list]:
    return json.loads(FILE.read_text()) if FILE.exists() else {}


def key(a: str, b: str, by: str) -> str:
    return f"{a} {b} {KIND.get(by, 'road')}"


def legs(spec: dict) -> list[tuple[str, str, str, list]]:
    """Each leg of a map scene: from, to, by, and the points it goes through."""
    ks = [spec["from"], *spec.get("via", []), spec["to"]]
    n = len(ks) - 1
    by = [spec["by"]] * n if isinstance(spec["by"], str) else spec["by"]
    through = spec.get("through", {})
    return [(a, b, by[i], through.get(str(i), [])) for i, (a, b) in enumerate(zip(ks, ks[1:], strict=False))]


def road(points: list) -> list:
    where = ";".join(f"{lon},{lat}" for lat, lon in points)
    req = urllib.request.Request(ROADS.format(where), headers={"User-Agent": "family-film"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return [(lat, lon) for lon, lat in json.load(r)["routes"][0]["geometry"]["coordinates"]]


def rails(points: list) -> dict:
    """The main railways around these points, as a graph; loose ends are joined to the nearest track."""
    lo, hi = np.min(points, 0) - 1.5, np.max(points, 0) + 1.5
    import struct

    z = zipfile.ZipFile(media.fetch(RAILS, "rails.zip"))
    raw = z.read(next(n for n in z.namelist() if n.endswith(".shp")))
    g, ends, at = defaultdict(dict), [], 100
    while at < len(raw):
        size = struct.unpack(">i", raw[at + 4 : at + 8])[0] * 2
        rec = raw[at + 8 : at + 8 + size]
        at += 8 + size
        if struct.unpack("<i", rec[:4])[0] != 3:
            continue
        parts, points = struct.unpack("<2i", rec[36:44])
        starts = [*struct.unpack(f"<{parts}i", rec[44 : 44 + 4 * parts]), points]
        xy = np.frombuffer(rec[44 + 4 * parts :], "<f8", points * 2).reshape(-1, 2)
        for a, b in zip(starts, starts[1:], strict=False):
            line = [(round(float(y), 4), round(float(x), 4)) for x, y in xy[a:b]]
            line = [p for p in line if (lo <= p).all() and (p <= hi).all()]
            ends += line[:1] + line[-1:]
            for p, q in zip(line, line[1:], strict=False):
                g[p][q] = g[q][p] = math.dist(p, q)
    nodes = np.array(list(g))
    for p in set(ends) & set(g):
        for i in np.flatnonzero(np.hypot(*(nodes - p).T) < 0.06):
            q = tuple(float(v) for v in nodes[i])
            if q != p and q not in g[p]:
                g[p][q] = g[q][p] = 3 * math.dist(p, q)
    return g


def rail(points: list) -> list:
    g, out = rails(points), []
    near = [min(g, key=lambda n, p=p: math.dist(n, p)) for p in points]
    for a, b in zip(near, near[1:], strict=False):
        best, back, todo = {a: 0.0}, {}, [(0.0, a)]
        while todo:
            d, n = heappop(todo)
            if n == b:
                break
            if d > best[n]:
                continue
            for m, w in g[n].items():
                if d + w < best.get(m, 1e9):
                    best[m], back[m] = d + w, n
                    heappush(todo, (d + w, m))
        if b not in best:
            raise SystemExit(f"no railway between {a} and {b}: add a point to go through")
        line = [b]
        while line[-1] != a:
            line.append(back[line[-1]])
        out += line[::-1]
    return out


def air(points: list) -> list:
    """A smooth line through the points."""
    p = np.array([points[0], *points, points[-1]], "f8")
    t = np.linspace(0, 1, 24, endpoint=False)[:, None]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:], strict=False):
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return [tuple(x) for x in np.vstack([*out, p[-1:]])]


def river(points: list) -> list:
    """Along the nearest river we have a shape for, between its points closest to where we got on and off."""
    best = None
    for x in json.loads(SHAPES.read_text())["water"]:
        p = np.array(x["line"], "f8")
        i, j = (int(np.argmin(np.hypot(*(p - q).T))) for q in (points[0], points[-1]))
        miss = math.dist(p[i], points[0]) + math.dist(p[j], points[-1])
        if best is None or miss < best[0]:
            best = miss, p[i : j + 1] if i <= j else p[j : i + 1][::-1]
    return [tuple(float(v) for v in x) for x in best[1]]


def wire(points: list) -> list:
    """A cable car: straight from station to station."""
    return points


def thin(line: list, far: float) -> list:
    """The line without the points that lie closer than `far` degrees to it."""
    p = np.array(line, "f8")
    keep, todo = {0, len(p) - 1}, [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d, q = p[b] - p[a], p[a + 1 : b] - p[a]
        size = np.hypot(*d)
        off = np.abs(d[0] * q[:, 1] - d[1] * q[:, 0]) / size if size > 1e-9 else np.hypot(*q.T)
        i = int(np.argmax(off))
        if off[i] > far:
            keep.add(a + 1 + i)
            todo += [(a, a + 1 + i), (a + 1 + i, b)]
    return [[round(float(v), 3 if far > 0.002 else 4) for v in p[i]] for i in sorted(keep)]


def length(line: list) -> int:
    """Kilometres along a line of latitudes and longitudes."""
    p = np.radians(np.array(line, "f8"))
    d = np.diff(p, axis=0)
    h = np.sin(d[:, 0] / 2) ** 2 + np.cos(p[:-1, 0]) * np.cos(p[1:, 0]) * np.sin(d[:, 1] / 2) ** 2
    return round(float((2 * 6371 * np.arcsin(np.sqrt(h))).sum()))


def find(story: dict, towns: dict) -> None:
    """Look up every leg of a story and keep it."""
    out = dict(saved())
    km = out.pop("km", {})  # measured before the lines are thinned
    for spec in story["scenes"]:
        if not spec.get("map"):
            continue
        for a, b, by, through in legs(spec):
            points = [towns[a]["at"], *through, towns[b]["at"]]
            k = key(a, b, by)
            line = {"air": air, "rail": rail, "road": road, "river": river, "wire": wire}[k.split()[-1]](points)
            km[k] = length(line)
            close = spec.get("close")  # the closer the map, the finer the line
            far = 0.05 if spec.get("far") else min(0.003, 0.3 / close) if close else 0.012
            out[k] = thin([points[0], *line, points[-1]], far)
            print(f"{k}: {km[k]} km, {len(out[k])} points")
    rows = ",\n".join(
        f" {json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}" for k, v in [("km", km), *sorted(out.items())]
    )
    FILE.write_text("{\n" + rows + "\n}\n")
    saved.cache_clear()
