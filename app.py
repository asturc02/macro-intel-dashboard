"""Macro Intelligence Dashboard — modular 3-tab entry point.

Composes the page from the ``data_engine`` (data) and ``views`` (UI) packages
into three top-level tabs — Executive Overview, Carry & FX Analytics, and Country
Deep-Dive — each folding in the full feature set (regime map, calendar, data
health, spread z-scores, CFTC positioning, time-series explorer, US leading
indicators). The previous flat implementation is retained as ``app_legacy.py``
for reference and is no longer run.

Run locally:  streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from data_engine import build_snapshot, warm_cache
from views import carry_fx, country, executive
from views.chrome import render_footer, render_hero, render_menu

st.set_page_config(
    page_title="Macro Intelligence Dashboard",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Theme is injected after set_page_config (Streamlit requires that ordering).
from views.theme import inject_theme  # noqa: E402

inject_theme()


def main() -> None:
    """Compose the page: top menu, hero, three tabs, and footer."""
    _, menu_col = st.columns([6, 1])
    with menu_col:
        api_key = render_menu()

    render_hero()

    if not api_key:
        st.info(
            "**Add a free FRED API key to begin.** Get one in ~30s at "
            "[fredaccount.stlouisfed.org/apikeys](https://fredaccount.stlouisfed.org/apikeys) "
            "and paste it into the top **☰ Menu**. It powers all macro series "
            "(FX needs no key)."
        )
        st.stop()

    with st.spinner("Pulling macro snapshot from FRED…"):
        warm_cache(api_key)
        snap = build_snapshot(api_key)

    tab_exec, tab_carry, tab_country = st.tabs(
        ["📋 Executive Overview", "💱 Carry & FX Analytics", "🌍 Country Deep-Dive"]
    )
    with tab_exec:
        executive.render(snap, api_key)
    with tab_carry:
        carry_fx.render(snap, api_key)
    with tab_country:
        country.render(snap, api_key)

    render_footer()


if __name__ == "__main__":
    main()
