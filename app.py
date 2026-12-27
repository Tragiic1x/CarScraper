"""The web page. Start it with: streamlit run app.py"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from agent.search import Deal, SearchOutcome, run_search
from db.storage import Storage
from scrapers.base import SearchQuery
from scrapers.sample import SampleAdapter, add_sample_history

COMING_LATER = ["AutoTrader", "Facebook Marketplace", "Dealers", "Kijiji"]


def search_samples(query: SearchQuery, use_samples: bool) -> SearchOutcome:
    """Search sample cars in a temporary database, away from real data."""
    with Storage(":memory:") as storage:
        add_sample_history(storage)
        return run_search(query, [SampleAdapter()] if use_samples else [], storage)


def show_filters() -> tuple[SearchQuery, bool, bool]:
    """Draw the sidebar. Returns the query, whether to use samples, and if clicked."""
    with st.sidebar.form("filters"):
        st.header("Find a car")
        make = st.text_input("Make", "Toyota", help="Leave blank for any make")
        model = st.text_input("Model", "Corolla", help="Leave blank for any model")
        left, right = st.columns(2)
        min_year = left.number_input("From year", 1980, 2030, 2004)
        max_year = right.number_input("To year", 1980, 2030, 2008)
        max_price = st.number_input("Max price ($)", 100, 200_000, 6000, step=500)
        max_km = st.number_input("Max km", 1000, 1_000_000, 250_000, step=10_000)
        radius = st.slider("Distance from Whitby (km)", 5, 200, 100, step=5)
        st.write("**Sources**")
        use_samples = st.checkbox("Sample cars", value=True)
        for name in COMING_LATER:
            st.checkbox(f"{name} (coming later)", disabled=True)
        clicked = st.form_submit_button("Search", type="primary", width="stretch")
    query = SearchQuery(
        make=make,
        model=model,
        min_year=int(min_year),
        max_year=int(max_year),
        max_price_cad=int(max_price),
        max_km=int(max_km),
        radius_km=int(radius),
    )
    return query, use_samples, clicked


def show_top_deals(deals: list[Deal]) -> None:
    """Show up to three of the best scored cars."""
    top = [deal for deal in deals if deal.result.deal_score is not None][:3]
    if not top:
        return
    st.subheader("Top deals")
    for column, deal in zip(st.columns(3), top):
        car = deal.listing
        with column.container(border=True):
            st.markdown(f"**{car.title}**")
            st.metric("Deal score", f"{deal.result.deal_score}/100")
            st.write(f"\\${car.price_cad:,} · {car.mileage_km:,} km · {car.location or 'Unknown'}")
            if deal.is_new:
                st.badge("New", color="blue")
            if deal.price_drop_cad:
                st.badge(f"Price dropped ${deal.price_drop_cad:,}", color="green")
            for reason in deal.result.reasons:
                st.caption("• " + reason.replace("$", "\\$"))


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


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title="Car Deal Hunter", page_icon="🚗", layout="wide")
    st.title("Car Deal Hunter")
    st.warning("These are made-up sample cars for testing. Real listings come next.")

    query, use_samples, clicked = show_filters()
    if clicked:
        st.session_state.pop("outcome", None)
        if (query.min_year or 0) > (query.max_year or 0):
            st.error("“From year” must not be later than “To year”.")
        elif not use_samples:
            st.error("Pick at least one source.")
        else:
            st.session_state["outcome"] = search_samples(query, use_samples)

    outcome: SearchOutcome | None = st.session_state.get("outcome")
    if outcome is None:
        st.info("Choose your filters on the left, then click Search.")
        return

    for error in outcome.errors:
        st.error(error)
    if outcome.deals:
        show_top_deals(outcome.deals)
        st.subheader(f"All matches ({len(outcome.deals)})")
        show_table(outcome.deals)
    else:
        st.info("No matching cars. Try a higher price, more km or a wider distance.")
    if outcome.rejected:
        with st.expander(f"Rejected ({len(outcome.rejected)})"):
            show_table(outcome.rejected)


main()
