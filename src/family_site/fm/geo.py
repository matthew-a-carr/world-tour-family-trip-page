"""Distances, road paths and place names (ported from family-map/geo_extras.py).

KM: flights = great circle; bus/van/car/train/moto = OSRM road distance between PUBLIC town coordinates
(fallback straight line x1.3); boats = straight x1.1. Results are cached in familymap/km-cache.json.
PLACE NAMES: offline GeoNames country files (cached in .cache/geonames, never committed). Nearest sight within
200 m, else "near <town>" within 30 km. Exact photo GPS never leaves the machine.
"""

import io
import json
import math
import os
import re
import unicodedata
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from family_site.paths import DATA, REPO

KMC = DATA / "km-cache.json"
GN = Path(os.environ.get("GEONAMES_DIR", REPO / ".cache" / "geonames"))
ISO = {"uk": "GB"}
SIGHT = {
    "T": {"PASS", "PK", "CAVE", "CLF"},
    "H": {"WFL", "WFLS", "LK", "BAY"},
    "S": {
        "TMPL",
        "PGDA",
        "MNMT",
        "HSTS",
        "TOWR",
        "CSTL",
        "RUIN",
        "MUS",
        "MKT",
        "CH",
        "SHRN",
        "OBPT",
        "BDG",
        "SQR",
        "GDN",
        "PAL",
        "ZOO",
    },
    "L": {"PRK", "RESV", "AMUS"},
}
PREFIX = re.compile(r"^(Thi Tran|Thanh Pho|Thi Xa|Xa|Huyen|Quan|Phuong|Khum|Srok|Ban|Muang|Amphoe|Tambon)\s+", re.I)
UA = {"User-Agent": "family-trip-page/1.0"}


def hav(a, b) -> float:
    r = math.pi / 180
    x = (
        math.sin((b[0] - a[0]) * r / 2) ** 2
        + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(x))


def _osrm(a, b):
    url = f"https://router.project-osrm.org/route/v1/driving/{a[1]:.4f},{a[0]:.4f};{b[1]:.4f},{b[0]:.4f}?overview=false"
    r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
    return r["routes"][0]["distance"] / 1000 if r.get("code") == "Ok" else None


def leg_km(a, b, mode, cache):
    key = "{:.3f},{:.3f}>{:.3f},{:.3f}:{}".format(a[0], a[1], b[0], b[1], mode or "")
    if key in cache:
        return cache[key]
    straight = hav(a, b)
    if mode == "flight" or (not mode and straight > 1500):
        km = straight
    elif mode == "boat":
        km = straight * 1.1
    else:
        try:
            km = _osrm(a, b)
        except urllib.error.HTTPError:
            km = None
        except Exception as e:  # network: not cached, retried next build
            print("osrm failed", key, e)
            return round(straight * 1.3)
        if km is None or km > straight * 3:
            km = straight * 1.3
    cache[key] = round(km)
    return cache[key]


def leg_geo(a, b, mode, cache):
    if mode in ("flight", "boat") or not mode:
        return None
    key = f"geo:{a[0]:.3f},{a[1]:.3f}>{b[0]:.3f},{b[1]:.3f}"
    if key in cache:
        return cache[key] or None
    url = f"https://router.project-osrm.org/route/v1/driving/{a[1]:.4f},{a[0]:.4f};{b[1]:.4f},{b[0]:.4f}?overview=simplified&geometries=geojson"
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        pts = (
            [[round(la, 3), round(lo, 3)] for lo, la in r["routes"][0]["geometry"]["coordinates"]]
            if r.get("code") == "Ok"
            else []
        )
    except urllib.error.HTTPError:
        pts = []
    except Exception as e:
        print("osrm geo failed", key, e)
        return None
    if len(pts) > 120:
        step = len(pts) / 120.0
        pts = [pts[int(i * step)] for i in range(120)] + [pts[-1]]
    cache[key] = pts
    return pts or None


def split_half(pts):
    d = [0.0]
    for p, q in zip(pts, pts[1:], strict=False):
        d.append(d[-1] + hav(p, q))
    half = d[-1] / 2
    k = next(i for i, x in enumerate(d) if x >= half)
    return pts[: k + 1], pts[k], pts[k:]


def day_trail_km(points) -> int:
    """points: [(taken, (lat, lon))] for ONE day; 1-300 km hops, x1.25 for winding roads."""
    tot, pts = 0.0, sorted(points)
    for (_, g1), (_, g2) in zip(pts, pts[1:], strict=False):
        h = hav(g1, g2)
        if 1 <= h <= 300:
            tot += h * 1.25
    return round(tot)


def load_cache() -> dict:
    try:
        return json.loads(KMC.read_text())
    except FileNotFoundError:
        return {}


def _write_whole(p: Path, data: bytes) -> None:
    """Replace a file in one go: another build running at the same time (parallel tests) never reads half of it."""
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    tmp.replace(p)


def save_cache(c: dict) -> None:
    _write_whole(KMC, json.dumps(c, indent=0, sort_keys=True).encode())


# ---------------- place names ----------------
_gaz: dict = {}


def _ascii(s: str) -> str:
    # GeoNames spells Đ two ways: U+0110 and the look-alike U+00D0 (Ð, "Ðà Nẵng Museum of Cham Culture"); both are D.
    s = s.replace("Đ", "D").replace("đ", "d").replace("Ð", "D").replace("ð", "d")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


# Saigon's districts are numbers in words: "Quận Một" is District 1. Without "Quận" they read as "near Mot".
_NUMBERS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9, "muoi": 10}
_NUMBERS |= {"muoi mot": 11, "muoi hai": 12}
# GeoNames names a visitor would not recognise -> the usual English one.
_KNOWN = {"Hoi truong Thong Nhat": "Independence Palace"}


def tidy_place(name: str, cc: str | None) -> str:
    """A photo's place name as the page shows it."""
    near, bare = ("near ", name[5:]) if name.startswith("near ") else ("", name)
    if cc == "vn":
        n = (
            _NUMBERS.get(re.sub(r"^quan ", "", bare.lower()))
            or (re.fullmatch(r"(?i)(?:quan )?(\d+)", bare) or [0, 0])[1]
        )
        bare = f"District {n}" if n else _KNOWN.get(bare, bare)
    return near + bare


def geonames_file(name: str) -> Path:
    GN.mkdir(parents=True, exist_ok=True)
    p = GN / name
    if not p.exists():
        data = urllib.request.urlopen(
            urllib.request.Request("https://download.geonames.org/export/dump/" + name, headers=UA), timeout=180
        ).read()
        _write_whole(p, data)
    return p


def gazetteer(cc):
    cc = ISO.get(cc, (cc or "").upper())
    if not cc:
        return None
    if cc in _gaz:
        return _gaz[cc]
    try:
        zp = geonames_file(cc + ".zip")
    except Exception as e:
        print("geonames download failed", cc, e)
        _gaz[cc] = None
        return None
    towns, sights = [], []
    with zipfile.ZipFile(io.BytesIO(zp.read_bytes())) as z:
        rows = z.read(cc + ".txt").decode("utf-8").splitlines()
    for line in rows:
        r = line.split("\t")
        if len(r) < 15:
            continue
        name = PREFIX.sub("", _ascii(r[1]) or r[2]).strip()
        if not name:
            continue
        pt = (float(r[4]), float(r[5]))
        if r[6] == "P" and (r[7] in ("PPLC", "PPLA", "PPLA2") or int(r[14] or 0) >= 5000):
            towns.append((pt, name))
        elif r[7] in SIGHT.get(r[6], ()):
            sights.append((pt, name))
    _gaz[cc] = (towns, sights)
    return _gaz[cc]


def place_name(gps, cc):
    """(name, km) for the nearest sight within 200 m, else ('near <town>', km) within 30 km, else None."""
    g = gazetteer(cc)
    if not g or not gps:
        return None
    towns, sights = g
    near = [(hav(gps, p), n) for p, n in sights if abs(p[0] - gps[0]) < 0.01 and abs(p[1] - gps[1]) < 0.01]
    near = [x for x in near if x[0] <= 0.2]
    if near:
        d, n = min(near)
        return n, d
    tw = [(hav(gps, p), n) for p, n in towns if abs(p[0] - gps[0]) < 0.4 and abs(p[1] - gps[1]) < 0.4]
    tw = [x for x in tw if x[0] <= 30]
    if tw:
        d, n = min(tw)
        return "near " + n, d
    return None
