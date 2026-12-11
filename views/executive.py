"""Tab 1 — Executive Overview.

A single high-density, read-only cross-country table (the "at-a-glance" macro
board) with KPI cards on top and a clean CSV export. Deliberately holds no charts
and no JSON export: it is the summary surface that the other two tabs drill into.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import config
import fred

from data_engine import clean_stance, explorer_series
from views import calendar_view, cb_board, health, regime

# Snapshot column -> Executive-table display label. Order defines column order.
_COLUMNS: list[tuple[str, str]] = [
    ("Economy", "Economy"),
    ("CCY", "CCY"),
    ("Central Bank", "Central Bank"),
    ("Policy %", "Policy %"),
    ("Real Rate %", "Real Rate %"),
    ("CPI YoY %", "CPI YoY %"),
    ("GDP YoY %", "Real GDP YoY %"),
    ("Unemp %", "Unemployment %"),
    ("10Y %", "10Y Yield %"),
    ("10Y vs US", "10Y vs US (pp)"),
    ("Stance", "Stance"),
]
_NUMERIC = {"Policy %", "Real Rate %", "CPI YoY %", "Real GDP YoY %",
            "Unemployment %", "10Y Yield %", "10Y vs US (pp)"}


def _gdp_yoy_column(api_key: str) -> dict[str, float | None]:
    """Latest true YoY real GDP per economy (compounded from the QoQ series)."""
    out: dict[str, float | None] = {}
    for c in config.COUNTRIES:
        _, val = fred.latest(explorer_series(c, "gdp_yoy", api_key))
        out[c.code] = val
    return out


def _plain_stance(badge: str) -> str:
    """Map a stance badge to a compact table label."""
    return clean_stance(badge) or "n/a"


def _display_frame(snap: pd.DataFrame, api_key: str) -> pd.DataFrame:
    """Assemble the ordered, display-labelled Executive Overview DataFrame."""
    gdp_yoy = _gdp_yoy_column(api_key)
    df = snap.copy()
    df["GDP YoY %"] = pd.Series(gdp_yoy)
    df["Stance"] = df["Stance"].map(_plain_stance)

    ordered = df[[src for src, _ in _COLUMNS]].copy()
    ordered.columns = [dst for _, dst in _COLUMNS]
    return ordered.reset_index(drop=True)


def _kpi_row(snap: pd.DataFrame) -> None:
    """Render the summary KPI cards above the table."""
    stances = snap["Stance"].map(clean_stance)
    hawks = int((stances == config.HAWK).sum())
    doves = int((stances == config.DOVE).sum())

    real = snap["Real Rate %"].dropna()
    best = real.idxmax() if not real.empty else None
    widest = snap["10Y vs US"].dropna()
    widest_code = widest.abs().idxmax() if not widest.empty else None

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Hawkish central banks", hawks)
    c2.metric("Dovish central banks", doves)
    if best is not None:
        c3.metric("Highest real rate", snap.loc[best, "Economy"],
                  f"{real.loc[best]:+.1f}%")
    else:
        c3.metric("Highest real rate", "—")
    if widest_code is not None:
        c4.metric("Widest 10Y vs US", snap.loc[widest_code, "Economy"],
                  f"{snap.loc[widest_code, '10Y vs US']:+.2f} pp")
    else:
        c4.metric("Widest 10Y vs US", "—")


def _overview(snap: pd.DataFrame, api_key: str) -> None:
    """The at-a-glance board: KPI cards, the read-only table, and CSV export."""
    st.caption(
        "One board for the whole cross-section: policy rates, real rates, "
        "inflation, growth, labour, and where the long end sits versus the US. "
        "Read-only — the Carry & FX and Country tabs drill into each column."
    )

    _kpi_row(snap)
    st.write("")

    table = _display_frame(snap, api_key)
    col_cfg = {
        col: st.column_config.NumberColumn(col, format="%.2f")
        for col in _NUMERIC
    }
    col_cfg["Economy"] = st.column_config.TextColumn("Economy", width="medium")
    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
        column_config=col_cfg,
    )

    st.download_button(
        "⬇️  Download table (CSV)",
        data=table.to_csv(index=False).encode("utf-8"),
        file_name="macro_executive_overview.csv",
        mime="text/csv",
    )
    st.caption(
        "Stance is inferred from the 6-month policy-rate trajectory versus the "
        "inflation target; **n/a** where no policy-rate path is available. "
        "Real rate = policy − CPI YoY. Not investment advice."
    )


def render(snap: pd.DataFrame, api_key: str) -> None:
    """Render the Executive Overview tab (inner sub-tabs).

    Args:
        snap: The cross-country snapshot (from :func:`data_engine.build_snapshot`).
        api_key: Resolved FRED key.
    """
    st.subheader("Executive overview")
    overview, banks_t, regime_t, calendar_t, health_t = st.tabs(
        ["📊 Board", "🏛️ Central banks", "🧭 Regime map", "📅 US calendar",
         "🩺 Data health"]
    )
    with overview:
        _overview(snap, api_key)
    with banks_t:
        cb_board.render(api_key)
    with regime_t:
        regime.render(api_key)
    with calendar_t:
        calendar_view.render(api_key)
    with health_t:
        health.render(api_key, snap)
