"""Tests for reading and saving Facebook pages, using a made-up page."""

from datetime import datetime, timedelta, timezone

import pytest

from agent.importer import save_listings
from db.storage import Storage
from sample_cars import FACEBOOK_PAGE, KIJIJI_PAGE
from scrapers.pasted import read_page

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=2)


def ad(price, title="2012 Chevrolet equinox", place="Oshawa, ON", earlier=None, km=None):
    lines = [f"{title} in {place}", f"CA${price:,}"]
    lines += [f"CA${earlier:,}"] if earlier else []
    lines += [title, place]
    lines += [km] if km else []
    return "\n".join(lines) + "\n"


@pytest.fixture
def storage():
    with Storage(":memory:") as store:
        yield store


def paste(storage, *ads, now=NOW):
    return save_listings(read_page("Marketplace\n" + "".join(ads)).listings, storage, now=now)


def saved_prices(storage):
    ids = storage.get_recent_ids(max_age_days=14, now=LATER)
    return sorted(storage.get_listing(listing_id).price_cad for listing_id in ids)


def test_reads_cars_and_skips_other_ads():
    page = read_page(FACEBOOK_PAGE)
    assert [(c.year, c.make, c.model, c.price_cad) for c in page.listings] == [
        (2006, "Toyota", "Corolla", 3900),
        (2011, "Dodge", "Grand Caravan", 2700),
        (2011, "Dodge", "Grand Caravan", 3000),
        (2009, "Mazda", "3", 50),
        (2008, "BMW", "X5", 3500),
        (2010, "Ford", None, 5499),
    ]
    assert page.skipped == 2


def test_reads_the_details():
    corolla, van, *_ = read_page(FACEBOOK_PAGE).listings
    assert (corolla.source, corolla.location) == ("Facebook Marketplace", "Toronto, ON")
    assert corolla.mileage_km == 185_000
    assert corolla.url.startswith("https://www.facebook.com/marketplace/")
    assert van.mileage_km is None
    assert "$3,800" in van.description


@pytest.mark.parametrize(
    ("line", "expected"),
    [("185K km", 185_000), ("212,500 km", 212_500), ("97.5K km", 97_500), ("Just listed", None)],
)
def test_km_formats(line, expected):
    assert read_page(ad(3000, km=line)).listings[0].mileage_km == expected


def test_same_page_twice_adds_nothing(storage):
    first = save_listings(read_page(FACEBOOK_PAGE).listings, storage, now=NOW)
    second = save_listings(read_page(FACEBOOK_PAGE).listings, storage, now=LATER)
    assert (first.new, first.seen_before) == (6, 0)
    assert (second.new, second.seen_before, second.price_drops) == (0, 6, 0)


def test_price_drop_on_a_later_page(storage):
    paste(storage, ad(3000))
    assert paste(storage, ad(2500), now=LATER).price_drops == 1
    [listing_id] = storage.get_recent_ids(max_age_days=14, now=LATER)
    assert storage.get_price_drop(listing_id) == 500


def test_two_cars_with_the_same_title_are_not_mixed_up(storage):
    paste(storage, ad(2700), ad(3000))
    # The $3,000 one sold, and the order changed: no invented drop.
    result = paste(storage, ad(2700), now=LATER)
    assert (result.new, result.price_drops) == (0, 0)
    assert saved_prices(storage) == [2700, 3000]


def test_crossed_out_price_shows_which_twin_dropped(storage):
    paste(storage, ad(2700), ad(3000))
    result = paste(storage, ad(2500, earlier=3000), ad(2700), now=LATER)
    assert (result.new, result.price_drops) == (0, 1)
    assert saved_prices(storage) == [2500, 2700]


def test_unclear_twin_is_a_new_car_not_a_price_drop(storage):
    paste(storage, ad(2700), ad(3000))
    result = paste(storage, ad(2000), now=LATER)
    assert (result.new, result.price_drops) == (1, 0)


def test_different_km_means_a_different_car(storage):
    paste(storage, ad(3000, km="185K km"))
    result = paste(storage, ad(2500, km="120K km"), now=LATER)
    assert (result.new, result.price_drops) == (1, 0)


def test_kijiji_pages_still_track_price_drops(storage):
    save_listings(read_page(KIJIJI_PAGE).listings, storage, now=NOW)
    cheaper = read_page(KIJIJI_PAGE.replace("$3,900", "$3,500")).listings
    result = save_listings(cheaper, storage, now=LATER)
    assert (result.new, result.price_drops) == (0, 1)


# --- Links to the exact ad ---


def link(number, text):
    return {"url": f"https://www.facebook.com/marketplace/item/{number}/?ref=search", "text": text}


EQUINOX = "2012 Chevrolet equinoxOshawa, ON"
TWINS = ad(2700, earlier=3800) + ad(3000)
TWIN_LINKS = [link(22, "CA$3,000" + EQUINOX), link(11, "CA$2,700CA$3,800" + EQUINOX)]


def urls(storage):
    ids = storage.get_recent_ids(max_age_days=14, now=LATER)
    return {storage.get_listing(i).price_cad: storage.get_listing(i).url for i in ids}


def test_each_twin_gets_its_own_link():
    cars = read_page(TWINS, TWIN_LINKS).listings
    assert {car.price_cad: car.url for car in cars} == {
        2700: "https://www.facebook.com/marketplace/item/11/",
        3000: "https://www.facebook.com/marketplace/item/22/",
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"url": "https://evil.example/marketplace/item/1/", "text": "CA$3,000" + EQUINOX},
        {"url": "javascript:alert(1)//marketplace/item/1", "text": "CA$3,000" + EQUINOX},
        link(5, "CA$9,000" + EQUINOX),
    ],
)
def test_wrong_links_are_ignored(bad):
    [car] = read_page(ad(3000), [bad]).listings
    assert "/search?" in car.url


def test_pasting_again_adds_links_to_saved_cars_and_keeps_them(storage):
    paste(storage, ad(2700, earlier=3800), ad(3000))
    linked = save_listings(read_page(TWINS, TWIN_LINKS).listings, storage, now=LATER)
    assert (linked.new, linked.price_drops) == (0, 0)
    assert urls(storage)[2700].endswith("/item/11/")
    paste(storage, ad(2700, earlier=3800), ad(3000), now=LATER)  # without links
    assert urls(storage)[2700].endswith("/item/11/")


def test_link_shows_which_twin_dropped(storage):
    save_listings(read_page(TWINS, TWIN_LINKS).listings, storage, now=NOW)
    page = read_page(ad(2000), [link(22, "CA$2,000" + EQUINOX)])
    result = save_listings(page.listings, storage, now=LATER)
    assert (result.new, result.price_drops) == (0, 1)
    assert set(urls(storage)) == {2700, 2000}


def test_a_different_link_is_a_different_car(storage):
    save_listings(read_page(ad(3000), [link(1, "CA$3,000" + EQUINOX)]).listings, storage, now=NOW)
    page = read_page(ad(2500), [link(2, "CA$2,500" + EQUINOX)])
    assert save_listings(page.listings, storage, now=LATER).new == 1


@pytest.mark.parametrize(
    ("title", "is_car"),
    [
        ("2008 Suzuki gsxr", False),
        ("2007 Suzuki boulevardc109r", False),
        ("2008 Harley-Davidson sportster883", False),
        ("2008 Suzuki SX4", True),
        ("2008 Honda accord", True),
    ],
)
def test_motorcycles_are_skipped(title, is_car):
    page = read_page(ad(2000) + ad(5000, title=title))
    assert (len(page.listings), page.skipped) == ((2, 0) if is_car else (1, 1))


# --- Photos ---

PHOTO = "https://scontent-yyz1-1.xx.fbcdn.net/v/t45/1_n.jpg?stp=c0.43&oh=abc&oe=69"


def test_each_twin_gets_its_own_photo(storage):
    links = [{**TWIN_LINKS[0], "image": PHOTO + "22"}, {**TWIN_LINKS[1], "image": PHOTO + "11"}]
    paste(storage, ad(2700, earlier=3800), ad(3000))
    save_listings(read_page(TWINS, links).listings, storage, now=NOW)
    paste(storage, ad(2700, earlier=3800), ad(3000), now=LATER)  # photos are kept
    ids = storage.get_recent_ids(max_age_days=14, now=LATER)
    cars = [storage.get_listing(listing_id) for listing_id in ids]
    assert {car.price_cad: car.image_url for car in cars} == {
        2700: PHOTO + "11",
        3000: PHOTO + "22",
    }


@pytest.mark.parametrize(
    "image",
    ["", "javascript:alert(1)", "https://evil.example/a.jpg", "https://x.fbcdn.net.evil.example/a"],
)
def test_other_pictures_are_ignored(image):
    page = read_page(ad(3000), [{**link(1, "CA$3,000" + EQUINOX), "image": image}])
    assert page.listings[0].image_url is None
