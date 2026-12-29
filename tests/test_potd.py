"""Photo of the day: a day keeps its Polaroid when its chosen photo is taken out of the album (28 Dec 2026)."""

import datetime as dt
import json

import pytest

from family_site.fm.build import photos_of_the_day
from family_site.job import photos

D1, D2 = "2026-12-05", "2026-12-06"


def node(*files, video=()):
    return {
        "id": "atown",
        "photos": [{"file": f, "date": D2, "v": "1"} | ({"video": 1} if f in video else {}) for f in files],
    }


def keys(potd, *nodes, today=D2):
    return [(x["date"], x["k"]) for x in photos_of_the_day(potd, list(nodes), today)]


def test_the_first_choice_shows_while_it_is_on_the_page():
    assert keys({D2: ["a.jpg", "b.jpg"]}, node("a.jpg", "b.jpg")) == [(D2, "a")]


def test_the_spare_shows_once_the_first_choice_has_left_the_album():
    assert keys({D2: ["a.jpg", "b.jpg"]}, node("b.jpg")) == [(D2, "b")]


def test_a_day_with_one_plain_file_name_still_works():
    assert keys({D2: "a.jpg"}, node("a.jpg")) == [(D2, "a")]


def test_a_day_with_nothing_left_a_clip_or_a_day_to_come_is_skipped():
    assert keys({D2: ["a.jpg", "b.jpg"]}, node("c.jpg")) == []
    assert keys({D2: ["a.jpg"]}, node("a.jpg", video=["a.jpg"])) == []
    assert keys({D2: ["a.jpg"]}, node("a.jpg"), today=D1) == []


def test_newest_day_first():
    old = {"id": "btown", "photos": [{"file": "o.jpg", "date": D1}]}
    assert keys({D1: "o.jpg", D2: ["a.jpg", "b.jpg"]}, old, node("b.jpg")) == [(D2, "b"), (D1, "o")]


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(photos, "FAMILY_MAP", tmp_path)
    monkeypatch.setattr(photos, "DATA", tmp_path)
    items = [{"id": f, "file": f + ".jpg", "date": D2, "added": "2026-12-06T10:00Z"} for f in "abc"]
    items[2]["hide"] = True
    (tmp_path / "photos.json").write_text(json.dumps(items), "utf-8")

    def run(potd):
        (tmp_path / "potd.json").write_text(json.dumps(potd), "utf-8")
        photos.new(dt.datetime(2026, 12, 6, 16, 3, tzinfo=dt.UTC))

    return run


def test_the_nightly_job_is_told_which_picks_are_gone(job, capsys):
    job({D1: "x.jpg", D2: ["a.jpg", "y.jpg"]})
    assert capsys.readouterr().out.splitlines()[-2:] == [f"POTD_GONE {D1} x.jpg", f"POTD_GONE {D2} y.jpg"]


def test_a_hidden_photo_counts_as_gone(job, capsys):
    job({D2: ["a.jpg", "c.jpg"]})
    assert capsys.readouterr().out.splitlines()[-1] == f"POTD_GONE {D2} c.jpg"


def test_nothing_is_said_while_every_pick_is_there(job, capsys):
    job({D2: ["a.jpg", "b.jpg"]})
    assert "POTD_GONE" not in capsys.readouterr().out
