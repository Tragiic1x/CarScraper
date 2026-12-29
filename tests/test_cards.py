"""Tests for ui/cards.py, mainly that ad text can't inject code into the page."""

from dataclasses import replace

import pytest

from agent.search import Deal
from scoring.engine import score_listing
from sample_cars import SAMPLE_CARS
from ui.cards import card_html, deal_label, welcome_html


def make_deal(**changes):
    car = replace(SAMPLE_CARS[0], **changes)
    return Deal(car, score_listing(car), price_drop_cad=None, is_new=False)


@pytest.mark.parametrize("field", ["title", "location", "source"])
def test_ad_text_is_escaped(field):
    html = card_html(make_deal(**{field: "<script>alert(1)</script>"}))
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


@pytest.mark.parametrize("url", ["", "javascript:alert(1)"])
def test_unsafe_or_missing_links_are_left_out(url):
    assert "href" not in card_html(make_deal(url=url))


def test_web_links_are_escaped():
    html = card_html(make_deal(url='https://example.com/?a=1&b="><b>'))
    assert 'href="https://example.com/?a=1&amp;b=&quot;&gt;&lt;b&gt;"' in html


def test_missing_and_placeholder_values_are_not_guessed():
    html = card_html(make_deal(price_cad=1, mileage_km=None, location=None))
    assert "Ask seller" in html
    assert "Km unknown" in html
    assert "Location unknown" in html


@pytest.mark.parametrize(
    ("score", "label"),
    [(100, "Great deal · 100"), (50, "Good deal · 50"), (0, "Weak deal · 0"), (None, "Not scored")],
)
def test_deal_labels(score, label):
    assert deal_label(score)[0] == label


def test_photo_is_shown_and_escaped():
    html = card_html(make_deal(image_url="https://a.fbcdn.net/1.jpg?a=1&b=2"))
    assert "url(&quot;https://a.fbcdn.net/1.jpg?a=1&amp;b=2&quot;)" in html
    assert "No photo yet" not in html


@pytest.mark.parametrize("url", [None, "https://evil.example/1.jpg", 'https://a.fbcdn.net/"><b>'])
def test_missing_or_unsafe_photo_uses_the_drawing(url):
    html = card_html(make_deal(image_url=url))
    assert "No photo yet" in html
    assert "evil" not in html and "<b>" not in html


def test_start_screen_shows_cars_with_photos_first():
    plain = make_deal(title="Plain car")
    photo = make_deal(title="Photo car", image_url="https://a.fbcdn.net/1.jpg")
    html = welcome_html([plain, photo])
    assert "<b>2</b>saved cars" in html
    assert "Photo car" in html and "Plain car" not in html
    assert "Plain car" in welcome_html([plain])


def test_start_screen_without_cars_explains_the_steps():
    assert "Paste" in welcome_html([])
