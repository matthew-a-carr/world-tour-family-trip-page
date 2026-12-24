"""prune-branches: which branches are stale, and the safety stops. No GitHub calls."""

import sys
from datetime import UTC, datetime

import pytest

from family_site import branches as B

NOW = datetime(2099, 3, 1, tzinfo=UTC)
OLD, NEW = "2099-01-01T00:00:00Z", "2099-02-20T00:00:00Z"


def br(name, made=OLD, protected=False):
    return {"name": name, "protected": protected, "made": made}


ALL = [br("main"), br("claude/old"), br("fix/recent", NEW), br("fix/open-pr"), br("keep/protected", protected=True)]


def test_only_old_branches_without_an_open_pr_are_stale():
    assert B.plan(ALL, {"fix/open-pr"}, NOW) == ["claude/old"]


def test_main_is_never_stale_even_when_old():
    assert "main" not in B.plan(ALL, set(), NOW)


def test_a_list_without_main_stops_the_run():
    with pytest.raises(RuntimeError, match="no main"):
        B.plan([br("claude/old")], set(), NOW)


@pytest.fixture
def run(monkeypatch, capsys):
    deleted = []

    def go(*argv, every=ALL):
        monkeypatch.setattr(B, "branches", lambda: every)
        monkeypatch.setattr(B, "open_heads", lambda: {"fix/open-pr"})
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
    assert deleted == [] and "1 stale" in out


def test_run_deletes_and_prints_no_names(run):
    deleted, out = run()
    assert deleted == ["claude/old"] and "Deleted 1 of 1" in out and "claude/old" not in out


def test_too_many_stale_branches_stops_before_deleting(run):
    many = [br("main")] + [br(f"old/{i}") for i in range(B.MAX_DELETE + 1)]
    with pytest.raises(SystemExit, match="not deleting"):
        run(every=many)
