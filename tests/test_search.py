"""Tests for agent/search.py using made-up cars."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from agent.search import SORT_OPTIONS, find_deals, sort_deals
from db.storage import Storage
from sample_cars import SAMPLE_CARS, save_cars
from scrapers.base import SearchQuery

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
COROLLA = SearchQuery(make="toyota", model="corolla", max_km=250_000)


@pytest.fixture
def storage():
    with Storage(":memory:") as store:
        save_cars(store, NOW)
        yield store


def ids(deals):
    return {deal.listing.source_id for deal in deals}


def test_best_score_first_and_unscored_last(storage):
    scores = [deal.result.deal_score for deal in find_deals(COROLLA, storage, now=NOW).deals]
    assert scores[-1] is None  # the $1 ad
    assert scores[:-1] == sorted(scores[:-1], reverse=True)


def test_red_flags_and_high_km_are_rejected(storage):
    outcome = find_deals(COROLLA, storage, now=NOW)
    assert ids(outcome.rejected) == {"5", "7"}
    assert ids(outcome.deals) == {"1", "2", "3", "4", "6"}


def test_filters_keep_unknown_values(storage):
    unknown = replace(
        SAMPLE_CARS[0], source_id="unknown", make=None, model=None, year=None, distance_km=None
    )
    storage.upsert_listing(unknown, now=NOW)
    query = replace(COROLLA, min_year=2006, max_year=2006, max_price_cad=4000, radius_km=10)
    assert ids(find_deals(query, storage, now=NOW).deals) == {"1", "unknown"}


def test_radius(storage):
    query = replace(COROLLA, radius_km=10)
    assert ids(find_deals(query, storage, now=NOW).deals) == {"1", "2"}


def test_over_budget_and_high_km_cars_count_towards_the_median_but_red_flags_do_not(storage):
    best = find_deals(replace(COROLLA, max_price_cad=4000), storage, now=NOW).deals[0]
    assert best.listing.source_id == "1"
    # Peers are 2, 3, 4 and 7 (over the km limit), not 5 (rebuilt title).
    median = (4800 + 5500) / 2
    assert best.result.price_vs_median_pct == pytest.approx((3900 / median - 1) * 100)


@pytest.mark.parametrize(
    ("by", "first", "last"),
    [
        ("Best deal", "1", "6"),
        ("Lowest price", "1", "6"),
        ("Lowest km", "3", "4"),
        ("Newest year", "4", "3"),
    ],
)
def test_sorting_puts_missing_values_last(storage, by, first, last):
    assert by in SORT_OPTIONS
    deals = find_deals(COROLLA, storage, now=NOW).deals
    ordered = [deal.listing.source_id for deal in sort_deals(deals, by)]
    assert (ordered[0], ordered[-1]) == (first, last)


def test_price_drops_and_new_labels(storage):
    deals = find_deals(COROLLA, storage, now=NOW).deals
    drops = {d.listing.source_id: d.price_drop_cad for d in deals if d.price_drop_cad}
    assert drops == {"1": 600}
    assert ids(deal for deal in deals if deal.is_new) == {"4"}


def test_nothing_is_new_on_the_first_day():
    with Storage(":memory:") as storage:
        storage.upsert_listing(SAMPLE_CARS[0], now=NOW)
        assert not find_deals(COROLLA, storage, now=NOW).deals[0].is_new


def test_cars_not_seen_for_two_weeks_disappear(storage):
    assert not find_deals(COROLLA, storage, now=NOW + timedelta(days=15)).deals
