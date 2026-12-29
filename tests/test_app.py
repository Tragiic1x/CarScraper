"""Checks that the page loads, searches and reads pasted pages. No network."""

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from db.storage import Storage
import ui.paste_box
from agent import ad_reader, recalls
from sample_cars import FACEBOOK_PAGE, KIJIJI_PAGE, save_cars

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("CAR_DEALS_DB", str(path))
    monkeypatch.setenv("CAR_DEALS_ENV", str(tmp_path / ".env"))
    monkeypatch.setenv("CAR_DEALS_AREA", str(tmp_path / "area.json"))
    return path


@pytest.fixture
def paste(monkeypatch):
    """Paste into the page. The test tool can't press Cmd+V in the real box."""
    waiting = []
    monkeypatch.setattr(ui.paste_box, "paste_box", lambda: waiting.pop() if waiting else None)

    def do_paste(page, text, links=()):
        waiting.append({"text": text, "links": list(links)})
        page.run()
        assert not page.exception

    return do_paste


def search(page):
    page.selectbox(key="make").select("Toyota").run()
    page.selectbox(key="model_Toyota").select("Corolla")
    page.button(key="search").click().run()
    assert not page.exception
    return page


@pytest.fixture
def empty(db_path):
    page = AppTest.from_file(APP, default_timeout=30).run()
    assert not page.exception
    return page


@pytest.fixture
def results(db_path):
    with Storage(db_path) as storage:
        save_cars(storage, datetime.now(timezone.utc))
    return search(AppTest.from_file(APP, default_timeout=30).run())


def test_page_waits_for_a_search(empty):
    assert not empty.dataframe


def test_nothing_saved_yet(empty):
    assert "No saved cars match" in search(empty).info[0].value


def test_pasting_a_page_adds_real_cars(empty, paste):
    page = search(empty)
    paste(page, KIJIJI_PAGE)
    assert "Read 5 cars: 5 new" in page.success[0].value
    assert "2006 Toyota Corolla CE" in list(page.dataframe[0].value["Car"])


def test_pasting_facebook_then_filtering(empty, paste):
    page = empty
    page.button(key="search").click().run()  # all makes
    page.number_input(key="max_year").set_value(2013)
    page.button(key="apply").click().run()
    paste(page, FACEBOOK_PAGE)
    assert "Read 6 cars: 6 new" in page.success[0].value
    assert len(page.dataframe[0].value) == 6
    assert any("don't show their km" in caption.value for caption in page.caption)
    page.selectbox(key="make").select("Dodge").run()
    page.selectbox(key="model_Dodge").select("Grand Caravan")
    page.number_input(key="max_price").set_value(2800)
    page.button(key="search").click().run()
    assert list(page.dataframe[0].value["Price"]) == [2700]


def add_km(page, title, km):
    box = page.selectbox(key="km_car")
    box.select_index(next(i for i, name in enumerate(box.options) if title in name)).run()
    next(box for box in page.number_input if box.label == "Km").set_value(km)
    page.button(key="save_km").click().run()
    assert not page.exception


def test_adding_km_gives_a_score(empty, paste):
    page = search(empty)
    paste(page, FACEBOOK_PAGE.replace("185K km\n", ""))
    assert page.dataframe[0].value["Score"].isna().all()
    add_km(page, "corolla", 185_000)
    assert any("Saved 185,000 km" in message.value for message in page.success)
    assert page.dataframe[0].value["Score"].notna().sum() == 1
    paste(page, FACEBOOK_PAGE.replace("185K km\n", ""))  # pasting again keeps it
    assert 185_000 in list(page.dataframe[0].value["Km"])


def test_km_over_the_limit_is_explained_and_can_be_fixed(empty, paste):
    page = search(empty)
    paste(page, FACEBOOK_PAGE.replace("185K km\n", ""))
    add_km(page, "corolla", 900_000)
    assert "over your 250,000 km limit" in page.warning[0].value
    add_km(page, "corolla", 90_000)
    assert any("out of 100" in message.value for message in page.success)


def test_saving_without_a_car_asks_for_one(results):
    results.button(key="save_km").click().run()
    assert "Choose a car" in results.warning[0].value


def test_real_paste_box_draws(empty):
    search(empty)  # without replacing the box


def test_recall_button(results, monkeypatch):
    def offline(*args, **kwargs):
        raise recalls.requests.ConnectionError

    monkeypatch.setattr(recalls.requests, "get", offline)
    monkeypatch.setattr(recalls, "WAIT_SECONDS", 0)
    results.button(key="check_recalls").click().run()
    assert not results.exception
    assert any("Couldn't reach" in text.value for text in results.markdown)


def test_bad_paste_shows_a_message(empty, paste):
    page = search(empty)
    paste(page, "something else")
    assert "Kijiji" in page.error[0].value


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


def test_all_makes(results):
    results.selectbox(key="make").select("All makes")
    results.button(key="search").click().run()
    assert not results.exception
    assert len(results.dataframe[0].value) > 5


def test_years_the_wrong_way_round_show_an_error(results):
    results.number_input(key="min_year").set_value(2010)
    results.button(key="apply").click().run()
    assert "From" in results.error[0].value


@pytest.mark.parametrize("sort", ["Lowest price", "Lowest km", "Newest year"])
def test_sort_options_work(results, sort):
    results.selectbox(key="sort").select(sort).run()
    assert not results.exception


def test_setting_the_area_changes_the_links(results):
    results.text_input(key="city").set_value("Ottawa")
    results.selectbox(key="province").select("ON")
    results.button(key="save_area").click().run()
    assert not results.exception
    assert results.selectbox(key="radius").label == "Distance from Ottawa"
    assert any("cit_ottawa" in link.proto.url for link in results.get("link_button"))


def test_reading_an_ad_fills_in_the_km_and_rejects_a_rebuilt_car(empty, paste, monkeypatch):
    ad = "Rebuilt title, has 190,000 km. Call 905-555-0199"
    answer = {
        "mileage_quote": "190,000 km",
        "problems": [{"kind": "title", "quote": "Rebuilt title"}],
    }
    monkeypatch.setattr(ad_reader, "_ask", lambda ad, key: answer)
    Path(os.environ["CAR_DEALS_ENV"]).write_text("GROQ_API_KEY=test")
    page = search(empty)
    paste(page, FACEBOOK_PAGE.replace("185K km\n", ""))
    box = page.selectbox(key="km_car")
    box.select_index(next(i for i, name in enumerate(box.options) if "corolla" in name)).run()
    page.text_area[0].set_value(ad)
    page.button(key="read_ad").click().run()
    assert not page.exception
    assert next(box for box in page.number_input if box.label == "Km").value == 190_000
    page.button(key="save_km").click().run()
    assert not page.exception
    assert "rebuilt title" in page.warning[0].value


def test_ad_reader_is_off_without_a_key(results):
    results.selectbox(key="km_car").select_index(0).run()
    assert not results.exception
    assert results.button(key="read_ad").disabled
