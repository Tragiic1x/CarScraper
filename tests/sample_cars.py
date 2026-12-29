"""Made-up cars and a made-up Kijiji page for tests. None are real ads."""

from datetime import timedelta
from dataclasses import replace

from models import Listing


def _car(number, year, make, model, price, km, distance, description):
    return Listing(
        source="mock",
        source_id=str(number),
        url="",
        title=" ".join(str(part) for part in (year, make, model) if part),
        description=description,
        make=make,
        model=model,
        year=year,
        price_cad=price,
        mileage_km=km,
        location="Toronto",
        distance_km=distance,
    )


SAMPLE_CARS = [
    _car(1, 2006, "Toyota", "Corolla", 3900, 185_000, 0, "One owner, no rust"),
    _car(2, 2007, "Toyota", "Corolla", 4800, 210_000, 8, "Selling as-is"),
    _car(3, 2005, "Toyota", "Corolla", 5500, 160_000, 50, "Certified, clean title"),
    _car(4, 2008, "Toyota", "Corolla", 5900, 240_000, 12, "New brakes and tires"),
    _car(5, 2006, "Toyota", "Corolla", 2200, 190_000, 50, "Rebuilt title, runs great"),
    _car(6, 2006, "Toyota", "Corolla", 1, 200_000, 12, "Message me for price"),
    _car(7, 2004, "Toyota", "Corolla", 2900, 345_000, 120, "Highway km, still going"),
    _car(8, 2006, "Honda", "Civic", 4200, 205_000, 8, "Never rebuilt, winter tires"),
    _car(9, 2008, "Honda", "Civic", 5800, None, 75, "Mileage on request"),
    _car(10, None, "Lexus", "IS 250", 7900, 198_000, 50, "Leather, sunroof"),
]


def save_cars(storage, now, *, new=("4",), old_prices={"1": 4500}):
    """Save the cars as if all but the new ones were first seen a week ago."""
    for car in SAMPLE_CARS:
        if car.source_id not in new:
            price = old_prices.get(car.source_id, car.price_cad)
            storage.upsert_listing(replace(car, price_cad=price), now=now - timedelta(days=7))
        storage.upsert_listing(car, now=now)


KIJIJI_PAGE = """
Skip to main content
Kijiji works with service providers to personalize the listings you see.
Cars & Trucks

$500 - $6K

Results 1 - 9 of 9
Lowest price
Clean car, one owner, no rust...
$3,900
2006 Toyota Corolla CE
185000 km
•
Automatic
•
Gas
Oshawa / Durham Region
•
< 9km
•
5 days ago
5.0

Clean car, one owner, no rust...
$3,900
2006 Toyota Corolla CE
185000 km
•
Automatic
•
Gas
Oshawa / Durham Region
•
< 9km
•
5 days ago

Dealer special, clean title...
$4,522
+taxes
Good price
2005 Toyota Corolla
127,735 km
•
Automatic
Toronto
•
< 30km
•
2 wks ago

CARFAX Report

Hi, I have a 2010 Toyota Corolla. It comes with four winter tires...
$4,350
Winter tire
28000 km
City of Toronto
•
< 28km
•
19 hrs ago

Runs and drives, needs front pads...
$5,000
car for sale
155000 km
Barrie
•
< 97km
•
1 wk ago

2010 XRS, manual...
Please Contact
2010 Corolla XRS
282000 km
Oakville / Halton Region
•
< 90km
•
1 mo ago

I am in search of a 2007, 2008 or 2009 Toyota Camry...
$3,000
WANTED: Toyota Camry
400000 km
Mississauga / Peel Region
•
< 63km
•
1 day ago

(2007 2008 2009 2010 Toyota Corolla Matrix Highlan...
$5,000
Need it Gone? Get Cash Today, Any Condition - AS IS.
300000 km
Muskoka
•
< 126km
•
5 days ago

Snow tires on black rims. The size is 205/...
$585
2022 Toyota Corolla 205/55R16 Winter Tire
25000 km
Hamilton
•
< 95km
•
3 wks ago

Go to page 1
Footer links
Price
From $500.00 to $6,000.00
"""

FACEBOOK_PAGE = """
New notification in settings
Marketplace
Search results
Filters
Price

to

Year

to

Categories
2006 Toyota corolla ce in Toronto, ON
CA$3,900
2006 Toyota corolla ce
Toronto, ON
185K km
2011 Dodge grand caravan in Oshawa, ON
CA$2,700
CA$3,800
2011 Dodge grand caravan
Oshawa, ON
2011 Dodge grand caravan in Oshawa, ON
CA$3,000
CA$3,500
2011 Dodge grand caravan
Oshawa, ON
Just listed
2009 Mazda mazda3 in Ajax, ON
CA$50
CA$900
2009 Mazda mazda3
Ajax, ON
2008 2008 BMW X5 3.0si ! in Oshawa, ON
CA$3,500
2008 2008 BMW X5 3.0si !
Oshawa, ON
2010 Ford in Ajax, ON
CA$5,499
2010 Ford
Ajax, ON
2007 Yamaha snowmobile in Oshawa, ON
CA$3,500
2007 Yamaha snowmobile
Oshawa, ON
Winter tires in Ajax, ON
CA$200
Winter tires
Ajax, ON
"""
