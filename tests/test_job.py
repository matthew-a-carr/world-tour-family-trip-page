"""The nightly job's own commands (run-lock, day-names, captions, i18n-set). Synthetic data."""

import json

import pytest

PLAN = {
    "2026-12-05": {"t": "Loop, day 1", "s": "On the road", "ideas": "Rode the pass"},
    "2026-12-06": {"t": "Lunch with Zed", "s": ""},
    "2027-01-07": {"t": "Atown", "s": "Market"},
}

PLACES = {
    "start": {"lat": 51.5, "lon": -0.1},
    "legs": {"Vietnam": {"cc": "vn", "lat": 16, "lon": 107}},
    "countries": {"vn": ["Vietnam", "", ""]},
    "stops": {"atown": {"line": "plan blurb", "lat": 21.0, "lon": 105.8}, "btown": {"lat": 10.8, "lon": 106.7}},
}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    fm = tmp_path / "travel-plan" / "family-map"
    fm.mkdir(parents=True)
    (tmp_path / "travel-plan" / "days").mkdir()
    (tmp_path / "travel-plan" / "days" / "names.json").write_text(json.dumps(PLAN), "utf-8")
    (tmp_path / "travel-plan" / "route").mkdir()
    stop = {"key": "atown", "place": "Atown", "first": "2026-12-05", "last": "2026-12-06", "leave": "2026-12-07"}
    (tmp_path / "travel-plan" / "route" / "route.json").write_text(json.dumps({"stops": [stop]}), "utf-8")
    (fm / "private-words.json").write_text('["Zed"]', "utf-8")
    photo = {"id": "p1", "file": "p1.jpg", "date": "2026-12-05"}
    (fm / "places.json").write_text(json.dumps(PLACES), "utf-8")
    data = tmp_path / "familymap"
    data.mkdir()
    (data / "route.json").write_text(json.dumps({"stops": [stop | {"leg": "Vietnam", "firm": "fixed"}]}), "utf-8")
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
    assert got["2026-12-05"] == {"t": "Loop, day 1", "s": "On the road"}  # and never the ideas
    assert "2026-12-06" not in got  # its only line names someone else
    assert days.label(got["2027-01-07"], "Atown") == "Cooking class"  # the correction wins, the town is not repeated


def test_day_names_stop_without_the_plan_and_say_so(folder):
    fm, _, days, _, _ = folder
    (fm.parent / "days" / "names.json").unlink()
    with pytest.raises(SystemExit, match="names.json is missing"):
        days.load()


def test_day_names_stop_without_the_list_of_private_words(folder):
    fm, _, days, _, _ = folder
    (fm / "private-words.json").unlink()
    with pytest.raises(SystemExit, match="private-words.json is missing"):
        days.load()


def test_captions_todo_set_and_recheck(folder, capsys, tmp_path):
    fm, captions, _, _, _ = folder
    captions.main(["todo"])
    (todo,) = json.loads(capsys.readouterr().out)
    assert todo["plan"] == "Rode the pass"
    assert todo["kind"] == "new" and todo["photo_places"] == ["Atown"] and todo["look_at"] == ["2026-12-05/p1.webp"]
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


def test_a_travel_day_gets_one_caption_per_stop(folder, capsys, tmp_path):
    fm, captions, _, _, _ = folder
    stop = {"leg": "Vietnam", "firm": "fixed"}
    route = [
        stop | {"key": "atown", "place": "Atown", "first": "2026-12-05", "last": "2026-12-06"},
        stop | {"key": "btown", "place": "Btown", "first": "2026-12-07", "last": "2026-12-08"},
    ]
    (captions.DATA / "route.json").write_text(json.dumps({"stops": route}), "utf-8")
    photo = {"date": "2026-12-07", "p": "k"}
    photos = [
        photo | {"id": "a", "file": "a.jpg", "area": [21.0, 105.8]},
        photo | {"id": "b", "file": "b.jpg", "area": [10.8, 106.7]},
    ]
    (captions.DATA / "photos.json").write_text(json.dumps(photos), "utf-8")
    captions.main(["todo"])
    todo = json.loads(capsys.readouterr().out)
    assert [(t["date"], t["photos"]) for t in todo] == [("2026-12-07@atown", 1), ("2026-12-07@btown", 1)]
    assert todo[1]["look_at"] == ["2026-12-07/b.webp"]
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"2026-12-07@atown": "Packed badly", "2026-12-07@btown": "Unpacked worse"}), "utf-8")
    captions.main(["set", str(f)])
    capsys.readouterr()
    captions.main(["todo"])
    assert json.loads(capsys.readouterr().out) == []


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


def test_day_photos_new_counts_what_arrived_since_the_last_run_and_logs_this_run(folder, capsys, monkeypatch):
    import datetime as dt

    from family_site.job import photos

    fm, captions, *_ = folder
    monkeypatch.setattr(photos, "FAMILY_MAP", fm)
    monkeypatch.setattr(photos, "DATA", captions.DATA)
    items = [
        {"id": "a", "file": "a.jpg", "date": "2026-12-05", "added": "2026-12-09T10:00Z"},
        {"id": "b", "file": "b.jpg", "date": "2026-12-10", "added": "2026-12-10T12:00Z", "video": "b.mp4"},
        {"id": "c", "file": "c.jpg", "date": "2026-12-06", "added": "2026-12-10T12:01Z"},
    ]
    (captions.DATA / "photos.json").write_text(json.dumps(items), "utf-8")
    (fm / "runs.jsonl").write_text('{"run": "2026-12-09T16:00Z", "album": 1}\nnot json\n', "utf-8")
    photos.new(dt.datetime(2026, 12, 10, 16, 3, tzinfo=dt.UTC))
    assert capsys.readouterr().out.splitlines() == [
        "ADDED_BY_DAY 2026-12-06:1 2026-12-10:1",
        "BACKDATED_DAYS 2026-12-06",
    ]
    logged = json.loads((fm / "runs.jsonl").read_text().splitlines()[-1])
    assert logged["run"] == "2026-12-10T16:03Z" and logged["album"] == 3
    assert logged["added"] == [
        {"file": "b.jpg", "date": "2026-12-10", "video": True},
        {"file": "c.jpg", "date": "2026-12-06", "video": False},
    ]
    assert logged["seen"] == "2026-12-10T12:01Z"
    # the job's own note in the log does not move the mark, and a photo stamped before this run but synced after it
    # is still reported, once
    with (fm / "runs.jsonl").open("a") as fh:
        fh.write('{"run": "2026-12-10T16:20Z", "note": "nightly"}\n')
    photos.new(dt.datetime(2026, 12, 10, 16, 30, tzinfo=dt.UTC))
    assert capsys.readouterr().out.splitlines() == ["ADDED_BY_DAY -", "BACKDATED_DAYS -"]
    late = {"id": "d", "file": "d.jpg", "date": "2026-12-10", "added": "2026-12-10T16:01Z"}
    (captions.DATA / "photos.json").write_text(json.dumps([*items, late]), "utf-8")
    photos.new(dt.datetime(2026, 12, 11, 16, 3, tzinfo=dt.UTC))
    assert capsys.readouterr().out.splitlines() == ["ADDED_BY_DAY 2026-12-10:1", "BACKDATED_DAYS -"]
    photos.new(dt.datetime(2026, 12, 11, 16, 4, tzinfo=dt.UTC))
    assert capsys.readouterr().out.splitlines() == ["ADDED_BY_DAY -", "BACKDATED_DAYS -"]


def test_day_photos_fetch_saves_each_picture_once(folder, capsys, monkeypatch, tmp_path):
    from family_site.job import photos

    _, captions, *_ = folder
    monkeypatch.setattr(photos, "DATA", captions.DATA)
    items = [
        {"id": "a", "file": "a.jpg", "date": "2026-12-05", "p": "blob-a", "place": "near Atown"},
        {"id": "b", "file": "b.jpg", "date": "2026-12-06", "p": "blob-b"},
    ]
    (captions.DATA / "photos.json").write_text(json.dumps(items), "utf-8")
    asked = []
    monkeypatch.setattr(photos, "_get", lambda blob: asked.append(blob) or b"webp")
    photos.main(["fetch", "2026-12-05", "--out", str(tmp_path / "dp")])
    photos.main(["fetch", "2026-12-05", "--out", str(tmp_path / "dp")])
    (got,) = json.loads(capsys.readouterr().out.split("]\n")[0] + "]")
    assert asked == ["blob-a"] and got["file"] == "a.jpg" and got["place"] == "near Atown"
    assert (tmp_path / "dp" / "2026-12-05" / "a.webp").read_bytes() == b"webp"


def test_captions_point_at_the_pictures_day_photos_saves(folder, capsys):
    _, captions, *_ = folder
    captions.main(["todo"])
    assert json.loads(capsys.readouterr().out)[0]["look_at"] == ["2026-12-05/p1.webp"]


def test_a_route_file_older_than_30_hours_is_called_stale():
    import datetime as dt

    from family_site.sync_inputs import route_age_note

    now = dt.datetime(2026, 12, 12, 16, 0, tzinfo=dt.UTC)
    assert route_age_note({"checked": "2026-12-11 23:45 UTC"}, now) == ""
    assert route_age_note({"checked": "2026-12-10 23:45 UTC"}, now).startswith("ROUTE STALE: route.json is 40 h old")
    assert route_age_note({}, now).startswith("ROUTE STALE: could not read")
