"""The stories in familymap/films.json: every photo is on the page, every word is in both languages, music is credited
and allowed, and each story fits its song (docs/films.md)."""

import json
import re

import pytest

from family_site import photolist
from family_site.paths import DATA

FILMS = json.loads((DATA / "films.json").read_text())
PHOTOS = {p["file"].split(".")[0]: p for p in photolist.load()}
LIVE = json.loads((DATA / "live.json").read_text())


def walk(x):
    yield x
    for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
        yield from walk(v)


@pytest.mark.parametrize("cc", FILMS)
def test_every_photo_is_on_the_page_and_clips_exist(cc):
    f = FILMS[cc]
    shots = [x for x in walk(f["scenes"]) if isinstance(x, dict) and "k" in x]
    assert len(shots) > 20
    for x in shots:
        assert x["k"] in PHOTOS and not PHOTOS[x["k"]].get("hide")
        if "play" in x:
            p = PHOTOS[x["k"]]
            assert p.get("pv") or LIVE.get(p["id"]), f"{x['k']} has nothing to play"
    assert len(f["card"]) == 3 and set(f["card"]) <= set(PHOTOS)


@pytest.mark.parametrize("cc", FILMS)
def test_words_are_in_both_languages_and_private_things_stay_out(cc):
    said = [x for x in walk({k: v for k, v in FILMS[cc].items() if k != "out"}) if isinstance(x, dict)]
    said = [x for x in said if {"en", "vi"} & set(x)]
    assert said
    for x in said:
        assert x.get("en", "").strip() and x.get("vi", "").strip(), x
        assert x["en"].count("{") == x["vi"].count("{"), x
        for s in (x["en"], x["vi"]):
            assert not re.search(r"[£$€]|\d{4,}(?<!2026)(?<!2027)(?<!2028)|\b\d{1,2}:\d\d\b|@", s), s


@pytest.mark.parametrize("cc", FILMS)
def test_the_song_fits_the_story_and_is_free_to_use_with_its_credit(cc):
    f = FILMS[cc]
    s = f["song"]
    assert sum(x["beats"] for x in f["scenes"]) == sum(b - a for a, b in s["use"])
    assert s["licence"].startswith(("CC BY 4", "CC BY 3", "CC0", "Ours"))
    credit = " ".join(x["en"] for x in walk(f["scenes"]) if isinstance(x, dict) and "en" in x)
    for word in (s["name"], s["by"], s["licence"]):
        assert word in credit, f"the end of the film must name {word}"


@pytest.mark.parametrize("cc", FILMS)
def test_every_journey_on_the_map_follows_the_real_way(cc):
    ways = json.loads((DATA / "film-ways.json").read_text())
    f = FILMS[cc]
    said = " ".join(x["en"] for x in walk(f["scenes"]) if isinstance(x, dict) and "en" in x)
    for leg in (leg for x in walk(f["scenes"]) if isinstance(x, dict) for leg in x.get("way", [])):
        assert any(k.startswith(f"{leg[0]} {leg[1]} ") for k in ways["km"]), leg
    for s in (x for x in f["scenes"] if x.get("map")):
        towns = [s["from"], *s.get("via", []), s["to"]]
        by = [s["by"]] * (len(towns) - 1) if isinstance(s["by"], str) else s["by"]
        for a, b, how in zip(towns[:-1], towns[1:], by, strict=True):
            kind = "air" if how in ("plane", "aeroplane") else "rail" if how == "train" else "road"
            assert len(ways[f"{a} {b} {kind}"]) >= (2 if kind == "air" else 5), f"run film {cc} --ways"
            assert kind != "road" or "OpenStreetMap" in said


@pytest.mark.parametrize("cc", FILMS)
def test_scenes_stay_long_enough_to_look_at(cc):
    f = FILMS[cc]
    for x in f["scenes"]:
        assert x["beats"] * f["song"]["bp"] >= 2.3, x


@pytest.mark.parametrize("cc", FILMS)
def test_the_finished_films_are_named(cc):
    out = FILMS[cc].get("out", {})
    for lang in out:
        assert re.fullmatch(r"[0-9a-f]{32}", out[lang]["big"]) and re.fullmatch(r"[0-9a-f]{32}", out[lang]["small"])
        assert 30 <= out[lang]["s"] <= 240


def test_the_numbers_at_the_end_are_counted_from_the_page():
    pytest.importorskip("cv2")
    from family_site.film.make import Film

    f = Film("vn", "vi")
    n = f.facts()
    assert n["days"] == n["nights"] + 1
    a, b = FILMS["vn"]["days"]
    assert n["photos"] + n["videos"] == sum(a <= p["date"] <= b and not p.get("hide") for p in PHOTOS.values())
    assert 2000 < n["km"] < 6000 and n["places"] >= 5
    assert f.num(3500) == "3.500" and Film("vn", "en").num(3500) == "3,500"


def test_one_map_after_another_carries_on_from_the_one_before():
    pytest.importorskip("cv2")
    from family_site.film import scenes
    from family_site.film.make import Film

    f = Film("vn", "en")
    pairs = [(a, b) for a, b in zip(f.scenes, f.scenes[1:], strict=False) if type(a) is type(b) is scenes.Map]
    assert pairs
    for a, b in pairs:
        b.ready()
        assert b.v0 is a.v1
