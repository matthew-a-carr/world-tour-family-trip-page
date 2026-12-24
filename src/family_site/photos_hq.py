"""Cloudflare-only sharper photos (Matt, 9 Dec 2026: photos on a laptop look much worse than the originals).

    uv run photo-hq [--dry-run] [--limit N]

The artifact holds one 1080 px WebP (q80) per photo, made from a 1600 px copy. For the Cloudflare page, replace the
R2 object for each photo's asset id with a 2048 px WebP (q88) made from the album's full-quality JPEG rendition, so
/_blob/<id> and the page HTML stay identical to the artifact's. EXIF (incl. GPS) is never written; the colour profile
is kept. If the album rendition's shape doesn't match the page's photo (edited/cropped later), it's skipped and keeps
the 1080 copy. Done ids go in media-hq.json (ids only).
Needs ICLOUD_ALBUM_TOKEN (or ALBUM_TOKEN), CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID; npx wrangler.
"""

import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

from family_site import r2
from family_site.album import album_token, lookup
from family_site.paths import FAMILY_MAP, REPO
from family_site.sync_media import BUCKET

DONE = REPO / "media-hq.json"
LONG_SIDE = 2048
QUALITY = 88


def to_webp(raw: bytes, want_ratio: float) -> bytes | None:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    if abs(img.width / img.height - want_ratio) > 0.02:
        return None
    icc = img.info.get("icc_profile")
    img = img.convert("RGB")
    img.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "WEBP", quality=QUALITY, method=6, **({"icc_profile": icc} if icc else {}))  # no exif= : no GPS
    return out.getvalue()


def main() -> None:
    dry = "--dry-run" in sys.argv
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 10**6
    photos = json.loads((FAMILY_MAP / "photos.json").read_text())
    by_name = {a["name"]: a["id"] for a in json.loads((FAMILY_MAP / "assets.json").read_text()).values()}
    done = set(json.loads(DONE.read_text())) if DONE.exists() else set()
    todo = []
    for p in photos:
        asset_id = by_name.get(p["file"].rsplit(".", 1)[0] + ".1080.webp")
        if asset_id and asset_id not in done and p.get("w") and p.get("h"):
            todo.append((p["id"], asset_id, p["w"] / p["h"]))
    print(f"{len(done)} photos already sharp in R2, {len(todo)} to do")
    if dry or not todo:
        return
    token = album_token()
    if not (token and os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID")):
        sys.exit("need ICLOUD_ALBUM_TOKEN, CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID")
    todo = todo[:limit]
    masters: dict = {}  # download URLs expire (~1 h, HTTP 410), so look them up 20 at a time, just before use
    fails = skipped = 0
    for i, (master, asset_id, ratio) in enumerate(todo):
        if master not in masters:
            masters = lookup(token, [m for m, _, _ in todo[i : i + 20]])
        try:
            res = masters[master]["fields"]["resJPEGMedRes"]["value"]
            with urllib.request.urlopen(res["downloadURL"].replace("${f}", "photo.jpg"), timeout=120) as r:
                webp = to_webp(r.read(), ratio)
            if webp is None:
                skipped += 1
                print(f"SKIP {asset_id[:8]}: shape differs from the page photo (edited later?)")
                continue
            with tempfile.TemporaryDirectory() as td:
                dst = Path(td) / "p.webp"
                dst.write_bytes(webp)
                subprocess.run(
                    [
                        "npx",
                        "--yes",
                        r2.WRANGLER,
                        "r2",
                        "object",
                        "put",
                        f"{BUCKET}/{asset_id}",
                        "--file",
                        str(dst),
                        "--content-type",
                        "image/webp",
                        "--remote",
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
            done.add(asset_id)
            DONE.write_text(json.dumps(sorted(done)))
            print(f"sharp {asset_id[:8]} {len(webp) // 1024} KB")
        except Exception as e:  # one bad photo must not stop the rest; it keeps its 1080 copy
            fails += 1
            print(f"FAILED {asset_id[:8]}: {type(e).__name__}: {str(e)[:120]}")
    print("OK" if not fails else f"{fails} FAILED (kept their 1080 copy; retried next run)", f"{skipped} skipped")


if __name__ == "__main__":
    main()
