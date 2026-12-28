"""Saves the cars from a pasted page and works out what changed."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime

from db.storage import Storage
from models import Listing
from scrapers.facebook import SOURCE as FACEBOOK
from scrapers.facebook import is_ad_url


@dataclass(frozen=True)
class SaveSummary:
    """What happened when a page was saved."""

    new: int
    seen_before: int
    price_drops: int


def _could_be_same(ad: Listing, car: Listing) -> bool:
    """Return False if the ad links or km show these are different cars."""
    if is_ad_url(ad.url) and is_ad_url(car.url) and ad.url != car.url:
        return False
    return None in (ad.mileage_km, car.mileage_km) or ad.mileage_km == car.mileage_km


def _match_facebook_ads(ads: list[Listing], saved: list[Listing]) -> list[Listing]:
    """Give each ad the ID of the saved car it matches, or a new ID.

    All of these share a title and town, so they may be one car or several.
    When it isn't clear which car changed price, treat the ad as a new car
    instead of inventing a price drop.
    """
    base = ads[0].source_id
    left = {car.source_id: car for car in saved}
    ids: dict[int, str] = {}

    for index, ad in enumerate(ads):  # the ad link is the surest match
        for source_id, car in left.items():
            if is_ad_url(ad.url) and ad.url == car.url:
                ids[index] = source_id
                del left[source_id]
                break

    def claim(earlier_price: bool) -> None:
        for index, ad in enumerate(ads):
            price = ad.price_cad
            if earlier_price:
                price = json.loads(ad.raw_json or "{}").get("earlier_price_cad")
            if index in ids or price is None:
                continue
            for source_id, car in left.items():
                if car.price_cad == price and _could_be_same(ad, car):
                    ids[index] = source_id
                    del left[source_id]
                    break

    claim(earlier_price=False)
    claim(earlier_price=True)
    if len(ads) == len(saved) == 1 and not ids and _could_be_same(ads[0], saved[0]):
        ids[0] = saved[0].source_id

    next_number = max((int(car.source_id.rsplit("-", 1)[1]) for car in saved), default=0) + 1
    for index in range(len(ads)):
        if index not in ids:
            ids[index] = f"{base}-{next_number}"
            next_number += 1

    # Don't lose a saved ad link when a later page was copied without links.
    saved_urls = {car.source_id: car.url for car in saved if is_ad_url(car.url)}
    return [
        replace(
            ad,
            source_id=ids[index],
            url=ad.url if is_ad_url(ad.url) else saved_urls.get(ids[index], ad.url),
        )
        for index, ad in enumerate(ads)
    ]


def save_listings(
    listings: list[Listing], storage: Storage, *, now: datetime | None = None
) -> SaveSummary:
    """Save every car, linking it to the same car from earlier pages."""
    ready: list[Listing] = []
    groups: dict[str, list[Listing]] = defaultdict(list)
    for listing in listings:
        if listing.source == FACEBOOK:
            groups[listing.source_id].append(listing)
        else:
            ready.append(listing)
    for base, ads in groups.items():
        ready += _match_facebook_ads(ads, storage.find_by_source_id(FACEBOOK, f"{base}-"))

    new = drops = 0
    for listing in ready:
        # Kijiji IDs are complete, so this finds at most that one ad.
        before = storage.find_by_source_id(listing.source, listing.source_id, exact=True)
        listing_id = storage.upsert_listing(listing, now=now)
        if not before:
            new += 1
        elif before[0].price_cad != listing.price_cad and storage.get_price_drop(listing_id):
            drops += 1
    return SaveSummary(new=new, seen_before=len(ready) - new, price_drops=drops)
