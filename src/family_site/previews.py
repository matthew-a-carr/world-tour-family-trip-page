"""Delete preview deployments whose branch is gone (run by .github/workflows/prune-previews.yml).

    uv run prune-previews [--dry-run] [--old-live] [--older-than-live]

Cloudflare keeps every preview online at its own address after the branch is merged and deleted, still showing the page
and photos as they were. A preview goes when its branch is no longer on origin; every preview of a branch that still
exists stays.

--old-live (the daily run) also deletes live deployments made before the one serving the site now, which always stays.
Every deploy leaves its copy online at its own address, still showing what a later fix took off the page. To undo a
bad deploy, revert the commit; there is no older copy to roll back to.

--older-than-live (Matt, 24 Dec 2026, security review: old copies showed exact days still to come) also deletes every
deployment, live or preview, made before the one serving the site now, which always stays. There is then no rollback
to an older copy, and old addresses stop working.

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


def list_previews(env: str = "preview") -> list[dict]:
    """Every deployment of one environment: {id, env, branch, made}."""
    out, page = [], 1
    while True:
        batch = call("GET", f"?env={env}&per_page={PER_PAGE}&page={page}")["result"]
        for d in batch:
            branch = ((d.get("deployment_trigger") or {}).get("metadata") or {}).get("branch") or ""
            out.append({"id": d["id"], "env": d.get("environment"), "branch": branch, "made": d.get("created_on", "")})
        if len(batch) < PER_PAGE:
            return out
        page += 1


def live() -> dict:
    """The deployment serving the site now: {id, made}."""
    token, acct = os.environ["CLOUDFLARE_API_TOKEN"], os.environ["CLOUDFLARE_ACCOUNT_ID"]
    url = f"{API}/accounts/{acct}/pages/projects/{PROJECT}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    d = (body.get("result") or {}).get("canonical_deployment") or {}
    if not body.get("success") or not d.get("id") or not d.get("created_on"):
        raise RuntimeError("could not tell which deployment is live: not deleting old ones")
    return {"id": d["id"], "made": d["created_on"]}


def older(deployments: list[dict], now_live: dict) -> list[dict]:
    """Every deployment made before the live one; never the live one, never one with no time."""
    if now_live["id"] not in {d["id"] for d in deployments}:
        raise RuntimeError("the live deployment is not in the list: not trusting it")
    return [d for d in deployments if d["id"] != now_live["id"] and d["made"] and d["made"] < now_live["made"]]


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
    ap.add_argument("--old-live", action="store_true", help="also live deployments older than the one serving the site")
    ap.add_argument("--older-than-live", action="store_true", help="also every deployment older than the live one")
    args = ap.parse_args()

    # Deployments first, branches second: a branch pushed in between is then seen as existing, so its preview stays.
    previews = list_previews()
    branches = live_branches()
    due = plan(previews, branches)
    gone = {d["branch"] for d in due}
    print(f"{len(previews)} previews; {len(due)} to delete from {len(gone)} branches that are gone.")
    if args.old_live or args.older_than_live:
        now_live = live()
        prod = list_previews("production")
        old = older(prod + (previews if args.older_than_live else []), now_live)
        ids = {d["id"] for d in due}
        due += [d for d in old if d["id"] not in ids]
        print(
            f"{len(prod)} live deployments; keeping the one serving the site, deleting "
            f"{sum(d['env'] == 'production' for d in old)} older ones and "
            f"{sum(d['env'] == 'preview' and d['id'] not in ids for d in old)} more previews made before it."
        )
        assert now_live["id"] not in {d["id"] for d in due}
    kept = [d for d in previews if d["id"] not in {x["id"] for x in due}]
    for b in sorted({d["branch"] for d in kept} & branches):
        print(f"  keeping {sum(d['branch'] == b for d in kept)} of {b}")
    if args.dry_run:
        print("Dry run: nothing deleted.")
        return
    with ThreadPoolExecutor(4) as pool:
        done = sum(pool.map(delete, [d["id"] for d in due]))
    print(f"Deleted {done} of {len(due)}.")
    if done < len(due):
        sys.exit("Some deployments are still online: run it again.")


if __name__ == "__main__":
    main()
