from family_site.fm.geo import _ascii


def test_ascii_keeps_both_kinds_of_d_with_stroke():
    # GeoNames writes Đà Nẵng with U+00D0 as well as U+0110; dropping it gave "a Nang Museum of Cham Culture".
    assert _ascii("Ðà Nẵng Museum of Cham Culture") == "Da Nang Museum of Cham Culture"
    assert _ascii("Đà Nẵng") == "Da Nang"
    assert _ascii("đền Ngọc Sơn") == "den Ngoc Son"
