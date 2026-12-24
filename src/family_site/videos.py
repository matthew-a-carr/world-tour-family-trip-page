"""Cloudflare-only 1080p videos (Matt, 9 Dec 2026: "just the 1080p versions and no 4K button, for the Cloudflare
page only"; the Claude artifact keeps its 720p copies).

    uv run video-1080 [--dry-run] [--limit N]

For every video on the page (family-map/photos.json entries with "video") whose asset id is in assets.json and not
yet in media-1080.json: download the ORIGINAL from the shared album (often 4K HEVC, sometimes HDR), re-encode to
1080p H.264 (short side 1080, capped at 5 Mbit/s, HDR tone-mapped to SDR, first 90 s like the artifact), strip ALL
metadata including location, check no location tag survived, and upload it to R2 under the SAME asset id,
replacing the 720p copy, so
/_blob/<id> and the page HTML stay identical to the artifact's. Done ids go in media-1080.json (ids only).
Needs ICLOUD_ALBUM_TOKEN (or ALBUM_TOKEN), CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID; ffmpeg; npx wrangler.
"""

import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from family_site import r2
from family_site.album import album_token, lookup
from family_site.paths import FAMILY_MAP, REPO
from family_site.sync_media import BUCKET

DONE = REPO / "media-1080.json"
VIDMAX = 90  # seconds, same trim as the artifact
SHORT_SIDE = 1080
HDR = {"arib-std-b67", "smpte2084"}
TONEMAP = (
    "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
)


def _probe(path: Path) -> dict:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,color_transfer:format_tags:stream_tags",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out)


def has_location(info: dict) -> bool:
    tags = [info.get("format", {}).get("tags", {})] + [s.get("tags", {}) for s in info.get("streams", [])]
    return any("location" in k.lower() or "gps" in k.lower() for t in tags for k in t)


def encode(src: Path, dst: Path) -> None:
    info = _probe(src)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    # The filter sees frames after autorotation (iPhone portrait clips are stored landscape + a rotation flag),
    # so decide the short side inside the filter, never upscaling.
    scale = f"scale='if(gt(iw,ih),-2,min({SHORT_SIDE},iw))':'if(gt(iw,ih),min({SHORT_SIDE},ih),-2)'"
    vf = scale + ("," + TONEMAP if v.get("color_transfer") in HDR else ",format=yuv420p")
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(src),
        "-t",
        str(VIDMAX),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-map_metadata",
        "-1",
        "-map_metadata:s",
        "-1",
        "-map_chapters",
        "-1",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "22",
        "-maxrate",
        "5M",
        "-bufsize",
        "10M",
        "-profile:v",
        "high",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        "-fflags",
        "+bitexact",
        str(dst),
    ]
    subprocess.run(cmd, check=True)
    if has_location(_probe(dst)):
        raise RuntimeError("location tag survived the re-encode; not uploading")


def main() -> None:
    dry = "--dry-run" in sys.argv
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 10**6
    photos = json.loads((FAMILY_MAP / "photos.json").read_text())
    by_name = {a["name"]: a["id"] for a in json.loads((FAMILY_MAP / "assets.json").read_text()).values()}
    done = set(json.loads(DONE.read_text())) if DONE.exists() else set()
    todo = [
        (p["id"], by_name[p["video"]])
        for p in photos
        if p.get("video") and by_name.get(p["video"]) not in (None, *done)
    ]
    print(f"{len(done)} videos already 1080p in R2, {len(todo)} to do")
    if dry or not todo:
        return
    token = album_token()
    if not (token and os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID")):
        sys.exit("need ICLOUD_ALBUM_TOKEN, CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID")
    todo = todo[:limit]
    masters: dict = {}  # download URLs expire (~1 h, HTTP 410), so look them up 20 at a time, just before use
    fails = 0
    for i, (master, asset_id) in enumerate(todo):
        if master not in masters:
            masters = lookup(token, [m for m, _ in todo[i : i + 20]])
        try:
            res = masters[master]["fields"]["resOriginalRes"]["value"]
            with tempfile.TemporaryDirectory() as td:
                src, dst = Path(td) / "in.mov", Path(td) / "out.mp4"
                with urllib.request.urlopen(res["downloadURL"].replace("${f}", "video.mov"), timeout=300) as r:
                    src.write_bytes(r.read())
                encode(src, dst)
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
                        "video/mp4",
                        "--remote",
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                size = dst.stat().st_size
            done.add(asset_id)
            DONE.write_text(json.dumps(sorted(done)))
            print(f"1080p {asset_id[:8]} {size / 1e6:.1f} MB")
        except Exception as e:  # one bad clip must not stop the rest; it keeps its 720p copy
            fails += 1
            print(f"FAILED {asset_id[:8]}: {type(e).__name__}: {str(e)[:120]}")
    print("OK" if not fails else f"{fails} FAILED (they keep the 720p copy and are retried next run)")


if __name__ == "__main__":
    main()
