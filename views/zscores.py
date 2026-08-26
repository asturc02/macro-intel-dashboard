"""Spread Z-Score monitor (folded into the Carry & FX tab).

For each key macro spread, a rolling 3-year z-score puts the current level on a
common "standard deviations from its own norm" scale, so a stretched curve slope
and an unusually wide cross-country yield gap are comparable at a glance.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import metrics
from data_engine.snapshot import _spread_series
from views.theme import style_fig


def _explainer() -> None:
    """In-tab visual explainer: the z-score idea, the ±σ scale, and a glossary."""
    with st.expander("📘  How to read this section — tables, charts & the theory"):
        st.markdown(
            "**The one idea.** A *spread* is one interest rate minus another. "
            "Different spreads live on different scales (the US curve slope moves "
            "around ±1pp; the AU–Japan gap sits near +3pp), so a raw number can't "
            "tell you what's *unusual*. The **z-score** rewrites every spread in "
            "one universal unit — **standard deviations from its own 3-year "
            "average** — so they all become comparable:"
        )
        st.latex(r"z=\frac{\text{today's spread}-\text{3-year average}}"
                 r"{\text{3-year standard deviation}}")
        st.markdown(
            """
            <div style="display:flex; gap:3px; margin:0.2rem 0 0.1rem 0;
                        font-size:0.72rem; font-weight:600; text-align:center;
                        color:#0A0E1A;">
              <div style="flex:1; background:#60A5FA; border-radius:8px 0 0 8px;
                          padding:8px 4px;">≤ −2σ<br>
                <span style="font-weight:500;">🔵 extreme low</span></div>
              <div style="flex:1; background:#F59E0B; padding:8px 4px;">−2…−1σ<br>
                <span style="font-weight:500;">🟠 low</span></div>
              <div style="flex:1.6; background:#6B7488; padding:8px 4px;">−1…+1σ<br>
                <span style="font-weight:500;">⚪ near normal</span></div>
              <div style="flex:1; background:#F59E0B; padding:8px 4px;">+1…+2σ<br>
                <span style="font-weight:500;">🟠 high</span></div>
              <div style="flex:1; background:#EF4444; border-radius:0 8px 8px 0;
                          padding:8px 4px;">≥ +2σ<br>
                <span style="font-weight:500;">🔴 extreme high</span></div>
            </div>
            <div style="color:#9AA6B8; font-size:0.75rem; margin-bottom:0.4rem;">
              ±2σ happens only ~2.5% of the time on each side — that's why it reads
              as an "extreme". This strip is exactly what the <b>Signal</b> column
              encodes.
            </div>
            """,
            unsafe_allow_html=True,
        )
        left, right = st.columns(2)
        with left:
            st.markdown(
                "**Two families of spread**\n"
                "- **Curve slope** (one country: 10Y − short rate). A *growth / "
                "recession* signal — an inverted (negative) US curve has preceded "
                "every US recession in ~50 years.\n"
                "- **Cross-country 10Y gap** (country A − country B). An *FX / "
                "carry* signal — money flows to the higher yield, lifting that "
                "currency. **AU − JGB** is the classic AUD/JPY carry trade.\n\n"
                "**Bond nicknames** (all just *that country's government bond*)\n"
                "- **Treasury** = 🇺🇸 US · **Bund** = 🇩🇪 Germany/euro area\n"
                "- **JGB** = 🇯🇵 Japan · **Gilt** = 🇬🇧 UK\n"
                "- **3M** = 3-month bill · **2Y** = 2-year note · **10Y** = 10-year"
            )
        with right:
            st.markdown(
                "**The table**\n"
                "- **Current** — today's spread (pp)\n"
                "- **3y avg** — its rolling 3-year mean (the \"normal\")\n"
                "- **Z-score** — SDs from that mean (the headline)\n"
                "- **%ile (3y)** — rank in its 3-year range (95% ≈ near widest)\n"
                "- **Signal** — the colored band above\n\n"
                "**The three charts**\n"
                "1. **Z-score bar** — every spread on one σ axis; dotted ±1σ, "
                "dashed ±2σ. *What's stretched today?*\n"
                "2. **Level + bands** — the spread vs shaded ±1σ/±2σ. Outside the "
                "bands = an extreme.\n"
                "3. **Rolling z-score** — the z through time. *How it got here.*"
            )
        st.caption(
            "Why only a handful of spreads? Each needs two clean, current, free "
            "series. The US is the only economy with a full free daily par curve "
            "(3M…30Y) on FRED, so it's the only one with a true within-country "
            "curve slope; for the rest we build cross-country 10Y gaps. Not "
            "investment advice."
        )


def render(api_key: str) -> None:
    """Render the Spread Z-Score monitor.

    Args:
        api_key: Resolved FRED key.
    """
    st.markdown("###### Spread z-scores — how stretched vs their own history")
    st.caption(
        "Each spread's **z-score** = (current level − 3-year rolling mean) ÷ "
        "3-year rolling standard deviation. **> +2 / < −2** is a ~2σ extreme, near "
        "**0** is business-as-usual — so a steep curve and a wide US–JGB gap can be "
        "compared side by side."
    )

    win_years = config.ZSCORE_WINDOW_YEARS
    rows: list[dict] = []
    hist: dict[str, tuple[pd.Series, pd.Series]] = {}
    for label, kind, ref, note in config.SPREADS:
        s = _spread_series(kind, ref, api_key)
        if s.empty:
            rows.append({"Spread": label, "Current": None, "3y avg": None,
                         "Z-score": None, "%ile (3y)": None, "Signal": "➖ n/a",
                         "note": note})
            continue
        ppy = metrics.periods_per_year(s.index)
        window = max(4, win_years * ppy)
        z = metrics.rolling_zscore(s, window)
        recent = s.tail(window)
        z_now = float(z.iloc[-1]) if not z.dropna().empty else None
        pct = (float((recent < s.iloc[-1]).mean()) * 100.0
               if len(recent) > 1 else None)
        rows.append({
            "Spread": label,
            "Current": round(float(s.iloc[-1]), 2),
            "3y avg": round(float(recent.mean()), 2),
            "Z-score": round(z_now, 2) if z_now is not None else None,
            "%ile (3y)": round(pct, 0) if pct is not None else None,
            "Signal": metrics.zscore_label(z_now),
            "note": note,
        })
        hist[label] = (s, z)

    df = pd.DataFrame(rows)
    table_cols = ["Spread", "Current", "3y avg", "Z-score", "%ile (3y)", "Signal"]
    st.dataframe(
        df[table_cols], use_container_width=True, hide_index=True,
        column_config={
            "Current": st.column_config.NumberColumn("Current (pp)", format="%.2f"),
            "3y avg": st.column_config.NumberColumn("3y avg (pp)", format="%.2f"),
            "Z-score": st.column_config.NumberColumn(
                "Z-score", format="%+.2f",
                help="Standard deviations from the 3-year mean"),
            "%ile (3y)": st.column_config.NumberColumn(
                "%ile (3y)", format="%d%%",
                help="Where the current level ranks within its 3-year range"),
        },
    )

    zdf = df.dropna(subset=["Z-score"]).sort_values("Z-score")
    if zdf.empty:
        st.info("No spread series resolved yet — check the FRED key / Data Health.")
        return
    colors = [
        config.COLOR_HAWK if abs(v) >= 2 else
        (config.COLOR_ACCENT if abs(v) >= 1 else config.COLOR_NEUTRAL)
        for v in zdf["Z-score"]
    ]
    fig = go.Figure(go.Bar(
        x=zdf["Z-score"], y=zdf["Spread"], orientation="h", marker_color=colors,
        text=[f"{v:+.2f}σ" for v in zdf["Z-score"]], textposition="outside",
    ))
    for xv, dash in ((0, "solid"), (1, "dot"), (-1, "dot"), (2, "dash"), (-2, "dash")):
        fig.add_vline(x=xv, line_width=1, line_dash=dash,
                      line_color=config.COLOR_NEUTRAL if xv == 0 else config.COLOR_GRID)
    fig.update_layout(title=f"Current z-score vs {win_years}-year history",
                      xaxis_title="Z-score (σ from 3y mean)", yaxis_title="")
    fig.update_traces(cliponaxis=False)
    zmax = max(2.4, float(zdf["Z-score"].abs().max()) + 0.6)
    fig.update_xaxes(range=[-zmax, zmax])
    st.plotly_chart(style_fig(fig, 360), use_container_width=True)

    st.markdown("###### Inspect one spread")
    resolved = [r["Spread"] for r in rows if r["Signal"] != "➖ n/a"]
    pick = st.selectbox("Spread", resolved, key="zscore_pick")
    note = next((r["note"] for r in rows if r["Spread"] == pick), "")
    if note:
        st.caption(f"ℹ️ {note}")
    s, z = hist[pick]
    ppy = metrics.periods_per_year(s.index)
    window = max(4, win_years * ppy)
    mp = max(2, window // 3)
    mean = s.rolling(window, min_periods=mp).mean()
    std = s.rolling(window, min_periods=mp).std()

    left, right = st.columns(2)
    with left:
        fig = go.Figure()
        for k, alpha in ((2, 0.06), (1, 0.12)):
            fig.add_trace(go.Scatter(
                x=s.index, y=(mean + k * std).values, line=dict(width=0),
                showlegend=False, hoverinfo="skip"))
            fig.add_trace(go.Scatter(
                x=s.index, y=(mean - k * std).values, line=dict(width=0),
                fill="tonexty", fillcolor=f"rgba(31,133,121,{alpha})",
                name=f"±{k}σ", hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=mean.index, y=mean.values, name="3y mean",
            line=dict(color=config.COLOR_NEUTRAL, dash="dash", width=1)))
        fig.add_trace(go.Scatter(
            x=s.index, y=s.values, name="Spread",
            line=dict(color=config.COLOR_ACCENT, width=2)))
        fig.update_layout(title=f"{pick} — level with 3y ±1σ/±2σ bands",
                          xaxis_title="Date", yaxis_title="Spread (pp)")
        st.plotly_chart(style_fig(fig, 340), use_container_width=True)
    with right:
        zz = z.dropna()
        fig = go.Figure(go.Scatter(
            x=zz.index, y=zz.values, name="Z-score",
            line=dict(color=config.COLOR_ACCENT, width=2),
            fill="tozeroy", fillcolor="rgba(31,133,121,0.10)"))
        for yv, dash in ((2, "dash"), (1, "dot"), (-1, "dot"), (-2, "dash")):
            fig.add_hline(y=yv, line_width=1, line_dash=dash,
                          line_color=config.COLOR_GRID)
        fig.add_hline(y=0, line_width=1, line_color=config.COLOR_NEUTRAL)
        fig.update_layout(title=f"{pick} — rolling z-score",
                          xaxis_title="Date", yaxis_title="Z-score (σ)")
        st.plotly_chart(style_fig(fig, 340), use_container_width=True)

    st.caption(
        "Z-score uses a rolling 3-year window (frequency inferred per series: "
        "daily for the curve-slope spreads, monthly for cross-country 10Y gaps). "
        "A high positive z means the spread is unusually wide/steep vs its own "
        "recent norm; deeply negative means unusually compressed/inverted. "
        "Descriptive, not a trade signal."
    )
    _explainer()
