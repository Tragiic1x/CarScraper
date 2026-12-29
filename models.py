"""Data shapes shared by storage, scoring, scrapers and the UI."""

from __future__ import annotations

from dataclasses import dataclass

# Sellers often write $0 or $1 to mean "contact me", so lower prices count as unknown.
MIN_REAL_PRICE_CAD = 100


@dataclass(frozen=True)
class Listing:
    """One used-car ad. None always means "unknown", never a guess."""

    source: str  # the site's name, such as "Kijiji"
    source_id: str  # the site's own ad ID
    url: str
    title: str
    description: str = ""
    make: str | None = None
    model: str | None = None
    year: int | None = None
    price_cad: int | None = None
    mileage_km: int | None = None
    location: str | None = None
    distance_km: int | None = None  # from the user's area
    image_url: str | None = None  # the ad's photo
    ad_text: str | None = None  # the seller's full description, if the user added it
    ad_problems: str | None = None  # problems found in ad_text, one per line
    raw_json: str | None = None  # original scraped data


@dataclass(frozen=True)
class PeerStats:
    """Price summary for similar cars."""

    median_price_cad: float
    count: int


@dataclass(frozen=True)
class ScoreResult:
    """Everything the scoring engine worked out about one listing."""

    rejected: bool
    deal_score: int | None  # 0-100; None if rejected or not scorable
    remaining_km: int | None
    cost_per_10k_km: float | None
    price_vs_median_pct: float | None  # -20.0 means 20% below the median
    reasons: list[str]  # readable explanations
    flags: list[str]  # codes such as "as_is" or "rebuilt_title"
