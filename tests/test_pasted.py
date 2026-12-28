"""Tests for scrapers/pasted.py, using a made-up page."""

import pytest

from sample_cars import KIJIJI_PAGE
from scrapers.pasted import read_page
from scrapers.text import PasteError, find_make_and_model, find_year


@pytest.fixture
def cars():
    return {car.title: car for car in read_page(KIJIJI_PAGE).listings}


def test_finds_each_car_once_and_skips_other_ads(cars):
    assert set(cars) == {
        "2006 Toyota Corolla CE",
        "2005 Toyota Corolla",
        "Winter tire",
        "car for sale",
        "2010 Corolla XRS",
    }
    assert read_page(KIJIJI_PAGE).skipped == 3


def test_reads_the_details(cars):
    car = cars["2006 Toyota Corolla CE"]
    assert (car.make, car.model, car.year) == ("Toyota", "Corolla", 2006)
    assert (car.price_cad, car.mileage_km) == (3900, 185_000)
    assert (car.location, car.distance_km) == ("Oshawa / Durham Region", 9)
    assert car.source == "Kijiji"
    assert car.url.startswith("https://www.kijiji.ca/")


def test_price_notes_are_not_the_title(cars):
    car = cars["2005 Toyota Corolla"]
    assert (car.price_cad, car.mileage_km) == (4522, 127_735)
    assert "plus tax" in car.description


def test_vague_title_uses_the_description_and_typo_km_is_unknown(cars):
    car = cars["Winter tire"]
    assert (car.make, car.model, car.year) == ("Toyota", "Corolla", 2010)
    assert car.mileage_km is None
    assert "28,000 km" in car.description


def test_unclear_details_stay_unknown(cars):
    car = cars["car for sale"]
    assert (car.make, car.model, car.year) == (None, None, None)
    assert cars["2010 Corolla XRS"].price_cad is None


def test_id_ignores_price_so_price_drops_are_found(cars):
    cheaper = read_page(KIJIJI_PAGE.replace("$3,900", "$3,500")).listings[0]
    assert cheaper.price_cad == 3500
    assert cheaper.source_id == cars["2006 Toyota Corolla CE"].source_id


@pytest.mark.parametrize("text", ["", "   ", "Some other website $3,900", "Kijiji is empty"])
def test_unreadable_text_explains_why(text):
    with pytest.raises(PasteError):
        read_page(text)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("2010 Mazda3 GS", ("Mazda", "3")),
        ("Mazda with 3 keys", ("Mazda", None)),
        ("Honda CRV", ("Honda", "CR-V")),
        ("Ford F150", ("Ford", "F-150")),
        ("2005 Mercedes Benz C230", ("Mercedes-Benz", None)),
        ("Chevy Cobalt", ("Chevrolet", "Cobalt")),
        ("97 corolla safetied", ("Toyota", "Corolla")),
        ("2010 Dodge grand caravan", ("Dodge", "Grand Caravan")),
        ("2012 Chrysler town & country", ("Chrysler", "Town & Country")),
        ("2010 Dodge ram 1500", ("Dodge", "Ram 1500")),
        ("2009 GMC 1500 club coupe", ("GMC", None)),
        ("2008 MINI cooper", ("MINI", "Cooper")),
        ("Clean mini van", (None, None)),
        ("Low km sedan", (None, None)),
    ],
)
def test_make_and_model(title, expected):
    assert find_make_and_model(title, "") == expected


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("2004 Toyota Corolla", "2003 Toyota Corolla", 2004),
        ("Safe Civic", "Certified Honda Civic 2008 in good shape", 2008),
        ("Corolla", "New brakes in 2023", None),
        ("Corolla 2005 or 2006", "", None),
        ("97 corolla", "", None),
    ],
)
def test_year(title, description, expected):
    make, model = find_make_and_model(title, description)
    assert find_year(title, description, make, model) == expected
