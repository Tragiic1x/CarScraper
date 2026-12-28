"""Builds the HTML for car cards.

Ad text comes from strangers, so everything from a listing must go through
escape() before it is put in the page.
"""

from __future__ import annotations

from base64 import b64encode
from collections.abc import Iterable
from html import escape

from agent.search import Deal
from models import MIN_REAL_PRICE_CAD
from scrapers.facebook import is_ad_url, is_photo_url

CAR_BLUE = "#7f9fd8"  # matches the page. It is a drawing, not the real car

HERO_HTML = (
    '<div class="hero"><h1>Find the best car deals near Whitby</h1>'
    "<p>Every car scored on price, mileage and warning signs</p></div>"
)

# (lowest score, label, colour class). Tune freely.
DEAL_LABELS = [
    (65, "Great deal", "great"),
    (50, "Good deal", "good"),
    (35, "Fair deal", "fair"),
    (0, "Weak deal", "weak"),
]


def car_picture() -> str:
    """Return a drawing of a car as an <img>, used when there is no photo."""
    wheel = (
        '<circle cx="{x}" cy="112" r="21" fill="#1b1f2a"/>'
        '<circle cx="{x}" cy="112" r="12" fill="#cfd5df"/>'
        '<circle cx="{x}" cy="112" r="4" fill="#1b1f2a"/>'
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 145">'
        '<ellipse cx="160" cy="133" rx="145" ry="7" fill="#000" opacity=".18"/>'
        f'<path fill="{CAR_BLUE}" d="M14 108 Q8 78 34 70 L84 60 Q114 22 152 20 L196 20 '
        'Q236 22 262 58 L292 66 Q310 74 306 108 Q304 114 296 114 L24 114 Q15 114 14 108Z"/>'
        '<path fill="#26304a" d="M99 60 Q122 31 152 30 L166 30 L166 60Z"/>'
        '<path fill="#26304a" d="M174 30 L195 30 Q224 31 244 60 L174 60Z"/>'
        '<path stroke="#000" stroke-opacity=".2" stroke-width="2" d="M170 62V108"/>'
        '<rect x="180" y="72" width="20" height="4" rx="2" fill="#fff" opacity=".6"/>'
        '<path fill="#fff4c2" d="M20 82 L42 76 L40 86 L18 90Z"/>'
        '<path fill="#a3180f" d="M288 72 L302 78 L304 90 L290 86Z"/>'
        f"{wheel.format(x=76)}{wheel.format(x=246)}</svg>"
    )
    data = b64encode(svg.encode()).decode()
    return f'<img alt="" src="data:image/svg+xml;base64,{data}">'


def lineup_html() -> str:
    """Return a row of cars, shown before the first search."""
    return f'<div class="lineup">{car_picture() * 3}</div>'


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
    if car.image_url and is_photo_url(car.image_url):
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
