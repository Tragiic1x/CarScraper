"""Runs a search: collect cars, save them, score them, and sort by deal."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from db.storage import Storage
from models import MIN_REAL_PRICE_CAD, Listing, ScoreResult
from scoring.engine import find_red_flags, score_listing
from scrapers.base import SearchQuery, SourceAdapter, SourceError

NEW_FOR = timedelta(hours=24)
SORT_OPTIONS = ["Best deal", "Lowest price", "Lowest km", "Newest year"]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Deal:
    """One listing with everything the page needs to show it."""

    listing: Listing
    result: ScoreResult
    price_drop_cad: int | None
    is_new: bool  # first seen within the last 24 hours


@dataclass(frozen=True)
class SearchOutcome:
    """Search results. A failed source adds an error but never stops the rest."""

    deals: list[Deal]  # best score first, unscored last
    rejected: list[Deal]
    errors: list[str]


@lru_cache(maxsize=10_000)  # the same ads are checked many times per search
def _has_red_flags(text: str) -> bool:
    """Cars with serious problems are cheap, so they would skew the median."""
    return bool(find_red_flags(text))


def _matches(listing: Listing, query: SearchQuery) -> bool:
    """Check year and price. Unknown values are kept, never guessed."""
    year, price = listing.year, listing.price_cad
    if year is not None:
        if query.min_year is not None and year < query.min_year:
            return False
        if query.max_year is not None and year > query.max_year:
            return False
    if price is None or price < MIN_REAL_PRICE_CAD or query.max_price_cad is None:
        return True
    return price <= query.max_price_cad


def sort_deals(deals: Sequence[Deal], by: str) -> list[Deal]:
    """Sort by one of SORT_OPTIONS. Cars missing that value go last."""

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
    return sorted(known, key=value) + unknown


def run_search(
    query: SearchQuery,
    adapters: Sequence[SourceAdapter],
    storage: Storage,
    *,
    now: datetime | None = None,
) -> SearchOutcome:
    """Search every source and return scored results."""
    now = now or datetime.now(timezone.utc)
    errors: list[str] = []
    listing_ids: dict[int, None] = {}  # a dict keeps order and drops repeats

    # Save everything first, so each car can be compared with all the others.
    for adapter in adapters:
        try:
            for listing in adapter.search(query):
                listing_ids[storage.upsert_listing(listing, now=now)] = None
        except SourceError as error:
            errors.append(f"{adapter.name}: {error}")
        except Exception:  # one broken source must never crash the search
            logger.exception("%s failed", adapter.name)
            errors.append(f"{adapter.name}: something went wrong, so it was skipped")

    deals: list[Deal] = []
    rejected: list[Deal] = []
    for listing_id in listing_ids:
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
        first_seen = storage.get_first_seen(listing_id)
        deal = Deal(
            listing=listing,
            result=score_listing(listing, max_km=query.max_km, peers=peers),
            price_drop_cad=storage.get_price_drop(listing_id),
            is_new=first_seen is not None and now - first_seen < NEW_FOR,
        )
        (rejected if deal.result.rejected else deals).append(deal)

    return SearchOutcome(deals=sort_deals(deals, "Best deal"), rejected=rejected, errors=errors)
