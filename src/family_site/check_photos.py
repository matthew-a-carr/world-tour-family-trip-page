"""Check that every photo, video and Live Photo clip the page lists is really served from R2.

Reads familymap/photos.json (p = 2048 px WebP, pv = 1080p video) and familymap/live.json (Live Photo clips), then asks
the live page for each /_blob/<id> with a HEAD request. Fails (exit 1) and names the photo's date when any is missing,
empty or of the wrong type. Run nightly by .github/workflows/photo-check.yml; no secrets needed.
"""

import argparse
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from family_site import live, photolist

SITE = "https://world-tour.matthewcarr.dev"
UA = "family-site-photo-check/1"
RETRY_S = 5


def wanted(photos: list[dict], clips: dict[str, str]) -> list[tuple[str, str, str]]:
    """(R2 id, expected type prefix, label) for every object the page can load."""
    out = []
    for p in photos:
        label = f"{p.get('date', '?')} {p['file']}"
        if p.get("p"):
            out.append((p["p"], "image/", label))
        else:
            out.append(("", "image/", f"{label} (no photo id)"))
        if p.get("video"):
            out.append((p.get("pv", ""), "video/", f"{label} video"))
    by_id = {p["id"]: p for p in photos}
    for master, key in clips.items():
        p = by_id.get(master)
        out.append((key, "video/", f"{p.get('date', '?')} {p['file']} live clip" if p else f"live clip {master}"))
    return out


def head(site: str, key: str) -> tuple[int, str, int]:
    req = urllib.request.Request(f"{site}/_blob/{key}", method="HEAD", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers.get("content-type", ""), int(r.headers.get("content-length") or 0)
    except urllib.error.HTTPError as e:
        return e.code, "", 0
    except OSError:
        return 0, "", 0


def problem(result: tuple[int, str, int], kind: str) -> str | None:
    status, ctype, size = result
    if status != 200:
        return f"HTTP {status or 'no answer'}"
    if not ctype.startswith(kind):
        return f"type {ctype or 'none'}, expected {kind}*"
    if size <= 0:
        return "empty"
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", default=SITE)
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    items = wanted(photolist.load(), live.load())
    bad = [(k, kind, label, "no R2 id") for k, kind, label in items if not k]
    todo = [(k, kind, label) for k, kind, label in items if k]

    def one(item):
        k, kind, label = item
        got = head(args.site, k)
        if got[0] == 0 or got[0] >= 500:  # a dropped connection or a server hiccup: ask again before calling it missing
            time.sleep(RETRY_S)
            got = head(args.site, k)
        why = problem(got, kind)
        return (k, kind, label, why) if why else None

    with ThreadPoolExecutor(args.workers) as pool:
        bad += [r for r in pool.map(one, todo) if r]

    print(f"Checked {len(todo)} objects ({len(items)} listed): {len(bad)} problem(s).")
    for k, _, label, why in sorted(bad, key=lambda b: b[2]):
        print(f"::error::{label}: {why} ({k or '-'})")
    sys.exit(1 if bad else 0)
