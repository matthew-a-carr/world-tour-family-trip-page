"""prune-media: what gets marked, what gets deleted, and the safety stops. No R2 or Cloudflare calls."""

import datetime as dt
import json
import subprocess
import sys

import pytest

from family_site import prune, r2

TODAY = dt.date(2027, 1, 20)
OLD = "2026-11-01T00:00:00Z"
K = [f"{i:032x}" for i in range(6)]


def obj(key, uploaded=OLD, size=1_000_000):
    return {"key": key, "size": size, "uploaded": uploaded}


def test_used_and_state_objects_are_never_marked():
    objects = [obj(K[0]), obj("_state/album-watch.json"), obj(K[1])]
    marks, due = prune.plan(objects, {K[0]}, {}, TODAY)
    assert marks == {K[1]: TODAY.isoformat()}
    assert due == []


def test_unused_object_is_deleted_only_after_the_grace_period():
    objects = [obj(K[0])]
    seen_13_days_ago = {K[0]: (TODAY - dt.timedelta(days=13)).isoformat()}
    seen_14_days_ago = {K[0]: (TODAY - dt.timedelta(days=14)).isoformat()}
    assert prune.plan(objects, set(), seen_13_days_ago, TODAY)[1] == []
    assert prune.plan(objects, set(), seen_14_days_ago, TODAY)[1] == objects


def test_recent_upload_is_kept_even_with_an_old_mark():
    objects = [obj(K[0], uploaded=(TODAY - dt.timedelta(days=3)).isoformat() + "T00:00:00Z")]
    _, due = prune.plan(objects, set(), {K[0]: "2026-11-01"}, TODAY)
    assert due == []


def test_mark_is_dropped_when_a_branch_uses_the_object_again():
    marks, due = prune.plan([obj(K[0])], {K[0]}, {K[0]: "2026-11-01"}, TODAY)
    assert marks == {} and due == []


def test_marks_for_objects_already_gone_are_forgotten():
    marks, _ = prune.plan([obj(K[1])], set(), {K[0]: "2026-11-01"}, TODAY)
    assert K[0] not in marks


def test_keys_in_use_reads_every_branch(tmp_path, monkeypatch):
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)  # noqa: E731
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (tmp_path / "familymap").mkdir()
    (tmp_path / "familymap/photos.json").write_text(json.dumps([{"p": K[0]}]))
    (tmp_path / "notes.json").write_text(json.dumps([K[5]]))  # outside familymap/: not a use
    git("add", ".")
    git("commit", "-qm", "a")
    git("checkout", "-qb", "preview")
    (tmp_path / "familymap/live.json").write_text(json.dumps({"m": K[1]}))
    git("add", ".")
    git("commit", "-qm", "b")
    monkeypatch.setattr(prune, "REPO", tmp_path)
    assert prune.keys_in_use(["main", "preview"]) == {K[0], K[1]}
    assert prune.keys_in_use(["main"]) == {K[0]}


def test_keys_in_use_refuses_no_branches():
    with pytest.raises(RuntimeError):
        prune.keys_in_use([])


@pytest.fixture
def run(monkeypatch, capsys):
    deleted, written = [], {}
    monkeypatch.setattr(prune, "refs", lambda: ["refs/remotes/origin/main"])
    monkeypatch.setattr(prune, "delete", deleted.append)
    monkeypatch.setattr(r2, "put_bytes", lambda data, key, ct="application/json": written.update({key: data}))
    monkeypatch.delenv("CONFIRM_PRUNE", raising=False)

    def go(objects, used, marks, *argv):
        monkeypatch.setattr(prune, "list_objects", lambda: objects)
        monkeypatch.setattr(prune, "keys_in_use", lambda refs: used)
        monkeypatch.setattr(r2, "get", lambda key: json.dumps(marks).encode() if marks else None)
        monkeypatch.setattr(sys, "argv", ["prune-media", *argv])
        prune.main()
        return deleted, written, capsys.readouterr().out

    return go


def test_run_deletes_due_objects_and_keeps_waiting_marks(run):
    objects = [obj(k) for k in K] + [obj(f"{i + 100:032x}") for i in range(20)]
    used = {o["key"] for o in objects} - {K[0], K[1]}
    deleted, written, out = run(objects, used, {K[0]: "2026-11-01"})
    assert deleted == [K[0]]
    assert json.loads(written[prune.MARKS]) == {K[1]: dt.datetime.now(dt.UTC).date().isoformat()}
    assert K[0] in out


def test_dry_run_changes_nothing(run):
    objects = [obj(k) for k in K] + [obj(f"{i + 100:032x}") for i in range(20)]
    deleted, written, out = run(objects, {o["key"] for o in objects} - {K[0]}, {K[0]: "2026-11-01"}, "--dry-run")
    assert deleted == [] and written == {}
    assert "Dry run" in out


def test_large_deletion_stops_without_the_exact_confirmation(run, monkeypatch):
    objects = [obj(k) for k in K]
    old = {k: "2026-11-01" for k in K}
    with pytest.raises(SystemExit, match="Stopped: 6 deletions"):
        run(objects, set(), old)
    monkeypatch.setenv("CONFIRM_PRUNE", "5")
    with pytest.raises(SystemExit):
        run(objects, set(), old)
    monkeypatch.setenv("CONFIRM_PRUNE", "6")
    deleted, _, _ = run(objects, set(), old)
    assert sorted(deleted) == K
