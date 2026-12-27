"""Made-up cars for trying out the page. None of these are real ads."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from db.storage import Storage
from models import Listing
from scrapers.base import SearchQuery

DISTANCE_FROM_WHITBY_KM = {  # approximate
    "Whitby": 0,
    "Oshawa": 8,
    "Ajax": 12,
    "Toronto": 50,
    "Mississauga": 75,
    "Hamilton": 120,
}


def _car(
    number: int,
    year: int | None,
    make: str,
    model: str,
    price: int | None,
    km: int | None,
    location: str,
    description: str,
) -> Listing:
    return Listing(
        source="sample",
        source_id=str(number),
        url="",
        title=" ".join(str(part) for part in (year, make, model) if part),
        description=description,
        make=make,
        model=model,
        year=year,
        price_cad=price,
        mileage_km=km,
        location=location,
    )


SAMPLE_CARS = [
    _car(1, 2006, "Toyota", "Corolla", 3900, 185_000, "Whitby", "One owner, no rust"),
    _car(2, 2007, "Toyota", "Corolla", 4800, 210_000, "Oshawa", "Selling as-is"),
    _car(3, 2005, "Toyota", "Corolla", 5500, 160_000, "Toronto", "Certified, clean title"),
    _car(4, 2008, "Toyota", "Corolla", 5900, 240_000, "Ajax", "New brakes and tires"),
    _car(5, 2006, "Toyota", "Corolla", 2200, 190_000, "Toronto", "Rebuilt title, runs great"),
    _car(6, 2006, "Toyota", "Corolla", 1, 200_000, "Ajax", "Message me for price"),
    _car(7, 2004, "Toyota", "Corolla", 2900, 345_000, "Hamilton", "Highway km, still going"),
    _car(8, 2006, "Honda", "Civic", 4200, 205_000, "Oshawa", "Never rebuilt, winter tires"),
    _car(9, 2007, "Honda", "Civic", 5200, 175_000, "Whitby", "Two owners"),
    _car(10, 2005, "Honda", "Civic", 3600, 260_000, "Toronto", "As is, small dents"),
    _car(11, 2008, "Honda", "Civic", 5800, None, "Mississauga", "Mileage on request"),
    _car(12, 2006, "Honda", "Civic", 1500, 230_000, "Ajax", "Transmission slipping"),
    _car(13, 2006, "Mazda", "3", 2800, 220_000, "Oshawa", "Total rust bucket"),
    _car(14, 2007, "Mazda", "3", 3400, 195_000, "Whitby", "Drives well"),
    _car(15, None, "Lexus", "IS 250", 7900, 198_000, "Toronto", "Leather, sunroof"),
]

EARLIER_PRICES = {"1": 4500, "8": 4600}  # shows price-drop badges
NEW_CARS = {"4", "9"}  # shows "new" labels


class SampleAdapter:
    """Searches the made-up cars. Works without a network connection."""

    name = "Sample cars"

    def search(self, query: SearchQuery) -> list[Listing]:
        """Return sample cars matching the make, model and radius."""
        make, model = query.make.strip().lower(), query.model.strip().lower()
        return [
            car
            for car in SAMPLE_CARS
            if make in (car.make or "").lower()
            and model in (car.model or "").lower()
            and (
                query.radius_km is None
                or DISTANCE_FROM_WHITBY_KM[car.location or ""] <= query.radius_km
            )
        ]


def add_sample_history(storage: Storage, *, now: datetime | None = None) -> None:
    """Pretend most sample cars were already seen a week ago."""
    week_ago = (now or datetime.now(timezone.utc)) - timedelta(days=7)
    for car in SAMPLE_CARS:
        if car.source_id not in NEW_CARS:
            price = EARLIER_PRICES.get(car.source_id, car.price_cad)
            storage.upsert_listing(replace(car, price_cad=price), now=week_ago)
