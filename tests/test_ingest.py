"""Exercise the real album pagination and file writes without contacting iCloud or R2."""

import base64
import io
import json
import sys
import threading
import time
import zlib
from unittest.mock import Mock

import pytest
from PIL import Image

from family_site import album, ingest, live, photolist, r2


@pytest.fixture
def sync(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["ingest"])
    for name in ("ALBUM_TOKEN", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
        monkeypatch.setenv(name, "test")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("CONFIRM_REMOVALS", raising=False)
    for module, names in ((photolist, ("PHOTOS", "TRAIL")), (live, ("LIVE", "FIT")), (ingest, ("HQ", "V1080"))):
        for name in names:
            monkeypatch.setattr(module, name, tmp_path / getattr(module, name).name)
    monkeypatch.setattr(album, "resolve", lambda token: ("mock", "", {}))
    monkeypatch.setattr(ingest, "LISTING_WAITS", ())
    monkeypatch.setattr(ingest, "photo", lambda m, a=None: (m["recordName"].encode(), Image.new("RGB", (20, 20))))
    photolist.save([{"id": str(i)} for i in range(20)])
    live.save({"0": "clip"})

    def run(count, *pages):
        responses = iter(pages)

        def post(url, body):
            if body["query"]["recordType"] == "HyperionIndexCountLookup":
                return {"records": [{"fields": {"itemCount": {"value": count}}}]}
            return next(responses)

        monkeypatch.setattr(album, "_post", post)
        ingest.main()

    return run


def page(*ids):
    records = []
    for i in ids:
        fields = {"masterRef": {"value": {"recordName": str(i)}}, "assetDate": {"value": 1796601600000}}
        records.append({"recordType": "CPLAsset", "recordName": f"a{i}", "fields": fields})
        records.append({"recordType": "CPLMaster", "recordName": str(i), "fields": {}})
    return {"records": records}


@pytest.mark.parametrize(
    "last",
    [page(), {"serverErrorCode": "TRY_AGAIN"}, page(0), {"records": page(19)["records"][:1]}],
)
def test_incomplete_listing_never_writes(sync, tmp_path, monkeypatch, last):
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    monkeypatch.setenv("CONFIRM_REMOVALS", "1")
    with pytest.raises(RuntimeError, match="Incomplete album"):
        sync(20, page(*range(19)), last, page())
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


def shifting_album(monkeypatch, arrivals):
    """An album listed newest first, like iCloud's. arrivals: {listing call number: ids that land just before it}."""
    items = list(range(119, -1, -1))
    calls = 0
    lock = threading.Lock()  # the pages are asked for at the same time

    def post(url, body):
        nonlocal calls
        with lock:
            if body["query"]["recordType"] == "HyperionIndexCountLookup":
                return {"records": [{"fields": {"itemCount": {"value": len(items)}}}]}
            items[:0] = arrivals.get(calls, [])
            calls += 1
            rank = body["query"]["filterBy"][1]["fieldValue"]["value"]
            return page(*items[rank : rank + 50])

    monkeypatch.setattr(album, "_post", post)
    waits = []
    monkeypatch.setattr(ingest, "LISTING_WAITS", (1, 2))
    monkeypatch.setattr(ingest.time, "sleep", waits.append)
    return waits


def test_photos_landing_while_the_album_is_read_start_the_listing_again(sync, monkeypatch):
    photolist.save([{"id": str(i)} for i in range(120)])
    monkeypatch.setattr(r2, "put", Mock())
    waits = shifting_album(monkeypatch, {1: [120, 121]})
    ingest.main()
    assert {p["id"] for p in photolist.load()} == {str(i) for i in range(122)}
    assert waits == [1]


def test_album_that_never_settles_stops_without_writing(sync, tmp_path, monkeypatch):
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    waits = shifting_album(monkeypatch, {n: [1000 + n] for n in range(1, 100)})
    with pytest.raises(album.IncompleteAlbum):
        ingest.main()
    assert waits == [1, 2]
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_album_pages_are_read_at_the_same_time(monkeypatch):
    items = list(range(250))
    together = threading.Barrier(2, timeout=5)  # broken, so the read fails, if pages are only asked for in turn

    def post(url, body):
        if body["query"]["recordType"] == "HyperionIndexCountLookup":
            return {"records": [{"fields": {"itemCount": {"value": len(items)}}}]}
        rank = body["query"]["filterBy"][1]["fieldValue"]["value"]
        if 0 < rank < 250:
            together.wait()
        return page(*items[rank : rank + 50])

    monkeypatch.setattr(album, "resolve", lambda token: ("mock", "", {}))
    monkeypatch.setattr(album, "_post", post)
    assets, masters = album.all_records("t")
    assert len(assets) == len(masters) == 250


def test_a_big_batch_refreshes_only_the_links_it_still_needs(sync, monkeypatch):
    """Photos still arriving must not matter here: the album isn't listed again, only the items to do are looked up."""
    clock = iter(range(0, 10**6, 400))  # each look at the clock is 400 s on, so links expire on every second item
    monkeypatch.setattr(ingest, "time", Mock(monotonic=lambda: next(clock), sleep=time.sleep))
    asked, used = [], []

    def lookup(token, names):
        asked.append(names)
        found = {n: {"recordName": n, "fields": {"fresh": True}} for n in names}
        return found | {names[-1]: {"recordName": names[-1], "serverErrorCode": "NOT_FOUND"}}

    def photo(master, asset=None):
        used.append((master["recordName"], "fresh" in master["fields"]))
        return master["recordName"].encode(), Image.new("RGB", (20, 20))

    monkeypatch.setattr(album, "lookup", lookup)
    monkeypatch.setattr(ingest, "photo", photo)
    monkeypatch.setattr(r2, "put", Mock())
    sync(24, page(*range(24)), page())
    assert asked == [["21", "22", "23"], ["23"]]
    assert used == [("20", False), ("21", True), ("22", True), ("23", False)]  # an item not found keeps what it had


def test_complete_listing_allows_a_small_removal(sync):
    first = page(*range(10))
    first["records"][0]["fields"]["isHidden"] = {"value": 1}
    sync(19, first, page(*range(10, 20)), page())
    assert [p["id"] for p in photolist.load()] == sorted(str(i) for i in range(1, 20))
    assert live.load() == {}


def test_count_changed_during_pagination(sync, monkeypatch):
    counts = iter([19, 20])
    monkeypatch.setattr(album, "_count", lambda *args: next(counts))
    with pytest.raises(RuntimeError, match="Incomplete album"):
        sync(19, page(*range(1, 20)), page())
    assert len(photolist.load()) == 20


@pytest.mark.parametrize(("total", "removed"), [(20, 2), (200, 10)])
def test_bulk_removals_require_the_exact_count(sync, monkeypatch, total, removed):
    photolist.save([{"id": str(i)} for i in range(total)])
    monkeypatch.setenv("CONFIRM_REMOVALS", "3")
    with pytest.raises(SystemExit, match=f"{removed} removals"):
        sync(total - removed, page(*range(removed, total)), page())
    assert len(photolist.load()) == total
    monkeypatch.setenv("CONFIRM_REMOVALS", str(removed))
    sync(total - removed, page(*range(removed, total)), page())
    assert len(photolist.load()) == total - removed


def test_partial_upload_saves_successes_and_retries_only_missing_items(sync, monkeypatch):
    put = Mock(side_effect=[TimeoutError(), None, None])
    monkeypatch.setattr(r2, "put", put)
    with pytest.raises(SystemExit) as err:
        sync(22, page(*range(22)), page())
    assert err.value.code == 3
    assert {p["id"] for p in photolist.load()} == {str(i) for i in range(22)} - {"20"}
    sync(22, page(*range(22)), page())
    assert len(photolist.load()) == 22
    assert put.call_count == 3
    assert put.call_args_list[0].args[1] == put.call_args_list[2].args[1]


def test_failed_clip_recovers_on_unchanged_album_without_reuploading_still(sync, monkeypatch):
    batch = page(*range(21))
    batch["records"][-1]["fields"]["resOriginalVidComplRes"] = {}
    put = Mock()
    clip = Mock(side_effect=[TimeoutError(), "recovered"])
    monkeypatch.setattr(r2, "put", put)
    monkeypatch.setattr(r2, "get", lambda key: b"still")
    monkeypatch.setattr(live, "clip", clip)
    with pytest.raises(SystemExit) as err:
        sync(21, batch, page())
    assert err.value.code == 3
    assert len(photolist.load()) == 21
    assert "20" not in live.load()
    sync(21, batch, page())
    sync(21, batch, page())
    assert live.load() == {"0": "clip", "20": "recovered"}
    assert clip.call_count == 2
    assert clip.call_args.args[1] == b"still"
    put.assert_called_once()


def test_an_album_edit_replaces_the_still_and_clip(sync, monkeypatch):
    """A new Live Photo key frame (or crop) lives on the asset record; the master never changes."""
    monkeypatch.setattr(
        ingest, "photo", lambda m, a=None: (ingest.edit_mark(a).encode() or b"orig", Image.new("RGB", (20, 20)))
    )
    put = Mock()
    clip = Mock(return_value="new-clip")
    monkeypatch.setattr(r2, "put", put)
    monkeypatch.setattr(live, "clip", clip)
    batch = page(*range(20))
    sync(20, batch, page())
    put.assert_not_called()
    before = {p["id"]: p for p in photolist.load()}["0"]
    asset, master = batch["records"][0], batch["records"][1]
    asset["fields"] |= {"resJPEGMedFingerprint": {"value": "edit1"}, "resVidComplRes": {}}
    master["fields"]["resOriginalVidComplRes"] = {}
    sync(20, batch, page())
    after = {p["id"]: p for p in photolist.load()}["0"]
    assert after["ed"] == "edit1"
    assert after["p"] != before.get("p") and after["v"] == after["p"][:8]
    assert put.call_count == 1
    assert clip.call_args.args[2] is asset
    assert live.load()["0"] == "new-clip"
    sync(20, batch, page())  # unchanged edit: nothing redone
    assert put.call_count == 1


def recipe(*edits, packed=True):
    raw = json.dumps({"adjustments": list(edits)}).encode()
    if packed:
        c = zlib.compressobj(wbits=-15)
        raw = c.compress(raw) + c.flush()
    return {"adjustmentSimpleDataEnc": {"value": base64.b64encode(raw).decode()}}


KEY_FRAME = {"identifier": "LivePhotoKeyFrame", "settings": {"time": {"value": 1475, "timescale": 600}}}


def test_a_new_key_frame_icloud_has_no_still_of_is_cut_from_the_clip(monkeypatch):
    png = io.BytesIO()
    Image.new("RGB", (30, 40), "red").save(png, "PNG")
    asked = []
    monkeypatch.setattr(live, "frame", lambda src, t: asked.append(round(t, 3)) or png.getvalue())
    monkeypatch.setattr(ingest, "_get", lambda url, timeout=0: url.encode())
    clip = {"value": {"downloadURL": "clip"}}
    master = {"fields": {"resOriginalVidComplRes": clip, "resJPEGMedRes": {"value": {"downloadURL": "still"}}}}
    for packed in (True, False):
        asset = {"fields": recipe({"identifier": "SemanticStyle", "settings": {}}, KEY_FRAME, packed=packed)}
        assert ingest.edit_mark(asset) == "keyframe 2.458"
        assert ingest.photo(master, asset)[1].size == (30, 40)
    assert asked == [2.458, 2.458]
    asset["fields"] |= {"resJPEGMedFingerprint": {"value": "real"}}  # iCloud's own still arrives: it takes over
    assert ingest.edit_mark(asset) == "real"
    assert ingest.chosen_frame(master, asset) is None


def test_an_edit_icloud_has_only_as_a_full_size_heic_is_used(monkeypatch):
    heic = io.BytesIO()
    Image.new("RGB", (64, 80), "red").save(heic, "HEIF")
    monkeypatch.setattr(ingest, "_get", lambda url, timeout=0: {"full": heic.getvalue()}[url])
    res = {"value": {"downloadURL": "full"}}
    asset = {"fields": recipe(KEY_FRAME) | {"resJPEGFullFingerprint": {"value": "e"}, "resJPEGFullRes": res}}
    master = {"fields": {"resJPEGMedRes": {"value": {"downloadURL": "original"}}, "resOriginalVidComplRes": {}}}
    assert ingest.edit_mark(asset) == "e"
    assert ingest.photo(master, asset)[1].size == (64, 80)


def test_a_replaced_clip_leaves_no_record_behind(sync, monkeypatch):
    """The prune keeps every key named under familymap/, so a leftover would keep the old clip in R2 for good."""
    monkeypatch.setattr(r2, "put", Mock())
    live.save_fit({"clip": [1.0, 0.0, 0.0], "old": [1.0, 0.0, 0.0]})
    ingest.HQ.write_text('["gone"]')
    ingest.V1080.write_text('["gone"]')
    sync(20, page(*range(20)), page())
    assert live.load_fit() == {"clip": [1.0, 0.0, 0.0]}
    assert ingest.HQ.read_text() == ingest.V1080.read_text() == "[]"


@pytest.mark.parametrize(
    "fields",
    [
        {},
        recipe({"identifier": "Crop", "settings": {}}),
        recipe(KEY_FRAME | {"enabled": False}),
        {"adjustmentSimpleDataEnc": {"value": base64.b64encode(b"not a recipe").decode()}},
    ],
)
def test_other_edits_have_no_key_frame(fields):
    assert live.key_frame({"fields": fields}) is None
    assert ingest.edit_mark({"fields": fields}) == ""


def test_the_newest_copy_of_a_master_wins(sync, monkeypatch):
    monkeypatch.setattr(r2, "put", Mock())
    monkeypatch.setattr(live, "clip", Mock(return_value="c"))
    batch = page(*range(20))
    copy = {"recordType": "CPLAsset", "recordName": "a0-edit", "fields": dict(batch["records"][0]["fields"])}
    copy["fields"] |= {"addedDate": {"value": 2}, "resJPEGMedFingerprint": {"value": "edit"}}
    batch["records"][0]["fields"]["addedDate"] = {"value": 1}
    batch["records"].insert(2, copy)
    sync(21, batch, page())
    assert {p["id"]: p for p in photolist.load()}["0"]["ed"] == "edit"


@pytest.mark.parametrize(("minutes", "waits"), [(5, True), (90, False), (None, False)])
def test_an_item_icloud_is_still_preparing_waits_and_does_not_fail(sync, tmp_path, monkeypatch, capsys, minutes, waits):
    batch = page(*range(22))
    if minutes is not None:
        batch["records"][-1]["created"] = {"timestamp": (time.time() - minutes * 60) * 1000}
    monkeypatch.setattr(r2, "put", Mock())
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    real = ingest.photo

    def photo(master, asset=None):
        if master["recordName"] == "21":
            raise ingest.NotReady("no JPEG rendition")
        return real(master, asset)

    monkeypatch.setattr(ingest, "photo", photo)
    if waits:
        sync(22, batch, page())
    else:
        with pytest.raises(SystemExit) as err:
            sync(22, batch, page())
        assert err.value.code == 3
    assert {p["id"] for p in photolist.load()} == {str(i) for i in range(21)}, "the item is not saved, the others are"
    assert (tmp_path / "out").read_text() == f"waiting={'true' if waits else 'false'}\n"
    assert ("waiting for iCloud 1" in capsys.readouterr().out) is waits


def test_an_item_with_no_files_is_not_ready(tmp_path, monkeypatch):
    with pytest.raises(ingest.NotReady):
        ingest.photo({"fields": {}})
    with pytest.raises(ingest.NotReady):
        ingest.video({"fields": {}}, tmp_path / "v.mp4")


@pytest.mark.parametrize(("edited", "waits"), [(True, True), (False, False)])
def test_only_an_edit_gives_an_old_item_a_new_hour(edited, waits):
    now = time.time() * 1000
    old, recent = {"timestamp": now - 72 * 3600e3}, {"timestamp": now - 120e3}
    fields = {"resJPEGMedFingerprint": {"value": "e1"}} if edited else {}
    asset = {"created": old, "modified": recent, "fields": fields}
    assert ingest.still_processing({"created": old}, asset) is waits
    assert ingest.still_processing({"created": old}, asset | {"created": recent})
