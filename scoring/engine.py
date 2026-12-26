"""Deterministic deal scoring. No database, network or LLM calls here.

Suggested order: work top to bottom, running `pytest tests/test_engine.py`
after each function.
"""

from __future__ import annotations

from models import Listing, PeerStats, ScoreResult

# Rough estimates, tune freely. Keys are lowercase.
DEFAULT_LIFESPAN_KM = 250_000
LIFESPAN_KM_BY_MAKE = {"toyota": 350_000, "honda": 350_000}


def get_lifespan_km(make: str | None) -> int:
    """Return the expected lifespan for a make, ignoring upper/lower case.

    Unknown or missing makes use DEFAULT_LIFESPAN_KM.
    """

    return LIFESPAN_KM_BY_MAKE.get((make or "").lower(), DEFAULT_LIFESPAN_KM)


def find_red_flags(text: str) -> list[str]:
    """Return codes for serious problems mentioned in the text.

    Codes: "parts_only", "rebuilt_title", "salvage_title", "needs_engine",
    "transmission_slipping", "rust_bucket".

    Negations such as "never rebuilt" must not count.
    """
    raise NotImplementedError


def find_warnings(text: str) -> list[str]:
    """Return codes for minor concerns. Code: "as_is" ("as is" or "as-is")."""
    raise NotImplementedError


def calculate_remaining_km(mileage_km: int, lifespan_km: int) -> int:
    """Return max(lifespan_km - mileage_km, 1)."""

    remaining = lifespan_km - mileage_km

    return max(remaining, 1)


def calculate_cost_per_10k_km(price_cad: int, remaining_km: int) -> float:
    """Return price_cad / (remaining_km / 10000)."""
    cost = price_cad / (remaining_km / 10000)

    return cost


def score_listing(
    listing: Listing,
    *,
    max_km: int | None = None,
    peers: PeerStats | None = None,
) -> ScoreResult:
    """Score one listing from 0 to 100, with reasons and flags.

    - Check both the title and the description for flags.
    - Reject if mileage is over max_km or there is any red flag. A rejected
      listing has deal_score=None and at least one reason.
    - If price or mileage is unknown, don't reject for that: use
      deal_score=None and add a reason.
    - If peers is None, score without the median comparison
      (price_vs_median_pct=None).
    - Past the lifespan, cost per 10k km becomes enormous, so cap its effect.
    """
    raise NotImplementedError
