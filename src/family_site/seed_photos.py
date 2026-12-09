"""One-off: start familymap/photos.json + trail.json from the Claude project's photo list (already in R2).

    uv run seed-photos

Uses the project's photos.json (exact GPS, in memory only), assets.json (R2 ids) and thumbs.json (cache key, preview).
Only photos whose files are already in R2 (media-uploaded.json) are written; anything else is left for `uv run ingest`.
"""

import json

from PIL import Image

from family_site import photolist as PL
from family_site.paths import DATA, FAMILY_MAP, REPO


def main() -> None:
    src = json.loads((FAMILY_MAP / "photos.json").read_text())
    by_name = {a["name"]: a["id"] for a in json.loads((FAMILY_MAP / "assets.json").read_text()).values()}
    thumbs = json.loads((FAMILY_MAP / "thumbs.json").read_text())
    in_r2 = set(json.loads((REPO / "media-uploaded.json").read_text()))
    route = json.loads((DATA / "route.json").read_text())
    places = json.loads((DATA / "places.json").read_text())
    out, pts, left = [], {}, 0
    for ph in src:
        if ph.get("gps") and ph.get("date"):
            pts.setdefault(ph["date"], []).append((ph["taken"], tuple(ph["gps"])))
        stem = ph["file"][:-4]
        p = by_name.get(stem + ".1080.webp")
        pv = by_name.get(ph["video"]) if ph.get("video") else None
        if p not in in_r2 or (ph.get("video") and pv not in in_r2):
            left += 1
            continue
        e = {
            k: ph[k]
            for k in ("id", "file", "taken", "date", "off", "w", "h", "video", "dur", "added", "caption")
            if ph.get(k)
        }
        e["area"] = PL.area(ph.get("gps"))
        e["place"] = PL.place_for(ph.get("gps"), ph.get("date"), route, places)
        t = thumbs.get(ph["file"], {})
        e["v"] = t.get("sha", p)[:8]
        if t.get("lq"):
            e["lq"] = t["lq"]
        e["p"] = p
        if pv:
            e["pv"] = pv
        jpg = FAMILY_MAP / "photos" / ph["file"]
        if jpg.exists():
            with Image.open(jpg) as im:
                e["dhash"] = PL.dhash(im)
        if ph.get("hide"):
            e["hide"] = True
        out.append({k: v for k, v in e.items() if v is not None})
    PL.save(out)
    PL.TRAIL.write_text(json.dumps(PL.trail(pts), indent=1) + "\n")
    print(f"seeded {len(out)} photos ({left} not in R2 yet: ingest will add them)")


if __name__ == "__main__":
    main()
