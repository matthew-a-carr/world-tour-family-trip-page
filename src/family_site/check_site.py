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


# Days after tomorrow that may stay in the repo: none of them says where we will be. Anything else needs made-up data
# (places that don't exist, years from 2090 on).
ALLOWED = {
    ("familymap/template.html", "2028-01-31"),  # the trip's planned end, for "Day n of N"
    ("docs/storage-and-limits.md", "2027-03-15"),  # Cloudflare's R2 price change
    ("tests/test_pipeline.py", "2026-12-31"),  # building the page across New Year
    ("tests/test_pipeline.py", "2027-01-01"),
    ("tests/test_job.py", "2027-01-07"),  # a made-up town's day, to test the plan's year rolling over
}
SKIP = (".png", ".jpg", ".jpeg", ".webp", ".ttf", ".woff2", ".lock", ".svg")


def future_days(data: Path = DATA, cut: str | None = None) -> list[str]:
    """Errors for days after tomorrow in familymap/*.json, and for night train/bus keys from the plan."""
    errs = []
    for p in sorted(data.glob("*.json")):
        ahead = dated_ahead(p.read_text(encoding="utf-8"), cut, yearless=False)
        if ahead:
            errs.append(f"familymap/{p.name}: {len(ahead)} day(s) still to come (only months: uv run sync-inputs)")
    route = data / "route.json"
    if route.exists():
        for i, s in enumerate(json.loads(route.read_text(encoding="utf-8"))["stops"], 1):
            if s["place"] in TRANSIT and not re.fullmatch(r"night-(train|bus)-\d+", s["key"]):
                # the key itself may name a train number, and this log is public: say where it is, not what it is
                errs.append(f"familymap/route.json: stop {i}, an overnight journey, is not keyed night-train-<n>")
    return errs


def repo_days(root: Path | None = None, cut: str | None = None) -> list[str]:
    """Errors for days after tomorrow in any tracked text file (code, tests and docs are as public as the page)."""
    root = root or Path.cwd()
    files = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=True).stdout
    errs = []
    for f in files.split("\n"):
        if not f or f.endswith(SKIP) or f.startswith("familymap/"):  # familymap/*.json: future_days
            continue
        try:
            text = (root / f).read_text(encoding="utf-8")
        except UnicodeDecodeError, FileNotFoundError, IsADirectoryError:
            continue
        allowed = {d for g, d in ALLOWED if g == f or f == "src/family_site/check_site.py"}  # this list itself
        ahead = [d for d in dated_ahead(text, cut, yearless=False) if d not in allowed]
        if ahead:
            errs.append(f"{f}: {len(ahead)} day(s) still to come (use made-up data, or add it to ALLOWED)")
    tpl = dated_ahead((DATA / "template.html").read_text(encoding="utf-8"), cut, yearless=False)
    if [d for d in tpl if ("familymap/template.html", d) not in ALLOWED]:
        errs.append("familymap/template.html: a day still to come")
    return errs


def commit_days(commits: str, cut: str | None = None) -> list[str]:
    """Errors for commit messages in a git range ("<before>..<after>") that name a day after tomorrow. CI runs this
    after the push, so it raises the alarm rather than stops it. Only new text, so a day with no year counts here."""
    if not commits:
        return []
    before, _, after = commits.partition("..")
    if not before or set(before) == {"0"}:  # a new branch: every commit it adds to main
        before = "origin/main"
    run = subprocess.run(["git", "log", "--format=%B", f"{before}..{after}"], capture_output=True, text=True)
    out = run.stdout if run.returncode == 0 else ""
    if run.returncode:  # a forced push whose old head is gone: the newest commit only
        out = subprocess.run(
            ["git", "log", "-1", "--format=%B", after], capture_output=True, text=True, check=True
        ).stdout
    ahead = dated_ahead(out, cut)
    return [f"commit messages being pushed: {len(ahead)} day(s) still to come"] if ahead else []


def main() -> None:
    site = Path(sys.argv[1]) if len(sys.argv) > 1 else SITE
    n, errs = check(site, os.environ.get("ALBUM_TOKEN", "").strip())
    # the template's own fixed days (the trip's planned end, for "Day n of N") are written and reviewed by hand
    fixed = set(dated_ahead((DATA / "template.html").read_text(encoding="utf-8"), yearless=False))
    for p in site.rglob("*.html"):
        ahead = set(dated_ahead(p.read_text(encoding="utf-8", errors="replace"), yearless=False)) - fixed
        if ahead:
            errs.append(f"site/{p.relative_to(site).as_posix()}: {len(ahead)} day(s) still to come")
    errs += future_days() + repo_days() + commit_days(os.environ.get("COMMITS", "").strip())
    if errs:
        print("\n".join(f"FAIL {e}" for e in errs))
        sys.exit(1)
    print(f"OK: {n} files checked")


if __name__ == "__main__":
    main()
