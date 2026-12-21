"""Delete media in R2 that no branch of the page uses any more (run by .github/workflows/prune-media.yml).

    uv run prune-media [--dry-run]

1. Lists every object in the media bucket (Cloudflare REST API, CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID).
2. An object is in use when its key appears anywhere under familymap/ on main or on any other branch on origin
   (previews included). `_state/` (the album watcher's own files) is never touched.
3. An unused object is first marked (in R2, `_state/prune-marks.json`) with the day it was first seen unused. It is
   deleted only when it has stayed unused for GRACE_DAYS and was uploaded more than GRACE_DAYS ago, so a photo put
   back in the album, or a branch pushed late, has two weeks to claim it again.
4. A run that would delete more than MAX_SHARE of the bucket stops and deletes nothing, unless CONFIRM_PRUNE is set to
   the exact number of deletions (a manual run, after checking the list).
Prints only object keys (content hashes) and sizes: no photo names, dates or locations.
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request

from family_site import r2
from family_site.paths import REPO

GRACE_DAYS = 14
MAX_SHARE = 0.10
MARKS = "_state/prune-marks.json"
PROTECTED = "_state/"
KEY = re.compile(r"\b[0-9a-f]{32}\b")
API = "https://api.cloudflare.com/client/v4"


def list_objects() -> list[dict]:
    """Every object in the bucket: {key, size, uploaded (ISO)}."""
    token, acct = os.environ["CLOUDFLARE_API_TOKEN"], os.environ["CLOUDFLARE_ACCOUNT_ID"]
    out, cursor = [], ""
    while True:
        url = f"{API}/accounts/{acct}/r2/buckets/{r2.BUCKET}/objects?per_page=1000"
        url += f"&cursor={cursor}" if cursor else ""
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = json.load(r)
        if not body.get("success"):
            raise RuntimeError(f"listing the bucket failed: {body.get('errors')}")
        out += [
            {"key": o["key"], "size": o.get("size", 0), "uploaded": o.get("last_modified", "")} for o in body["result"]
        ]
        info = body.get("result_info") or {}
        cursor = info.get("cursor", "")
        if not info.get("is_truncated") or not cursor:
            return out


def refs() -> list[str]:
    """main and every other branch on origin (fetched by the workflow)."""
    r = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname)", "refs/remotes/origin/"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    )
    return [x for x in r.stdout.split() if not x.endswith("/HEAD")]


def keys_in_use(branches: list[str]) -> set[str]:
    """Every 32-hex key mentioned under familymap/ on any of the branches."""
    if not branches:
        raise RuntimeError("no branches to read: fetch origin first")
    used: set[str] = set()
    for ref in branches:
        r = subprocess.run(
            ["git", "grep", "-ohE", "[0-9a-f]{32}", ref, "--", "familymap/"],
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        if r.returncode not in (0, 1):  # 1 = no match
            raise RuntimeError(f"git grep failed on {ref}")
        used |= set(KEY.findall(r.stdout))
    return used


def plan(
    objects: list[dict], used: set[str], marks: dict[str, str], today: dt.date
) -> tuple[dict[str, str], list[dict]]:
    """New marks (key → day first seen unused) and the objects due for deletion today."""
    cutoff = (today - dt.timedelta(days=GRACE_DAYS)).isoformat()
    new_marks, due = {}, []
    for o in objects:
        k = o["key"]
        if k.startswith(PROTECTED) or k in used:
            continue
        new_marks[k] = marks.get(k, today.isoformat())
        if new_marks[k] <= cutoff and o["uploaded"][:10] <= cutoff:
            due.append(o)
    return new_marks, due


def delete(key: str) -> None:
    cmd = ["npx", "--yes", "wrangler@4", "r2", "object", "delete", f"{r2.BUCKET}/{key}", "--remote"]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="list what would be marked and deleted; change nothing")
    args = ap.parse_args()
    today = dt.datetime.now(dt.UTC).date()

    objects = list_objects()
    used = keys_in_use(refs())
    raw = r2.get(MARKS)
    marks = json.loads(raw) if raw else {}
    new_marks, due = plan(objects, used, marks, today)
    media = [o for o in objects if not o["key"].startswith(PROTECTED)]
    mb = lambda os_: sum(o["size"] for o in os_) / 1e6  # noqa: E731

    print(f"{len(media)} media objects ({mb(media):.0f} MB); {len(used)} keys in use across branches")
    print(
        f"{len(new_marks)} unused ({mb([o for o in objects if o['key'] in new_marks]):.0f} MB), "
        f"{len(due)} due for deletion ({mb(due):.0f} MB) after {GRACE_DAYS} days unused"
    )
    for o in sorted(due, key=lambda o: -o["size"]):
        print(f"  delete {o['key']} {o['size'] / 1e6:.1f} MB")

    if len(due) > MAX_SHARE * max(len(media), 1) and os.environ.get("CONFIRM_PRUNE") != str(len(due)):
        sys.exit(
            f"Stopped: {len(due)} deletions is more than {MAX_SHARE:.0%} of the bucket. Check the list, then "
            f"confirm this count in a manual Prune media run."
        )
    if args.dry_run:
        print("Dry run: nothing marked or deleted.")
        return
    for o in due:
        delete(o["key"])
        new_marks.pop(o["key"], None)
    r2.put_bytes(json.dumps(new_marks, indent=0, sort_keys=True).encode(), MARKS)
    print(f"Deleted {len(due)}; {len(new_marks)} marked and waiting.")


if __name__ == "__main__":
    main()
