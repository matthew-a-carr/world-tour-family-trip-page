"""Delete stale branches (run daily by .github/workflows/prune-previews.yml; Matt, 24 Dec 2026).

    uv run prune-branches [--dry-run]

A branch is stale when it is not main, not protected, has no open pull request, and its newest commit is more than
STALE_DAYS old. Its preview goes in the same run (prune-previews runs after this). A run that would delete more than
MAX_DELETE branches stops: that is more than ever builds up, so something is wrong. Prints counts only.

A deleted branch can be restored from its pull request page ("Restore branch") or by pushing the commit again.
"""

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

API = "https://api.github.com"
STALE_DAYS = 30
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
    """Every branch: {name, protected, made} where made is its newest commit's committer date."""
    out = []
    for b in paged("/branches"):
        c = call("GET", f"/commits/{b['commit']['sha']}")
        out.append(
            {"name": b["name"], "protected": b.get("protected", False), "made": c["commit"]["committer"]["date"]}
        )
    return out


def open_heads() -> set[str]:
    """Branches of this repo that an open pull request comes from."""
    repo = os.environ["GITHUB_REPOSITORY"]
    return {
        p["head"]["ref"] for p in paged("/pulls?state=open") if (p["head"].get("repo") or {}).get("full_name") == repo
    }


def plan(all_branches: list[dict], heads: set[str], now: datetime) -> list[str]:
    if "main" not in {b["name"] for b in all_branches}:
        raise RuntimeError("the branch list has no main: not trusting it")
    cut = (now - timedelta(days=STALE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return sorted(
        b["name"]
        for b in all_branches
        if b["name"] not in KEEP and not b["protected"] and b["name"] not in heads and b["made"] and b["made"] < cut
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="count what would be deleted; change nothing")
    args = ap.parse_args()

    # Branches first, pull requests second: a pull request opened in between is then seen, so its branch stays.
    every = branches()
    heads = open_heads()
    due = plan(every, heads, datetime.now(UTC))
    print(f"{len(every)} branches; {len(due)} stale (no open pull request, no commit for {STALE_DAYS} days).")
    if len(due) > MAX_DELETE:
        sys.exit(f"More than {MAX_DELETE} stale branches: not deleting any. Check them by hand.")
    if args.dry_run:
        print("Dry run: nothing deleted.")
        return
    done = 0
    for name in due:
        try:
            call("DELETE", f"/git/refs/heads/{urllib.parse.quote(name, safe='/')}")
            done += 1
        except Exception as e:  # one failure must not stop the rest; the run still ends red
            print(f"  could not delete one branch: {type(e).__name__}")
    print(f"Deleted {done} of {len(due)}.")
    if done < len(due):
        sys.exit("Some stale branches are still there: run it again.")


if __name__ == "__main__":
    main()
