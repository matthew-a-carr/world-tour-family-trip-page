"""Bring the shared album and the page's photo list into step (run by GitHub Actions, .github/workflows/album-sync.yml).

    uv run ingest [--dry-run] [--limit N]

1. Lists every item in the album (anonymous CloudKit, ALBUM_TOKEN). An item is known by its permanent master record id.
2. Items no longer in the album are dropped from the list (the page follows the album).
3. Each new item: 2048 px WebP from Apple's large JPEG (no EXIF/GPS); a video is also re-encoded from the original to
   1080p H.264 (metadata stripped, checked). Both go to R2 under sha256(content)[:32]. The entry gets its date and time
   taken (so late uploads land on the right day), a rounded area and a place name; the exact location is never stored.
   An item edited in the album (a new Live Photo key frame, a crop, a filter) carries its edited renditions on the
   asset record; they are used instead of the master's, and a change in them (fingerprint kept as `ed`) re-renders the
   still and its clip.
4. trail.json (km of day trips per day) is recomputed from the exact locations, in memory.
5. An item reaches the album a few minutes before iCloud has made its JPEG. Until it is an hour old it counts as
   waiting, not failed: the run stays green and says `waiting=true`, and the workflow looks again in a few minutes.
   An edit made later has the same hour.
Exit 3 means partial success: saved items are safe to publish, missing items and clips are retried next run.
Never prints the token, the album address or any location.
"""

import datetime as dt
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from family_site import album, r2
from family_site import live as LV
from family_site import photolist as PL
from family_site.paths import DATA, REPO
from family_site.photos_hq import LONG_SIDE, QUALITY
from family_site.videos import encode

register_heif_opener()  # iCloud sometimes has an edited still only as HEIC

HQ = REPO / "media-hq.json"
V1080 = REPO / "media-1080.json"
LINK_LIFE = 600  # s: the album's download links die after ~20 min (HTTP 410), so get fresh ones every 10
LISTING_WAITS = (15, 30, 60, 120)  # s before each new try when photos arrive while the album is being read
ICLOUD_GRACE = 3600  # s: how long a new item may lack its files before that is a failure (iCloud usually needs minutes)


class NotReady(RuntimeError):
    """The item is in the album, but iCloud has no file for it yet."""


def still_processing(master: dict, asset: dict) -> bool:
    """Whether the item reached iCloud, or was edited there, so recently that its missing files are normal.

    Only an edit counts the asset's modified time: any other change to an old item must not start the hour again."""
    times = [master.get("created"), asset.get("created"), asset.get("modified") if edit_mark(asset) else None]
    newest = max((t or {}).get("timestamp", 0) for t in times)
    return time.time() - newest / 1000 < ICLOUD_GRACE


def _get(url: str, timeout: int = 300) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def list_album(token: str) -> tuple[dict, dict]:
    """The complete album. The list is newest first, so an upload while it is read shifts it."""
    for wait in LISTING_WAITS:
        try:
            return album.all_records(token)
        except album.IncompleteAlbum as ex:
            print(f"{ex}; reading it again in {wait} s", flush=True)
            time.sleep(wait)
    return album.all_records(token)


def edit_mark(asset: dict) -> str:
    """Fingerprint of the album's edited still, or "" when the item is unedited.

    A new Live Photo key frame without an edited still is marked by its time, so a real still can replace it."""
    done = asset["fields"].get(f"{LV.edited_still(asset)}Fingerprint", {}).get("value", "")
    t = None if done else LV.key_frame(asset)
    return done if t is None else f"keyframe {t:.3f}"


def chosen_frame(master: dict, asset: dict | None) -> bytes | None:
    """A new key frame that iCloud has no still of, cut from the clip; None for any other item."""
    t = LV.key_frame(asset)
    res = master["fields"].get("resOriginalVidComplRes")
    if t is None or not res:
        return None
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "l.mov"
        src.write_bytes(_get(res["value"]["downloadURL"].replace("${f}", "live.mov")))
        return LV.frame(src, t)


def photo(master: dict, asset: dict | None = None) -> tuple[bytes, Image.Image]:
    raw = chosen_frame(master, asset)
    if raw is None:
        size = LV.edited_still(asset)
        f = asset["fields"] if asset and size else master["fields"]
        res = f.get(f"{size or 'resJPEGMed'}Res") or f.get("resJPEGThumbRes")
        if not res:
            raise NotReady("no JPEG rendition")
        raw = _get(res["value"]["downloadURL"].replace("${f}", "photo.jpg"))
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    icc = img.info.get("icc_profile")
    img = img.convert("RGB")
    img.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "WEBP", quality=QUALITY, method=6, **({"icc_profile": icc} if icc else {}))
    return out.getvalue(), img


def video(master: dict, dst: Path) -> int:
    f = master["fields"]
    res = f.get("resOriginalRes") or f.get("resVidMedRes")
    if not res:
        raise NotReady("no video file")
    src = dst.with_suffix(".mov")
    src.write_bytes(_get(res["value"]["downloadURL"].replace("${f}", "video.mov"), 600))
    encode(src, dst)
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dst)],
        capture_output=True,
        text=True,
    ).stdout.strip()
    return round(float(out or 0))


def _ids(path: Path) -> set:
    return set(json.loads(path.read_text())) if path.exists() else set()


def main() -> None:
    dry = "--dry-run" in sys.argv
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 10**6
    token = album.album_token()
    if not token:
        sys.exit("ALBUM_TOKEN not set")
    if not dry and not (os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID")):
        sys.exit("CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID not set")
    route = json.loads((DATA / "route.json").read_text())
    places = json.loads((DATA / "places.json").read_text())
    assets, masters = list_album(token)
    listed = time.monotonic()
    live = {}
    for a in assets.values():
        m = album.master_of(a)
        added = a["fields"].get("addedDate", {}).get("value", 0)
        # one master can sit in the album twice (an edited copy re-added beside the original): the newest wins
        if (
            m in masters
            and album.is_live(a)
            and added >= live.get(m, {"fields": {}})["fields"].get("addedDate", {}).get("value", 0)
        ):
            live[m] = a
    photos = PL.load()
    known = {p["id"]: p for p in photos}
    gone = [p for p in photos if p["id"] not in live]
    if not dry and gone and (len(gone) >= 10 or len(gone) * 10 >= len(photos)):
        if os.environ.get("CONFIRM_REMOVALS") != str(len(gone)):
            sys.exit(f"Stopped {len(gone)} removals. Check the album, then confirm this count in a manual Album sync.")
    photos = [p for p in photos if p["id"] in live]

    # per-day trail from every album item's exact location (memory only); also the place/time for new items
    pts: dict[str, list] = {}
    info = {}
    for mid, a in live.items():
        md = album.meta(masters[mid])
        local, off = album.when(a, md)
        g = album.gps(md, a)
        info[mid] = (local, off, g)
        if local and g:
            pts.setdefault(local.date().isoformat(), []).append((local.isoformat(), g))

    new = [mid for mid in live if mid not in known]
    print(f"album {len(live)} items, page list {len(photos)}, new {len(new)}, removed {len(gone)}")
    hq, v1080 = _ids(HQ), _ids(V1080)
    lives = LV.load()
    missing_clips = [mid for mid in live if mid in known and mid not in lives and LV.has_clip(masters[mid])]
    edited = [
        mid
        for mid in live
        if mid in known
        and mid not in missing_clips
        and not album.is_video(masters[mid])
        and known[mid].get("ed", "") != edit_mark(live[mid])
    ]
    if edited:
        print(f"edited {len(edited)}")
    added, fails, waiting = [], 0, 0
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ")
    todo = (new + missing_clips + edited)[:limit]
    for i, mid in enumerate(todo):
        local, off, g = info[mid]
        if not dry and time.monotonic() - listed > LINK_LIFE:  # big batch: links expired (12 Dec, 10 of 60)
            try:
                fresh = album.lookup(token, todo[i:])
                masters = masters | {k: m for k, m in fresh.items() if "fields" in m}
                listed = time.monotonic()
            except Exception as ex:
                print(f"could not refresh the album links: {type(ex).__name__}")
        mst = masters[mid]
        if dry:
            kind = (
                "edit"
                if mid in edited
                else "live clip"
                if mid in known
                else "video"
                if album.is_video(mst)
                else "photo"
            )
            print("would add", local.date().isoformat() if local else "?", kind)
            continue
        try:
            if mid in edited:
                webp, img = photo(mst, live[mid])
                e = known[mid]
                p = hashlib.sha256(webp).hexdigest()[:32]
                with tempfile.TemporaryDirectory() as td:
                    pf = Path(td) / "p.webp"
                    pf.write_bytes(webp)
                    r2.put(pf, p, "image/webp")
                hq.add(p)
                if LV.has_clip(mst):
                    lives[mid] = LV.clip(mst, webp, live[mid])
                e |= {"p": p, "v": p[:8], "w": img.width, "h": img.height, "lq": PL.lq(img), "dhash": PL.dhash(img)}
                e.pop("ed", None)
                if edit_mark(live[mid]):
                    e["ed"] = edit_mark(live[mid])
                print(f"updated an edited {e.get('date', '?')} photo {p[:8]}")
                continue
            if mid in known:
                lives[mid] = LV.clip(mst, r2.get(known[mid]["p"]), live[mid])
                continue
            webp, img = photo(mst, live[mid])
            stem = hashlib.sha1(mid.encode()).hexdigest()[:16]
            e = {"id": mid, "file": stem + ".jpg", "taken": local.isoformat() if local else "", "off": off}
            e["ed"] = "" if album.is_video(mst) else edit_mark(live[mid])
            e["date"] = local.date().isoformat() if local else ""
            e |= {"w": img.width, "h": img.height, "lq": PL.lq(img), "dhash": PL.dhash(img), "added": now}
            e["area"], e["place"] = PL.where(g, e["date"], route, places)
            e["p"] = hashlib.sha256(webp).hexdigest()[:32]
            e["v"] = e["p"][:8]
            with tempfile.TemporaryDirectory() as td:
                pf = Path(td) / "p.webp"
                pf.write_bytes(webp)
                if album.is_video(mst):
                    vf = Path(td) / "v.mp4"
                    e["dur"] = video(mst, vf)
                    e["pv"] = hashlib.sha256(vf.read_bytes()).hexdigest()[:32]
                    e["video"] = stem + ".mp4"
                    r2.put(vf, e["pv"], "video/mp4")
                    v1080.add(e["pv"])
                r2.put(pf, e["p"], "image/webp")
                hq.add(e["p"])
            if LV.has_clip(mst):  # Live Photo: its ~3 s clip too (silent; plays while the photo is pressed)
                try:
                    lives[mid] = LV.clip(mst, webp, live[mid])
                except Exception as ex:  # keep the still and retry only the clip next time
                    fails += 1
                    print(f"FAILED one live clip: {type(ex).__name__}")
            e = {k: v for k, v in e.items() if v not in (None, "")}
            if PL.is_reupload(e, photos):
                e["hide"] = True
            photos.append(e)
            added.append(e)
            print(f"added {e['date']} {'video' if e.get('video') else 'photo'} {e['p'][:8]}")
        except Exception as ex:  # one bad item must not stop the rest; retried next run
            if isinstance(ex, NotReady) and still_processing(mst, live[mid]):
                waiting += 1
                print(f"waiting for iCloud: one item has {ex}")
                continue
            fails += 1
            print(f"FAILED one item: {type(ex).__name__}{f' ({ex})' if isinstance(ex, NotReady) else ''}")
    if dry:
        return
    PL.save(photos)
    LV.save({k: v for k, v in (LV.load() | lives).items() if k in live})
    PL.TRAIL.write_text(json.dumps(PL.trail(pts), indent=1) + "\n")
    # Only what the page uses: a replaced clip named in live-fit.json would never be pruned from R2.
    clips = set(LV.load().values())
    LV.save_fit({k: v for k, v in LV.load_fit().items() if k in clips})
    # union first: photo-hq/video-1080 may have written meanwhile
    HQ.write_text(json.dumps(sorted((hq | _ids(HQ)) & {p.get("p") for p in photos})))
    V1080.write_text(json.dumps(sorted((v1080 | _ids(V1080)) & {p.get("pv") for p in photos})))
    by_day: dict[str, int] = {}
    for e in added:
        by_day[e.get("date") or "?"] = by_day.get(e.get("date") or "?", 0) + 1
    line = (
        f"added {len(added)} ({', '.join(f'{d}: {n}' for d, n in sorted(by_day.items())) or '-'}), removed {len(gone)}"
    )
    line += f", waiting for iCloud {waiting}" if waiting else ""
    line += f", failed {fails}" if fails else ""
    print(line)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(f"### Album sync\n{line}\n")
    if os.environ.get("GITHUB_OUTPUT"):  # the workflow's second try writes it again; the last value wins
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"waiting={'true' if waiting else 'false'}\n")
    if fails:
        sys.exit(3)


if __name__ == "__main__":
    main()
