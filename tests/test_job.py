"""The nightly job's own commands (run-lock, day-names, captions, i18n-set). Synthetic data."""

import json

import pytest

PLAN = """<script>const DD=[["c","x","y","z",[["Sat 5 Dec","Loop, day 1","On the road","detail"],
["Sun 6 Dec","Lunch with Zed","",""],["Thu 7 Jan","Atown","Market",""]]]];
</script>"""


@pytest.fixture
def folder(tmp_path, monkeypatch):
    fm = tmp_path / "travel-plan" / "family-map"
    fm.mkdir(parents=True)
    (tmp_path / "travel-plan" / "trip-itinerary-dec-jan").mkdir()
    (tmp_path / "travel-plan" / "trip-itinerary-dec-jan" / "Our-trip-at-a-glance.html").write_text(PLAN, "utf-8")
    (tmp_path / "travel-plan" / "route").mkdir()
    stop = {"key": "atown", "place": "Atown", "first": "2026-12-05", "last": "2026-12-06", "leave": "2026-12-07"}
    (tmp_path / "travel-plan" / "route" / "route.json").write_text(json.dumps({"stops": [stop]}), "utf-8")
    (fm / "private-words.json").write_text('["Zed"]', "utf-8")
    photo = {"id": "p1", "file": "p1.jpg", "date": "2026-12-05"}
    (fm / "photos.json").write_text(json.dumps([photo]), "utf-8")
    (fm / "places.json").write_text(json.dumps({"stops": {"atown": {"line": "plan blurb"}}}), "utf-8")
    data = tmp_path / "familymap"
    data.mkdir()
    (data / "photos.json").write_text(json.dumps([photo | {"place": "near Atown"}]), "utf-8")
    from family_site.fm import i18n
    from family_site.job import captions, days, lock

    for mod in (captions, days, lock):
        monkeypatch.setattr(mod, "FAMILY_MAP", fm)
    monkeypatch.setattr(captions, "DATA", data)
    monkeypatch.setattr("family_site.paths.FAMILY_MAP", fm)
    monkeypatch.setattr(captions, "today", lambda: "2026-12-10")
    return fm, captions, days, lock, i18n


def test_day_names_come_from_the_plan_then_corrections_and_never_name_someone_else(folder):
    fm, _, days, _, _ = folder
    (fm / "days-extra.json").write_text(json.dumps({"2027-01-07": {"t": "Atown", "s": "Cooking class"}}), "utf-8")
    got = days.load()
    assert got["2026-12-05"] == {"t": "Loop, day 1", "s": "On the road"}
    assert "2026-12-06" not in got  # its only line names someone else
    assert days.label(got["2027-01-07"], "Atown") == "Cooking class"  # the year rolls over, the town is not repeated


def test_day_names_stop_without_the_list_of_private_words(folder):
    fm, _, days, _, _ = folder
    (fm / "private-words.json").unlink()
    with pytest.raises(SystemExit, match="private-words.json is missing"):
        days.load()


def test_captions_todo_set_and_recheck(folder, capsys, tmp_path):
    fm, captions, _, _, _ = folder
    captions.main(["todo"])
    (todo,) = json.loads(capsys.readouterr().out)
    assert todo["kind"] == "new" and todo["photo_places"] == ["Atown"] and todo["look_at"] == ["photos/p1.jpg"]
    f = tmp_path / "c.json"
    bad = {"2026-12-05": "Back at the hotel", "2026-12-04": "With Zed", "2026-12-03": "A vibrant day"}
    f.write_text(json.dumps(bad), "utf-8")
    captions.main(["set", str(f)])
    out = capsys.readouterr().out
    assert "captions saved: 0, rejected: 3" in out and 'not family-safe: "hotel"' in out
    assert "names someone other" in out and 'AI-slop word "vibrant"' in out
    f.write_text(json.dumps({"2026-12-05": "Rode all day, ate twice"}), "utf-8")
    captions.main(["set", str(f)])
    assert json.loads((fm / "captions.json").read_text()) == {"2026-12-05": "Rode all day, ate twice"}
    f.write_text(json.dumps({"2026-12-05": "Another go"}), "utf-8")
    captions.main(["set", str(f)])
    assert "kept existing: 1" in capsys.readouterr().out.splitlines()[-1]
    # a new photo for a captioned day brings it back as a recheck, and set may then replace it
    photos = [{"id": i, "file": i + ".jpg", "date": "2026-12-05"} for i in ("p1", "p2")]
    (captions.DATA / "photos.json").write_text(json.dumps(photos), "utf-8")
    captions.main(["todo"])
    assert json.loads(capsys.readouterr().out)[0]["kind"] == "recheck"
    captions.main(["set", str(f)])
    assert json.loads((fm / "captions.json").read_text())["2026-12-05"] == "Another go"


def test_place_lines_are_listed_until_written_after_we_leave(folder, capsys, tmp_path):
    fm, captions, _, _, _ = folder
    captions.main(["lines"])
    (line,) = json.loads(capsys.readouterr().out)
    assert line["key"] == "atown" and [d["date"] for d in line["days"]] == ["2026-12-05", "2026-12-06", "2026-12-07"]
    f = tmp_path / "l.json"
    f.write_text(json.dumps({"atown": "Two nights by the river", "nowhere": "x"}), "utf-8")
    captions.main(["lines-set", str(f)])
    assert capsys.readouterr().out.splitlines() == [
        'REJECTED atown not allowed: "nights"', "REJECTED nowhere unknown stop", "lines saved: 0, rejected: 2"
    ]  # fmt: skip
    f.write_text(json.dumps({"atown": "Two days by the river"}), "utf-8")
    captions.main(["lines-set", str(f)])
    assert json.loads((fm / "places.json").read_text())["stops"]["atown"]["line"] == "Two days by the river"
    capsys.readouterr()
    captions.main(["lines"])
    assert json.loads(capsys.readouterr().out) == []


def test_i18n_set_keeps_existing_and_checks_placeholders(folder, capsys, tmp_path):
    fm, _, _, _, i18n = folder
    (fm / "i18n.json").write_text(json.dumps({"langs": ["en", "vi"], "strings": {"Hello": {"vi": "Chào"}}}), "utf-8")
    f = tmp_path / "t.json"
    f.write_text(json.dumps({"Hello": "Khác", "Day {n}": "Ngày {n}", "Stop {n}": "Dừng", "Fee": "£5"}), "utf-8")
    i18n.set_main(["vi", str(f)])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "saved 1, rejected 2, kept existing 1" and len(out) == 3
    assert json.loads((fm / "i18n.json").read_text())["strings"] == {
        "Day {n}": {"vi": "Ngày {n}"},
        "Hello": {"vi": "Chào"},
    }


def test_run_lock_lets_one_run_in(folder, capsys):
    _, _, _, lock, _ = folder
    lock.main(["acquire", "a"])
    with pytest.raises(SystemExit):
        lock.main(["acquire", "b"])
    assert capsys.readouterr().out.splitlines()[1].startswith("LOCKED by a since ")
    lock.main(["release", "b"])
    lock.main(["release", "a"])
    lock.main(["status"])
    assert capsys.readouterr().out.splitlines() == ["not held by b (nothing to release)", "released", "null"]
