"""Multi-country / multi-metric time-series explorer — folded into Country tab."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import metrics
import utils
from data_engine import explorer_series
from views.chrome import palette_picker, window_control
from views.theme import style_fig


def render(api_key: str) -> None:
    """Render the time-series explorer.

    Args:
        api_key: Resolved FRED key.
    """
    st.markdown("###### Time-series explorer — compare a metric across economies")
    st.caption(
        "Compare any macro metric across economies — including **GDP YoY** "
        "(compounded from the live quarterly series) and **Core CPI YoY**. Toggle "
        "**Normalize** to overlay different-unit series on one z-score scale."
    )

    c1, c2 = st.columns([3, 2])
    with c1:
        codes = st.multiselect(
            "Economies", options=[c.code for c in config.COUNTRIES],
            default=["US"], format_func=lambda x: config.COUNTRY_BY_CODE[x].name,
            key="ts_codes",
        )
    with c2:
        metric_key = st.selectbox(
            "Metric", options=list(config.METRIC_LABELS.keys()),
            format_func=lambda k: config.METRIC_LABELS[k], key="ts_metric",
        )

    c3, c4 = st.columns([3, 1])
    with c3:
        window_years = window_control("ts_window")
    with c4:
        palette = palette_picker("ts_palette")
    start = utils.window_start(window_years)

    opt1, opt2 = st.columns(2)
    with opt1:
        normalize = st.checkbox(
            "Normalize to rolling z-score (compare units on one σ scale)",
            value=False, key="ts_normalize",
        )
    with opt2:
        dual = st.checkbox(
            "Add a second metric (first economy)", value=False, key="ts_dual",
        )
    metric_key2 = None
    if dual:
        metric_key2 = st.selectbox(
            "Second metric", options=[k for k in config.METRIC_LABELS if k != metric_key],
            format_func=lambda k: config.METRIC_LABELS[k], key="ts_metric2",
        )

    if not codes:
        st.info("Pick at least one economy.")
        return

    def _prep(s: pd.Series) -> pd.Series:
        if not normalize or s.empty:
            return s
        ppy = metrics.periods_per_year(s.index)
        return metrics.rolling_zscore(s, max(4, 3 * ppy)).dropna()

    use_y2 = bool(metric_key2) and not normalize

    fig = go.Figure()
    for i, code in enumerate(codes):
        c = config.COUNTRY_BY_CODE[code]
        s = _prep(explorer_series(c, metric_key, api_key, start))
        if s.empty:
            continue
        fig.add_trace(go.Scatter(
            x=s.index, y=s.values, name=f"{c.currency} · {config.METRIC_LABELS[metric_key]}",
            line=dict(color=palette[i % len(palette)]),
        ))

    if metric_key2:
        c = config.COUNTRY_BY_CODE[codes[0]]
        s2 = _prep(explorer_series(c, metric_key2, api_key, start))
        if not s2.empty:
            fig.add_trace(go.Scatter(
                x=s2.index, y=s2.values,
                name=f"{c.currency} · {config.METRIC_LABELS[metric_key2]}",
                line=dict(color=config.COLOR_ACCENT, dash="dash"),
                yaxis="y2" if use_y2 else "y",
            ))
            if use_y2:
                fig.update_layout(yaxis2=dict(
                    title=config.METRIC_LABELS[metric_key2], overlaying="y",
                    side="right", gridcolor=config.COLOR_GRID,
                ))

    if normalize:
        for yv, dash in ((2, "dash"), (1, "dot"), (-1, "dot"), (-2, "dash")):
            fig.add_hline(y=yv, line_width=1, line_dash=dash,
                          line_color=config.COLOR_GRID)
        fig.add_hline(y=0, line_width=1, line_color=config.COLOR_NEUTRAL)
        title = f"{config.METRIC_LABELS[metric_key]} — normalized (rolling z-score)"
        ytitle = "Rolling z-score (σ from 3y mean)"
    else:
        title = f"{config.METRIC_LABELS[metric_key]} over time"
        ytitle = config.METRIC_LABELS[metric_key]

    fig.update_layout(title=title, xaxis_title="Date", yaxis_title=ytitle)
    st.plotly_chart(style_fig(fig, 460), use_container_width=True)

    notes = []
    if metric_key == "gdp_yoy" or metric_key2 == "gdp_yoy":
        notes.append("**GDP YoY** is compounded from the live QoQ growth series "
                     "(the direct OECD YoY series froze), so it stays current.")
    if metric_key == "core_cpi" or metric_key2 == "core_cpi":
        notes.append("**Core CPI** is current for the US (FRED CPILFESL); the euro "
                     "area (DE proxy), UK, Canada and Norway use the OECD core "
                     "series, which lags ~1yr; other economies have no free core "
                     "series and are omitted.")
    if normalize:
        notes.append("**Normalized** view shows each series as standard deviations "
                     "from its own rolling 3-year mean, so differently-scaled "
                     "metrics/economies line up; ±1σ/±2σ guides are drawn.")
    if notes:
        st.caption("  \n".join(notes))
