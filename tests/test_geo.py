from family_site.fm.geo import _ascii, tidy_place


def test_ascii_keeps_both_kinds_of_d_with_stroke():
    # GeoNames writes Đà Nẵng with U+00D0 as well as U+0110; dropping it gave "a Nang Museum of Cham Culture".
    assert _ascii("Ðà Nẵng Museum of Cham Culture") == "Da Nang Museum of Cham Culture"
    assert _ascii("Đà Nẵng") == "Da Nang"
    assert _ascii("đền Ngọc Sơn") == "den Ngoc Son"


def test_saigon_districts_are_numbers_not_words():
    # GeoNames has "Quận Một"; with "Quận" stripped a photo was "near Mot".
    assert tidy_place("near Mot", "vn") == "near District 1"
    assert tidy_place("near Quan Muoi Mot", "vn") == "near District 11"
    assert tidy_place("near Ba", "vn") == "near District 3"
    assert tidy_place("near Ba", "fj") == "near Ba"  # a real town elsewhere
    assert tidy_place("near Thanh Ba", "vn") == "near Thanh Ba"
    assert tidy_place("Hoi truong Thong Nhat", "vn") == "Independence Palace"
