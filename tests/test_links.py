"""Tests for scrapers/links.py. They only read the addresses, never open them."""

from urllib.parse import parse_qs, urlsplit

import pytest

from area import Area
from scrapers.base import SearchQuery
from scrapers.links import autotrader_link, facebook_link, kijiji_link, site_links

TORONTO = Area("Toronto", "ON", "12345", 43.65, -79.38)
COROLLA = SearchQuery("Toyota", "Corolla", 2004, 2008, 6000, 250_000, 100)


def settings(url):
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


def test_facebook():
    found = settings(facebook_link(COROLLA, TORONTO))
    assert found["query"] == "Toyota Corolla"
    assert found["category_id"] == "546583916084032"  # Vehicles
    assert (found["minYear"], found["maxYear"]) == ("2004", "2008")
    assert (found["minPrice"], found["maxPrice"]) == ("500", "6000")
    assert (found["maxMileage"], found["radius"]) == ("250000", "100")


def test_autotrader():
    url = autotrader_link(COROLLA, TORONTO)
    assert urlsplit(url).path == "/cars/toyota/corolla/reg_on/cit_toronto"
    found = settings(url)
    assert (found["modelyearfrom"], found["modelyearto"]) == ("2004", "2008")
    assert found["offer"] == "U"
    assert (found["priceto"], found["kmto"], found["zipr"]) == ("6000", "250000", "100")


def test_kijiji():
    url = kijiji_link(COROLLA, TORONTO)
    assert urlsplit(url).path == "/b-cars-trucks/ontario/toyota-corolla/k0c174l9004"
    found = settings(url)
    assert (found["price"], found["year"]) == ("500__6000", "2004__2008")
    assert found["kilometers"] == "__250000"


def test_tiny_budget_has_no_lowest_price():
    query = SearchQuery("Toyota", "Corolla", max_price_cad=400)
    assert "minPrice" not in settings(facebook_link(query, TORONTO))
    assert "pricefrom" not in settings(autotrader_link(query, TORONTO))
    assert settings(kijiji_link(query, TORONTO))["price"] == "__400"


def test_any_car():
    assert settings(facebook_link(SearchQuery(), TORONTO))["query"] == "car"
    assert urlsplit(autotrader_link(SearchQuery(), TORONTO)).path == "/cars/reg_on/cit_toronto"
    assert urlsplit(kijiji_link(SearchQuery(), TORONTO)).path == "/b-cars-trucks/ontario/c174l9004"


@pytest.mark.parametrize("model", ["Santa Fe", "a/b?c=1&d#e"])
def test_links_stay_on_the_right_site(model):
    hosts = [urlsplit(link.url).netloc for link in site_links(SearchQuery("Hyundai", model))]
    assert hosts == ["www.facebook.com", "www.autotrader.ca", "www.kijiji.ca"]
    assert all("None" not in link.url for link in site_links(SearchQuery("Hyundai", model)))
    assert not urlsplit(autotrader_link(SearchQuery("Hyundai", model), TORONTO)).fragment


def test_each_site_uses_the_area():
    assert urlsplit(facebook_link(COROLLA, TORONTO)).path == "/marketplace/12345/search"
    assert settings(autotrader_link(COROLLA, TORONTO))["zip"] == "Toronto"
    found = settings(kijiji_link(COROLLA, TORONTO))
    assert (found["address"], found["ll"]) == ("Toronto, ON", "43.65,-79.38")


def test_other_provinces_and_towns_with_spaces():
    area = Area("Red Deer", "AB")
    assert urlsplit(autotrader_link(COROLLA, area)).path.endswith("/reg_ab/cit_red-deer")
    assert urlsplit(kijiji_link(COROLLA, area)).path.endswith("/canada/toyota-corolla/k0c174l0")


def test_no_area_leaves_the_place_out():
    assert urlsplit(facebook_link(COROLLA, Area())).path == "/marketplace/search"
    assert urlsplit(autotrader_link(COROLLA, Area())).path == "/cars/toyota/corolla"
    assert not {"zip", "zipr"} & set(settings(autotrader_link(COROLLA, Area())))
    assert not {"address", "ll", "radius"} & set(settings(kijiji_link(COROLLA, Area())))
