"""Tests for agent/search.py using sample or fake sources, never live sites."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from agent.search import SORT_OPTIONS, run_search, sort_deals
from db.storage import Storage
from scrapers.base import SearchQuery, SourceError
from scrapers.sample import SAMPLE_CARS, SampleAdapter, add_sample_history

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
COROLLA = SearchQuery(make="toyota", model="corolla", max_km=250_000)


class FakeAdapter:
    def __init__(self, listings=(), error=None):
        self.name = "Fake"
        self.listings, self.error = listings, error

    def search(self, query):
        if self.error:
            raise self.error
        return list(self.listings)


@pytest.fixture
def storage():
    with Storage(":memory:") as store:
        yield store


def ids(deals):
    return {deal.listing.source_id for deal in deals}


def test_best_score_first_and_unscored_last(storage):
    deals = run_search(COROLLA, [SampleAdapter()], storage, now=NOW).deals
    scores = [deal.result.deal_score for deal in deals]
    assert scores[-1] is None  # the $1 ad
    assert scores[:-1] == sorted(scores[:-1], reverse=True)


def test_red_flags_and_high_km_are_rejected(storage):
    outcome = run_search(COROLLA, [SampleAdapter()], storage, now=NOW)
    assert ids(outcome.rejected) == {"5", "7"}
    assert ids(outcome.deals) == {"1", "2", "3", "4", "6"}


def test_year_and_price_filters_keep_unknown_values(storage):
    query = SearchQuery(min_year=2006, max_year=2006, max_price_cad=4000)
    outcome = run_search(query, [SampleAdapter()], storage, now=NOW)
    # 6 has a placeholder price. 15 has no year, but costs too much.
    assert ids(outcome.deals) == {"1", "6"}
    no_year = replace(SAMPLE_CARS[0], source_id="no-year", year=None)
    outcome = run_search(query, [FakeAdapter([no_year])], storage, now=NOW)
    assert ids(outcome.deals) == {"no-year"}


def test_cars_over_budget_still_count_towards_the_median(storage):
    query = replace(COROLLA, max_price_cad=4000)
    deals = run_search(query, [SampleAdapter()], storage, now=NOW).deals
    assert deals[0].listing.source_id == "1"
    assert deals[0].result.price_vs_median_pct is not None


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
    deals = run_search(COROLLA, [SampleAdapter()], storage, now=NOW).deals
    ordered = [deal.listing.source_id for deal in sort_deals(deals, by)]
    assert (ordered[0], ordered[-1]) == (first, last)


def test_red_flag_cars_do_not_affect_the_median_but_high_km_cars_do(storage):
    deals = run_search(COROLLA, [SampleAdapter()], storage, now=NOW).deals
    best = next(deal for deal in deals if deal.listing.source_id == "1")
    # Peers are 2, 3, 4 and 7 (over the km limit), not 5 (rebuilt title).
    median = (4800 + 5500) / 2
    assert best.result.price_vs_median_pct == pytest.approx((3900 / median - 1) * 100)


def test_radius(storage):
    query = replace(COROLLA, radius_km=10)
    assert ids(run_search(query, [SampleAdapter()], storage, now=NOW).deals) == {"1", "2"}


@pytest.mark.parametrize("error", [SourceError("blocked us"), ValueError("bug")])
def test_one_broken_source_does_not_stop_the_others(storage, error):
    adapters = [FakeAdapter(error=error), SampleAdapter()]
    outcome = run_search(COROLLA, adapters, storage, now=NOW)
    assert outcome.deals
    assert len(outcome.errors) == 1
    assert outcome.errors[0].startswith("Fake:")


def test_price_drops_and_new_labels(storage):
    add_sample_history(storage, now=NOW)
    deals = run_search(COROLLA, [SampleAdapter()], storage, now=NOW).deals
    assert {d.listing.source_id: d.price_drop_cad for d in deals if d.price_drop_cad} == {
        "1": 600
    }
    assert ids(deal for deal in deals if deal.is_new) == {"4"}


def test_car_stops_being_new_after_a_day(storage):
    run_search(COROLLA, [SampleAdapter()], storage, now=NOW)
    later = NOW + timedelta(hours=25)
    deals = run_search(COROLLA, [SampleAdapter()], storage, now=later).deals
    assert not any(deal.is_new for deal in deals)
