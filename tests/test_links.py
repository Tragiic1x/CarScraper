"""Tests for scrapers/links.py. They only read the addresses, never open them."""

from urllib.parse import parse_qs, urlsplit

import pytest

from scrapers.base import SearchQuery
from scrapers.links import autotrader_link, facebook_link, kijiji_link, site_links

COROLLA = SearchQuery("Toyota", "Corolla", 2004, 2008, 6000, 250_000, 100)


def settings(url):
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


def test_facebook():
    found = settings(facebook_link(COROLLA))
    assert found["query"] == "Toyota Corolla"
    assert found["category_id"] == "546583916084032"  # Vehicles
    assert (found["minYear"], found["maxYear"]) == ("2004", "2008")
    assert (found["minPrice"], found["maxPrice"]) == ("500", "6000")
    assert (found["maxMileage"], found["radius"]) == ("250000", "100")


def test_autotrader():
    url = autotrader_link(COROLLA)
    assert urlsplit(url).path == "/cars/toyota/corolla/reg_on/cit_whitby"
    found = settings(url)
    assert (found["modelyearfrom"], found["modelyearto"]) == ("2004", "2008")
    assert found["offer"] == "U"
    assert (found["priceto"], found["kmto"], found["zipr"]) == ("6000", "250000", "100")


def test_kijiji():
    url = kijiji_link(COROLLA)
    assert urlsplit(url).path == "/b-cars-trucks/ontario/toyota-corolla/k0c174l9004"
    found = settings(url)
    assert (found["price"], found["year"]) == ("500__6000", "2004__2008")
    assert found["kilometers"] == "__250000"


def test_tiny_budget_has_no_lowest_price():
    query = SearchQuery("Toyota", "Corolla", max_price_cad=400)
    assert "minPrice" not in settings(facebook_link(query))
    assert "pricefrom" not in settings(autotrader_link(query))
    assert settings(kijiji_link(query))["price"] == "__400"


def test_any_car():
    assert settings(facebook_link(SearchQuery()))["query"] == "car"
    assert urlsplit(autotrader_link(SearchQuery())).path == "/cars/reg_on/cit_whitby"
    assert urlsplit(kijiji_link(SearchQuery())).path == "/b-cars-trucks/ontario/c174l9004"


@pytest.mark.parametrize("model", ["Santa Fe", "a/b?c=1&d#e"])
def test_links_stay_on_the_right_site(model):
    hosts = [urlsplit(link.url).netloc for link in site_links(SearchQuery("Hyundai", model))]
    assert hosts == ["www.facebook.com", "www.autotrader.ca", "www.kijiji.ca"]
    assert all("None" not in link.url for link in site_links(SearchQuery("Hyundai", model)))
    assert not urlsplit(autotrader_link(SearchQuery("Hyundai", model))).fragment
