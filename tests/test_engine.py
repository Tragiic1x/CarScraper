"""Tests for scoring/engine.py. They check behaviour, not exact score weights."""

from dataclasses import replace

import pytest

from models import Listing, PeerStats
from scoring import engine

CAR = Listing(
    source="mock",
    source_id="1",
    url="https://example.com/1",
    title="2006 Toyota Corolla",
    description="Runs and drives well",
    make="Toyota",
    model="Corolla",
    year=2006,
    price_cad=4000,
    mileage_km=200_000,
)
PEERS = PeerStats(median_price_cad=5000.0, count=5)

RED_FLAG_EXAMPLES = [
    ("Selling for parts only", "parts_only"),
    ("PARTS ONLY, no keys", "parts_only"),
    ("Has a rebuilt title", "rebuilt_title"),
    ("Salvage title, runs great", "salvage_title"),
    ("Needs engine, body is good", "needs_engine"),
    ("Transmission slipping in 3rd gear", "transmission_slipping"),
    ("Total rust bucket but it drives", "rust_bucket"),
]


# --- Lifespan and maths ---


@pytest.mark.parametrize("make", ["toyota", "Toyota", "TOYOTA"])
def test_lifespan_ignores_case(make):
    assert engine.get_lifespan_km(make) == engine.LIFESPAN_KM_BY_MAKE["toyota"]


@pytest.mark.parametrize("make", [None, "", "SomeUnknownMake"])
def test_unknown_make_uses_default_lifespan(make):
    assert engine.get_lifespan_km(make) == engine.DEFAULT_LIFESPAN_KM


@pytest.mark.parametrize(
    ("mileage", "lifespan", "expected"),
    [(200_000, 350_000, 150_000), (250_000, 250_000, 1), (400_000, 250_000, 1)],
)
def test_remaining_km(mileage, lifespan, expected):
    assert engine.calculate_remaining_km(mileage, lifespan) == expected


def test_cost_per_10k_km():
    assert engine.calculate_cost_per_10k_km(3000, 150_000) == pytest.approx(200)


# --- Flags ---


@pytest.mark.parametrize(("text", "flag"), RED_FLAG_EXAMPLES)
def test_red_flags_are_found(text, flag):
    assert engine.find_red_flags(text) == [flag]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Clean car, one owner",
        "No rust",
        "Never rebuilt",
        "Never salvage",
        "Not a rust bucket",
        "Transmission not slipping",
        "Doesn't need engine work",
        "Rebuilt transmission last year",
    ],
)
def test_harmless_text_has_no_red_flags(text):
    assert engine.find_red_flags(text) == []


def test_negation_does_not_hide_a_later_problem():
    assert engine.find_red_flags("No rust. Rebuilt title.") == ["rebuilt_title"]


@pytest.mark.parametrize("text", ["Selling as is", "Sold AS-IS", "as-is, no warranty"])
def test_as_is_is_only_a_warning(text):
    assert engine.find_warnings(text) == ["as_is"]
    assert engine.find_red_flags(text) == []


@pytest.mark.parametrize("text", ["Certified and ready to drive", "Has issues with AC"])
def test_clean_text_has_no_warnings(text):
    assert engine.find_warnings(text) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("No rust, rebuilt title", ["rebuilt_title"]),
        ("No rust rebuilt title", ["rebuilt_title"]),
        ("Title is rebuilt", ["rebuilt_title"]),
        ("Needs a new engine", ["needs_engine"]),
        ("Transmission is starting to slip", ["transmission_slipping"]),
        ("Never had a salvage title", []),
        ("No accidents or rebuilt title", []),
        ("Doesn’t need a new engine", []),
        ("Clean title rebuilt engine", []),
        ("Needs engine mount", []),
    ],
)
def test_realistic_ad_wording(text, expected):
    assert engine.find_red_flags(text) == expected


# --- Rejections ---


@pytest.mark.parametrize("field", ["title", "description"])
@pytest.mark.parametrize(("text", "flag"), RED_FLAG_EXAMPLES)
def test_red_flags_reject_the_listing(field, text, flag):
    result = engine.score_listing(replace(CAR, **{field: text}), peers=PEERS)
    assert result.rejected is True
    assert result.deal_score is None
    assert flag in result.flags
    assert result.reasons


def test_mileage_at_the_limit_is_allowed():
    assert engine.score_listing(CAR, max_km=200_000).rejected is False


def test_mileage_over_the_limit_is_rejected():
    result = engine.score_listing(CAR, max_km=199_999)
    assert result.rejected is True
    assert result.deal_score is None
    assert result.reasons


def test_as_is_warns_without_rejecting_or_raising_the_score():
    plain = engine.score_listing(CAR, peers=PEERS)
    as_is = engine.score_listing(replace(CAR, description="Selling as-is"), peers=PEERS)
    assert as_is.rejected is False
    assert "as_is" in as_is.flags
    assert as_is.deal_score <= plain.deal_score


# --- Missing data ---


@pytest.mark.parametrize("field", ["price_cad", "mileage_km"])
def test_missing_price_or_mileage_is_kept_without_a_score(field):
    result = engine.score_listing(
        replace(CAR, **{field: None}), max_km=250_000, peers=PEERS
    )
    assert result.rejected is False
    assert result.deal_score is None
    assert result.cost_per_10k_km is None
    assert result.reasons


@pytest.mark.parametrize("price", [0, 1, 99])
def test_placeholder_price_counts_as_unknown(price):
    result = engine.score_listing(replace(CAR, price_cad=price), peers=PEERS)
    assert result.rejected is False
    assert result.deal_score is None
    assert result.cost_per_10k_km is None
    assert result.price_vs_median_pct is None


def test_missing_year_is_still_scored_without_peers():
    result = engine.score_listing(replace(CAR, year=None))
    assert result.rejected is False
    assert result.deal_score is not None
    assert result.price_vs_median_pct is None


# --- Score ---


def test_result_contains_the_calculated_numbers():
    result = engine.score_listing(CAR, peers=PEERS)
    remaining = engine.LIFESPAN_KM_BY_MAKE["toyota"] - CAR.mileage_km
    assert result.remaining_km == remaining
    assert result.cost_per_10k_km == pytest.approx(4000 / (remaining / 10_000))
    assert result.price_vs_median_pct == pytest.approx(-20.0)
    assert result.reasons


@pytest.mark.parametrize("peers", [None, PEERS])
@pytest.mark.parametrize("mileage", [0, 200_000, 600_000])
@pytest.mark.parametrize("price", [100, 500, 4000, 100_000])
def test_score_is_always_a_whole_number_from_0_to_100(price, mileage, peers):
    car = replace(CAR, price_cad=price, mileage_km=mileage)
    score = engine.score_listing(car, peers=peers).deal_score
    assert isinstance(score, int)
    assert 0 <= score <= 100


def test_cheaper_car_scores_higher():
    cheap = engine.score_listing(replace(CAR, price_cad=3000), peers=PEERS)
    pricey = engine.score_listing(replace(CAR, price_cad=7000), peers=PEERS)
    assert cheap.deal_score > pricey.deal_score


def test_lower_mileage_car_scores_higher():
    low = engine.score_listing(replace(CAR, mileage_km=120_000), peers=PEERS)
    high = engine.score_listing(replace(CAR, mileage_km=300_000), peers=PEERS)
    assert low.deal_score > high.deal_score


def test_same_input_gives_same_result():
    assert engine.score_listing(CAR, peers=PEERS) == engine.score_listing(CAR, peers=PEERS)
