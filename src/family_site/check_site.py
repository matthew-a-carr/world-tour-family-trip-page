"""CI check for the public family page. Exits 1 on anything that must not go live.

    uv run check-site [site_dir]

Checks: required files exist; every file is under Cloudflare Pages' 25 MiB limit and the file count is under
20,000; no media files committed (they belong in R2;
only small site/icons/*.png app icons are allowed); and a privacy guard for things that must never be on a
public page (the iCloud album link, the album token from the ALBUM_TOKEN env var/secret, GPS EXIF tags,
booking-site links, email addresses). Also, nothing public may hold an exact day after tomorrow (Vietnam time; Matt,
security review 24 Dec 2026): not familymap/*.json, not the built page, and not the messages of the commits being
pushed (COMMITS = a git range such as "<before>..<sha>", set by CI), and no night train or bus key may carry a number
from the plan (they are "night-train-<n>").
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from family_site.paths import DATA, SITE
from family_site.sync_inputs import TRANSIT, dated_ahead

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


def future_days(data: Path = DATA, cut: str | None = None) -> list[str]:
    """Errors for exact days after tomorrow in familymap/*.json, and for night train/bus keys from the plan."""
    errs = []
    for p in sorted(data.glob("*.json")):
        ahead = dated_ahead(p.read_text(encoding="utf-8"), cut)
        if ahead:
            errs.append(
                f"familymap/{p.name}: {len(ahead)} exact day(s) still to come (only months: uv run sync-inputs)"
            )
    route = data / "route.json"
    if route.exists():
        for s in json.loads(route.read_text(encoding="utf-8"))["stops"]:
            if s["place"] in TRANSIT and not re.fullmatch(r"night-(train|bus)-\d+", s["key"]):
                errs.append(f"familymap/route.json: overnight journey key {s['key']!r} is not night-train-<n>")
    return errs


def commit_days(commits: str, cut: str | None = None) -> list[str]:
    """Errors for commit messages in a git range that name a day after tomorrow."""
    if not commits:
        return []
    before, _, after = commits.partition("..")
    out = ""
    if before and set(before) != {"0"}:  # all zeros: a new branch
        out = subprocess.run(["git", "log", "--format=%B", commits], capture_output=True, text=True).stdout
    if not out:  # a new branch, or a forced push whose old head is gone: the newest commit only
        out = subprocess.run(
            ["git", "log", "-1", "--format=%B", after], capture_output=True, text=True, check=True
        ).stdout
    ahead = dated_ahead(out, cut)
    return [f"commit messages being pushed: {len(ahead)} exact day(s) still to come"] if ahead else []


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else SITE
    n, errs = check(site, os.environ.get("ALBUM_TOKEN", "").strip())
    # the template's own fixed days (the trip's planned end, for "Day n of N") are written and reviewed by hand
    fixed = set(dated_ahead((DATA / "template.html").read_text(encoding="utf-8")))
    for p in site.rglob("*.html"):
        ahead = set(dated_ahead(p.read_text(encoding="utf-8", errors="replace"))) - fixed
        if ahead:
            errs.append(f"site/{p.relative_to(site).as_posix()}: {len(ahead)} exact day(s) still to come")
    errs += future_days() + commit_days(os.environ.get("COMMITS", "").strip())
    if errs:
        print("\n".join(f"FAIL {e}" for e in errs))
        sys.exit(1)
    print(f"OK: {n} files checked")


if __name__ == "__main__":
    main()
