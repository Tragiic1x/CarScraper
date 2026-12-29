"""The web page. Start it with: streamlit run app.py"""

from __future__ import annotations

import os
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from agent.ad_reader import AdFacts, load_key, read_ad
from agent.importer import save_listings
from agent.recalls import look_up_recalls
from agent.search import SHOW_FOR_DAYS, SORT_OPTIONS, Deal, SearchOutcome, find_deals, sort_deals
from area import PROVINCES, Area, load_area, save_area
from db.storage import Storage
from scrapers.base import SearchQuery
from scrapers.catalog import MODELS_BY_MAKE
from scrapers.facebook import is_ad_url
from scrapers.links import site_links
from scrapers.pasted import read_page
from scrapers.text import PasteError
from ui.cards import HERO_HTML, cards_html, deal_label, welcome_html
from ui.paste_box import paste_box
from ui.theme import CSS

# Tests set CAR_DEALS_DB so they never touch the real database.
DB_PATH = os.environ.get("CAR_DEALS_DB") or Path(__file__).parent / "car_deals.db"
ENV_PATH = Path(os.environ.get("CAR_DEALS_ENV") or Path(__file__).parent / ".env")
AREA_PATH = Path(os.environ.get("CAR_DEALS_AREA") or Path(__file__).parent / "my_area.json")
ALL_MAKES, ALL_MODELS = "All makes", "All models"
RECALL_CARS = 5  # how many top cars to check at once
FILTER_DEFAULTS = {
    "min_year": 2004,
    "max_year": 2008,
    "max_price": 6000,
    "max_km": 250_000,
}

def show_area() -> Area:
    """Let the user set their town. Returns the current area."""
    area = load_area(AREA_PATH)
    with st.popover(f"Your area: {area.name}" if area.city else "Set your area"):
        with st.form("area", border=False):
            city = st.text_input("City or town", value=area.city, key="city")
            province = st.selectbox(
                "Province",
                PROVINCES,
                index=PROVINCES.index(area.province) if area.province in PROVINCES else None,
                placeholder="Choose one",
                key="province",
            )
            saved = st.form_submit_button("Save area", type="primary", key="save_area")
        st.caption(
            "Used for the site buttons and kept on this computer. Facebook may use the "
            "location in your account instead, so check it there too."
        )
        if saved and city.strip() and province is None:
            st.warning("Choose a province too.")
        elif saved:
            save_area(AREA_PATH, city, province or "")
            st.rerun()
    return area


def show_search_bar(area: Area) -> tuple[str, str, int, bool]:
    """Draw the main search bar. Returns make, model, radius and if clicked."""
    with st.container(key="search_bar"):
        columns = st.columns([3, 3, 3, 2], vertical_alignment="bottom")
        makes = [ALL_MAKES, *MODELS_BY_MAKE]
        make = columns[0].selectbox("Make", makes, key="make")
        models = [ALL_MODELS, *MODELS_BY_MAKE.get(make, [])]
        model = columns[1].selectbox(
            "Model", models, key=f"model_{make}", disabled=make == ALL_MAKES
        )
        radius = columns[2].selectbox(
            f"Distance from {area.city or 'you'}",
            [10, 25, 50, 100, 250],
            index=3,
            format_func=lambda km: f"{km} km",
            key="radius",
        )
        clicked = columns[3].button("Search", type="primary", width="stretch", key="search")
    return (
        "" if make == ALL_MAKES else make,
        "" if model == ALL_MODELS else model,
        radius,
        clicked,
    )


def show_filters() -> bool:
    """Draw the filter panel. Returns whether Apply was clicked."""
    st.subheader("Filters")
    with st.container(key="filters"):
        with st.expander("Price", expanded=True):
            st.number_input("Max price ($)", 100, 200_000, step=500, key="max_price")
        with st.expander("Years", expanded=True):
            left, right = st.columns(2)
            left.number_input("From", 1980, 2030, key="min_year")
            right.number_input("To", 1980, 2030, key="max_year")
        with st.expander("Mileage", expanded=True):
            st.number_input("Max km", 1000, 1_000_000, step=10_000, key="max_km")
        return st.button("Apply filters", type="primary", width="stretch", key="apply")


def remember_search(make: str, model: str, radius: int) -> None:
    """Check the filters and remember the search."""
    state = st.session_state
    state["error"] = None
    if state["min_year"] > state["max_year"]:
        state["error"] = "“From” year must not be later than “To” year."
    else:
        state["query"] = SearchQuery(
            make=make,
            model=model,
            min_year=state["min_year"],
            max_year=state["max_year"],
            max_price_cad=state["max_price"],
            max_km=state["max_km"],
            radius_km=radius,
        )


def show_site_links(query: SearchQuery, area: Area) -> None:
    """Show buttons that open the same search on the real sites."""
    st.markdown("**See real cars for this search**")
    links = site_links(query, area)
    for column, link in zip(st.columns(len(links)), links):
        column.link_button(f"Open {link.name}", link.url, width="stretch")


def show_paste_box(expanded: bool) -> None:
    """Let the user add every car from a results page they copied."""
    with st.expander("Add cars from a results page", expanded=expanded):
        st.markdown(
            "1. Click **Open Facebook Marketplace** or **Open Kijiji** above. "
            "On Facebook, scroll down to load more cars.\n"
            "2. Press **Cmd+A**, then **Cmd+C** on that page.\n"
            "3. Click the box below and press **Cmd+V**. The cars are added right away."
        )
        pasted = paste_box()
        if pasted is None:
            return
        try:
            page = read_page(pasted["text"], pasted["links"])
        except PasteError as error:
            st.error(str(error))
            return
        with Storage(DB_PATH) as storage:
            saved = save_listings(page.listings, storage)
        linked = sum(is_ad_url(car.url) for car in page.listings)
        st.success(
            f"Read {len(page.listings)} cars: {saved.new} new, {saved.seen_before} seen "
            f"before, {saved.price_drops} with a price drop. {linked} link straight to the ad. Skipped {page.skipped} ads that "
            "weren't cars for sale. Only cars that match your filters show below."
        )


def show_ad_reader(car_id: tuple[str, str]) -> AdFacts | None:
    """Let AI find the km and problems in an ad. Returns what it found, if anything."""
    state, key = st.session_state, load_key(ENV_PATH)
    text = st.text_area(
        "Seller's description (optional)",
        placeholder="Open the ad, copy the description and paste it here",
        key=f"ad_{car_id}",
    )
    if st.button("Read ad with AI", key="read_ad", disabled=not key):
        with st.spinner("Reading the ad..."):
            facts = read_ad(text, key)
        state["ad_facts"] = (car_id, text, facts)
        if facts.mileage_km is not None:
            state[f"km_{car_id}"] = facts.mileage_km  # fills in the box below
    if not key:
        st.caption("To use this, add a free Groq key to the .env file. You can still type the km.")
        return None
    st.caption("Sends the description to Groq, without phone numbers or emails.")
    read_id, read_text, facts = state.get("ad_facts", (None, "", None))
    if facts is None or read_id != car_id or read_text != text:
        return None
    if facts.error:
        st.error(facts.error)
        return None
    if facts.mileage_km is not None:
        lines = [f"Km: {facts.mileage_km:,}, from “{facts.mileage_quote}”"]
    else:
        lines = ["Km: not clear from the ad, so type it below if you know it"]
    lines += facts.problems or ["No problems found, but read the ad yourself too"]
    if facts.ignored:
        lines.append(f"Left out {facts.ignored} answers that weren't really in the ad")
    st.html(f"<b>Check these before saving</b><ul>{''.join(f'<li>{escape(x)}</li>' for x in lines)}</ul>")
    return facts


def show_km_box(outcome: SearchOutcome) -> None:
    """Let the user add a car's km and description, so it can be scored."""
    # Rejected cars are included, so a typo that got a car rejected can be fixed.
    found = [*sort_deals(outcome.deals, "Lowest price"), *outcome.rejected]
    cars = {(deal.listing.source, deal.listing.source_id): deal for deal in found}
    if not cars:
        return

    def name(car_id: tuple[str, str]) -> str:
        car = cars[car_id].listing
        price = "price unknown" if car.price_cad is None else f"${car.price_cad:,}"
        km = "no km yet" if car.mileage_km is None else f"{car.mileage_km:,} km"
        return f"{car.title} · {price} · {car.location or 'location unknown'} · {km}"

    with st.expander("Add a car's details to get its score", expanded=True):
        car_id = st.selectbox(
            "Car", list(cars), index=None, format_func=name,
            placeholder="Choose a car, or type to find it", key="km_car",
        )
        facts = show_ad_reader(car_id) if car_id else None
        left, right = st.columns([3, 2], vertical_alignment="bottom")
        km = left.number_input(
            "Km", 1000, 1_000_000, value=None, step=1000, placeholder="185000",
            key=f"km_{car_id}",  # so each car starts with an empty box
        )
        clicked = right.button("Save details", type="primary", width="stretch", key="save_km")
        if clicked and (car_id is None or (km is None and facts is None)):
            st.warning("Choose a car and type its km first.")
        elif clicked:
            with Storage(DB_PATH) as storage:
                if km is not None:
                    storage.set_mileage(*car_id, km)
                if facts is not None:
                    storage.set_ad_details(*car_id, facts.ad_text, facts.problems)
            st.session_state["km_saved"] = car_id
            st.rerun()  # so the cards below show the new score

        saved = cars.get(st.session_state.pop("km_saved", None))
        if saved is None:
            return
        km = saved.listing.mileage_km
        done = f"Saved {'the details' if km is None else f'{km:,} km'} for the {saved.listing.title}."
        if saved.result.rejected:
            why = next(r for r in saved.result.reasons if r.startswith("Rejected"))
            st.warning(f"{done} {why}.")
        elif saved.result.deal_score is None:
            missing = "its km" if km is None else "a real price"
            st.info(f"{done} It still needs {missing} before it can be scored.")
        else:
            st.success(f"{done} {deal_label(saved.result.deal_score)[0]} out of 100.")


def show_recalls(deals: list[Deal]) -> None:
    """Let the user check the first few cars for safety recalls."""
    cars = [(deal.listing.make, deal.listing.model, deal.listing.year) for deal in deals]
    cars = list(dict.fromkeys(car for car in cars if None not in car))[:RECALL_CARS]
    if not cars:
        return
    with st.expander("Safety recalls for the top cars"):
        checked = st.session_state.setdefault("recalls", {})
        if st.button("Check recalls", key="check_recalls"):
            with st.spinner("Checking recalls..."):
                for car in cars:
                    if car not in checked or checked[car].error:
                        checked[car] = look_up_recalls(*car)
        for car in cars:
            report = checked.get(car)
            if report is None:
                continue
            name = report.searched_as or " ".join(str(part) for part in car)
            if report.error:
                st.markdown(f"**{name}:** {report.error}")
                continue
            st.markdown(f"**{name}:** {len(report.recalls)} recalls issued")
            for recall in report.recalls:
                urgent = "**Do not drive until fixed.** " if recall.do_not_drive else ""
                st.markdown(f"- {urgent}{recall.component} ({recall.campaign})")
        st.caption(
            "US recalls (NHTSA) for that model and year. They may already be fixed, so "
            "check the car's VIN with the maker before buying. Recalls don't change the score."
        )


def show_table(deals: list[Deal]) -> None:
    """Show cars in a table. Clicking a column heading sorts it."""
    rows = [
        {
            "Score": deal.result.deal_score,
            "Car": deal.listing.title,
            "Price": deal.listing.price_cad,
            "Price drop": deal.price_drop_cad,
            "New": "New" if deal.is_new else "",
            "Km": deal.listing.mileage_km,
            "Cost per 10k km": deal.result.cost_per_10k_km,
            "Location": deal.listing.location,
            "Distance": deal.listing.distance_km,
            "Why": "; ".join(deal.result.reasons),
            "Source": deal.listing.source,
            "Link": deal.listing.url or None,
        }
        for deal in deals
    ]
    table = pd.DataFrame(rows)
    numbers = ["Score", "Price", "Price drop", "Km", "Cost per 10k km", "Distance"]
    table[numbers] = table[numbers].apply(pd.to_numeric)  # so sorting uses numbers
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "Score": st.column_config.NumberColumn(format="%d"),
            "Price": st.column_config.NumberColumn(format="$%d"),
            "Price drop": st.column_config.NumberColumn(format="▼ $%d"),
            "Km": st.column_config.NumberColumn(format="localized"),
            "Cost per 10k km": st.column_config.NumberColumn(format="$%.0f"),
            "Distance": st.column_config.NumberColumn(format="< %d km"),
            "Link": st.column_config.LinkColumn(display_text="Open"),
        },
    )


def show_results(outcome: SearchOutcome) -> None:
    """Show the cars as cards, with a table and rejected cars in other tabs."""
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    count = len(outcome.deals)
    left.subheader(f"{count} car{'' if count == 1 else 's'} found")
    sort = right.selectbox("Sort by", SORT_OPTIONS, key="sort")

    no_km = sum(deal.listing.mileage_km is None for deal in outcome.deals)
    if no_km:
        st.caption(
            f"{no_km} of these don't show their km, so they can't be scored and the Max km "
            "filter can't check them. Find the km in the ad or ask the seller, then add it below."
        )
    show_km_box(outcome)
    show_recalls(sort_deals(outcome.deals, sort))

    cards, table, rejected = st.tabs(["Cards", "Table", f"Rejected ({len(outcome.rejected)})"])
    with cards:
        if outcome.deals:
            scored = [deal for deal in outcome.deals if deal.result.deal_score is not None]
            ranks = {id(deal): place for place, deal in enumerate(scored[:3], start=1)}
            st.html(cards_html(sort_deals(outcome.deals, sort), ranks))
        else:
            st.info("No saved cars match. Add a results page, or loosen your filters.")
    with table:
        if outcome.deals:
            show_table(outcome.deals)
    with rejected:
        if outcome.rejected:
            st.html(cards_html(outcome.rejected))
        else:
            st.write("Nothing was rejected.")


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title="Car Deal Hunter", page_icon="🚗", layout="wide")
    st.html(CSS)
    state = st.session_state
    for key, value in FILTER_DEFAULTS.items():
        state[key] = state.get(key, value)  # also keeps values while filters are hidden

    st.html(HERO_HTML)
    make, model, radius, clicked = show_search_bar(load_area(AREA_PATH))
    area = show_area()
    if clicked:
        remember_search(make, model, radius)

    if "query" not in state and not state.get("error"):
        with Storage(DB_PATH) as storage:
            saved = find_deals(SearchQuery(), storage).deals
        st.html(welcome_html(saved))
        return

    filters, results = st.columns([1, 3], gap="large")
    with filters:
        if show_filters():
            remember_search(make, model, radius)
    with results:
        if state.get("error"):
            st.error(state["error"])
            return
        show_site_links(state["query"], area)
        with Storage(DB_PATH) as storage:
            is_empty = not storage.get_recent_ids(max_age_days=SHOW_FOR_DAYS)
        show_paste_box(expanded=is_empty)
        with Storage(DB_PATH) as storage:  # after the paste box, to include new cars
            outcome = find_deals(state["query"], storage)
        show_results(outcome)


main()
