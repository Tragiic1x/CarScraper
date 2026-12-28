"""A paste box that keeps the ad links and photos, which a normal text box throws away.

It only reads what the user pastes. It never visits a website.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

HTML = '<textarea rows="3" placeholder="Click here, then press Cmd+V"></textarea>'

CSS = """
textarea { width: 100%; box-sizing: border-box; padding: 0.9rem; font: inherit; resize: none;
           color: var(--st-text-color); background: var(--st-secondary-background-color);
           border: 2px dashed #9aa1ab; border-radius: 0.8rem; }
textarea:focus { outline: none; border-color: var(--st-primary-color); }
"""

# DOMParser only reads the copied page: it runs no scripts and loads no pictures.
# Only the words, ad links and photo addresses are passed on, not the rest of the page.
JS = """
export default function(component) {
    const { setTriggerValue, parentElement } = component;
    const box = parentElement.querySelector("textarea");
    box.placeholder = "Click here, then press Cmd+V";
    box.onpaste = (event) => {
        event.preventDefault();
        const text = event.clipboardData.getData("text/plain");
        const html = event.clipboardData.getData("text/html");
        const page = new DOMParser().parseFromString(html, "text/html");
        const links = [...page.querySelectorAll('a[href*="/marketplace/item/"]')].map(
            (link) => ({
                url: link.getAttribute("href"),
                text: link.textContent,
                image: link.querySelector("img")?.getAttribute("src") ?? "",
            })
        );
        box.placeholder = "Reading the page...";
        setTriggerValue("pasted", { text, links });
        setTimeout(() => { box.placeholder = "Click here, then press Cmd+V"; }, 1500);
    };
}
"""


def paste_box() -> dict[str, Any] | None:
    """Show the box. Returns {"text", "links"} once, right after a paste."""
    component = st.components.v2.component("paste_box", html=HTML, css=CSS, js=JS)
    pasted = component(key="paste_box", on_pasted_change=lambda: None).pasted
    return dict(pasted) if pasted else None
