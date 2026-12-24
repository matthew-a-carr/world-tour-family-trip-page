"""prune-previews: which previews go, and the safety stops. No Cloudflare or GitHub calls."""

import sys

import pytest

from family_site import previews


def dep(i, branch, env="preview"):
    return {"id": f"id-{i}", "env": env, "branch": branch}


ALL = [dep(1, "claude/merged"), dep(2, "claude/merged"), dep(3, "fix/open"), dep(4, "fix/open"), dep(5, "codex/old")]


def test_only_previews_of_branches_that_are_gone_are_deleted():
    assert [d["id"] for d in previews.plan(ALL, {"main", "fix/open"})] == ["id-1", "id-2", "id-5"]


def test_live_deployments_and_unknown_branches_are_never_deleted():
    odd = [dep(1, "claude/gone", env="production"), dep(2, ""), dep(3, "claude/gone", env=None)]
    assert previews.plan(odd, {"main"}) == []


@pytest.mark.parametrize("branches", [set(), {"fix/open"}])
def test_a_branch_list_without_main_stops_the_run(branches):
    with pytest.raises(RuntimeError, match="no main"):
        previews.plan(ALL, branches)


def test_listing_reads_every_page(monkeypatch):
    def item(i):
        return {"id": str(i), "environment": "preview", "deployment_trigger": {"metadata": {"branch": "b"}}}

    pages = {1: [item(i) for i in range(25)], 2: [item(i) for i in range(25, 50)], 3: [{"id": "x"}]}
    monkeypatch.setattr(previews, "call", lambda m, path: {"result": pages[int(path.rsplit("=", 1)[1])]})
    got = previews.list_previews()
    assert len(got) == 51
    assert got[-1] == {"id": "x", "env": None, "branch": "", "made": ""}


@pytest.fixture
def run(monkeypatch, capsys):
    deleted = []
    monkeypatch.setattr(previews, "list_previews", lambda: ALL)
    monkeypatch.setattr(previews, "live_branches", lambda: {"main", "fix/open"})

    def go(*argv, fail=()):
        def call(method, path):
            assert method == "DELETE" and path.endswith("?force=true")
            i = path[1:].split("?")[0]
            if i in fail:
                raise RuntimeError("no")
            deleted.append(i)
            return {}

        monkeypatch.setattr(previews, "call", call)
        monkeypatch.setattr(sys, "argv", ["prune-previews", *argv])
        previews.main()
        return sorted(deleted), capsys.readouterr().out

    go.deleted = deleted
    return go


def test_dry_run_deletes_nothing(run):
    deleted, out = run("--dry-run")
    assert deleted == [] and "3 to delete from 2 branches" in out and "keeping 2 of fix/open" in out


def test_run_deletes_and_does_not_name_old_branches(run):
    deleted, out = run()
    assert deleted == ["id-1", "id-2", "id-5"]
    assert "Deleted 3 of 3" in out and "claude/merged" not in out


def test_one_failure_does_not_stop_the_rest_but_ends_red(run):
    with pytest.raises(SystemExit):
        run(fail={"id-2"})
    assert sorted(run.deleted) == ["id-1", "id-5"]


# --older-than-live (Matt, 24 Dec 2026): old copies showed exact days still to come.
def made(i, env, when, branch="main"):
    return {"id": f"id-{i}", "env": env, "branch": branch, "made": when}


PROD = [
    made(10, "production", "2026-12-20T01:00:00Z"),
    made(11, "production", "2026-12-23T01:00:00Z"),
    made(12, "production", "2026-12-24T01:00:00Z"),
]
LIVE = {"id": "id-11", "made": "2026-12-23T01:00:00Z"}  # a rollback: a newer one exists but is not serving


def test_older_keeps_the_live_one_and_anything_newer():
    prev = [
        made(20, "preview", "2026-12-22T00:00:00Z", "fix/open"),
        made(21, "preview", "2026-12-23T05:00:00Z", "fix/open"),
        made(22, "preview", "", "fix/open"),
    ]
    assert [d["id"] for d in previews.older(PROD + prev, LIVE)] == ["id-10", "id-20"]


def test_older_stops_when_the_live_one_is_not_listed():
    with pytest.raises(RuntimeError, match="not in the list"):
        previews.older(PROD, {"id": "id-99", "made": "2026-12-23T01:00:00Z"})


def test_live_stops_without_a_canonical_deployment(monkeypatch):
    import io
    import json as _json

    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "t")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a")

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(
        previews.urllib.request,
        "urlopen",
        lambda req, timeout: R(_json.dumps({"success": True, "result": {}}).encode()),
    )
    with pytest.raises(RuntimeError, match="which deployment is live"):
        previews.live()


def test_older_than_live_run_deletes_old_copies_but_not_the_live_one(run, monkeypatch):
    prev = [dict(d, made="2026-12-22T00:00:00Z") for d in ALL] + [
        made(30, "preview", "2026-12-24T00:00:00Z", "fix/open")
    ]
    monkeypatch.setattr(previews, "list_previews", lambda env="preview": PROD if env == "production" else prev)
    monkeypatch.setattr(previews, "live", lambda: LIVE)
    deleted, out = run("--older-than-live")
    assert deleted == ["id-1", "id-10", "id-2", "id-3", "id-4", "id-5"]
    assert "id-11" not in deleted and "id-12" not in deleted and "id-30" not in deleted
    assert "deleting 1 older ones and 2 more previews" in out and "keeping 1 of fix/open" in out


def test_older_than_live_dry_run_deletes_nothing(run, monkeypatch):
    monkeypatch.setattr(previews, "list_previews", lambda env="preview": PROD if env == "production" else [])
    monkeypatch.setattr(previews, "live", lambda: LIVE)
    deleted, out = run("--dry-run", "--older-than-live")
    assert deleted == [] and "Dry run" in out


def test_the_daily_run_deletes_old_live_copies_but_keeps_previews_of_open_branches(run, monkeypatch):
    prev = [dict(d, made="2026-12-22T00:00:00Z") for d in ALL]
    monkeypatch.setattr(previews, "list_previews", lambda env="preview": PROD if env == "production" else prev)
    monkeypatch.setattr(previews, "live", lambda: LIVE)
    deleted, out = run("--old-live")
    assert deleted == ["id-1", "id-10", "id-2", "id-5"]  # not id-11 (live), nor id-3 and id-4 (an open branch)
    assert "keeping 2 of fix/open" in out
