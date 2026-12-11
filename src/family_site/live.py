"""Live Photos (Matt, 11 Dec 2026: "Do the Live Photos show as lives?"). The shared album keeps each Live Photo's
~3 s motion clip next to the still; the page shows a LIVE badge and plays the clip while the photo is pressed.

    uv run live-photos [--dry-run] [--limit N]

For every photo on the page (photos.json, not a video) whose album master has a Live Photo clip and that is not yet in
familymap/live.json: download the clip, re-encode it to a silent 1080p H.264 MP4 (no audio: other people's voices stay
off a public page; all metadata stripped and checked for location), upload it to R2 under sha256(content)[:32] and
record {master id: key} in live.json. ingest.py calls clip() for new photos, so this is only needed for a backfill.
Needs ICLOUD_ALBUM_TOKEN (or ALBUM_TOKEN), CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID; ffmpeg; npx wrangler.
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from family_site import album, r2
from family_site import photolist as PL
from family_site.paths import DATA
from family_site.videos import HDR, TONEMAP, _probe, has_location

LIVE = DATA / "live.json"
SHORT_SIDE = 1080


def load() -> dict[str, str]:
    return json.loads(LIVE.read_text()) if LIVE.exists() else {}


def save(m: dict[str, str]) -> None:
    LIVE.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(m.items())) + "\n}\n")


def has_clip(master: dict) -> bool:
    return not album.is_video(master) and "resOriginalVidComplRes" in master["fields"]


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


def clip(master: dict) -> str:
    """Download, encode and upload one Live Photo clip; returns its R2 key."""
    res = master["fields"]["resOriginalVidComplRes"]["value"]["downloadURL"].replace("${f}", "live.mov")
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "l.mov", Path(td) / "l.mp4"
        with urllib.request.urlopen(res, timeout=300) as r:
            src.write_bytes(r.read())
        encode(src, dst)
        key = hashlib.sha256(dst.read_bytes()).hexdigest()[:32]
        r2.put(dst, key, "video/mp4")
        return key


def main() -> None:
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
