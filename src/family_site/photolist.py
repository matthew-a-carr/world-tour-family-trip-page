"""The repo photo list (familymap/photos.json) and the helpers that fill it. NO exact GPS is ever stored.

Each entry: id (album master record), file (<stem>.jpg, the page's key), taken, date, off, area ([lat, lon] rounded to
0.1°, about 11 km: enough to tell two towns apart on travel days), place (name worked out from the exact location at
ingest), w, h, v (cache key), lq (tiny blurred preview), p (R2 id of the 2048 px WebP), pv (R2 id of the 1080p video),
video, dur, added, hide, dhash, caption, ed (fingerprint of the album's edited still, when the item was
edited in Photos). Per-day photo-trail km goes in familymap/trail.json.
"""

import base64
import datetime as dt
import io
import json

from PIL import Image

from family_site.fm import geo
from family_site.paths import DATA

PHOTOS = DATA / "photos.json"
TRAIL = DATA / "trail.json"


def load() -> list[dict]:
    try:
        return json.loads(PHOTOS.read_text())
    except FileNotFoundError:
        return []


def save(photos: list[dict]) -> None:
    for p in photos:
        if "gps" in p or "lat" in p:
            raise RuntimeError("exact GPS must never be written to the repo")
    PHOTOS.write_text(
        json.dumps(sorted(photos, key=lambda p: (p.get("taken", ""), p["id"])), indent=1, ensure_ascii=False) + "\n"
    )


def area(g) -> list[float] | None:
    return [round(g[0], 1), round(g[1], 1)] if g else None


# Stays at a relative's home: {town: (lat, lon)}. This repo is public, so a photo taken within FAMILY_KM of the town
# keeps only the town's own area and no place name: nothing says where the home is (security review, 24 Dec 2026).
FAMILY_STAYS = {"Ben Tre": (10.24, 106.38)}
FAMILY_KM = 33  # wide enough to hide the home, less than halfway to Saigon so travel-day photos keep their stop


def family_town(g) -> tuple[float, float] | None:
    """The town whose family stay an exact location falls in."""
    return next((t for t in FAMILY_STAYS.values() if geo.hav(tuple(g), t) <= FAMILY_KM), None) if g else None


def where(g, date: str, route: dict, places: dict) -> tuple[list[float] | None, str | None]:
    """(rounded area, place name) to store for a photo's exact location."""
    if town := family_town(g):
        return area(town), None
    return area(g), place_for(g, date, route, places)


def place_for(g, date: str, route: dict, places: dict) -> str | None:
    """Place name for an exact location: try the countries we were in that day (± a day for border crossings)."""
    if not g or not date:
        return None
    d0 = dt.date.fromisoformat(date)
    lo, hi = (d0 - dt.timedelta(days=1)).isoformat(), (d0 + dt.timedelta(days=1)).isoformat()
    ccs = {"uk"} if date <= "2026-12-02" else set()
    for s in route["stops"]:
        if "first" in s and s["first"] <= hi and s["last"] >= lo:
            cc = places["legs"].get(s["leg"], {}).get("cc")
            if cc:
                ccs.add(cc)
    best, where = None, None
    for cc in sorted(ccs):
        r = geo.place_name(tuple(g), cc)
        if r and (not best or r[1] < best[1]):
            best, where = r, cc
    return geo.tidy_place(best[0], where) if best else None


def trail(points_by_day: dict[str, list]) -> dict[str, int]:
    """{date: km} from [(taken, (lat, lon))] per day. Only totals are stored.

    A point at a family stay counts as the town's own, so a total never gives the distance to the home."""
    out = {d: geo.day_trail_km([(t, family_town(g) or g) for t, g in pts]) for d, pts in points_by_day.items()}
    return {d: km for d, km in sorted(out.items()) if km}


def dhash(im: Image.Image) -> str:
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    return f"{sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1]):016x}"


def lq(im: Image.Image) -> str:
    r = im.convert("RGB").copy()
    r.thumbnail((20, 60))
    b = io.BytesIO()
    r.save(b, "WEBP", quality=40)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()


def is_reupload(new: dict, photos: list[dict]) -> bool:
    """Matt 8 Dec: every photo shows. Only the same picture uploaded twice (same look, taken within 2 s) is hidden."""
    if not new.get("dhash") or not new.get("taken") or new.get("video"):
        return False
    t = dt.datetime.fromisoformat(new["taken"][:19])
    for p in photos:
        if p is new or p.get("hide") or p.get("video") or p.get("dhash") != new["dhash"] or not p.get("taken"):
            continue
        if abs((dt.datetime.fromisoformat(p["taken"][:19]) - t).total_seconds()) <= 2:
            return True
    return False
