"""Links that open the same search on each site, in the user's own browser.

The app never loads these pages itself: AutoTrader and Kijiji's terms don't
allow automated access. If a site ignores one of these settings, search there by
hand, copy the address, and update the matching function below.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, urlencode

from scrapers.base import SearchQuery

WHITBY_LAT, WHITBY_LNG = 43.8975, -78.9429
# Copied from a Marketplace address after choosing Whitby and Vehicles there.
FACEBOOK_WHITBY = "105559566144042"
FACEBOOK_VEHICLES = "546583916084032"
SKIP_PARTS_BELOW_CAD = 500  # cheaper ads are mostly parts, tires and rentals


@dataclass(frozen=True)
class SiteLink:
    """A button that opens a search on another site."""

    name: str
    url: str


def _slug(text: str) -> str:
    """Turn "Santa Fe" into "santa-fe" for use in an address."""
    return quote("-".join(text.lower().split()), safe="-")


def _with_settings(address: str, settings: dict[str, object | None]) -> str:
    """Add settings to an address, leaving out the ones that are None."""
    known = {key: value for key, value in settings.items() if value is not None}
    return f"{address}?{urlencode(known)}"


def _between(low: int | None, high: int | None) -> str | None:
    """Write a range the way Kijiji does, such as "2004__2008"."""
    if low is None and high is None:
        return None
    return f"{'' if low is None else low}__{'' if high is None else high}"


def _lowest_price(query: SearchQuery) -> int | None:
    """Return the price to start from, or None if the budget is below it."""
    budget = query.max_price_cad
    if budget is not None and budget <= SKIP_PARTS_BELOW_CAD:
        return None
    return SKIP_PARTS_BELOW_CAD


def facebook_link(query: SearchQuery) -> str:
    """Return a Marketplace search, cheapest first."""
    return _with_settings(
        f"https://www.facebook.com/marketplace/{FACEBOOK_WHITBY}/search",
        {
            "category_id": FACEBOOK_VEHICLES,
            "query": f"{query.make} {query.model}".strip() or "car",
            "minPrice": _lowest_price(query),
            "maxPrice": query.max_price_cad,
            "minYear": query.min_year,
            "maxYear": query.max_year,
            "maxMileage": query.max_km,
            "radius": query.radius_km,
            "sortBy": "price_ascend",
            "exact": "false",
        },
    )


def autotrader_link(query: SearchQuery) -> str:
    """Return an AutoTrader.ca search, cheapest first."""
    parts = [_slug(part) for part in (query.make, query.model) if part.strip()]
    address = "/".join(["https://www.autotrader.ca/cars", *parts, "reg_on", "cit_whitby"])
    return _with_settings(
        address,
        {
            "pricefrom": _lowest_price(query),
            "priceto": query.max_price_cad,
            "modelyearfrom": query.min_year,
            "modelyearto": query.max_year,
            "kmto": query.max_km,
            "zip": "Whitby",
            "zipr": query.radius_km,
            "cy": "CA",
            "atype": "C",  # cars
            "offer": "U",  # used
            "damaged_listing": "exclude",
            "sort": "price",
            "desc": 0,
        },
    )


def kijiji_link(query: SearchQuery) -> str:
    """Return a Kijiji cars and trucks search, cheapest first."""
    words = _slug(f"{query.make} {query.model}")
    # c174 is Cars & Trucks, l9004 is Ontario, and k0 means search by words.
    ending = f"{words}/k0c174l9004" if words else "c174l9004"
    return _with_settings(
        f"https://www.kijiji.ca/b-cars-trucks/ontario/{ending}",
        {
            "price": _between(_lowest_price(query), query.max_price_cad),
            "year": _between(query.min_year, query.max_year),
            "kilometers": _between(None, query.max_km),
            "address": "Whitby, ON",
            "ll": f"{WHITBY_LAT},{WHITBY_LNG}",
            "radius": query.radius_km,
            "sort": "priceAsc",
        },
    )


def site_links(query: SearchQuery) -> list[SiteLink]:
    """Return one link per site for this search."""
    return [
        SiteLink("Facebook Marketplace", facebook_link(query)),
        SiteLink("AutoTrader", autotrader_link(query)),
        SiteLink("Kijiji", kijiji_link(query)),
    ]
