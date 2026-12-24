"""prune-branches: which branches are stale, and the safety stops. No GitHub calls."""

import sys
from datetime import UTC, datetime

import pytest

from family_site import branches as B

NOW = datetime(2099, 3, 1, tzinfo=UTC)
OLD, NEW = "2099-02-21T00:00:00Z", "2099-02-23T00:00:00Z"  # 8 and 6 days before NOW


def br(name, made=OLD, protected=False):
    return {"name": name, "protected": protected, "made": made, "sha": f"sha-{name}"}


ALL = [
    br("main"),
    br("claude/old"),
    br("fix/recent", NEW),
    br("fix/open-pr"),
    br("keep/protected", protected=True),
    br("wip/never-had-a-pr"),
]
OPEN = {"fix/open-pr"}
EVER = {"main", "claude/old", "fix/recent", "fix/open-pr", "keep/protected"}


def names(bs):
    return [b["name"] for b in bs]


def test_only_old_branches_with_a_closed_pr_are_stale():
    assert names(B.plan(ALL, OPEN, EVER, NOW)) == ["claude/old"]


def test_a_branch_that_never_had_a_pr_is_kept():
    assert "wip/never-had-a-pr" not in names(B.plan(ALL, set(), EVER, NOW))


def test_main_is_never_stale_even_when_old():
    assert "main" not in names(B.plan(ALL, set(), EVER, NOW))


def test_a_list_without_main_stops_the_run():
    with pytest.raises(RuntimeError, match="no main"):
        B.plan([br("claude/old")], set(), {"claude/old"}, NOW)


@pytest.fixture
def run(monkeypatch, capsys):
    deleted = []

    def go(*argv, every=ALL, moved=()):
        monkeypatch.setattr(B, "branches", lambda: every)
        monkeypatch.setattr(
            B, "pr_heads", lambda: (OPEN, EVER | {b["name"] for b in every if b["name"].startswith("old/")})
        )
        monkeypatch.setattr(B, "head", lambda name: "new" if name in moved else f"sha-{name}")
        monkeypatch.setattr(B, "datetime", type("D", (), {"now": staticmethod(lambda tz: NOW)}))

        def call(method, path):
            assert method == "DELETE" and path.startswith("/git/refs/heads/")
            deleted.append(path.removeprefix("/git/refs/heads/"))

        monkeypatch.setattr(B, "call", call)
        monkeypatch.setattr(sys, "argv", ["prune-branches", *argv])
        B.main()
        return deleted, capsys.readouterr().out

    return go


def test_dry_run_deletes_nothing(run):
    deleted, out = run("--dry-run")
    assert deleted == [] and "1 stale" in out and "keeping 1 that never had a pull request" in out


def test_a_branch_pushed_during_the_run_is_kept(run):
    deleted, out = run(moved={"claude/old"})
    assert deleted == [] and "moved during the run" in out


def test_run_deletes_and_prints_no_names(run):
    deleted, out = run()
    assert deleted == ["claude/old"] and "Deleted 1 of 1" in out and "claude/old" not in out


def test_too_many_stale_branches_stops_before_deleting(run):
    many = [br("main")] + [br(f"old/{i}") for i in range(B.MAX_DELETE + 1)]
    with pytest.raises(SystemExit, match="not deleting"):
        run(every=many)
