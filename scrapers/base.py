"""What every car source must provide."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from models import Listing


@dataclass(frozen=True)
class SearchQuery:
    """What the user is looking for. None or blank text means "any"."""

    make: str = ""
    model: str = ""
    min_year: int | None = None
    max_year: int | None = None
    max_price_cad: int | None = None
    max_km: int | None = None
    radius_km: int | None = None  # distance from Whitby


class SourceError(Exception):
    """A source could not be searched, for example because it blocked us."""


class SourceAdapter(Protocol):
    """A place to search for cars. Real sites and sample cars both fit this shape."""

    name: str

    def search(self, query: SearchQuery) -> list[Listing]:
        """Return listings for the make, model and radius.

        Don't filter by price or year: other cars are needed for the median.
        Raise SourceError if the source is blocked or unavailable.
        """
        ...
