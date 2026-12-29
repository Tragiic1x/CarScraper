"""Where the user lives, saved in a private file on their own computer."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

PROVINCES = ["AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"]


@dataclass(frozen=True)
class Area:
    """The user's area. A blank city means it isn't set, so sites use their own."""

    city: str = ""
    province: str = ""  # two letters, such as "ON"
    # Optional extras that can be added to the file by hand for closer matches.
    facebook_id: str = ""  # the number after /marketplace/ in a Facebook address
    latitude: float | None = None
    longitude: float | None = None

    @property
    def name(self) -> str:
        """Return a name such as "Toronto, ON", or blank if it isn't set."""
        return ", ".join(part for part in (self.city, self.province) if part)


def load_area(path: Path) -> Area:
    """Read the saved area. A missing or damaged file means it isn't set."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        return Area(
            city=str(saved.get("city") or ""),
            province=str(saved.get("province") or ""),
            facebook_id=str(saved.get("facebook_id") or ""),
            latitude=None if saved.get("latitude") is None else float(saved["latitude"]),
            longitude=None if saved.get("longitude") is None else float(saved["longitude"]),
        )
    except (OSError, ValueError, TypeError, AttributeError):
        return Area()


def save_area(path: Path, city: str, province: str) -> Area:
    """Save a new area. The extras are kept only if the town hasn't changed."""
    city = " ".join(city.split())
    province = province if city else ""
    old = load_area(path)
    same = (old.city.lower(), old.province) == (city.lower(), province)
    area = old if same else Area(city=city, province=province)
    path.write_text(json.dumps(asdict(area), indent=2), encoding="utf-8")
    return area
