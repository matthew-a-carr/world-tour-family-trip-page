"""Delete preview deployments whose branch is gone (run by .github/workflows/prune-previews.yml).

    uv run prune-previews [--dry-run]

Cloudflare keeps every preview online at its own address after the branch is merged and deleted, still showing the page
and photos as they were. A preview goes when its branch is no longer on origin; every preview of a branch that still
exists stays. Live deployments are never touched: they are what a rollback goes back to.

Prints counts only: no preview addresses and no names of deleted branches (the Actions log is public).
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from family_site.paths import REPO

API = "https://api.cloudflare.com/client/v4"
PROJECT = "world-tour-family-trip-page"
PER_PAGE = 25  # the most this endpoint allows


def call(method: str, path: str) -> dict:
    token, acct = os.environ["CLOUDFLARE_API_TOKEN"], os.environ["CLOUDFLARE_ACCOUNT_ID"]
    url = f"{API}/accounts/{acct}/pages/projects/{PROJECT}/deployments{path}"
    req = urllib.request.Request(url, method=method, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if not body.get("success"):
        raise RuntimeError(f"Cloudflare refused: {body.get('errors')}")
    return body


def list_previews() -> list[dict]:
    """Every preview deployment: {id, env, branch}."""
    out, page = [], 1
    while True:
        batch = call("GET", f"?env=preview&per_page={PER_PAGE}&page={page}")["result"]
        for d in batch:
            branch = ((d.get("deployment_trigger") or {}).get("metadata") or {}).get("branch") or ""
            out.append({"id": d["id"], "env": d.get("environment"), "branch": branch})
        if len(batch) < PER_PAGE:
            return out
        page += 1


def live_branches() -> set[str]:
    """Branches on origin right now (asked of GitHub, not the local clone)."""
    r = subprocess.run(
        ["git", "ls-remote", "--heads", "origin"], cwd=REPO, check=True, capture_output=True, text=True, timeout=60
    )
    return {line.split("refs/heads/", 1)[1] for line in r.stdout.splitlines() if "refs/heads/" in line}


def plan(previews: list[dict], branches: set[str]) -> list[dict]:
    """The previews to delete: certainly a preview, of a known branch that is gone."""
    if "main" not in branches:
        raise RuntimeError("the branch list has no main: not trusting it")
    return [d for d in previews if d["env"] == "preview" and d["branch"] and d["branch"] not in branches]


def delete(deployment_id: str) -> bool:
    try:
        call("DELETE", f"/{deployment_id}?force=true")  # force: also when a branch address points at it
    except Exception as e:  # one failure must not stop the rest; the run still ends red
        print(f"  could not delete one preview: {type(e).__name__}")
        return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="count what would be deleted; change nothing")
    args = ap.parse_args()

    # Deployments first, branches second: a branch pushed in between is then seen as existing, so its preview stays.
    previews = list_previews()
    branches = live_branches()
    due = plan(previews, branches)
    gone = {d["branch"] for d in due}
    print(f"{len(previews)} previews; {len(due)} to delete from {len(gone)} branches that are gone.")
    for b in sorted({d["branch"] for d in previews} & branches):
        print(f"  keeping {sum(d['branch'] == b for d in previews)} of {b}")
    if args.dry_run:
        print("Dry run: nothing deleted.")
        return
    with ThreadPoolExecutor(4) as pool:
        done = sum(pool.map(delete, [d["id"] for d in due]))
    print(f"Deleted {done} of {len(due)}.")
    if done < len(due):
        sys.exit("Some previews are still online: run it again.")


if __name__ == "__main__":
    main()
