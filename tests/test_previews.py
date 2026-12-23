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
    assert got[-1] == {"id": "x", "env": None, "branch": ""}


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
