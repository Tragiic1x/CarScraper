"""Builds the HTML for car cards.

Ad text comes from strangers, so everything from a listing must go through
escape() before it is put in the page.
"""

from __future__ import annotations

from base64 import b64encode
from collections.abc import Iterable, Sequence
from functools import lru_cache
from html import escape

from agent.search import Deal
from models import MIN_REAL_PRICE_CAD
from scrapers.facebook import is_ad_url, is_photo_url

WELCOME_CARS = 8  # how many cars the start screen shows

HERO_HTML = (
    '<div class="hero"><h1>Find the best car deals <span>near you</span></h1>'
    "<p>Every car scored on price, mileage and warning signs</p></div>"
)

# (lowest score, label, colour class). Tune freely.
DEAL_LABELS = [
    (65, "Great deal", "great"),
    (50, "Good deal", "good"),
    (35, "Fair deal", "fair"),
    (0, "Weak deal", "weak"),
]


def _wheel(x: int) -> str:
    """Return the drawing of one wheel, centred at x."""
    spokes = "".join(
        f'<path transform="rotate({angle} {x} 178)" fill="url(#rim)" '
        f'd="M{x - 6} 176 L{x - 4} 152 L{x + 4} 152 L{x + 6} 176Z"/>'
        for angle in range(0, 360, 45)
    )
    return (
        f'<circle cx="{x}" cy="178" r="40" fill="#14161b"/>'
        f'<circle cx="{x}" cy="178" r="29" fill="#2b2f38"/>{spokes}'
        f'<circle cx="{x}" cy="178" r="28" fill="none" stroke="url(#rim)" stroke-width="4"/>'
        f'<circle cx="{x}" cy="178" r="7" fill="#e6e9ee"/>'
    )


@lru_cache(maxsize=1)
def car_picture() -> str:
    """Return a drawing of a car as an <img>, used when there is no photo."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 235"><defs>'
        '<linearGradient id="body" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#eef1f5"/><stop offset=".45" stop-color="#b4bcc9"/>'
        '<stop offset=".6" stop-color="#8791a1"/><stop offset="1" stop-color="#4b5362"/>'
        '</linearGradient><linearGradient id="glass" x1="0" y1="0" x2=".5" y2="1">'
        '<stop offset="0" stop-color="#5b6a80"/><stop offset=".5" stop-color="#222a37"/>'
        '<stop offset="1" stop-color="#10141b"/></linearGradient>'
        '<linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#f4f6f8"/><stop offset="1" stop-color="#8a92a0"/>'
        '</linearGradient><radialGradient id="shadow">'
        '<stop offset="0" stop-color="#000" stop-opacity=".45"/>'
        '<stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>'
        '<ellipse cx="320" cy="215" rx="310" ry="18" fill="url(#shadow)"/>'
        '<path fill="#15181e" d="M80 130H570V186H80Z"/>'  # dark wheel wells
        '<path fill="url(#body)" d="M28 158C26 140 34 128 60 122L150 107C200 70 250 52 320 50'
        "C400 48 450 62 505 99L575 109C604 115 614 132 612 158L608 172C606 180 600 184 592 184"
        "L561 184A49 49 0 1 0 463 184L187 184A49 49 0 1 0 89 184L44 184C34 184 29 176 28 158Z"
        '"/>'
        '<path fill="url(#glass)" d="M172 107C212 78 254 63 314 61L314 105Z"/>'
        '<path fill="url(#glass)" d="M324 61C392 60 434 70 480 99L324 105Z"/>'
        '<path stroke="#fff" stroke-opacity=".55" stroke-width="2" fill="none" '
        'd="M62 127C200 112 420 108 596 122"/>'
        '<path stroke="#1d222b" stroke-opacity=".45" stroke-width="2" fill="none" '
        'd="M319 106L322 180M198 110C192 132 194 150 200 180M452 104C462 124 458 140 448 156"/>'
        '<path fill="#e9edf2" d="M282 120h24v5h-24zM418 118h24v5h-24z"/>'
        '<path fill="#5a6271" d="M186 98l20-3 2 12-18 2z"/>'  # mirror
        '<path fill="#fdf6d8" stroke="#6d7686" d="M36 138C46 128 62 124 84 121L74 133Z"/>'
        '<path fill="#b3202a" d="M566 113L598 122C606 128 609 134 609 142L584 130Z"/>'
        f"{_wheel(138)}{_wheel(512)}</svg>"
    )
    data = b64encode(svg.encode()).decode()
    return f'<img alt="" src="data:image/svg+xml;base64,{data}">'


def welcome_html(deals: Sequence[Deal]) -> str:
    """Return the start screen: the user's own cars, or the steps to add some."""
    if not deals:
        steps = [
            ("Search", "Pick a car above, or leave it on all makes."),
            ("Copy", "Open Facebook Marketplace and copy the results page."),
            ("Paste", "Paste it in, and every car is added with its photo."),
        ]
        boxes = "".join(
            f'<div class="step"><b>{number}</b><h3>{title}</h3><p>{text}</p></div>'
            for number, (title, text) in enumerate(steps, start=1)
        )
        return f'<div class="steps">{boxes}</div>'

    with_photos = [deal for deal in deals if _has_photo(deal)]
    drops = sum(bool(deal.price_drop_cad) for deal in deals)
    scored = sum(deal.result.deal_score is not None for deal in deals)
    stats = "".join(
        f"<div><b>{number}</b>{label}</div>"
        for number, label in [(len(deals), "saved cars"), (scored, "scored"), (drops, "price drops")]
    )
    picks = (with_photos or list(deals))[:WELCOME_CARS]
    return f'<div class="stats">{stats}</div><h2 class="picks">From your saved cars</h2>' + (
        cards_html(picks)
    )


def _has_photo(deal: Deal) -> bool:
    url = deal.listing.image_url
    return url is not None and is_photo_url(url)


def deal_label(score: int | None) -> tuple[str, str]:
    """Return the label and colour class for a score."""
    if score is None:
        return "Not scored", "unknown"
    for lowest, label, css_class in DEAL_LABELS:
        if score >= lowest:
            return f"{label} · {score}", css_class
    return "Not scored", "unknown"


def card_html(deal: Deal, rank: int | None = None) -> str:
    """Return one car card. A rank of 1 to 3 adds a "pick" tag."""
    car = deal.listing
    label, css_class = deal_label(deal.result.deal_score)
    if deal.result.rejected:
        label, css_class = "Rejected", "weak"

    tags = []
    if rank is not None:
        tags.append(f'<span class="tag">#{rank} pick</span>')
    if deal.is_new:
        tags.append('<span class="tag new">New</span>')
    if deal.price_drop_cad:
        tags.append(f'<span class="tag drop">Dropped ${deal.price_drop_cad:,}</span>')

    has_price = car.price_cad is not None and car.price_cad >= MIN_REAL_PRICE_CAD
    price = f"${car.price_cad:,}" if has_price else "Ask seller"
    km = f"{car.mileage_km:,} km" if car.mileage_km is not None else "Km unknown"
    reasons = "".join(f"<li>{escape(reason)}</li>" for reason in deal.result.reasons)
    if car.description:
        reasons += f"<li>Ad says: {escape(car.description)}</li>"
    for problem in (car.ad_problems or "").splitlines():
        reasons += f"<li>{escape(problem)}</li>"
    away = f" · under {car.distance_km} km away" if car.distance_km is not None else ""
    # Only real web links are allowed, never "javascript:" ones.
    link = ""
    if car.url.startswith(("https://", "http://")):
        action = "Open ad" if is_ad_url(car.url) else "Search for this car"
        link = (
            f'<a class="open" href="{escape(car.url)}" target="_blank" '
            f'rel="noopener noreferrer">{action}</a>'
        )
    photo = ""
    note = '<span class="nophoto">No photo yet</span>'
    if _has_photo(deal):
        # Covers the drawing, which shows again if the photo stops working. A
        # background, because a broken <img> would show a "?" icon.
        style = escape(f'background-image: url("{car.image_url}")')
        photo = f'<div class="real" style="{style}"></div>'
        note = ""
    return (
        f'<div class="card"><div class="photo">{car_picture()}{note}{photo}'
        f'<div class="tags">{"".join(tags)}</div></div>'
        f"<h3>{escape(car.title)}</h3>"
        f'<div class="meta">{km}</div>'
        f'<div class="meta">{escape(car.location or "Location unknown")}{away}</div>'
        f'<div class="meta">From: {escape(car.source)}</div>'
        f'<div class="row"><span class="deal {css_class}">{label}</span>'
        f'<span class="price">{price}</span></div>'
        f"<details><summary>Why?</summary><ul>{reasons}</ul></details>{link}</div>"
    )


def cards_html(deals: Iterable[Deal], ranks: dict[int, int] | None = None) -> str:
    """Return a grid of cards. Ranks maps id(deal) to its place in the top 3."""
    ranks = ranks or {}
    cards = "".join(card_html(deal, ranks.get(id(deal))) for deal in deals)
    return f'<div class="cards">{cards}</div>'
