"""CI check for the public family page. Exits 1 on anything that must not go live.

    uv run check-site [site_dir]

Checks: required files exist; every file is under Cloudflare Pages' 25 MiB limit and the file count is under
20,000; no media files committed (they belong in R2;
only small site/icons/*.png app icons are allowed); and a privacy guard for things that must never be on a
public page (the iCloud album link, the album token from the ALBUM_TOKEN env var/secret, GPS EXIF tags,
booking-site links, email addresses).
"""

import os
import re
import sys
from pathlib import Path

from family_site.paths import SITE

REQUIRED = ("index.html", "geo.json", "_headers", "robots.txt")
MAX_FILE = 25 * 1024 * 1024
MAX_FILES = 20_000
MEDIA = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".heic", ".mp4", ".mov")
TEXT = (".html", ".json", ".js", ".txt")
FORBIDDEN: list[tuple[str, str]] = [
    (r"photos\.icloud\.com/shared", "iCloud shared album link"),
    (r"ckdatabasews\.icloud\.com|sharedstreams", "iCloud album API address"),
    (r"GPSLatitude|GPSLongitude", "GPS EXIF tag"),
    (r"booking\.com/|agoda\.com/|airbnb\.[a-z.]+/", "booking site link"),
    (r"[\w.%+-]+@[\w-]+(\.[\w-]+)*\.(com|net|org|dev|uk|co|me|io|vn|au)\b", "email address"),
]


def check(site: Path, album_token: str = "") -> tuple[int, list[str]]:
    """Return (files checked, errors)."""
    rules = list(FORBIDDEN)
    # The album token is a secret: CI gets it from the ALBUM_TOKEN secret, so it is never written in the repo.
    if album_token:
        rules.append((re.escape(album_token), "iCloud album token"))
    errs = [f"missing site/{f}" for f in REQUIRED if not (site / f).is_file()]
    files = [p for p in site.rglob("*") if p.is_file()]
    for p in files:
        rel = p.relative_to(site).as_posix()
        if p.stat().st_size > MAX_FILE:
            errs.append(f"{rel} is over 25 MiB (Pages limit)")
        icon = p.parent.name == "icons" and p.suffix.lower() == ".png" and p.stat().st_size < 64_000
        if p.suffix.lower() in MEDIA and not icon:
            errs.append(f"{rel}: media belongs in R2, not git")
        if p.suffix.lower() in TEXT:
            text = p.read_text(encoding="utf-8", errors="replace")
            errs += [f"{rel}: contains {why}" for pat, why in rules if re.search(pat, text, re.I)]
    if len(files) > MAX_FILES:
        errs.append(f"{len(files)} files, over the 20,000 Pages limit")
    return len(files), errs


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else SITE
    n, errs = check(site, os.environ.get("ALBUM_TOKEN", "").strip())
    if errs:
        print("\n".join(f"FAIL {e}" for e in errs))
        sys.exit(1)
    print(f"OK: {n} files checked")


if __name__ == "__main__":
    main()
