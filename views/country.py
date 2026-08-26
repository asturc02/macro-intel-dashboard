"""Tab 3 — Country Deep-Dive.

A per-economy drill-down: current-value tiles plus themed sub-panels for rates &
prices, the yield curve, and growth/external. Coverage is honest — the rates and
labour history resolve for every economy, the full par curve only for the US, and
the deeper component/maturity/external panels are stubbed until their (mostly
US-only, mostly FRED) series are wired into the data engine.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import utils
from data_engine import explorer_series, get_series, metric_series
from views import leading, timeseries
from views.chrome import window_control
from views.theme import style_fig


# --- current-value tiles ----------------------------------------------------
def _tiles(code: str, snap: pd.DataFrame) -> None:
    """Render the two-row grid of current-value tiles."""
    row = snap.loc[code]
    r1 = st.columns(4)
    r1[0].metric("Policy rate", utils.fmt(row["Policy %"], "%"))
    r1[1].metric("CPI YoY", utils.fmt(row["CPI YoY %"], "%"))
    r1[2].metric("Real rate", utils.fmt(row["Real Rate %"], "%"))
    r1[3].metric("Stance", row["Stance"])
    r2 = st.columns(4)
    r2[0].metric("GDP (annualized)", utils.fmt(row["GDP %"], "%"))
    r2[1].metric("Unemployment", utils.fmt(row["Unemp %"], "%"))
    r2[2].metric("10Y yield", utils.fmt(row["10Y %"], "%"))
    r2[3].metric("10Y vs US", utils.fmt_signed(row["10Y vs US"], " pp"))


def _area(s: pd.Series, title: str, height: int = 280) -> go.Figure:
    """A single accent-filled area line, themed."""
    fig = go.Figure(go.Scatter(
        x=s.index, y=s.values, mode="lines",
        line=dict(color=config.COLOR_ACCENT, width=2),
        fill="tozeroy", fillcolor="rgba(31,133,121,0.08)",
    ))
    fig.update_layout(title=title, xaxis_title="Date", yaxis_title="")
    return style_fig(fig, height)


# --- sub-panel: rates, prices & labour --------------------------------------
def _panel_rates(code: str, api_key: str) -> None:
    """2×2 policy / CPI / unemployment / 10Y history + headline-vs-core CPI."""
    c = config.COUNTRY_BY_CODE[code]
    window_years = window_control(f"cd_window_{code}", default="5Y")
    start = utils.window_start(window_years)

    charts = [
        ("policy_rate", "Policy rate (%)"),
        ("cpi_yoy", "CPI YoY (%)"),
        ("unemployment", "Unemployment (%)"),
        ("y10", "10Y yield (%)"),
    ]
    grid = st.columns(2)
    for i, (metric, label) in enumerate(charts):
        with grid[i % 2]:
            s = metric_series(c, metric, api_key, start)
            if s.empty:
                st.info(f"{label}: no free data for {c.name}.")
                continue
            # Stable, position-based key (NOT per-country): lets Streamlit update
            # the figure in place when the country changes, instead of unmounting
            # and remounting the Plotly component — which leaves it stale inside a
            # tab. Unique within a single render, so no duplicate-key clash.
            st.plotly_chart(_area(s, label), use_container_width=True,
                            key=f"cd_rates_{metric}")

    # Headline vs core CPI where a core series exists for this economy.
    core = explorer_series(c, "core_cpi", api_key, start)
    headline = metric_series(c, "cpi_yoy", api_key, start)
    if not core.empty and not headline.empty:
        st.markdown("###### Headline vs core CPI (YoY)")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=headline.index, y=headline.values,
                                 name="Headline", line=dict(color=config.COLOR_ACCENT, width=2)))
        fig.add_trace(go.Scatter(x=core.index, y=core.values,
                                 name="Core", line=dict(color=config.COLOR_HAWK, width=2, dash="dash")))
        if c.inflation_target:
            fig.add_hline(y=c.inflation_target, line_color=config.COLOR_NEUTRAL,
                          line_width=1, line_dash="dot")
        fig.update_layout(title="Headline vs core CPI (YoY, %)",
                          xaxis_title="Date", yaxis_title="%")
        st.plotly_chart(style_fig(fig, 320), use_container_width=True,
                        key="cd_rates_corecpi")


# --- sub-panel: yield curve -------------------------------------------------
def _panel_curve(code: str, api_key: str) -> None:
    """US par curve (now vs 6/12m ago) + 10Y-2Y history; 10Y history elsewhere."""
    c = config.COUNTRY_BY_CODE[code]
    if code == config.BASE_COUNTRY:
        mats, now, m6, m12 = [], [], [], []
        for label in config.US_CURVE_ORDER:
            s = get_series(config.US_CURVE[label], api_key, None)
            if s.empty:
                continue
            mats.append(label)
            now.append(float(s.iloc[-1]))
            last = s.index[-1]
            s6 = s[s.index <= last - pd.DateOffset(months=6)]
            s12 = s[s.index <= last - pd.DateOffset(months=12)]
            m6.append(float(s6.iloc[-1]) if not s6.empty else None)
            m12.append(float(s12.iloc[-1]) if not s12.empty else None)
        if mats:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=mats, y=m12, name="12m ago",
                                     line=dict(color=config.COLOR_NEUTRAL, dash="dot")))
            fig.add_trace(go.Scatter(x=mats, y=m6, name="6m ago",
                                     line=dict(color=config.COLOR_DOVE, dash="dash")))
            fig.add_trace(go.Scatter(x=mats, y=now, name="Now",
                                     line=dict(color=config.COLOR_ACCENT, width=3),
                                     mode="lines+markers"))
            fig.update_layout(title="US Treasury par curve — now vs 6 & 12 months ago",
                              xaxis_title="Maturity", yaxis_title="Yield (%)")
            st.plotly_chart(style_fig(fig, 360), use_container_width=True,
                            key="cd_curve_par")

        start = utils.window_start(window_control(f"cd_curve_window_{code}", default="5Y"))
        sp = get_series(config.SPREAD_10Y_2Y, api_key, start)
        if not sp.empty:
            latest = float(sp.iloc[-1])
            state = "INVERTED ⚠️" if latest < 0 else "normal"
            fig = go.Figure(go.Scatter(
                x=sp.index, y=sp.values, line=dict(color=config.COLOR_ACCENT),
                fill="tozeroy", fillcolor="rgba(31,133,121,0.18)", name="10Y-2Y"))
            fig.add_hline(y=0, line_color=config.COLOR_HAWK, line_width=1)
            fig.update_layout(title=f"10Y − 2Y spread — {latest:+.2f} pp ({state})",
                              xaxis_title="Date", yaxis_title="Spread (pp)")
            st.plotly_chart(style_fig(fig, 320), use_container_width=True,
                            key="cd_curve_spread")
    else:
        start = utils.window_start(window_control(f"cd_curve_window_{code}", default="5Y"))
        s = get_series(c.y10, api_key, start)
        if s.empty:
            st.info(f"No free 10Y series for {c.name}.")
        else:
            st.plotly_chart(_area(s, "10Y sovereign yield (%)", 340),
                            use_container_width=True, key="cd_curve_y10")
        st.caption(
            f"Only the US has a full free daily par curve (3M→30Y on FRED). For "
            f"{c.name} we show the 10Y history; a 2Y/curve-slope and a debt "
            "maturity wall need series not yet wired for this economy."
        )


# --- sub-panel: growth & external -------------------------------------------
def _panel_growth(code: str, api_key: str) -> None:
    """Real GDP YoY history + honest stubs for components / external sector."""
    c = config.COUNTRY_BY_CODE[code]
    gdp = explorer_series(c, "gdp_yoy", api_key)
    if gdp.empty:
        st.info(f"No free GDP series for {c.name}.")
    else:
        st.plotly_chart(_area(gdp.tail(40), "Real GDP YoY (%)", 320),
                        use_container_width=True, key="cd_growth_gdp")
    st.markdown(
        "> **Coming next (needs new data wiring):** GDP component breakdown "
        "(consumption / investment / government / net exports), retail sales & "
        "industrial production, the current-account balance (% of GDP), and the "
        "trade balance with top trading partners. These are FRED-rich for the US "
        "and Euro Area and sparse for the EM economies — they will be added per "
        "economy with honest **n/a** where no free source exists."
    )


def _single_country(snap: pd.DataFrame, api_key: str) -> None:
    """The per-country drill-down: selector → tiles → 3 themed sub-panels."""
    code = st.selectbox(
        "Economy",
        options=[c.code for c in config.COUNTRIES],
        format_func=lambda x: config.COUNTRY_BY_CODE[x].name,
        key="country_deepdive_select",
    )
    c = config.COUNTRY_BY_CODE[code]
    flag = config.FLAGS.get(code, "")
    tag = " · emerging market" if c.is_emerging else ""
    st.caption(
        f"{flag}  **{c.name}** — {c.currency} · {c.central_bank} · inflation "
        f"target {c.inflation_target:.1f}%{tag}"
    )

    _tiles(code, snap)
    st.write("")

    rates, curve, growth = st.tabs(
        ["📈 Rates, prices & labour", "🪜 Yield curve", "🏭 Growth & external"]
    )
    with rates:
        _panel_rates(code, api_key)
    with curve:
        _panel_curve(code, api_key)
    with growth:
        _panel_growth(code, api_key)


def render(snap: pd.DataFrame, api_key: str) -> None:
    """Render the Country Deep-Dive tab (single-country / compare / US-leading).

    Args:
        snap: The cross-country snapshot (from :func:`data_engine.build_snapshot`).
        api_key: Resolved FRED key.
    """
    st.subheader("Country deep-dive")
    mode = st.segmented_control(
        "Mode", ["🔍 Single country", "📊 Compare metrics", "🚦 US leading"],
        default="🔍 Single country", key="country_mode",
    )
    if mode == "📊 Compare metrics":
        timeseries.render(api_key)
    elif mode == "🚦 US leading":
        leading.render(api_key)
    else:
        _single_country(snap, api_key)
