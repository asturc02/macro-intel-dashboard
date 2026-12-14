"""FX & rates analytics (Carry & FX tab, Section 2D).

Three complementary lenses on the dollar and cross-country rate structure, all
from free/official data:

* **Dollar context** — the Fed's trade-weighted dollar indices (the free, official
  stand-in for the licensed ICE "DXY").
* **Divergence matrix** — the pairwise policy-rate differential grid: the raw carry
  structure across the G10 + EM at a glance.
* **Rate-diff ↔ FX** — for each G10 currency, the 10Y-vs-US differential, how
  stretched it is (3y z-score), and the historical sensitivity (beta) of the
  currency's monthly appreciation to changes in that differential.

Descriptive and educational — not investment advice.
"""

from __future__ import annotations

import datetime as _dt

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import fred
import metrics
import utils
from core import fx_analytics as fa
from data_engine import get_fx_history, get_series, metric_series
from views.theme import style_fig

# G10 currencies (non-USD, Frankfurter-quoted) carried through the FX panel.
_G10_FX: tuple[str, ...] = tuple(
    c.code for c in config.COUNTRIES if c.currency != "USD" and not c.is_emerging
)


def _age_dot(as_of: pd.Timestamp | None, stale_days: int = 45) -> str:
    """A freshness dot + age string for a latest-observation date."""
    if as_of is None or pd.isna(as_of):
        return "⚪ n/a"
    age = (pd.Timestamp(_dt.date.today()) - pd.Timestamp(as_of).normalize()).days
    dot = "🟢" if age <= stale_days else ("🟡" if age <= stale_days * 3 else "🔴")
    return f"{dot} {pd.Timestamp(as_of).date()} · {age}d old"


# --- 1) Dollar context ------------------------------------------------------

def _dollar_context(api_key: str) -> None:
    """Trade-weighted dollar indices: KPIs + a 2-year line."""
    st.markdown("###### US dollar — trade-weighted indices (the free, official DXY)")
    st.caption(
        "The ICE **DXY** is a licensed index with no free feed. The Federal "
        "Reserve's **trade-weighted dollar indices** (H.10, daily) are the open, "
        "official equivalent — *Broad* covers all trading partners; *Advanced "
        "economies* tracks the major floating currencies, closest to the DXY."
    )

    series: dict[str, pd.Series] = {}
    for label, sid, _note in config.DOLLAR_INDICES:
        s = get_series(sid, api_key, None)
        if not s.empty:
            series[label] = s

    if not series:
        st.info("Dollar-index series did not resolve (check the FRED key / Data Health).")
        return

    broad = series.get("Broad")
    if broad is not None:
        as_of, level = fred.latest(broad)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Broad USD index", utils.fmt(level, decimals=2))
        c2.metric("Δ 1-month", utils.fmt_signed(fred.change_over(broad, 1)))
        c3.metric("Δ 3-month", utils.fmt_signed(fred.change_over(broad, 3)))
        c4.metric("Δ 12-month", utils.fmt_signed(fred.change_over(broad, 12)))
        st.caption(f"Latest: {_age_dot(as_of)} · source Fed H.10 (DTWEXBGS).")

    cutoff = pd.Timestamp(_dt.date.today()) - pd.DateOffset(years=2)
    fig = go.Figure()
    for i, (label, s) in enumerate(series.items()):
        recent = s[s.index >= cutoff]
        fig.add_trace(go.Scatter(
            x=recent.index, y=recent.values, name=label,
            line=dict(width=2, color=config.PALETTE[i % len(config.PALETTE)]),
        ))
    fig.update_layout(title="Trade-weighted US dollar — last 2 years",
                      xaxis_title="Date", yaxis_title="Index (Jan-2006 = 100)")
    st.plotly_chart(style_fig(fig, 340), use_container_width=True)


# --- 2) Divergence matrix ---------------------------------------------------

def _divergence_matrix(snap: pd.DataFrame) -> None:
    """Pairwise policy-rate differential heatmap across all resolved economies."""
    st.divider()
    st.markdown("###### Policy-rate divergence matrix — pairwise carry (row − column)")
    st.caption(
        "Each cell is **policy[row] − policy[column]** in percentage points: how "
        "much more the row currency pays than the column currency. Warm = the row "
        "out-yields the column (positive carry going long the row, short the "
        "column); cool = the reverse. The raw carry structure behind every pair."
    )

    resolved = snap.dropna(subset=["Policy %"]).copy()
    resolved = resolved.sort_values("Policy %", ascending=False)
    rates = {row["CCY"]: float(row["Policy %"]) for _, row in resolved.iterrows()}
    if len(rates) < 2:
        st.info("Not enough policy rates resolved to build the matrix.")
        return

    mat = fa.divergence_matrix(rates)
    codes = list(mat.index)
    text = [[("" if pd.isna(v) else f"{v:+.2f}") for v in mat.loc[r]] for r in codes]

    # Color-clip at a robust bound so the tight G10 structure stays legible even
    # when a high-yield EM leg (e.g. ARS ~20pp) would otherwise saturate the
    # scale. Cell *text* always shows the true differential.
    off_diag = np.abs(mat.values[~np.eye(len(codes), dtype=bool)])
    true_max = float(np.nanmax(np.abs(mat.values))) if np.isfinite(off_diag).any() else 1.0
    bound = max(4.0, round(2.0 * float(np.nanmedian(off_diag)), 1)) if off_diag.size else 1.0
    bound = min(bound, true_max) or 1.0
    fig = go.Figure(go.Heatmap(
        z=mat.values, x=codes, y=codes, text=text, texttemplate="%{text}",
        textfont=dict(size=11),
        zmid=0, zmin=-bound, zmax=bound,
        colorscale=[[0.0, config.COLOR_DOVE], [0.5, config.COLOR_RAISED],
                    [1.0, config.COLOR_HAWK]],
        colorbar=dict(title="pp"),
        hovertemplate="Long %{y} / short %{x}: %{z:+.2f} pp<extra></extra>",
    ))
    fig.update_layout(title="Carry (policy-rate differential), pp",
                      xaxis_title="Short (funding) leg", yaxis_title="Long leg")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(style_fig(fig, 460), use_container_width=True)
    if true_max > bound + 0.05:
        st.caption(
            f"Color saturates beyond ±{bound:.1f} pp so the G10 cells stay readable; "
            f"the widest gap is {true_max:.1f} pp (a high-yield EM leg). Cells show "
            "the exact differential."
        )


# --- 3) Rate differential vs US & FX sensitivity ----------------------------

def _rate_fx_panel(api_key: str) -> None:
    """Per-currency 10Y-vs-US differential, its z-score, and FX beta."""
    st.divider()
    st.markdown("###### Rate differential vs US & FX sensitivity (10Y, monthly)")
    st.caption(
        "For each G10 currency: the **10Y yield gap vs the US** (the FX-relevant "
        "tenor), how stretched that gap is versus its own 3-year history "
        "(**z-score**), and the **beta** of the currency's monthly appreciation to "
        "a +1pp widening of the gap. A positive beta is the textbook direction — a "
        "wider yield advantage tends to lift the currency."
    )

    us = config.COUNTRY_BY_CODE[config.BASE_COUNTRY]
    us_y10 = get_series(us.y10, api_key, None)
    win = config.FX_RATE_WINDOW_YEARS

    rows: list[dict] = []
    inspect: dict[str, dict] = {}
    for code in _G10_FX:
        c = config.COUNTRY_BY_CODE[code]
        foreign = metric_series(c, "y10", api_key)
        diff = fa.differential(foreign, us_y10)
        if diff.empty:
            rows.append({"CCY": c.currency, "10Y − US": None, "Z-score": None,
                         "Signal": "➖ n/a", "FX β": None, "R²": None, "n": 0})
            continue
        ppy = metrics.periods_per_year(diff.index)
        window = max(4, win * ppy)
        z = metrics.rolling_zscore(diff, window).dropna()
        z_now = float(z.iloc[-1]) if not z.empty else None

        fx_level = get_fx_history(c.currency)
        appr, dchg = fa.monthly_appreciation_vs_diff(fx_level, diff)
        fit = fa.ols_beta(appr, dchg)

        rows.append({
            "CCY": c.currency,
            "10Y − US": round(float(diff.iloc[-1]), 2),
            "Z-score": round(z_now, 2) if z_now is not None else None,
            "Signal": metrics.zscore_label(z_now),
            "FX β": fit["beta"], "R²": fit["r2"], "n": fit["n"],
        })
        inspect[c.currency] = {
            "diff": diff, "z": z, "appr": appr, "dchg": dchg,
            "fit": fit, "as_of": diff.index[-1],
        }

    df = pd.DataFrame(rows)
    st.dataframe(
        df, use_container_width=True, hide_index=True,
        column_config={
            "10Y − US": st.column_config.NumberColumn(
                "10Y − US (pp)", format="%+.2f",
                help="Foreign 10Y yield minus the US 10Y (latest overlapping month)"),
            "Z-score": st.column_config.NumberColumn(
                "Z-score", format="%+.2f", help="SDs from the 3-year mean gap"),
            "FX β": st.column_config.NumberColumn(
                "FX β", format="%+.2f",
                help="Monthly appreciation (%) per +1pp widening of the 10Y gap"),
            "R²": st.column_config.NumberColumn(
                "R²", format="%.2f", help="Fit quality of the appreciation↔gap regression"),
            "n": st.column_config.NumberColumn("n", help="Monthly observations in the fit"),
        },
    )
    st.download_button(
        "⬇️  Download rate-diff & FX beta (CSV)",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="rate_diff_fx_beta.csv", mime="text/csv",
    )

    if not inspect:
        st.info("No currency resolved a 10Y-vs-US differential yet.")
        return

    st.markdown("###### Inspect one currency")
    pick = st.selectbox("Currency", list(inspect), key="fx_rate_pick")
    d = inspect[pick]
    st.caption(
        f"Differential latest: {_age_dot(d['as_of'])}. Foreign 10Y yields are "
        "monthly OECD series (some lag ~1y in this environment); the beta uses "
        "overlapping months only."
    )

    left, right = st.columns(2)
    with left:
        diff = d["diff"]
        cutoff = diff.index.max() - pd.DateOffset(years=max(5, win + 2))
        recent = diff[diff.index >= cutoff]
        fig = go.Figure(go.Scatter(
            x=recent.index, y=recent.values, name="10Y − US",
            line=dict(color=config.COLOR_ACCENT, width=2),
            fill="tozeroy", fillcolor="rgba(31,133,121,0.10)"))
        fig.add_hline(y=0, line_width=1, line_color=config.COLOR_NEUTRAL)
        fig.update_layout(title=f"{pick} 10Y − US differential",
                          xaxis_title="Date", yaxis_title="Differential (pp)")
        st.plotly_chart(style_fig(fig, 340), use_container_width=True)

    with right:
        appr, dchg = d["appr"], d["dchg"]
        fit = d["fit"]
        if fit["beta"] is None or appr.empty:
            st.info(
                f"Not enough overlapping monthly data for {pick} to fit a beta "
                f"(n={fit['n']}).")
        else:
            xv = dchg.to_numpy(dtype="float64")
            yv = appr.to_numpy(dtype="float64")
            slope, intercept = np.polyfit(xv, yv, 1)
            xs = np.array([xv.min(), xv.max()])
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=xv, y=yv, mode="markers", name="Monthly obs",
                marker=dict(size=8, color=config.COLOR_ACCENT,
                            line=dict(width=1, color="#0A0E1A")),
                hovertemplate="Δgap %{x:+.2f}pp → appr %{y:+.2f}%<extra></extra>"))
            fig.add_trace(go.Scatter(
                x=xs, y=slope * xs + intercept, mode="lines", name="OLS fit",
                line=dict(color=config.COLOR_HAWK, width=2, dash="dash")))
            fig.add_hline(y=0, line_width=1, line_color=config.COLOR_GRID)
            fig.add_vline(x=0, line_width=1, line_color=config.COLOR_GRID)
            fig.update_layout(
                title=f"{pick} appreciation vs Δ(10Y − US) · β={fit['beta']:+.2f}, "
                      f"R²={fit['r2']:.2f}, n={fit['n']}",
                xaxis_title="Monthly change in 10Y gap (pp)",
                yaxis_title="Monthly appreciation (%)")
            st.plotly_chart(style_fig(fig, 340), use_container_width=True)

    st.caption(
        "Appreciation = −monthly % change of USD/<ccy> (so a positive value is the "
        "foreign currency strengthening). Monthly data, backward-looking; macro FX "
        "is noisy, so R² is typically low. Foreign **2Y** yields have no clean free "
        "daily series — the US daily 2Y/10Y curve slope lives in the **Spread "
        "z-scores** tab. Descriptive, not a trade signal."
    )


def render(snap: pd.DataFrame, api_key: str) -> None:
    """Render the FX & rates sub-tab.

    Args:
        snap: The cross-country snapshot (from :func:`data_engine.build_snapshot`).
        api_key: Resolved FRED key.
    """
    _dollar_context(api_key)
    _divergence_matrix(snap)
    _rate_fx_panel(api_key)
