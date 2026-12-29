"""What the user is looking for."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchQuery:
    """Search settings. None or blank text means "any"."""

    make: str = ""
    model: str = ""
    min_year: int | None = None
    max_year: int | None = None
    max_price_cad: int | None = None
    max_km: int | None = None
    radius_km: int | None = None  # distance from the user's area
