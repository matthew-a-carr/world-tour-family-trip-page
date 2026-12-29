"""Upload photos/videos listed in the project folder that aren't in R2 yet (from before album sync; not part of any job).

    uv run sync-media [--dry-run]

Reads family-map/assets.json (sha -> {id, name, size}) and uploads family-map/photos/<name> to R2 bucket
family-trip-media under key <id>, which the page loads as /_blob/<id>. Uploaded ids are
kept in media-uploaded.json (ids only: no photos, GPS or names leave the project folder).
Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID (environment secrets) and npx wrangler.
"""

import json
import os
import subprocess
import sys

from family_site import r2
from family_site.paths import FAMILY_MAP, REPO

BUCKET = "family-trip-media"
DONE = REPO / "media-uploaded.json"
TYPES = {".webp": "image/webp", ".avif": "image/avif", ".jpg": "image/jpeg", ".mp4": "video/mp4"}


def main() -> None:
    dry = "--dry-run" in sys.argv
    assets = json.loads((FAMILY_MAP / "assets.json").read_text())
    done = set(json.loads(DONE.read_text())) if DONE.exists() else set()
    todo = [a for a in assets.values() if a["id"] not in done]
    print(f"{len(assets)} assets, {len(done)} already in R2, {len(todo)} to upload")
    if not dry and not (os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID")):
        sys.exit("CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID not set: add them as environment secrets")
    for a in todo:
        path = FAMILY_MAP / "photos" / a["name"]
        ctype = TYPES.get(path.suffix, "application/octet-stream")
        if dry:
            print("would upload", a["id"], a["name"], a["size"])
            continue
        cmd = [
            "npx",
            "--yes",
            r2.WRANGLER,
            "r2",
            "object",
            "put",
            f"{BUCKET}/{a['id']}",
            "--file",
            str(path),
            "--content-type",
            ctype,
            "--remote",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        done.add(a["id"])
        DONE.write_text(json.dumps(sorted(done)))
    print("OK")


if __name__ == "__main__":
    main()
