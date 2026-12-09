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
        {"cc": "vn", "first": "2026-12-04", "name": "Ha Giang", "line": "", "photos": [{"date": "2026-12-05"}]},
        {"cc": "au", "first": "2028-01-07", "name": "Sydney", "line": "", "photos": [{"date": "2028-01-08"}]},
    ]
    doodles.pick(nodes, {"vn": ["Vietnam"], "au": ["Australia"]}, {"2026-12-05": "Pillion on the loop."}, DATA)
    vn, au = nodes[0]["dd"]["2026-12-05"], nodes[1]["dd"]["2028-01-08"]
    assert "moped" in vn and "roo" not in vn
    assert "roo" in au and not {"banhmi", "moped"} & set(au)
    assert len(vn) == doodles.PER_DAY
