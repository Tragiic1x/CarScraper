"""Checks that the page loads and searches. Sample cars only, no network."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def page():
    page = AppTest.from_file(APP, default_timeout=30).run()
    assert not page.exception
    return page


@pytest.fixture
def results(page):
    page.button(key="search").click().run()
    assert not page.exception
    return page


def test_page_waits_for_a_search(page):
    assert not page.dataframe


def test_search_shows_the_cars(results):
    assert any("5 cars found" in heading.value for heading in results.subheader)
    table = results.dataframe[0].value
    assert table["Score"].iloc[0] == table["Score"].max()
    assert table["Price drop"].max() == 600


def test_links_match_the_applied_filters(results):
    results.number_input(key="max_price").set_value(4000)
    results.button(key="apply").click().run()
    urls = [link.proto.url for link in results.get("link_button")]
    assert len(urls) == 3
    assert all("4000" in url for url in urls)


def test_filters_apply_and_stay_after_a_new_search(results):
    results.number_input(key="max_price").set_value(4000)
    results.button(key="apply").click().run()
    assert len(results.dataframe[0].value) == 2  # $3,900 and the $1 ad
    results.button(key="search").click().run()
    assert results.number_input(key="max_price").value == 4000
    assert len(results.dataframe[0].value) == 2


def test_no_matches_shows_a_message(results):
    results.selectbox(key="make").select("Subaru")
    results.button(key="search").click().run()
    assert not results.exception
    assert "No matching cars" in results.info[0].value


def test_all_makes(results):
    results.selectbox(key="make").select("All makes")
    results.button(key="search").click().run()
    assert not results.exception
    assert len(results.dataframe[0].value) > 5


def test_years_the_wrong_way_round_show_an_error(results):
    results.number_input(key="min_year").set_value(2010)
    results.button(key="apply").click().run()
    assert "From" in results.error[0].value


def test_no_source_shows_an_error(results):
    results.toggle(key="use_samples").set_value(False)
    results.button(key="apply").click().run()
    assert "at least one source" in results.error[0].value


@pytest.mark.parametrize("sort", ["Lowest price", "Lowest km", "Newest year"])
def test_sort_options_work(results, sort):
    results.selectbox(key="sort").select(sort).run()
    assert not results.exception
