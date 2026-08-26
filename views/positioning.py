"""CFTC Commitments-of-Traders positioning (private, folded into Carry & FX).

Two views behind the private gate: a Leveraged-Fund positioning dashboard and a
desk-grade institutional COT report (deterministic engine + an optional, strictly
grounded Claude narrative). Ported from the legacy private section.
"""

from __future__ import annotations

import datetime
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import cot_analytics
import metrics
from data_engine import get_cot, get_cot_full, get_usd_index, get_usd_pair
from views.theme import style_fig


# ============================================================================
# Leveraged-fund positioning dashboard
# ============================================================================
def _dashboard() -> None:
    """Leveraged-Fund net positioning across the tracked currency futures."""
    st.markdown("#### CFTC Commitments of Traders — Leveraged-Fund positioning")
    st.caption(
        "Weekly speculative positioning from the CFTC (Traders in Financial "
        "Futures report, **Leveraged Funds** = hedge funds / CTAs). **Net** = long "
        "− short; **% OI** normalizes by contract size; the **z-score** is vs the "
        "3-year norm, so a crowded long/short stands out. Data is Tuesday's close, "
        "released Fridays. Specs short JPY = yen-funded carry."
    )

    win = 3 * 52
    rows: list[dict] = []
    hist: dict[str, tuple[pd.DataFrame, pd.Series]] = {}
    for ccy, contract in config.COT_CONTRACTS.items():
        df = get_cot(contract)
        if df.empty:
            continue
        z = metrics.rolling_zscore(df["net"], max(4, win))
        z_now = float(z.iloc[-1]) if not z.dropna().empty else None
        wk_chg = (float(df["net"].iloc[-1] - df["net"].iloc[-2])
                  if len(df) > 1 else None)
        rows.append({
            "CCY": ccy, "Contract": contract,
            "Net (contracts)": int(df["net"].iloc[-1]),
            "Net % OI": round(float(df["net_pct_oi"].iloc[-1]), 1),
            "Δ 1wk": int(wk_chg) if wk_chg is not None else None,
            "Z-score": round(z_now, 2) if z_now is not None else None,
            "Signal": metrics.zscore_label(z_now),
        })
        hist[ccy] = (df, z)

    if not rows:
        st.info("CFTC positioning did not resolve (the weekly feed may be busy).")
        return

    df_tbl = pd.DataFrame(rows)
    as_of = max(d.index[-1] for d, _ in hist.values())
    st.caption(f"Latest report: **{as_of.date().isoformat()}** (Tuesday close).")
    st.dataframe(
        df_tbl[["CCY", "Net (contracts)", "Net % OI", "Δ 1wk", "Z-score", "Signal"]],
        use_container_width=True, hide_index=True,
        column_config={
            "Net (contracts)": st.column_config.NumberColumn("Net (contracts)", format="%d"),
            "Net % OI": st.column_config.NumberColumn("Net % OI", format="%+.1f%%"),
            "Δ 1wk": st.column_config.NumberColumn("Δ 1wk", format="%+d"),
            "Z-score": st.column_config.NumberColumn(
                "Z-score", format="%+.2f", help="Net positioning vs its 3-year norm"),
        },
    )

    bar = df_tbl.sort_values("Net % OI")
    colors = [config.COLOR_DOVE if v >= 0 else config.COLOR_HAWK for v in bar["Net % OI"]]
    fig = go.Figure(go.Bar(
        x=bar["Net % OI"], y=bar["CCY"], orientation="h", marker_color=colors,
        text=[f"{v:+.1f}%" for v in bar["Net % OI"]], textposition="outside",
    ))
    fig.add_vline(x=0, line_color=config.COLOR_NEUTRAL, line_width=1)
    fig.update_layout(title="Leveraged-fund net positioning (% of open interest)",
                      xaxis_title="Net long ← 0 → net short is negative", yaxis_title="")
    fig.update_traces(cliponaxis=False)
    vmin, vmax = bar["Net % OI"].min(), bar["Net % OI"].max()
    fig.update_xaxes(range=[vmin - 4, vmax + 4])
    st.plotly_chart(style_fig(fig, 340), use_container_width=True)

    st.markdown("###### Inspect one currency")
    pick = st.selectbox("Currency", list(hist.keys()), key="cot_pick")
    d, z = hist[pick]
    start = d.index[-1] - pd.DateOffset(years=5)
    d5 = d[d.index >= start]
    z5 = z[z.index >= start].dropna()
    left, right = st.columns(2)
    with left:
        fig = go.Figure(go.Scatter(
            x=d5.index, y=d5["net"].values, name="Net contracts",
            line=dict(color=config.COLOR_ACCENT, width=2),
            fill="tozeroy", fillcolor="rgba(31,133,121,0.10)"))
        fig.add_hline(y=0, line_color=config.COLOR_NEUTRAL, line_width=1)
        fig.update_layout(title=f"{pick} — leveraged-fund net position",
                          xaxis_title="Date", yaxis_title="Net (contracts)")
        st.plotly_chart(style_fig(fig, 320), use_container_width=True)
    with right:
        fig = go.Figure(go.Scatter(
            x=z5.index, y=z5.values, name="Z-score",
            line=dict(color=config.COLOR_ACCENT, width=2)))
        for yv, dash in ((2, "dash"), (1, "dot"), (-1, "dot"), (-2, "dash")):
            fig.add_hline(y=yv, line_width=1, line_dash=dash, line_color=config.COLOR_GRID)
        fig.add_hline(y=0, line_width=1, line_color=config.COLOR_NEUTRAL)
        fig.update_layout(title=f"{pick} — positioning z-score (3y)",
                          xaxis_title="Date", yaxis_title="Z-score (σ)")
        st.plotly_chart(style_fig(fig, 320), use_container_width=True)

    st.caption(
        "Source: CFTC Public Reporting (Socrata), TFF futures-only, Leveraged "
        "Funds. Positioning is a contrarian-at-extremes gauge, not a timing signal."
    )


# ============================================================================
# Institutional COT report (deterministic + optional Claude narrative)
# ============================================================================
def _report_rows() -> tuple[list[dict], pd.Timestamp | None]:
    """Fetch and assemble the per-currency metrics rows for the COT report."""
    rows: list[dict] = []
    dates: list[pd.Timestamp] = []

    def _spot(ccy: str, as_of: pd.Timestamp | None) -> tuple[float | None, float | None]:
        s = get_usd_pair(ccy)
        if s.empty:
            return None, None
        now = float(s.iloc[-1])
        if as_of is None:
            return now, None
        prior = s[s.index <= as_of]
        if prior.empty:
            return now, None
        base = float(prior.iloc[-1])
        return now, (round((now / base - 1) * 100, 2) if base else None)

    udf = get_usd_index()
    if not udf.empty:
        as_of = udf.index[-1]
        dates.append(as_of)
        oi_1w = ((udf["oi"].iloc[-1] / udf["oi"].iloc[-2] - 1) * 100
                 if len(udf) > 1 and udf["oi"].iloc[-2] else None)
        row = cot_analytics.build_row(
            "USD", udf["lev_net"], None, None,
            float(udf["dealer_net"].iloc[-1]), float(udf["oi"].iloc[-1]), oi_1w)
        row["is_usd"] = True
        rows.append(row)

    for ccy, contract in config.COT_CONTRACTS.items():
        df = get_cot_full(contract)
        if df.empty:
            continue
        as_of = df.index[-1]
        dates.append(as_of)
        am_1w = (float(df["am_net"].iloc[-1] - df["am_net"].iloc[-2])
                 if len(df) > 1 else None)
        oi_1w = ((df["oi"].iloc[-1] / df["oi"].iloc[-2] - 1) * 100
                 if len(df) > 1 and df["oi"].iloc[-2] else None)
        row = cot_analytics.build_row(
            ccy, df["lev_net"], float(df["am_net"].iloc[-1]), am_1w,
            float(df["dealer_net"].iloc[-1]), float(df["oi"].iloc[-1]), oi_1w)
        spot_now, spot_chg = _spot(ccy, as_of)
        row["spot_now"], row["spot_chg"] = spot_now, spot_chg
        rows.append(row)

    return rows, (max(dates) if dates else None)


def _flow_read(r: dict) -> str:
    """One-line Hedge-Funds-vs-Asset-Managers flow read for a currency."""
    lev = r.get("net")
    am = r.get("am_net")
    if lev is None:
        return "No positioning data."
    lev_side = "long" if lev > 0 else "short"
    if am is None or pd.isna(am):
        return (f"Speculators net **{lev_side} {abs(lev):,.0f}** "
                "(Asset-Manager split n/a for the USD index).")
    am_side = "long" if am > 0 else "short"
    align = "aligned" if (lev > 0) == (am > 0) else "diverging"
    return (f"Hedge funds net **{lev_side} {abs(lev):,.0f}**; asset managers net "
            f"**{am_side} {abs(am):,.0f}** — *{align}*.")


def _report_markdown(rows: list[dict], cs: dict, as_of: pd.Timestamp | None) -> str:
    """Render the full report as a shareable Markdown desk note."""
    d = as_of.date().isoformat() if as_of is not None else "n/a"
    out = [f"# Institutional COT Positioning Report — {d}", "",
           "## 1. Executive Summary & Carry-Trade Health",
           f"- **Macro stance:** {cs['regime']}",
           f"- **Carry Stress Index:** {cs['score']}/100 "
           f"(funders {cs['funder_crowd']}, targets {cs['target_crowd']})",
           f"- {cs['verdict']}", "",
           "## 2. Institutional Positioning",
           "| CCY | Lev Net | 1W | 4W | OI Δ% | 3Y %ile | 3Y Z | Scenario |",
           "| :-- | --: | --: | --: | --: | --: | --: | :-- |"]
    for r in rows:
        if r.get("net") is None:
            continue
        out.append(
            f"| {r['ccy']} | {r['net']:,.0f} | {(r.get('net_1w') or 0):+,.0f} | "
            f"{(r.get('net_4w') or 0):+,.0f} | {(r.get('oi_1w_pct') or 0):+.1f} | "
            f"{r.get('percentile_3y')} | {r.get('zscore_3y')} | {r['table_scenario']} |")
    out += ["", "## 3. Scenario Analysis & Bias"]
    for r in rows:
        if r.get("net") is None:
            continue
        out += [f"### {r['ccy']} — {r['scenario']} ({r['band']}, {r.get('percentile_3y')}th pct)",
                f"- Flow: {_flow_read(r).replace('**','').replace('*','')}",
                f"- Bias: {r['bias'].replace('**','').replace('*','')}", ""]
    out += ["## 4. Educational Capsule & Limitations",
            "- **Leveraged Funds** = hedge funds/CTAs (momentum). **Asset Managers** "
            "= structural real-money. **Dealers** = sell-side hedgers — do not follow "
            "their net for momentum.",
            "- **3-day lag:** data is Tuesday's close, released Friday. If a "
            "high-impact event (NFP/CPI/central bank) hit Wed–Fri, discount the "
            "reading and wait for confirmation.",
            "- **Extremes (>90th / <10th pct)** are a risk-management trigger to "
            "stop *adding* leverage to a crowded trend — not an immediate reversal "
            "signal.",
            "- USD = ICE Dollar Index (Legacy non-commercials); its 5Y range is "
            "limited to available history (~2022+). NOK has no COT contract.",
            "", "_Source: CFTC Commitments of Traders (Socrata). Educational — not "
            "investment advice._"]
    return "\n".join(out)


def _llm_narrative(
    rows: list[dict], cs: dict, as_of: pd.Timestamp | None
) -> tuple[str | None, str | None]:
    """Optional Claude narrative, grounded strictly in the computed facts."""
    if not config.ANTHROPIC_API_KEY:
        return None, "no ANTHROPIC_API_KEY configured"
    try:
        import anthropic
    except ImportError:
        return None, "anthropic package not installed"

    facts = {
        "report_date": as_of.date().isoformat() if as_of is not None else None,
        "carry_stress": cs,
        "currencies": [{k: r.get(k) for k in (
            "ccy", "net", "net_1w", "net_4w", "percentile_3y", "zscore_3y",
            "band", "scenario", "oi_trend")} for r in rows],
    }
    system = (
        "You are a senior FX macro strategist writing a concise institutional desk "
        "note on CFTC futures positioning. Use ONLY the figures in the provided "
        "JSON — never invent, round away, or alter a number, and never introduce a "
        "currency not present. Ground every claim in the data. Tone: analytical, "
        "institutional, focused on capital flows and carry. Output GitHub-flavored "
        "Markdown, tight and skimmable. This is educational, not investment advice."
    )
    user = (
        "Write exactly two short sections from this positioning data:\n\n"
        "**Market Read** — 3–4 sentences on global risk appetite and carry-trade "
        "health, explicitly citing the carry stress score and the crowded legs.\n\n"
        "**Desk Calls** — one crisp bullet per currency with a directional bias "
        "consistent with its scenario and percentile.\n\n"
        f"DATA:\n```json\n{json.dumps(facts, default=str)}\n```"
    )
    try:
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        resp = client.messages.create(
            model="claude-opus-5",
            max_tokens=2000,
            output_config={"effort": "low"},
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return (text or None), (None if text else "empty response")
    except Exception as exc:  # keep the optional feature from ever crashing the tab
        return None, f"{exc.__class__.__name__}"


def _report() -> None:
    """The deterministic institutional COT positioning report."""
    st.markdown("## 📋 Institutional COT Positioning Report")
    st.caption(
        "Desk-grade, rule-based read of CFTC positioning (TFF Leveraged Funds + "
        "Asset Managers + Dealers; USD via the ICE Dollar Index). Every number is "
        "reproducible from the feed — no black box."
    )

    with st.spinner("Pulling CFTC positioning…"):
        rows, as_of = _report_rows()
    resolved = [r for r in rows if r.get("net") is not None]
    if not resolved:
        st.info("CFTC positioning did not resolve — the weekly feed may be busy.")
        return
    cs = cot_analytics.carry_stress(resolved)
    d = as_of.date().isoformat() if as_of is not None else "n/a"

    if config.ANTHROPIC_API_KEY:
        if st.toggle("✨ Polish with Claude (AI strategist narrative)", key="cot_llm"):
            with st.spinner("Claude is writing the desk note…"):
                narrative, err = _llm_narrative(resolved, cs, as_of)
            if narrative:
                st.markdown(narrative)
                st.caption("✨ AI narrative, grounded strictly in the figures below "
                           "(Claude adds no numbers). The rule-based report follows.")
                st.divider()
            else:
                st.warning(f"Claude polish unavailable ({err}). Showing the "
                           "rule-based report only.")
    else:
        st.caption("💡 Optional: set `ANTHROPIC_API_KEY` (env locally, Streamlit "
                   "secret online) to unlock a ✨ Claude-written strategist "
                   "narrative on top of this deterministic report.")

    st.markdown("### 1 · Executive Summary & Carry-Trade Health")
    st.caption(f"Latest report: **{d}** (Tuesday close, released Friday).")
    m1, m2, m3 = st.columns(3)
    m1.metric("Macro stance", cs["regime"].split(" (")[0])
    m2.metric("Carry Stress Index", f"{cs['score']:.0f} / 100" if cs["score"] is not None else "n/a")
    crowded = sorted((r for r in resolved if r.get("percentile_3y") is not None),
                     key=lambda r: abs((r["percentile_3y"] or 50) - 50), reverse=True)
    if crowded:
        top = crowded[0]
        m3.metric("Most stretched", top["ccy"], f"{top['percentile_3y']:.0f}th pct")
    st.markdown(f"**Carry read.** {cs['verdict']}  \n"
                f"Funding legs crowding **{cs['funder_crowd']}/100**, target legs "
                f"**{cs['target_crowd']}/100** (funders {', '.join(cot_analytics.FUNDERS)}; "
                f"targets {', '.join(cot_analytics.TARGETS)}).")

    st.markdown("### 2 · Institutional Positioning")
    tbl = pd.DataFrame([{
        "CCY": r["ccy"],
        "Lev Net": r["net"],
        "1W Δ": r.get("net_1w"),
        "4W Δ": r.get("net_4w"),
        "OI Δ%": r.get("oi_1w_pct"),
        "3Y %ile": r.get("percentile_3y"),
        "3Y Z": r.get("zscore_3y"),
        "Scenario": r["table_scenario"],
    } for r in resolved])
    st.dataframe(
        tbl, use_container_width=True, hide_index=True,
        column_config={
            "Lev Net": st.column_config.NumberColumn("Lev Net", format="%d"),
            "1W Δ": st.column_config.NumberColumn("1W Δ", format="%+d"),
            "4W Δ": st.column_config.NumberColumn("4W Δ", format="%+d"),
            "OI Δ%": st.column_config.NumberColumn("OI Δ%", format="%+.1f%%"),
            "3Y %ile": st.column_config.NumberColumn("3Y %ile", format="%.0f"),
            "3Y Z": st.column_config.NumberColumn("3Y Z", format="%+.2f"),
        },
    )
    st.caption(
        "**Scenario:** Accumulation = fresh capital extends the trend · Crowded = "
        "3Y extreme (>85 / <15) · Unwind = position cut against the trend · "
        "Covering = move without OI support · Neutral = consolidating."
    )

    st.markdown("### 3 · Scenario Analysis & Actionable Bias")
    for r in resolved:
        head = f"{r['ccy']} · {r['scenario']} · {r.get('percentile_3y')}th pct"
        with st.expander(head):
            st.markdown(f"- **Flow:** {_flow_read(r)}")
            st.markdown(f"- **OI trend:** {r['oi_trend']}")
            if r.get("spot_chg") is not None:
                st.markdown(f"- **Spot (Tue→now):** {r['spot_chg']:+.2f}% "
                            "(move since the COT cutoff — mind the 3-day lag).")
            st.markdown(f"- **Bias:** {r['bias']}")

    st.markdown("### 4 · Educational Capsule & Data Limitations")
    st.markdown(
        "- **Who's who.** *Leveraged Funds* (hedge funds/CTAs) are momentum, "
        "short-to-medium term. *Asset Managers* are structural real-money (pensions/"
        "insurers). *Dealers* hedge balance sheets — **don't** follow their net for "
        "momentum.\n"
        "- **The 3-day lag.** COT captures **Tuesday's** close but prints **Friday** "
        "3:30pm ET. If NFP/CPI or a central-bank decision landed Wed–Fri, discount "
        "the reading and wait for the next print to confirm.\n"
        "- **Using extremes.** A percentile **>90%** is **not** an instant short — "
        "it's a risk-management trigger to **stop adding leverage** to a crowded "
        "trend. Extremes can persist; they mark risk, not timing.\n"
        "- **Data notes.** USD = ICE Dollar Index (Legacy *non-commercials*, a "
        "category proxy); its 5Y range is limited to ~2022+. NOK has no COT contract."
    )

    st.divider()
    md = _report_markdown(resolved, cs, as_of)
    payload = {"generated_at": datetime.datetime.now(datetime.timezone.utc)
               .isoformat(timespec="seconds"), "report_date": d,
               "carry_stress": cs, "currencies": resolved}
    e1, e2 = st.columns(2)
    with e1:
        st.download_button("⬇️  Download report (Markdown)", data=md,
                           file_name=f"cot_report_{d}.md", mime="text/markdown",
                           use_container_width=True)
    with e2:
        st.download_button("⬇️  Download data (JSON)",
                           data=json.dumps(payload, indent=2, ensure_ascii=False,
                                           default=str),
                           file_name=f"cot_report_{d}.json",
                           mime="application/json", use_container_width=True)


def render() -> None:
    """Render the private positioning workspace (dashboard ↔ report switch).

    The weekly CFTC feed is loaded behind an explicit button so it never runs on
    the page's cold load — ``st.tabs`` renders every inner panel eagerly, so
    without this gate the COT fetch (~15–20s) would block the whole app on start.
    """
    st.caption("🔒 Private — CFTC Commitments-of-Traders positioning.")
    if not st.session_state.get("cot_loaded"):
        st.info(
            "The weekly CFTC COT feed loads on demand (~15–20s the first time, "
            "cached after). It's kept off the page's cold start so the rest of "
            "the dashboard opens fast."
        )
        if st.button("▶  Load positioning data"):
            st.session_state["cot_loaded"] = True
            st.rerun()
        return

    view = st.segmented_control(
        "View", ["Positioning dashboard", "📋 COT Report"],
        default="Positioning dashboard", key="positioning_view",
    )
    if view == "📋 COT Report":
        _report()
    else:
        _dashboard()
