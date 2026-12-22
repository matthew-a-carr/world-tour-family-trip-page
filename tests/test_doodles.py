"""Doodle library and daily picks (docs/doodles.md)."""

from family_site.fm import doodles
from family_site.paths import DATA


def test_every_doodle_has_svg_and_tags():
    lib = doodles.library(DATA)
    assert len(lib) >= 10
    for name, d in lib.items():
        assert d["s"].startswith("<"), name
        assert d["a"] in doodles.ANIMS


def test_picks_follow_the_day_and_country():
    nodes = [
        {
            "cc": "vn",
            "first": "2027-03-04",
            "name": "Ha Giang",
            "line": "",
            "photos": [{"date": "2027-03-05"}],
            "cap": {"2027-03-05": "Pillion on the loop."},
        },
        {"cc": "au", "first": "2028-01-07", "name": "Sydney", "line": "", "photos": [{"date": "2028-01-08"}]},
    ]
    doodles.pick(nodes, {"vn": ["Vietnam"], "au": ["Australia"]}, DATA)
    vn, au = nodes[0]["dd"]["2027-03-05"], nodes[1]["dd"]["2028-01-08"]
    assert "moped" in vn and "roo" not in vn
    assert "roo" in au and not {"banhmi", "moped"} & set(au)
    assert doodles.MIN_PER_DAY <= len(vn) <= doodles.MAX_PER_DAY


def test_busy_days_get_more_doodles():
    def day(cap):
        nodes = [
            {
                "cc": "vn",
                "first": "2027-03-04",
                "name": "Somewhere",
                "line": "",
                "photos": [{"date": "2027-03-05"}],
                "cap": {"2027-03-05": cap},
            }
        ]
        doodles.pick(nodes, {"vn": ["Vietnam"]}, DATA)
        return nodes[0]["dd"]["2027-03-05"]

    assert len(day("")) == doodles.MIN_PER_DAY
    busy = day("Moped up the mountains, a waterfall swim, banh mi, coffee, beers and a temple.")
    assert len(busy) == doodles.MAX_PER_DAY
