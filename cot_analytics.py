"""Deterministic quant engine for the COT positioning report.

Pure, rule-based functions over already-fetched positioning numbers — no network,
no UI, no LLM. Given the same inputs they always produce the same metrics, bands,
scenarios and narrative, so the report is fully reproducible and unit-testable by
construction. Consumed by the report module in ``app.py``.

Terminology
-----------
* **Leveraged Funds** — hedge funds / CTAs (speculative momentum money).
* **Asset Managers** — pension/insurance (structural, slower money).
* **Dealers** — sell-side intermediaries (the TFF stand-in for "commercials").
* **Net** — long minus short contracts. **% OI** — net over open interest.
"""

from __future__ import annotations

import pandas as pd

# --- Diagnostic thresholds (documented, tunable in one place) ---------------
CROWDED_HIGH: float = 85.0   # percentile at/above this = crowded long / ceiling
CROWDED_LOW: float = 15.0    # percentile at/below this = crowded short / floor
EXTREME_HIGH: float = 90.0   # risk-management trigger (stop adding leverage)
EXTREME_LOW: float = 10.0
OI_MOVE: float = 1.0         # |OI 1w % change| above this counts as a real move
UNWIND_FRAC: float = 0.15    # 1w net change > this share of |net|, against the
                             # position, flags an unwind/liquidation

# Carry-trade legs.
FUNDERS: tuple[str, ...] = ("JPY", "CHF", "EUR")   # specs typically short
TARGETS: tuple[str, ...] = ("BRL", "MXN", "AUD")   # specs typically long


def percentile(current: float | None, lo: float | None, hi: float | None) -> float | None:
    """Position of ``current`` within a historical ``[lo, hi]`` range, 0–100.

    Args:
        current: Current net position.
        lo: Historical minimum (e.g. 3-year low).
        hi: Historical maximum.

    Returns:
        ``(current - lo) / (hi - lo) * 100`` clamped to [0, 100], or ``None`` when
        inputs are missing or the range is degenerate.
    """
    if current is None or lo is None or hi is None or hi <= lo:
        return None
    pct = (current - lo) / (hi - lo) * 100.0
    return round(max(0.0, min(100.0, pct)), 1)


def zscore(current: float | None, mean: float | None, std: float | None) -> float | None:
    """Standard-deviations of ``current`` from ``mean`` (``None`` if std is 0)."""
    if current is None or mean is None or std is None or std == 0:
        return None
    return round((current - mean) / std, 2)


def band(pct: float | None) -> str:
    """Map a percentile to a crowding band label."""
    if pct is None:
        return "n/a"
    if pct >= CROWDED_HIGH:
        return "Crowded Long"
    if pct <= CROWDED_LOW:
        return "Crowded Short"
    return "Healthy"


def oi_trend(net_change: float | None, oi_change: float | None) -> str:
    """Confirm trend strength from net-position vs open-interest changes.

    The classic 2×2: whether fresh capital is entering (position + OI both
    expanding) or the move is just position-covering (OI falling).

    Args:
        net_change: 1-week change in net position.
        oi_change: 1-week change in open interest (contracts or %; sign is used).

    Returns:
        A short label describing the flow quality.
    """
    if net_change is None or oi_change is None:
        return "n/a"
    rising_pos = net_change > 0
    rising_oi = oi_change > 0
    if abs(net_change) < 1e-9:
        return "Flat"
    if rising_pos and rising_oi:
        return "Fresh longs (new capital)"
    if not rising_pos and rising_oi:
        return "Fresh shorts (new capital)"
    if rising_pos and not rising_oi:
        return "Short covering (no new capital)"
    return "Long liquidation (no new capital)"


def classify_scenario(
    pct: float | None,
    net: float | None,
    net_1w: float | None,
    oi_chg_pct: float | None,
) -> tuple[str, str, str]:
    """Assign the market scenario (A/B/C/D) for one currency.

    Priority: an unwind (violent move against the position) is flagged first, then
    historical extremes (crowded), then trend expansion, else consolidation.

    Args:
        pct: 3-year percentile of the net position.
        net: Current net position.
        net_1w: 1-week change in net position.
        oi_chg_pct: 1-week open-interest % change.

    Returns:
        ``(code, scenario_label, table_label)`` — ``code`` in ``A/B/C/D/–``,
        ``table_label`` is the compact Module-2 word.
    """
    if net is None or net_1w is None:
        return "–", "Insufficient data", "n/a"

    against = (net > 0 and net_1w < 0) or (net < 0 and net_1w > 0)
    magnitude = abs(net_1w) / abs(net) if abs(net) > 1e-9 else 0.0
    oi_up = oi_chg_pct is not None and oi_chg_pct > OI_MOVE
    oi_down = oi_chg_pct is not None and oi_chg_pct < -OI_MOVE
    expanding = (net > 0 and net_1w > 0) or (net < 0 and net_1w < 0)

    if against and magnitude >= UNWIND_FRAC:
        return "D", "Unwind / forced liquidation", "Unwind"
    if pct is not None and (pct >= CROWDED_HIGH or pct <= CROWDED_LOW):
        return "B", "Crowded trade / reversal risk", "Crowded"
    if expanding and oi_up:
        return "A", "Trend expansion (fresh capital)", "Accumulation"
    if against and oi_down:
        return "C", "Position covering (no OI support)", "Covering"
    return "–", "Consolidation / neutral", "Neutral"


def actionable_bias(
    ccy: str, scenario_code: str, pct: float | None, net: float | None
) -> str:
    """Rule-based directional bias line for one currency (vs USD).

    Args:
        ccy: Currency code.
        scenario_code: The scenario code from :func:`classify_scenario`.
        pct: 3-year percentile.
        net: Current net position.

    Returns:
        A short, deterministic trading-bias sentence.
    """
    long_bias = net is not None and net > 0
    side = "long" if long_bias else "short"
    if scenario_code == "B":
        if pct is not None and pct >= CROWDED_HIGH:
            return (f"Positioning is a **crowded {side}** ({pct:.0f}th pct) — avoid "
                    f"adding {ccy} longs; manage risk, watch for reversal.")
        return (f"Positioning is a **crowded short** ({pct:.0f}th pct) — squeeze "
                f"risk; avoid fresh {ccy} shorts.")
    if scenario_code == "A":
        return (f"**Trend intact** — fresh capital backs the {side}; favour buying "
                f"dips in the prevailing {ccy} direction.")
    if scenario_code == "D":
        return (f"**Active unwind** — specs cutting the {side} fast; step aside "
                f"until the flush settles.")
    if scenario_code == "C":
        return (f"**Covering, not conviction** — move lacks new capital; fade "
                f"strength, low follow-through expected.")
    return f"Balanced positioning — no strong {ccy} bias from flows this week."


def carry_stress(rows: list[dict]) -> dict:
    """Compute the Carry-Trade Stress Index from per-currency percentiles.

    Crowding is measured on the carry legs: **funders** (specs short → *low*
    percentile is crowded) and **targets** (specs long → *high* percentile is
    crowded). When both legs are stretched the carry trade is crowded and prone to
    a violent unwind; when mid-range, carry is accumulating healthily.

    Args:
        rows: Per-currency dicts with ``ccy``, ``percentile_3y`` and ``net``.

    Returns:
        A dict with ``score`` (0–100 stress), ``regime`` (Risk-On/Off), ``verdict``
        and the leg readings.
    """
    by = {r["ccy"]: r for r in rows}
    funder_crowd, target_crowd, funder_net, target_net = [], [], [], []
    for c in FUNDERS:
        r = by.get(c)
        if r and r.get("percentile_3y") is not None:
            funder_crowd.append(100.0 - r["percentile_3y"])  # low pct = crowded short
            if r.get("net") is not None:
                funder_net.append(r["net"])
    for c in TARGETS:
        r = by.get(c)
        if r and r.get("percentile_3y") is not None:
            target_crowd.append(r["percentile_3y"])           # high pct = crowded long
            if r.get("net") is not None:
                target_net.append(r["net"])

    crowd_vals = funder_crowd + target_crowd
    if not crowd_vals:
        return {"score": None, "regime": "n/a", "verdict": "Insufficient data.",
                "funder_crowd": None, "target_crowd": None}
    score = round(sum(crowd_vals) / len(crowd_vals), 0)

    # Carry is "on" (Risk-On) when specs are net short funders and net long targets.
    carry_on = (funder_net and sum(funder_net) < 0) and (target_net and sum(target_net) > 0)
    regime = "Risk-On (carry active)" if carry_on else "Risk-Off / carry unwinding"

    if score >= 80:
        verdict = ("**Elevated carry-unwind risk** — both funding and target legs "
                   "are crowded; a risk-off shock could force a rapid unwind.")
    elif score >= 55:
        verdict = ("Carry accumulation **active and extending** — positioning is "
                   "committed but not yet at historic extremes.")
    else:
        verdict = ("Carry positioning **light / building** — room to add; little "
                   "crowding stress on the legs.")
    return {
        "score": score, "regime": regime, "verdict": verdict,
        "funder_crowd": round(sum(funder_crowd) / len(funder_crowd), 0) if funder_crowd else None,
        "target_crowd": round(sum(target_crowd) / len(target_crowd), 0) if target_crowd else None,
    }


def build_row(ccy: str, hist_net: pd.Series, am_net: float | None,
              am_1w: float | None, dealer_net: float | None,
              oi: float | None, oi_1w_pct: float | None) -> dict:
    """Assemble the full metrics row for one currency from its net-position history.

    Args:
        ccy: Currency code.
        hist_net: Weekly Leveraged-Funds (or spec) net-position history, ascending.
        am_net: Latest Asset-Manager net (``None`` for USD-index/Legacy).
        am_1w: Asset-Manager 1-week change.
        dealer_net: Latest Dealer/commercial net.
        oi: Latest open interest.
        oi_1w_pct: Open-interest 1-week % change.

    Returns:
        A dict of every field the report table and scenario logic need.
    """
    if hist_net is None or hist_net.empty:
        return {"ccy": ccy, "net": None}
    net = float(hist_net.iloc[-1])
    net_1w = float(net - hist_net.iloc[-2]) if len(hist_net) > 1 else None
    net_4w = float(net - hist_net.iloc[-5]) if len(hist_net) > 4 else None
    w3, w5 = hist_net.tail(156), hist_net.tail(260)
    pct3 = percentile(net, float(w3.min()), float(w3.max()))
    pct5 = percentile(net, float(w5.min()), float(w5.max()))
    z3 = zscore(net, float(w3.mean()), float(w3.std()))
    code, scen, tbl = classify_scenario(pct3, net, net_1w, oi_1w_pct)
    return {
        "ccy": ccy, "net": net, "net_1w": net_1w, "net_4w": net_4w,
        "am_net": am_net, "am_1w": am_1w, "dealer_net": dealer_net,
        "oi": oi, "oi_1w_pct": oi_1w_pct,
        "percentile_3y": pct3, "percentile_5y": pct5, "zscore_3y": z3,
        "band": band(pct3), "oi_trend": oi_trend(net_1w, oi_1w_pct),
        "scenario_code": code, "scenario": scen, "table_scenario": tbl,
        "bias": actionable_bias(ccy, code, pct3, net),
    }
