"""Tests for db/storage.py. Temporary databases only, no network."""

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from db.storage import Storage
from models import Listing

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=1)

CAR = Listing(
    source="mock",
    source_id="1",
    url="https://example.com/1",
    title="2006 Toyota Corolla",
    description="Runs well",
    make="Toyota",
    model="Corolla",
    year=2006,
    price_cad=4000,
    mileage_km=200_000,
    location="Toronto",
    raw_json='{"id": 1}',
)


@pytest.fixture
def storage(tmp_path):
    with Storage(tmp_path / "test.db") as store:
        yield store


def add_cars(storage, prices, *, now=NOW, prefix="peer", **changes):
    for number, price in enumerate(prices):
        car = replace(CAR, source_id=f"{prefix}-{number}", price_cad=price, **changes)
        storage.upsert_listing(car, now=now)


# --- Saving listings ---


def test_insert_and_read_back(storage):
    assert storage.get_listing(storage.upsert_listing(CAR, now=NOW)) == CAR


def test_unknown_id_returns_none(storage):
    assert storage.get_listing(999) is None
    assert storage.get_price_drop(999) is None


def test_update_does_not_duplicate(storage):
    first_id = storage.upsert_listing(CAR, now=NOW)
    second_id = storage.upsert_listing(replace(CAR, title="New title"), now=LATER)
    assert first_id == second_id
    assert storage.get_listing(first_id).title == "New title"


def test_first_seen_does_not_change_on_repeat_visits(storage):
    listing_id = storage.upsert_listing(CAR, now=NOW)
    storage.upsert_listing(CAR, now=LATER)
    assert storage.get_first_seen(listing_id) == NOW
    assert storage.get_first_seen(999) is None


def test_same_ad_id_on_two_sources_is_two_listings(storage):
    first_id = storage.upsert_listing(CAR, now=NOW)
    second_id = storage.upsert_listing(replace(CAR, source="kijiji"), now=NOW)
    assert first_id != second_id


def test_missing_values_stay_unknown(storage):
    bare = Listing(source="mock", source_id="2", url="u", title="Old car")
    assert storage.get_listing(storage.upsert_listing(bare, now=NOW)) == bare


def test_repeat_visit_keeps_known_details_but_not_price(storage):
    listing_id = storage.upsert_listing(CAR, now=NOW)
    bare = Listing(source="mock", source_id="1", url=CAR.url, title=CAR.title)
    storage.upsert_listing(bare, now=LATER)
    assert storage.get_listing(listing_id) == replace(CAR, price_cad=None)


def test_data_survives_reopening(tmp_path):
    path = tmp_path / "test.db"
    with Storage(path) as store:
        listing_id = store.upsert_listing(CAR, now=NOW)
    with Storage(path) as store:
        assert store.get_listing(listing_id) == CAR


def test_negative_price_is_refused_and_changes_nothing(storage):
    listing_id = storage.upsert_listing(CAR, now=NOW)
    with pytest.raises(sqlite3.IntegrityError):
        storage.upsert_listing(replace(CAR, price_cad=-1), now=LATER)
    assert storage.get_listing(listing_id) == CAR


# --- Price history and drops ---


@pytest.mark.parametrize(
    ("prices", "expected_drop", "expected_history"),
    [
        ([4000], None, [4000]),
        ([4000, 4000], None, [4000]),
        ([4000, 3500], 500, [4000, 3500]),
        ([4000, 3500, 3500], 500, [4000, 3500]),
        ([4000, 4500], None, [4000, 4500]),
        ([4000, 3500, 3800], None, [4000, 3500, 3800]),
        ([4000, None], None, [4000]),
        ([4000, None, 3500], 500, [4000, 3500]),
        ([None, 4000], None, [4000]),
        ([4000, 1], None, [4000, 1]),
        ([4000, 1, 3500], 500, [4000, 1, 3500]),
        ([4000, 1, 4000], None, [4000, 1, 4000]),
    ],
)
def test_price_changes(storage, prices, expected_drop, expected_history):
    for day, price in enumerate(prices):
        listing_id = storage.upsert_listing(
            replace(CAR, price_cad=price), now=NOW + timedelta(days=day)
        )
    assert storage.get_price_drop(listing_id) == expected_drop
    history = storage.get_price_history(listing_id)
    assert [price for _, price in history] == expected_history


# --- Peer medians ---


@pytest.mark.parametrize(
    ("prices", "expected"),
    [([3000, 9000, 4000], 4000), ([3000, 4000, 5000, 9000], 4500)],
)
def test_median(storage, prices, expected):
    add_cars(storage, prices)
    stats = storage.get_peer_stats("Toyota", "Corolla", 2006, now=NOW)
    assert stats.median_price_cad == expected
    assert stats.count == len(prices)


def test_year_window_includes_two_years_but_not_three(storage):
    for year in (2003, 2004, 2006, 2008, 2009):
        add_cars(storage, [4000], prefix=str(year), year=year)
    assert storage.get_peer_stats("Toyota", "Corolla", 2006, now=NOW).count == 3


def test_peers_ignore_case_and_extra_spaces(storage):
    add_cars(storage, [3000, 4000, 5000], make=" TOYOTA ", model="corolla")
    assert storage.get_peer_stats("toyota", " Corolla", 2006, now=NOW).count == 3


def test_other_models_are_not_peers(storage):
    add_cars(storage, [3000, 4000, 5000])
    add_cars(storage, [9000], prefix="camry", model="Camry")
    assert storage.get_peer_stats("Toyota", "Corolla", 2006, now=NOW).count == 3


def test_car_is_not_its_own_peer(storage):
    add_cars(storage, [3000, 4000, 5000])
    own_id = storage.upsert_listing(replace(CAR, price_cad=1000), now=NOW)
    stats = storage.get_peer_stats("Toyota", "Corolla", 2006, exclude_id=own_id, now=NOW)
    assert (stats.median_price_cad, stats.count) == (4000, 3)


def test_old_ads_and_missing_or_placeholder_prices_are_not_peers(storage):
    add_cars(storage, [3000, 4000, 5000])
    add_cars(storage, [None, 0, 1, 99], prefix="no-price")
    add_cars(storage, [9000], prefix="old", now=NOW - timedelta(days=91))
    assert storage.get_peer_stats("Toyota", "Corolla", 2006, now=NOW).count == 3


def test_skipped_ads_are_not_peers(storage):
    add_cars(storage, [3000, 4000, 5000])
    add_cars(storage, [500], prefix="bad-title", title="Rebuilt Corolla")
    add_cars(storage, [500], prefix="bad-text", description="Rebuilt title")
    stats = storage.get_peer_stats(
        "Toyota", "Corolla", 2006, skip_text=lambda text: "Rebuilt" in text, now=NOW
    )
    assert (stats.median_price_cad, stats.count) == (4000, 3)


def test_too_few_peers_returns_none(storage):
    add_cars(storage, [3000, 4000])
    assert storage.get_peer_stats("Toyota", "Corolla", 2006, now=NOW) is None


@pytest.mark.parametrize(
    ("make", "model", "year"),
    [(None, "Corolla", 2006), ("Toyota", None, 2006), ("Toyota", "Corolla", None)],
)
def test_unknown_make_model_or_year_has_no_peers(storage, make, model, year):
    add_cars(storage, [3000, 4000, 5000])
    assert storage.get_peer_stats(make, model, year, now=NOW) is None


def test_database_from_before_photos_keeps_its_cars(tmp_path):
    path = tmp_path / "old.db"
    with Storage(path) as store:
        listing_id = store.upsert_listing(CAR, now=NOW)
    old = sqlite3.connect(path)
    old.execute("ALTER TABLE listings DROP COLUMN image_url")
    old.commit()
    old.close()
    for _ in range(2):  # opening it again must be fine too
        with Storage(path) as store:
            assert store.get_listing(listing_id) == CAR


def test_typed_km_is_kept_when_a_later_page_has_none(storage):
    no_km = replace(CAR, mileage_km=None)
    listing_id = storage.upsert_listing(no_km, now=NOW)
    assert storage.set_mileage("mock", "1", 185_000)
    storage.upsert_listing(no_km, now=LATER)
    assert storage.get_listing(listing_id).mileage_km == 185_000
    assert not storage.set_mileage("mock", "missing", 185_000)


def test_ad_details_are_kept_and_checked_by_peers(storage):
    listing_id = storage.upsert_listing(CAR, now=NOW)
    storage.set_ad_details("mock", "1", "Salvage car", ["Rust: x", "Other: y"])
    storage.upsert_listing(CAR, now=LATER)
    saved = storage.get_listing(listing_id)
    assert (saved.ad_text, saved.ad_problems) == ("Salvage car", "Rust: x\nOther: y")
    add_cars(storage, [3000, 4000])
    peers = {"min_peers": 1, "now": LATER, "skip_text": lambda text: "Salvage" in text}
    assert storage.get_peer_stats("Toyota", "Corolla", 2006, **peers).count == 2
