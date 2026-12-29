"""Finds saved cars that match a search, scores them, and sorts by deal."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from db.storage import Storage
from models import MIN_REAL_PRICE_CAD, Listing, ScoreResult
from scoring.engine import find_red_flags, score_listing
from scrapers.base import SearchQuery

NEW_FOR = timedelta(hours=24)
SORT_OPTIONS = ["Best deal", "Lowest price", "Lowest km", "Newest year"]
SHOW_FOR_DAYS = 14  # cars not seen for this long have probably sold


@dataclass(frozen=True)
class Deal:
    """One listing with everything the page needs to show it."""

    listing: Listing
    result: ScoreResult
    price_drop_cad: int | None
    is_new: bool  # first seen in the last 24 hours, but not on the first day of use


@dataclass(frozen=True)
class SearchOutcome:
    """Search results."""

    deals: list[Deal]  # best score first, unscored last
    rejected: list[Deal]


@lru_cache(maxsize=10_000)  # the same ads are checked many times per search
def _has_red_flags(text: str) -> bool:
    """Cars with serious problems are cheap, so they would skew the median."""
    return bool(find_red_flags(text))


def _matches(listing: Listing, query: SearchQuery) -> bool:
    """Check the search settings. Unknown values are kept, never guessed."""
    for wanted, actual in ((query.make, listing.make), (query.model, listing.model)):
        if wanted and actual is not None and wanted.lower() != actual.lower():
            return False
    if None not in (query.radius_km, listing.distance_km):
        if listing.distance_km > query.radius_km:
            return False
    year, price = listing.year, listing.price_cad
    if year is not None:
        if query.min_year is not None and year < query.min_year:
            return False
        if query.max_year is not None and year > query.max_year:
            return False
    if price is None or price < MIN_REAL_PRICE_CAD or query.max_price_cad is None:
        return True
    return price <= query.max_price_cad


def _price_or_last(deal: Deal) -> float:
    """Return the price, or infinity if it is unknown or a placeholder."""
    price = deal.listing.price_cad
    return price if price is not None and price >= MIN_REAL_PRICE_CAD else float("inf")


def sort_deals(deals: Sequence[Deal], by: str) -> list[Deal]:
    """Sort by one of SORT_OPTIONS. Cars missing that value go last, cheapest first."""

    def value(deal: Deal) -> int | None:
        car = deal.listing
        if by == "Lowest price":
            real = car.price_cad is not None and car.price_cad >= MIN_REAL_PRICE_CAD
            return car.price_cad if real else None
        if by == "Lowest km":
            return car.mileage_km
        number = car.year if by == "Newest year" else deal.result.deal_score
        return None if number is None else -number  # biggest first

    known = [deal for deal in deals if value(deal) is not None]
    unknown = [deal for deal in deals if value(deal) is None]
    return sorted(known, key=value) + sorted(unknown, key=_price_or_last)


def find_deals(
    query: SearchQuery, storage: Storage, *, now: datetime | None = None
) -> SearchOutcome:
    """Score every recently saved car that matches the search."""
    now = now or datetime.now(timezone.utc)
    seen: dict[int, datetime | None] = {
        listing_id: storage.get_first_seen(listing_id)
        for listing_id in storage.get_recent_ids(max_age_days=SHOW_FOR_DAYS, now=now)
    }
    # On the first day every car would be "new", so the label would mean nothing.
    first_day = all(first is None or now - first < NEW_FOR for first in seen.values())

    deals: list[Deal] = []
    rejected: list[Deal] = []
    for listing_id, first_seen in seen.items():
        listing = storage.get_listing(listing_id)
        if listing is None or not _matches(listing, query):
            continue
        peers = storage.get_peer_stats(
            listing.make,
            listing.model,
            listing.year,
            exclude_id=listing_id,
            skip_text=_has_red_flags,
            now=now,
        )
        # The full ad is checked for red flags too, if the user added it.
        full = f"{listing.description}\n{listing.ad_text or ''}"
        deal = Deal(
            listing=listing,
            result=score_listing(
                replace(listing, description=full), max_km=query.max_km, peers=peers
            ),
            price_drop_cad=storage.get_price_drop(listing_id),
            is_new=not first_day and first_seen is not None and now - first_seen < NEW_FOR,
        )
        (rejected if deal.result.rejected else deals).append(deal)

    return SearchOutcome(deals=sort_deals(deals, "Best deal"), rejected=rejected)
