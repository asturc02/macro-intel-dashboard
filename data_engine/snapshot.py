"""Cross-country snapshot assembly and the machine-readable macro summary.

Pulls the cached series from :mod:`data_engine.cache` and derives the per-economy
row used by every view (real rate, carry-vs-USD, stance, implied Sharpe, …), plus
the structured ``macro-summary/v1`` document for programmatic export.
"""

from __future__ import annotations

import datetime

import pandas as pd
import streamlit as st

import config
import fred
import metrics
import utils

from data_engine.cache import (
    explorer_series,
    get_cross_spot,
    get_cross_vol,
    get_fx_vol,
    get_series,
    metric_series,
)
from providers import central_banks

# Currencies whose actual policy rate has no free history feed (RBA/RBNZ blocked,
# BoJ fragile, SNB pending): their current level is taken from the maintained
# config/cb_rates.yaml instead of the stale OECD proxy.
_YAML_ONLY_RATES: frozenset[str] = frozenset({"JPY", "AUD", "NZD", "CHF"})


def _current_policy(currency: str, proxy_latest: float | None) -> float | None:
    """Prefer the maintained actual rate for feed-less banks; else the series value.

    For USD/EUR/GBP/CAD/NOK (live feeds) and BR/AR (Selic/BCRA overrides) the
    series value already *is* the actual rate, so it passes through. Only the
    YAML-only banks (JPY/AUD/NZD/CHF) are patched to their maintained level.
    """
    if currency in _YAML_ONLY_RATES:
        manual = central_banks._from_yaml(currency).rate
        if manual is not None:
            return manual
    return proxy_latest


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def build_snapshot(api_key: str) -> pd.DataFrame:
    """Build the cross-country macro snapshot used across the app.

    For every configured economy this resolves the latest policy rate, CPI YoY,
    unemployment, and 10Y yield, then derives the real rate, carry-vs-USD, 10Y
    differential, 6-month rate trajectory, monetary stance, FX volatility, and a
    volatility-adjusted carry ("implied Sharpe").

    Args:
        api_key: Resolved FRED key.

    Returns:
        A DataFrame indexed by country code with one row per economy.
    """
    us = config.COUNTRY_BY_CODE[config.BASE_COUNTRY]
    us_policy = _current_policy(
        us.currency, fred.latest(metric_series(us, "policy_rate", api_key))[1])
    us_y10 = fred.latest(metric_series(us, "y10", api_key))[1]

    rows: list[dict] = []
    for c in config.COUNTRIES:
        policy = _current_policy(
            c.currency, fred.latest(metric_series(c, "policy_rate", api_key))[1])
        cpi = fred.latest(metric_series(c, "cpi_yoy", api_key))[1]
        unemp = fred.latest(metric_series(c, "unemployment", api_key))[1]
        y10 = fred.latest(metric_series(c, "y10", api_key))[1]
        rate_chg = fred.change_over(metric_series(c, "policy_rate", api_key), 6)

        gdp_q = fred.latest(get_series(c.gdp_qoq, api_key, None))[1] if c.gdp_qoq else None
        gdp = round(((1 + gdp_q / 100) ** 4 - 1) * 100, 2) if gdp_q is not None else None

        carry = metrics.carry_vs_base(policy, us_policy)
        vol = get_fx_vol(c.currency) if c.currency != "USD" else None
        # Stance needs a policy-rate trajectory; without it (some EM), inflation
        # alone is not a stance signal, so report n/a rather than a false "Hawk".
        stance = (
            utils.stance_badge(
                metrics.classify_stance(rate_chg, cpi, c.inflation_target)
            )
            if policy is not None
            else "➖ n/a"
        )
        rows.append(
            {
                "code": c.code,
                "Economy": c.name,
                "CCY": c.currency,
                "Central Bank": c.central_bank,
                "Stance": stance,
                "Policy %": policy,
                "CPI YoY %": cpi,
                "Real Rate %": metrics.real_rate(policy, cpi),
                "10Y %": y10,
                "GDP %": gdp,
                "Carry vs USD": carry,
                "10Y vs US": metrics.yield_diff_vs_base(y10, us_y10),
                "Unemp %": unemp,
                "FX Vol %": round(vol, 1) if vol is not None else None,
                "Carry/Vol": metrics.implied_sharpe(carry, vol),
                "EM": c.is_emerging,
            }
        )
    return pd.DataFrame(rows).set_index("code")


def num(v: object) -> float | None:
    """Coerce a value to a JSON-safe float, mapping missing/NaN to ``None``."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else round(f, 4)


def clean_stance(badge: str) -> str | None:
    """Reduce a stance value (e.g. ``"Hawk"``) to a plain label for JSON."""
    for label in (config.HAWK, config.NEUTRAL, config.DOVE):
        if label in (badge or ""):
            return label
    return None


def _spread_series(kind: str, ref: object, api_key: str) -> pd.Series:
    """Resolve one macro spread to a date-indexed series (percentage points)."""
    if kind == "fred":
        return get_series(str(ref), api_key, None)
    code_a, code_b = ref  # type: ignore[misc]
    a = get_series(config.COUNTRY_BY_CODE[code_a].y10, api_key, None)
    b = get_series(config.COUNTRY_BY_CODE[code_b].y10, api_key, None)
    if a.empty or b.empty:
        return pd.Series(dtype="float64")
    joined = pd.concat([a, b], axis=1).dropna()
    if joined.empty:
        return pd.Series(dtype="float64")
    return (joined.iloc[:, 0] - joined.iloc[:, 1]).astype("float64")


def build_macro_summary(snap: pd.DataFrame, api_key: str) -> dict:
    """Assemble a structured, machine-readable macro summary for export.

    Args:
        snap: The cross-country snapshot (from :func:`build_snapshot`).
        api_key: Resolved FRED key.

    Returns:
        A JSON-serializable dict (schema ``macro-summary/v1``).
    """
    economies: list[dict] = []
    for c in config.COUNTRIES:
        row = snap.loc[c.code]
        growth = (fred.change_over(get_series(c.gdp_qoq, api_key, None), 12)
                  if c.gdp_qoq else None)
        infl = fred.change_over(metric_series(c, "cpi_yoy", api_key), 12)
        regime = (metrics.classify_regime(growth, infl)
                  if growth is not None and infl is not None else None)
        _, core = fred.latest(explorer_series(c, "core_cpi", api_key))
        _, gdp_yoy = fred.latest(explorer_series(c, "gdp_yoy", api_key))
        economies.append({
            "code": c.code, "name": c.name, "currency": c.currency,
            "central_bank": c.central_bank,
            "inflation_target": c.inflation_target,
            "is_emerging": bool(c.is_emerging),
            "stance": clean_stance(row["Stance"]),
            "regime": regime,
            "policy_rate": num(row["Policy %"]),
            "cpi_yoy": num(row["CPI YoY %"]),
            "core_cpi_yoy": num(core),
            "real_rate": num(row["Real Rate %"]),
            "unemployment": num(row["Unemp %"]),
            "gdp_annualized": num(row["GDP %"]),
            "gdp_yoy": num(gdp_yoy),
            "y10": num(row["10Y %"]),
            "carry_vs_usd": num(row["Carry vs USD"]),
            "y10_vs_us": num(row["10Y vs US"]),
            "fx_vol": num(row["FX Vol %"]),
            "carry_vol_ratio": num(row["Carry/Vol"]),
        })

    pairs: list[dict] = []
    for long_c, short_c in config.CARRY_PAIRS:
        cl = config.COUNTRY_BY_CODE[long_c]
        cs = config.COUNTRY_BY_CODE[short_c]
        p_long = num(snap.loc[long_c, "Policy %"])
        p_short = num(snap.loc[short_c, "Policy %"])
        carry = metrics.carry_vs_base(p_long, p_short)
        vol = get_cross_vol(cl.currency, cs.currency)
        pairs.append({
            "pair": f"{cl.currency}/{cs.currency}",
            "long": cl.currency, "short": cs.currency,
            "carry": num(carry), "fx_vol": num(vol),
            "carry_vol_ratio": num(metrics.implied_sharpe(carry, vol)),
            "spot": num(get_cross_spot(cl.currency, cs.currency)),
        })

    spreads: list[dict] = []
    for label, kind, ref, note in config.SPREADS:
        s = _spread_series(kind, ref, api_key)
        if s.empty:
            spreads.append({"name": label, "current": None, "mean_3y": None,
                            "z_score": None, "percentile_3y": None})
            continue
        window = max(4, config.ZSCORE_WINDOW_YEARS * metrics.periods_per_year(s.index))
        z = metrics.rolling_zscore(s, window).dropna()
        recent = s.tail(window)
        pct = float((recent < s.iloc[-1]).mean()) * 100.0 if len(recent) > 1 else None
        spreads.append({
            "name": label,
            "current": num(s.iloc[-1]), "mean_3y": num(recent.mean()),
            "z_score": num(z.iloc[-1]) if not z.empty else None,
            "percentile_3y": num(pct),
        })

    us_curve: dict[str, float | None] = {}
    for lbl in config.US_CURVE_ORDER:
        cs = get_series(config.US_CURVE[lbl], api_key, None)
        us_curve[lbl] = num(cs.iloc[-1]) if not cs.empty else None

    return {
        "schema": "macro-summary/v1",
        "generated_at": datetime.datetime.now(datetime.timezone.utc)
                        .isoformat(timespec="seconds"),
        "base_currency": config.COUNTRY_BY_CODE[config.BASE_COUNTRY].currency,
        "source": "Macro Intelligence Dashboard — Cristopher Astur",
        "disclaimer": "Educational use; free public data (FRED, national/official "
                      "statistics offices, ECB). Not investment advice.",
        "economies": economies,
        "carry_pairs": pairs,
        "spread_zscores": spreads,
        "us_yield_curve": us_curve,
    }
