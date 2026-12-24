"""Delete stale branches (run daily by .github/workflows/prune-previews.yml; Matt, 24 Dec 2026).

    uv run prune-branches [--dry-run]

A branch is stale when it is not main, not protected, had a pull request that is now closed (merged or not) and none
open, and its newest commit is more than STALE_DAYS old. A branch that never had a pull request is kept and counted:
it can't be brought back from GitHub once deleted. Its preview goes in the same run (prune-previews runs after this).
A run that would delete more than MAX_DELETE branches stops: that is more than ever builds up, so something is wrong.
Each branch's head is read again just before it is deleted, and a branch that moved is kept. Prints counts only.

A deleted branch can be restored from its pull request page ("Restore branch"). Its age is still its newest commit's,
so it goes again at the next run unless it gets a new commit or an open pull request that day.
"""

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

API = "https://api.github.com"
STALE_DAYS = 7  # Matt, 24 Dec 2026
MAX_DELETE = 10
KEEP = {"main"}


def call(method: str, path: str) -> object:
    req = urllib.request.Request(
        f"{API}/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        method=method,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
    return json.loads(body) if body else None


def paged(path: str) -> list[dict]:
    out, page = [], 1
    while True:
        batch = call("GET", f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def branches() -> list[dict]:
    """Every branch: {name, protected, sha, made} where made is its newest commit's committer date."""
    out = []
    for b in paged("/branches"):
        sha = b["commit"]["sha"]
        made = call("GET", f"/commits/{sha}")["commit"]["committer"]["date"]
        out.append({"name": b["name"], "protected": b.get("protected", False), "sha": sha, "made": made})
    return out


def pr_heads() -> tuple[set[str], set[str]]:
    """Branches of this repo that an open pull request comes from, and those that any pull request ever came from."""
    repo = os.environ["GITHUB_REPOSITORY"]
    pulls = [p for p in paged("/pulls?state=all") if (p["head"].get("repo") or {}).get("full_name") == repo]
    return {p["head"]["ref"] for p in pulls if p["state"] == "open"}, {p["head"]["ref"] for p in pulls}


def plan(every: list[dict], open_: set[str], ever: set[str], now: datetime) -> list[dict]:
    """The branches to delete, by name."""
    if "main" not in {b["name"] for b in every}:
        raise RuntimeError("the branch list has no main: not trusting it")
    cut = (now - timedelta(days=STALE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def stale(b: dict) -> bool:
        kept = b["name"] in KEEP or b["protected"] or b["name"] in open_ or b["name"] not in ever
        return not kept and bool(b["made"]) and b["made"] < cut

    return sorted(filter(stale, every), key=lambda b: b["name"])


def head(name: str) -> str:
    """The branch's newest commit right now."""
    return call("GET", f"/git/ref/heads/{urllib.parse.quote(name, safe='/')}")["object"]["sha"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="count what would be deleted; change nothing")
    args = ap.parse_args()

    # Branches first, pull requests second: a pull request opened in between is then seen, so its branch stays.
    every = branches()
    open_, ever = pr_heads()
    due = plan(every, open_, ever, datetime.now(UTC))
    never = sum(b["name"] not in KEEP | ever and not b["protected"] for b in every)
    print(f"{len(every)} branches; {len(due)} stale (pull request closed, no commit for {STALE_DAYS} days).")
    if never:
        print(f"  keeping {never} that never had a pull request (they could not be brought back)")
    if len(due) > MAX_DELETE:
        sys.exit(f"More than {MAX_DELETE} stale branches: not deleting any. Check them by hand.")
    if args.dry_run:
        print("Dry run: nothing deleted.")
        return
    done = moved = 0
    for b in due:
        try:
            if head(b["name"]) != b["sha"]:
                moved += 1
                continue
            call("DELETE", f"/git/refs/heads/{urllib.parse.quote(b['name'], safe='/')}")
            done += 1
        except Exception as e:  # one failure must not stop the rest; the run still ends red
            print(f"  could not delete one branch: {type(e).__name__}")
    print(f"Deleted {done} of {len(due)}." + (f" Kept {moved} that moved during the run." if moved else ""))
    if done + moved < len(due):
        sys.exit("Some stale branches are still there: run it again.")


if __name__ == "__main__":
    main()
