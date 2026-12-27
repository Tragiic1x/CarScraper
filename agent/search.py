"""Runs a search: collect cars, save them, score them, and sort by deal."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from db.storage import Storage
from models import MIN_REAL_PRICE_CAD, Listing, ScoreResult
from scoring.engine import score_listing
from scrapers.base import SearchQuery, SourceAdapter, SourceError

NEW_FOR = timedelta(hours=24)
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
            listing.make, listing.model, listing.year, exclude_id=listing_id, now=now
        )
        first_seen = storage.get_first_seen(listing_id)
        deal = Deal(
            listing=listing,
            result=score_listing(listing, max_km=query.max_km, peers=peers),
            price_drop_cad=storage.get_price_drop(listing_id),
            is_new=first_seen is not None and now - first_seen < NEW_FOR,
        )
        (rejected if deal.result.rejected else deals).append(deal)

    deals.sort(
        key=lambda deal: -1 if deal.result.deal_score is None else deal.result.deal_score,
        reverse=True,
    )
    return SearchOutcome(deals=deals, rejected=rejected, errors=errors)
