"""Listing (frame section 3): seek tokens as the pilot's seek.py, page times drawn with random.Random(20261216) uniform
over the window, pages read in draw order, crates counted once, and the prefilter on listing data only."""
import datetime as dt
import random

from crates_fakes import listed
from crates_backtest import frame, listing
from crates_backtest import rules_v2 as R


def utc(*a):
    return dt.datetime(*a, tzinfo=dt.timezone.utc)


def test_seek_tokens_match_the_pilots_own_page_tokens():
    # Tokens copied from the pilot's request log (pages it read on 2026-12-15).
    assert listing.seek_token(utc(2026, 9, 26, 23, 29, 35).timestamp()) == "WzE3OTA0NjUzNzUwMDAwMDAsMjE0NzQ4MzY0N10"
    assert listing.seek_token(utc(2026, 9, 20, 12).timestamp()) == "WzE3ODk5MDU2MDAwMDAwMDAsMjE0NzQ4MzY0N10"
    assert listing.decode_seek("WzE3OTA0NjUzNzUwMDAwMDAsMjE0NzQ4MzY0N10") == [1790465375000000, 2147483647]


def test_seek_token_keeps_microseconds_and_strips_padding():
    tok = listing.seek_token(1790465375.123456)
    assert "=" not in tok and listing.decode_seek(tok)[0] == 1790465375123456


def test_the_seed_is_the_builds_not_the_pilots():
    assert frame.SEED == 20261216


def test_page_times_are_uniform_over_the_window_from_one_seeded_stream():
    lo, hi = listing.window_bounds(R.CORE_WINDOW)
    assert (lo, hi) == (utc(2026, 9, 17).timestamp(), utc(2026, 10, 15).timestamp())
    rng = random.Random(20261216)
    expect = [rng.uniform(lo, hi) for _ in range(5)]
    draws = listing.Draws()
    assert [draws.get(i).t for i in range(1, 6)] == expect
    assert all(d.phase == "core" and lo <= d.t < hi for d in map(draws.get, range(1, 121)))


def test_draws_after_the_core_pages_come_from_the_same_stream_over_the_extended_window():
    draws = listing.Draws(core_pages=3)
    rng = random.Random(frame.SEED)
    clo, chi = listing.window_bounds(R.CORE_WINDOW)
    elo, ehi = listing.window_bounds(R.EXTENDED_WINDOW)
    expect = [rng.uniform(clo, chi) for _ in range(3)] + [rng.uniform(elo, ehi) for _ in range(2)]
    got = [draws.get(i) for i in (5, 4, 3, 2, 1)][::-1]           # any access order gives the same draws
    assert [d.t for d in got] == expect
    assert [d.phase for d in got] == ["core"] * 3 + ["extension"] * 2


def test_a_draw_names_its_page_url_and_time():
    d = listing.Draws().get(1)
    assert d.url == frame.LISTING_URL.format(token=d.token)
    assert d.url.startswith("https://crates.io/api/v1/crates?sort=new&per_page=100&seek=")
    assert d.iso.endswith("Z") and listing.decode_seek(d.token) == [round(d.t * 1_000_000), 2147483647]


def test_crates_already_seen_on_an_earlier_page_are_counted_once_and_prefiltered_on_listing_data():
    pages = listing.Pages()
    a = listed("widget", "2026-09-20T00:00:00Z")
    b = listed("other-core", "2026-09-20T00:01:00Z")
    c = listed("loose", "2026-09-20T00:02:00Z", repo="")
    new1 = pages.add(1, [a, b, c])
    new2 = pages.add(2, [dict(a, downloads=9), listed("Widget2", "2026-09-21T00:00:00Z")])
    assert [x.name for x in new1] == ["widget", "other-core", "loose"]
    assert [x.name for x in new2] == ["Widget2"]
    assert pages.crates["widget"].page == 1 and pages.crates["widget"].downloads == 0
    assert [x.name for x in pages.prefiltered()] == ["widget", "Widget2"]
