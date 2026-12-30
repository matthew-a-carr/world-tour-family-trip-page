"""Live Photos (Matt, 11 Dec 2026: "Do the Live Photos show as lives?"). The shared album keeps each Live Photo's
~3 s motion clip next to the still; the page shows a LIVE badge and plays the clip while the photo is pressed.

    uv run live-photos [--dry-run] [--limit N]

For every photo on the page (photos.json, not a video) whose album master has a Live Photo clip and that is not yet in
familymap/live.json: download the clip, re-encode it to a silent 1080p H.264 MP4 (no audio: other people's voices stay
off a public page; all metadata stripped and checked for location), upload it to R2 under sha256(content)[:32] and
record {master id: key} in live.json. ingest.py calls clip() for new photos, so this is only needed for a backfill.
Needs ICLOUD_ALBUM_TOKEN (or ALBUM_TOKEN), CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID; ffmpeg; npx wrangler.
"""

import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from family_site import album, r2
from family_site import photolist as PL
from family_site.paths import DATA
from family_site.videos import HDR, TONEMAP, _probe, has_location

LIVE = DATA / "live.json"
FIT = (
    DATA / "live-fit.json"
)  # {clip key: [scale, dx, dy]}: lines the clip up with its still (no jump when it hands back)
SHORT_SIDE = 1080


def load() -> dict[str, str]:
    return json.loads(LIVE.read_text()) if LIVE.exists() else {}


def save(m: dict[str, str]) -> None:
    LIVE.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(m.items())) + "\n}\n")


def fit(clip_mp4: Path, still: bytes) -> list[float]:
    """Scale and shift (fractions of the frame) that put the clip's best-matching frame (the moment the still was taken)
    exactly over the still, so playback starts and ends without the picture jumping."""
    import io

    from PIL import Image, ImageChops, ImageStat

    im = Image.open(io.BytesIO(still)).convert("L")
    a = im.resize((96, round(96 * im.height / im.width)))
    w0, h0 = a.size
    dur = float(_probe_dur(clip_mp4) or 3)
    best = (1e9, 1.0, 0.0, 0.0)

    def diff(fr, s, dx, dy):
        w, h = fr.size
        cw, ch, cx, cy = w / s, h / s, w / 2 - dx * w / s, h / 2 - dy * h / s
        b = fr.crop((cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)).resize((w0, h0))
        m = round(w0 * 0.08)
        return ImageStat.Stat(ImageChops.difference(b, a).crop((m, m, w0 - m, h0 - m))).mean[0]

    with tempfile.TemporaryDirectory() as td:
        for fx in (0.5, 0.65):
            f = Path(td) / "f.png"
            cmd = [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-ss",
                f"{dur * fx:.2f}",
                "-i",
                str(clip_mp4),
                "-frames:v",
                "1",
                str(f),
            ]
            subprocess.run(cmd, check=True)
            fr = Image.open(f).convert("L")
            fr = fr.resize(
                (288, round(288 * fr.height / fr.width)), Image.Resampling.BOX
            )  # crops on a small copy: fast
            # coarse grid, then a fine search around the best point
            cand = [
                (diff(fr, s, dx, dy), s, dx, dy)
                for s in (0.94, 0.97, 1.0, 1.03, 1.06, 1.09, 1.12)
                for dx in (-0.05, -0.03, -0.01, 0.01, 0.03, 0.05)
                for dy in (-0.05, -0.03, -0.01, 0.01, 0.03, 0.05)
            ]
            _, s0, x0, y0 = min(cand)
            cand += [
                (diff(fr, s0 + i / 100, x0 + j / 100, y0 + k / 100), s0 + i / 100, x0 + j / 100, y0 + k / 100)
                for i in (-1, 0, 1)
                for j in (-1, 0, 1)
                for k in (-1, 0, 1)
            ]
            cand.append((diff(fr, 1.0, 0.0, 0.0), 1.0, 0.0, 0.0))
            best = min([best, *cand])
    return [round(best[1], 3), round(best[2], 3), round(best[3], 3)]


def _probe_dur(p: Path) -> str:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def load_fit() -> dict[str, list]:
    return json.loads(FIT.read_text()) if FIT.exists() else {}


def save_fit(m: dict[str, list]) -> None:
    FIT.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(m.items())) + "\n}\n")


def has_clip(master: dict) -> bool:
    return not album.is_video(master) and "resOriginalVidComplRes" in master["fields"]


def edited_still(asset: dict | None) -> str:
    """Which edited still iCloud has for an item: its usual size, else the full size, else "" for none."""
    f = (asset or {}).get("fields", {})
    return next((n for n in ("resJPEGMed", "resJPEGFull") if f"{n}Fingerprint" in f), "")


def key_frame(asset: dict | None) -> float | None:
    """Seconds into the clip of a newly chosen key frame that iCloud has no picture of, else None.

    Photos keeps a new key frame as an edit. iCloud normally gets the edited still with it, but sometimes only the
    edit's recipe arrives, and then the album still serves the frame the camera chose."""
    f = (asset or {}).get("fields", {})
    recipe = f.get("adjustmentSimpleDataEnc", {}).get("value")
    if not recipe or edited_still(asset):
        return None
    try:
        raw = base64.b64decode(recipe)
        edits = json.loads(raw if raw[:1] == b"{" else zlib.decompress(raw, -15))["adjustments"]
        t = next(
            e["settings"]["time"] for e in edits if e["identifier"] == "LivePhotoKeyFrame" and e.get("enabled", True)
        )
        return t["value"] / t["timescale"]
    except ValueError, KeyError, TypeError, StopIteration, ZeroDivisionError, zlib.error:
        return None


def frame(src: Path, seconds: float) -> bytes | None:
    """One full-size frame of a clip as a PNG, or None when the clip has no frame there."""
    v = next(s for s in _probe(src)["streams"] if s["codec_type"] == "video")
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{seconds:.3f}", "-i", str(src), "-map", "0:v:0", "-frames:v", "1"]
    if v.get("color_transfer") in HDR:
        cmd += ["-vf", TONEMAP]
    cmd += ["-f", "image2pipe", "-c:v", "png", "-"]
    return subprocess.run(cmd, check=True, capture_output=True).stdout or None


def encode(src: Path, dst: Path) -> None:
    v = next(s for s in _probe(src)["streams"] if s["codec_type"] == "video")
    scale = f"scale='if(gt(iw,ih),-2,min({SHORT_SIDE},iw))':'if(gt(iw,ih),min({SHORT_SIDE},ih),-2)'"
    vf = scale + ("," + TONEMAP if v.get("color_transfer") in HDR else ",format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", "6", "-map", "0:v:0", "-an"]
    cmd += ["-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1", "-vf", vf]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "4M", "-bufsize", "8M"]
    cmd += ["-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    cmd += ["-movflags", "+faststart", "-fflags", "+bitexact", str(dst)]
    subprocess.run(cmd, check=True)
    if has_location(_probe(dst)):
        raise RuntimeError("location tag survived the re-encode; not uploading")


def clip(master: dict, still: bytes | None = None, asset: dict | None = None) -> str:
    """Download, encode and upload one Live Photo clip; returns its R2 key (records its fit if given the still).

    An edited item (new key frame, trim) carries its edited clip on the asset record; that one is used when present.
    """
    edited = (asset or {}).get("fields", {}).get("resVidComplRes")
    res = (edited or master["fields"]["resOriginalVidComplRes"])["value"]["downloadURL"].replace("${f}", "live.mov")
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "l.mov", Path(td) / "l.mp4"
        with urllib.request.urlopen(res, timeout=300) as r:
            src.write_bytes(r.read())
        encode(src, dst)
        key = hashlib.sha256(dst.read_bytes()).hexdigest()[:32]
        r2.put(dst, key, "video/mp4")
        if still:
            try:
                # a still cut from the clip itself already lies exactly over it
                save_fit(load_fit() | {key: [1.0, 0.0, 0.0] if key_frame(asset) is not None else fit(dst, still)})
            except Exception as ex:  # no fit just means no correction
                print(f"no fit for one clip: {type(ex).__name__}")
        return key


def main() -> None:
    if "--fit" in sys.argv:
        return fit_all()
    dry = "--dry-run" in sys.argv
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 10**6
    token = album.album_token()
    if not token:
        sys.exit("ALBUM_TOKEN not set")
    _, masters = album.all_records(token)
    done = load()
    todo = [p["id"] for p in PL.load() if not p.get("video") and p["id"] not in done and p["id"] in masters]
    todo = [m for m in todo if has_clip(masters[m])]
    print(f"live clips: {len(done)} done, {len(todo)} to do")
    n = 0
    for mid in todo[:limit]:
        if dry:
            continue
        try:
            try:
                done[mid] = clip(masters[mid])
            except urllib.error.HTTPError as ex:  # download links expire after ~20 min: fetch fresh ones once and retry
                if ex.code != 410:
                    raise
                _, masters = album.all_records(token)
                done[mid] = clip(masters[mid])
            n += 1
            if n % 10 == 0:
                save(done)
                print(f"  {n} done")
        except Exception as ex:  # one bad clip must not stop the rest; retried next run
            print(f"FAILED one clip: {type(ex).__name__}: {str(ex)[:120]}")
    if not dry:
        save(done)
    print(f"added {n} live clips")


def fit_all() -> None:
    """uv run live-photos --fit: work out the fit for every clip that has none (reads clip + still back from R2)."""
    photos = {p["id"]: p for p in PL.load()}
    fits = load_fit()
    todo = [(mid, k) for mid, k in load().items() if k not in fits and mid in photos]
    print(f"fits: {len(fits)} done, {len(todo)} to do")
    for i, (mid, key) in enumerate(todo, 1):
        try:
            clipb, still = r2.get(key), r2.get(photos[mid]["p"])
            if not clipb or not still:
                continue
            with tempfile.TemporaryDirectory() as td:
                f = Path(td) / "c.mp4"
                f.write_bytes(clipb)
                fits[key] = fit(f, still)
        except Exception as ex:
            print(f"FAILED one fit: {type(ex).__name__}: {str(ex)[:120]}")
        if i % 20 == 0:
            save_fit(fits)
            print(f"  {i} done")
    save_fit(fits)
