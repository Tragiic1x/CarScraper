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


def test_page_waits_for_a_search(page):
    assert "click Search" in page.info[0].value
    assert not page.dataframe


def test_search_shows_top_deals_and_table(page):
    page.button[0].click().run()
    assert not page.exception
    assert len(page.metric) == 3
    table = page.dataframe[0].value
    assert table["Score"].iloc[0] == table["Score"].max()
    assert table["Price drop"].max() == 600


def test_no_matches_shows_a_message(page):
    page.text_input[0].set_value("Ferrari")
    page.button[0].click().run()
    assert not page.exception
    assert "No matching cars" in page.info[0].value


def test_years_the_wrong_way_round_show_an_error(page):
    page.number_input[0].set_value(2010)
    page.button[0].click().run()
    assert "From year" in page.error[0].value


def test_no_source_shows_an_error(page):
    page.checkbox[0].uncheck()
    page.button[0].click().run()
    assert "at least one source" in page.error[0].value


def test_any_make_works(page):
    page.text_input[0].set_value("")
    page.text_input[1].set_value("")
    page.button[0].click().run()
    assert not page.exception
    assert len(page.dataframe[0].value) > 5
