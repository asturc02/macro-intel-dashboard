"""US leading / expectation indicators — folded into the Country tab."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import utils
from data_engine import get_series
from views.chrome import window_control
from views.theme import style_fig


def _leading_row(
    sid: str, transform: str, api_key: str
) -> tuple[float | None, float | None, pd.Series]:
    """Compute the latest value, change vs prior, and display series for a series."""
    raw = get_series(sid, api_key, None)
    if raw.empty:
        return None, None, raw
    if transform == "level_k":
        disp = raw / 1000.0
    elif transform == "mom_diff_k":
        disp = raw.diff().dropna()
    elif transform == "yoy":
        disp = (raw.pct_change(12) * 100).dropna()
    else:
        disp = raw
    if disp.empty:
        return None, None, disp
    latest = float(disp.iloc[-1])
    delta = float(disp.iloc[-1] - disp.iloc[-2]) if len(disp) > 1 else None
    return latest, delta, disp


def render(api_key: str) -> None:
    """Render the US leading-indicators panel.

    Args:
        api_key: Resolved FRED key.
    """
    st.markdown("###### US leading indicators")
    st.caption(
        "High-frequency, directional US series watched ahead of the major "
        "releases: employment tends to turn first, and **core PCE** is the Fed's "
        "preferred inflation gauge (prioritized over CPI)."
    )
    window_years = window_control("leading_window", default="2Y")
    start = utils.window_start(window_years)

    st.markdown("**Employment — leads the cycle**")
    for col, (label, sid, transform, note) in zip(
        st.columns(len(config.LEADING_EMPLOYMENT)), config.LEADING_EMPLOYMENT
    ):
        latest, delta, disp = _leading_row(sid, transform, api_key)
        with col:
            if latest is None:
                st.metric(label, "n/a")
                st.caption(note)
                continue
            invert = transform == "level_k"
            st.metric(
                label, f"{latest:,.0f}K",
                f"{delta:+,.0f}K" if delta is not None else None,
                delta_color="inverse" if invert else "normal",
            )
            d = disp[disp.index >= pd.Timestamp(start)] if start else disp
            fig = go.Figure(go.Scatter(
                x=d.index, y=d.values, mode="lines",
                line=dict(color=config.COLOR_ACCENT, width=2),
            ))
            fig.update_layout(margin=dict(l=0, r=0, t=6, b=0), showlegend=False)
            st.plotly_chart(style_fig(fig, 140), use_container_width=True)
            st.caption(note)

    st.markdown("**Inflation — Fed watches core PCE over CPI**")
    yoy_series: dict[str, pd.Series] = {}
    for col, (label, sid, transform, note) in zip(
        st.columns(len(config.LEADING_INFLATION)), config.LEADING_INFLATION
    ):
        latest, delta, disp = _leading_row(sid, transform, api_key)
        yoy_series[label] = disp
        with col:
            if latest is None:
                st.metric(label, "n/a")
                st.caption(note)
                continue
            st.metric(
                label, f"{latest:.2f}%",
                f"{delta:+.2f} pp" if delta is not None else None,
                delta_color="off",
            )
            st.caption(note)

    fig = go.Figure()
    for i, (label, s) in enumerate(yoy_series.items()):
        if s is None or s.empty:
            continue
        d = s[s.index >= pd.Timestamp(start)] if start else s
        fig.add_trace(go.Scatter(
            x=d.index, y=d.values, name=label,
            line=dict(color=config.PALETTE[i % len(config.PALETTE)]),
        ))
    fig.add_hline(y=2.0, line_dash="dot", line_color=config.COLOR_NEUTRAL,
                  annotation_text="2% target")
    fig.update_layout(title="US inflation gauges (YoY %)",
                      xaxis_title="Date", yaxis_title="YoY %")
    st.plotly_chart(style_fig(fig, 380), use_container_width=True)
