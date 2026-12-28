"""Reads a results page that the user copied and pasted from a site.

Only text the user copied by hand is read. Nothing here visits a website.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from urllib.parse import quote

from models import Listing
from scrapers.facebook import is_facebook_page, read_facebook_page
from scrapers.text import (
    NOT_A_CAR_FOR_SALE,
    PasteError,
    PastedPage,
    check_km,
    find_make_and_model,
    find_year,
)

PRICE = re.compile(r"\$([\d,]+)(?:\.\d\d)?$")
NO_PRICE = re.compile(r"(please contact|free|swap ?/ ?trade)$", re.IGNORECASE)
PRICE_NOTE = re.compile(r"(\+ ?tax(es)?|(great|good|fair|high) price)$", re.IGNORECASE)
KM = re.compile(r"([\d,]+) km$", re.IGNORECASE)
DISTANCE = re.compile(r"< ?(\d+) ?km$", re.IGNORECASE)


def _find_ad_url(title: str) -> str:
    """Return a Kijiji search for the title, since copied text has no links."""
    words = re.findall(r"[a-z0-9]+", title.lower())[:8]
    return f"https://www.kijiji.ca/b-cars-trucks/ontario/{quote('-'.join(words))}/k0c174l9004"


def _read_kijiji_ad(lines: list[str], start: int, end: int) -> Listing | None:
    """Read one ad. lines[start] is its price and lines[start - 1] its text."""
    price = PRICE.match(lines[start])
    description = lines[start - 1] if start else ""
    rest = lines[start + 1 : end]
    notes = ""
    while rest and PRICE_NOTE.match(rest[0]):
        if "tax" in rest.pop(0).lower():
            notes += "Price is plus tax. "
    if not rest:
        return None

    title, details = rest[0], [line for line in rest[1:] if line != "•"]
    place = next((i for i, line in enumerate(details) if DISTANCE.match(line)), None)
    if place is None:
        return None  # every real ad shows how far away it is
    km_text = KM.match(details[0])
    location = details[place - 1] if place and not KM.match(details[place - 1]) else None

    make, model = find_make_and_model(title, description)
    year = find_year(title, description, make, model)
    listed_km = int(km_text[1].replace(",", "")) if km_text else None
    km, km_note = check_km(listed_km, year)
    # The page shows no ad number, so make one from things that rarely change.
    # The price is left out so that price drops can be spotted.
    identity = f"{title}|{listed_km}|{location}".lower()
    return Listing(
        source="Kijiji",
        source_id=hashlib.sha256(identity.encode()).hexdigest()[:16],
        url=_find_ad_url(title),
        title=title,
        description=notes + km_note + description,
        make=make,
        model=model,
        year=year,
        price_cad=int(price[1].replace(",", "")) if price else None,
        mileage_km=km,
        location=location,
        distance_km=int(DISTANCE.match(details[place])[1]),
    )


def read_page(text: str, links: Sequence[dict[str, str]] = ()) -> PastedPage:
    """Find every car in a pasted results page. Raises PasteError if it can't."""
    if not text.strip():
        raise PasteError("The box is empty. Copy a results page and paste it first.")
    if "kijiji" in text.lower() and "ca$" not in text.lower():
        page = _read_kijiji_page(text)
    elif is_facebook_page(text):
        page = read_facebook_page(text, links)
    else:
        raise PasteError("This doesn't look like a Facebook Marketplace or Kijiji page.")
    if not page.listings:
        raise PasteError("No cars found. Copy the whole results page with Cmd+A, then Cmd+C.")
    return page


def _read_kijiji_page(text: str) -> PastedPage:
    """Find every car in a pasted Kijiji page. The list may be empty."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    starts = [i for i, line in enumerate(lines) if PRICE.match(line) or NO_PRICE.match(line)]
    listings: dict[str, Listing] = {}  # by ID, because some ads appear twice
    skipped: set[str] = set()
    for start, end in zip(starts, [*starts[1:], len(lines)]):
        ad = _read_kijiji_ad(lines, start, end)
        if ad is None:
            continue
        if NOT_A_CAR_FOR_SALE.search(f"{ad.title}\n{ad.description}"):
            skipped.add(ad.source_id)
        else:
            listings[ad.source_id] = ad
    return PastedPage(list(listings.values()), len(skipped))
