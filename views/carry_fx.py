"""Tab 2 — Carry Trade & FX Analytics.

The risk-adjusted carry surface. Tab 1 owns the full cross-country table, so this
tab focuses on the *analytics*: real policy rates by currency, carry-vs-USD
against realized FX volatility, and the cross-currency carry-pair ranking (a
transparent "implied Sharpe"). Swap-spread and COT overlays are stubbed inline
until their data is wired / the private gate is integrated.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import metrics
import utils
from data_engine import get_cross_spot, get_cross_vol
from views import fx_rates, positioning, zscores
from views.chrome import private_access
from views.theme import style_fig


def _kpi_row(snap: pd.DataFrame) -> None:
    """Summary cards for the carry surface."""
    cv = snap["Carry/Vol"].dropna()
    carry = snap["Carry vs USD"].dropna()
    vol = snap["FX Vol %"].dropna()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Economies", f"{len(snap)}")
    if not cv.empty:
        top = cv.idxmax()
        c2.metric("Best carry/vol", snap.loc[top, "CCY"], f"{cv.max():+.2f}")
    else:
        c2.metric("Best carry/vol", "—")
    if not carry.empty:
        hi = carry.idxmax()
        c3.metric("Highest carry vs USD", snap.loc[hi, "CCY"],
                  f"{carry.max():+.2f} pp")
    else:
        c3.metric("Highest carry vs USD", "—")
    if not vol.empty:
        lo = vol.idxmin()
        c4.metric("Calmest FX (low vol)", snap.loc[lo, "CCY"],
                  f"{vol.min():.1f}%")
    else:
        c4.metric("Calmest FX (low vol)", "—")


def _vol_adjusted_carry(snap: pd.DataFrame) -> None:
    """Real-rate bar and the carry-vs-vol scatter, side by side."""
    left, right = st.columns(2)
    with left:
        rr = snap.dropna(subset=["Real Rate %"]).sort_values("Real Rate %")
        if rr.empty:
            st.info("No real-rate data resolved yet.")
        else:
            colors = [config.COLOR_DOVE if v < 0 else config.COLOR_HAWK
                      for v in rr["Real Rate %"]]
            fig = go.Figure(go.Bar(
                x=rr["Real Rate %"], y=rr["CCY"], orientation="h",
                marker_color=colors,
                text=[utils.fmt_signed(v) for v in rr["Real Rate %"]],
                textposition="outside",
            ))
            fig.update_layout(title="Real policy rate by currency",
                              xaxis_title="Real rate (pp)", yaxis_title="Currency")
            fig.update_traces(cliponaxis=False)
            vmin, vmax = rr["Real Rate %"].min(), rr["Real Rate %"].max()
            fig.update_xaxes(range=[vmin - 0.7, vmax + 0.7])
            st.plotly_chart(style_fig(fig, 380), use_container_width=True)

    with right:
        sc = snap.dropna(subset=["Carry vs USD", "FX Vol %"])
        if sc.empty:
            st.info("No carry/vol data resolved yet.")
        else:
            fig = go.Figure(go.Scatter(
                x=sc["FX Vol %"], y=sc["Carry vs USD"], mode="markers+text",
                text=sc["CCY"], textposition="top center",
                marker=dict(size=13, color=sc["Carry vs USD"],
                            colorscale="RdYlGn", line=dict(width=1, color="#333")),
            ))
            fig.update_layout(title="Carry vs USD vs FX volatility",
                              xaxis_title="Annualized FX vol (%)",
                              yaxis_title="Carry vs USD (pp)")
            fig.add_hline(y=0, line_color=config.COLOR_NEUTRAL, line_width=1)
            st.plotly_chart(style_fig(fig, 380), use_container_width=True)


def _carry_pairs_frame(snap: pd.DataFrame) -> pd.DataFrame:
    """Build the cross-currency carry-pair table."""
    def _policy(code: str) -> float | None:
        v = snap.loc[code, "Policy %"] if code in snap.index else None
        return None if v is None or pd.isna(v) else float(v)

    rows: list[dict] = []
    for long_c, short_c in config.CARRY_PAIRS:
        cl = config.COUNTRY_BY_CODE[long_c]
        cs = config.COUNTRY_BY_CODE[short_c]
        carry = metrics.carry_vs_base(_policy(long_c), _policy(short_c))
        vol = get_cross_vol(cl.currency, cs.currency)
        spot = get_cross_spot(cl.currency, cs.currency)
        rows.append({
            "Pair": f"{cl.currency}/{cs.currency}",
            "Long": cl.currency, "Short": cs.currency,
            "Carry (pp)": carry,
            "FX vol %": round(vol, 1) if vol is not None else None,
            "Carry/Vol": metrics.implied_sharpe(carry, vol),
            "Spot": round(spot, 2) if spot is not None else None,
        })
    return pd.DataFrame(rows)


def _carry_pairs(snap: pd.DataFrame) -> None:
    """Cross-currency carry-pair table, ranked bar, and CSV export."""
    st.divider()
    st.markdown("###### Carry pairs — cross-currency carry & risk-adjusted ranking")
    st.caption(
        "A carry *pair* goes **long** the base leg and **short** (borrows) the "
        "quote leg. **Carry** = policy[long] − policy[short]; **FX vol** is the "
        "annualized realized vol of the real cross rate; **Carry/Vol** ranks the "
        "pairs by reward per unit of FX risk. Conventional quotes are kept, so a "
        "negative carry (the funding leg out-yields the base) is shown honestly."
    )

    df = _carry_pairs_frame(snap)
    st.dataframe(
        df, use_container_width=True, hide_index=True,
        column_config={
            "Carry (pp)": st.column_config.NumberColumn("Carry (pp)", format="%+.2f"),
            "FX vol %": st.column_config.NumberColumn("FX vol %", format="%.1f"),
            "Carry/Vol": st.column_config.NumberColumn(
                "Carry/Vol", format="%+.2f",
                help="Carry ÷ annualized FX vol — risk-adjusted carry"),
            "Spot": st.column_config.NumberColumn(
                "Spot", format="%.2f", help="Latest cross rate (quote per 1 base)"),
        },
    )
    st.download_button(
        "⬇️  Download carry pairs (CSV)",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="carry_pairs.csv", mime="text/csv",
    )

    ranked = df.dropna(subset=["Carry/Vol"]).sort_values("Carry/Vol")
    if ranked.empty:
        st.info("No carry-pair data resolved (policy rate or FX vol unavailable).")
        return
    colors = [config.COLOR_DOVE if v >= 0 else config.COLOR_HAWK
              for v in ranked["Carry/Vol"]]
    fig = go.Figure(go.Bar(
        x=ranked["Carry/Vol"], y=ranked["Pair"], orientation="h",
        marker_color=colors,
        text=[f"{v:+.2f}" for v in ranked["Carry/Vol"]], textposition="outside",
    ))
    fig.add_vline(x=0, line_color=config.COLOR_NEUTRAL, line_width=1)
    fig.update_layout(title="Carry pairs ranked by Carry / FX-vol (implied Sharpe)",
                      xaxis_title="Carry ÷ FX vol", yaxis_title="")
    fig.update_traces(cliponaxis=False)
    vmin, vmax = ranked["Carry/Vol"].min(), ranked["Carry/Vol"].max()
    fig.update_xaxes(range=[min(vmin, 0) - 0.3, max(vmax, 0) + 0.3])
    st.plotly_chart(style_fig(fig, 320), use_container_width=True)
    st.caption(
        "Policy-rate carry is a *funding* proxy, not a live forward-points carry, "
        "and realized vol looks backward. Directional & educational — not a trade "
        "signal. JPY-funded pairs dominate because Japan's policy rate anchors "
        "near zero."
    )


def _carry_section(snap: pd.DataFrame) -> None:
    """The core carry surface: KPIs, vol-adjusted carry, and carry pairs."""
    st.caption(
        "Real rate = policy − CPI YoY. Carry & the 10Y differential are vs USD. "
        "Carry/Vol divides interest-rate carry by annualized realized FX vol — a "
        "transparent, risk-adjusted ranking of carry attractiveness."
    )
    _kpi_row(snap)
    st.write("")
    _vol_adjusted_carry(snap)
    _carry_pairs(snap)
    with st.expander("🔜  Also planned here"):
        st.markdown(
            "- **2-year swap-spread monitor** (vs USD & EUR) — needs a swap-rate "
            "feed; no free source wired yet.\n"
            "- **CFTC COT leveraged-fund overlay** on spot FX and rate spreads — "
            "using the positioning data from the **🔒 Positioning** sub-tab."
        )


def render(snap: pd.DataFrame, api_key: str) -> None:
    """Render the Carry & FX Analytics tab (inner sub-tabs).

    Args:
        snap: The cross-country snapshot (from :func:`data_engine.build_snapshot`).
        api_key: Resolved FRED key.
    """
    st.subheader("Carry trade & FX analytics")

    labels = ["💱 Carry", "🌐 FX & rates", "📏 Spread z-scores"]
    unlocked = private_access()
    if unlocked:
        labels.append("🔒 Positioning (COT)")
    subtabs = st.tabs(labels)
    with subtabs[0]:
        _carry_section(snap)
    with subtabs[1]:
        fx_rates.render(snap, api_key)
    with subtabs[2]:
        zscores.render(api_key)
    if unlocked:
        with subtabs[3]:
            positioning.render()
