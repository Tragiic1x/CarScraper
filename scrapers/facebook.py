"""Reads a Facebook Marketplace results page that the user copied and pasted.

Each car on the page looks like this. The second price (the one crossed out on
the page) and the km line are often missing:

    2012 Chevrolet equinox in Oshawa, ON
    CA$2,700
    CA$3,800
    2012 Chevrolet equinox
    Oshawa, ON
    185K km
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import replace
from urllib.parse import urlencode

from models import Listing
from scrapers.links import FACEBOOK_WHITBY
from scrapers.text import (
    NOT_A_CAR_FOR_SALE,
    YEAR,
    PastedPage,
    check_km,
    find_make_and_model,
    find_year,
)

SOURCE = "Facebook Marketplace"
PRICE = re.compile(r"(?:CA?)?\$ ?([\d,]+)$")
FREE = re.compile(r"free$", re.IGNORECASE)
LOCATION = re.compile(r"[^\d$]+, [A-Z]{2}$")
KM = re.compile(r"([\d,]+(?:\.\d+)?) ?(k)? ?km\b", re.IGNORECASE)
ITEM_URL = re.compile(r"(?:https://(?:www\.|web\.|m\.)?facebook\.com)?/marketplace/item/(\d+)")
PHOTO_URL = re.compile(r"https://[a-z0-9.-]+\.fbcdn\.net/[^\s\"'<>\\()]+$")
NOT_CAR_BRANDS = re.compile(
    r"\b(yamaha|ski-?doo|sea-?doo|can-?am|polaris|arctic cat|kawasaki|harley|ducati|ktm)\b"
    # These brands also make cars, so look for their motorcycles by name.
    r"|\bsuzuki (bandit|gsx|katana|boulevard|v-?strom|hayabusa)"
    r"|\bhonda (cbr|crf|shadow|rebel|gold ?wing|grom)",
    re.IGNORECASE,
)


def is_facebook_page(text: str) -> bool:
    """Return whether the text looks like it was copied from Marketplace."""
    canadian_price = re.search(r"^\s*CA?\$ ?\d", text, re.MULTILINE)
    return canadian_price is not None or "marketplace" in text.lower()


def _read_price(line: str) -> int | None:
    """Return the price, or None if the line isn't one. Free counts as $0."""
    if FREE.match(line):
        return 0
    found = PRICE.match(line)
    return int(found[1].replace(",", "")) if found else None


def _read_km(line: str) -> int | None:
    """Read "185K km" or "185,000 km". None if the line isn't a mileage."""
    found = KM.match(line)
    if not found:
        return None
    return round(float(found[1].replace(",", "")) * (1000 if found[2] else 1))


def _find_ad_url(title: str) -> str:
    """Return a Marketplace search for the title, since copied text has no links."""
    settings = urlencode({"query": title, "exact": "false"})
    return f"https://www.facebook.com/marketplace/{FACEBOOK_WHITBY}/search?{settings}"


def is_ad_url(url: str) -> bool:
    """Return whether the link opens one exact ad, not a search."""
    return ITEM_URL.match(url) is not None


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def is_photo_url(url: str) -> bool:
    """Return whether the address is a photo on Facebook's own picture servers."""
    return PHOTO_URL.match(url) is not None


def _photos_by_link(links: Sequence[dict[str, str]]) -> dict[str, str]:
    """Return {clean ad link: its photo}, ignoring any other pictures."""
    found = {}
    for link in links:
        item, image = ITEM_URL.match(link["url"]), link.get("image", "")
        if item and is_photo_url(image):
            found.setdefault(_clean_ad_url(item[1]), image)
    return found


def _clean_ad_url(number: str) -> str:
    return f"https://www.facebook.com/marketplace/item/{number}/"


def _links_by_text(links: Sequence[dict[str, str]]) -> dict[str, str]:
    """Return {clean ad link: its text without spaces}, ignoring any other links."""
    found = {}
    for link in links:
        item = ITEM_URL.match(link["url"])
        if item:
            url = _clean_ad_url(item[1])
            found[url] = found.get(url, "") + _squash(link["text"])
    return found


def _find_ad_links(ad: Listing, links: dict[str, str]) -> list[str]:
    """Return the links whose text shows this ad's prices, title and town."""
    earlier = json.loads(ad.raw_json or "{}")["earlier_price_cad"]
    price = rf"(\${ad.price_cad:,}|free)" if ad.price_cad == 0 else rf"\${ad.price_cad:,}"
    before = "" if earlier is None else rf"c?a?\${earlier:,}"
    name = re.escape(_squash(f"{ad.title}{ad.location}"))
    return [url for url, text in links.items() if re.search(price + before + name, text)]


def _read_ad(lines: list[str], start: int) -> Listing | None:
    """Read the ad whose price is at lines[start]. None if it isn't a full ad."""
    price = _read_price(lines[start])
    rest = lines[start + 1 : start + 5]
    earlier = _read_price(rest[0]) if rest else None
    if earlier is not None:
        rest = rest[1:]
    if len(rest) < 2 or not LOCATION.match(rest[1]):
        return None

    title, location = rest[0], rest[1]
    listed_km = _read_km(rest[2]) if len(rest) > 2 else None
    make, model = find_make_and_model(title, "")
    # Facebook puts the year first, so trust that one if the title has several.
    first = re.match(YEAR, title)
    year = find_year(first[0] if first else title, "", make, model)
    km, note = check_km(listed_km, year)
    if earlier is not None and earlier > (price or 0):
        note += f"Facebook showed an earlier price of ${earlier:,}."
    # Copied text has no ad number. agent/importer.py finishes this ID, because
    # two different cars can share a title and town.
    identity = hashlib.sha256(f"{title}|{location}".lower().encode()).hexdigest()[:16]
    return Listing(
        source=SOURCE,
        source_id=identity,
        url=_find_ad_url(title),
        title=title,
        description=note.strip(),
        make=make,
        model=model,
        year=year,
        price_cad=price,
        mileage_km=km,
        location=location,
        raw_json=json.dumps({"earlier_price_cad": earlier, "listed_km": listed_km}),
    )


def read_facebook_page(text: str, links: Sequence[dict[str, str]] = ()) -> PastedPage:
    """Find every car in a pasted Marketplace page. The list may be empty.

    links holds the page's ad links as {"url", "text", "image"}, if copied too.
    """
    ad_links, photos = _links_by_text(links), _photos_by_link(links)
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    found: dict[tuple, Listing] = {}  # an ad can repeat while the page scrolls
    skipped = 0
    for start, line in enumerate(lines):
        if _read_price(line) is None:
            continue
        if start and _read_price(lines[start - 1]) is not None:
            continue  # the crossed-out earlier price, not another ad
        ad = _read_ad(lines, start)
        if ad is None:
            continue
        is_car = ad.make is not None or ad.year is not None
        if not is_car or NOT_CAR_BRANDS.search(ad.title) or NOT_A_CAR_FOR_SALE.search(ad.title):
            skipped += 1
        else:
            found[(ad.source_id, ad.price_cad, ad.raw_json)] = ad
    listings: list[Listing] = []
    for ad in found.values():
        urls = _find_ad_links(ad, ad_links)
        # Several links mean several ads that look exactly the same.
        listings += [
            replace(ad, url=url, image_url=photos.get(url)) for url in urls
        ] or [ad]
    return PastedPage(listings, skipped)
