"""The web page. Start it with: streamlit run app.py"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from agent.search import SORT_OPTIONS, Deal, SearchOutcome, run_search, sort_deals
from db.storage import Storage
from scrapers.base import SearchQuery
from scrapers.catalog import MODELS_BY_MAKE
from scrapers.links import site_links
from scrapers.sample import SampleAdapter, add_sample_history
from ui.cards import HERO_HTML, cards_html, lineup_html
from ui.theme import CSS

ALL_MAKES, ALL_MODELS = "All makes", "All models"
FILTER_DEFAULTS = {
    "min_year": 2004,
    "max_year": 2008,
    "max_price": 6000,
    "max_km": 250_000,
    "use_samples": True,
}

def search_samples(query: SearchQuery) -> SearchOutcome:
    """Search sample cars in a temporary database, away from real data."""
    with Storage(":memory:") as storage:
        add_sample_history(storage)
        return run_search(query, [SampleAdapter()], storage)


def show_search_bar() -> tuple[str, str, int, bool]:
    """Draw the main search bar. Returns make, model, radius and if clicked."""
    with st.container(key="search_bar"):
        columns = st.columns([3, 3, 3, 2], vertical_alignment="bottom")
        makes = [ALL_MAKES, *MODELS_BY_MAKE]
        make = columns[0].selectbox("Make", makes, index=makes.index("Toyota"), key="make")
        models = [ALL_MODELS, *MODELS_BY_MAKE.get(make, [])]
        model = columns[1].selectbox(
            "Model", models, key=f"model_{make}", disabled=make == ALL_MAKES
        )
        radius = columns[2].selectbox(
            "Distance from Whitby",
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
        with st.expander("Sources"):
            st.toggle("Sample cars", key="use_samples")
        return st.button("Apply filters", type="primary", width="stretch", key="apply")


def update_results(make: str, model: str, radius: int) -> None:
    """Check the filters, run the search and remember the results."""
    state = st.session_state
    state["error"] = None
    if state["min_year"] > state["max_year"]:
        state["error"] = "“From” year must not be later than “To” year."
    elif not state["use_samples"]:
        state["error"] = "Turn on at least one source."
    else:
        query = SearchQuery(
            make=make,
            model=model,
            min_year=state["min_year"],
            max_year=state["max_year"],
            max_price_cad=state["max_price"],
            max_km=state["max_km"],
            radius_km=radius,
        )
        state["query"] = query
        state["outcome"] = search_samples(query)


def show_site_links(query: SearchQuery) -> None:
    """Show buttons that open the same search on the real sites."""
    st.markdown("**See real cars for this search**")
    links = site_links(query)
    for column, link in zip(st.columns(len(links)), links):
        column.link_button(f"Open {link.name}", link.url, width="stretch")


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
            "Why": "; ".join(deal.result.reasons),
            "Source": deal.listing.source,
            "Link": deal.listing.url or None,
        }
        for deal in deals
    ]
    table = pd.DataFrame(rows)
    numbers = ["Score", "Price", "Price drop", "Km", "Cost per 10k km"]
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
            "Link": st.column_config.LinkColumn(display_text="Open ad"),
        },
    )


def show_results(outcome: SearchOutcome) -> None:
    """Show the cars as cards, with a table and rejected cars in other tabs."""
    for error in outcome.errors:
        st.error(error)
    left, right = st.columns([3, 1], vertical_alignment="bottom")
    count = len(outcome.deals)
    left.subheader(f"{count} car{'' if count == 1 else 's'} found")
    sort = right.selectbox("Sort by", SORT_OPTIONS, key="sort")

    cards, table, rejected = st.tabs(["Cards", "Table", f"Rejected ({len(outcome.rejected)})"])
    with cards:
        if outcome.deals:
            scored = [deal for deal in outcome.deals if deal.result.deal_score is not None]
            ranks = {id(deal): place for place, deal in enumerate(scored[:3], start=1)}
            st.html(cards_html(sort_deals(outcome.deals, sort), ranks))
        else:
            st.info("No matching cars. Try a higher price, more km or a wider distance.")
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
    make, model, radius, clicked = show_search_bar()
    if clicked:
        update_results(make, model, radius)

    if "outcome" not in state:
        st.html(lineup_html())
        return

    filters, results = st.columns([1, 3], gap="large")
    with filters:
        if show_filters():
            update_results(make, model, radius)
    with results:
        if state.get("error"):
            st.error(state["error"])
        else:
            show_site_links(state["query"])
            st.caption("⚠️ The cars below are made-up samples for testing, not real ads.")
            show_results(state["outcome"])


main()
