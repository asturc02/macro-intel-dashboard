"""Central-bank board (Section 2A): one assembled row per bank.

Composes, for the full G10 + BRL + ARS: the *actual* policy rate and the date it
last changed (``providers.central_banks``), the 3/6/12-month change, the stance
(``metrics.classify_stance`` on the actual 6-month trajectory vs target), the real
policy rate, the hand-set guidance tag and next meeting (YAML), and an
expected-path proxy (2Y − policy, US only for now). Each row also carries a
freshness status for its rate.

This lives in ``data_engine`` (not ``core``) because it uses the cached data
layer; the pure pieces it relies on — stance, change windows, validation — are
tested on their own.
"""

from __future__ import annotations

from functools import lru_cache

import pandas as pd
import streamlit as st
import yaml

import config
import fred
import metrics
from data_engine.cache import SOURCE_LABEL, get_series, metric_series
from providers import central_banks as cb
from providers.central_banks import PolicyRate


@lru_cache(maxsize=4)
def _load_yaml(path: str) -> dict:
    """Load and cache a YAML config file (empty dict on failure)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError):
        return {}


def next_meeting(
    dates: list, today: pd.Timestamp
) -> tuple[pd.Timestamp | None, int | None]:
    """Return the next meeting date after ``today`` and the days until it.

    Pure: ``dates`` is the raw list from the calendar YAML (ISO strings/dates).
    """
    upcoming = []
    for d in dates or []:
        try:
            ts = pd.Timestamp(d).normalize()
        except (ValueError, TypeError):
            continue
        if ts >= today:
            upcoming.append(ts)
    if not upcoming:
        return None, None
    nxt = min(upcoming)
    return nxt, int((nxt - today).days)


def _cpi_latest(entry: dict, api_key: str) -> float | None:
    """Latest headline CPI YoY for a board entry (country override or FRED series)."""
    code = entry.get("country")
    if code:
        series = metric_series(config.COUNTRY_BY_CODE[code], "cpi_yoy", api_key)
        return float(series.iloc[-1]) if not series.empty else None
    sid = entry.get("cpi_series")
    if sid:
        _, val = fred.latest(get_series(sid, api_key, None))
        return val
    return None


def _freshness(rate: cb.PolicyRate, today: pd.Timestamp | None = None) -> str:
    """Freshness chip for a policy rate: manual / ok / broken.

    A policy rate that simply hasn't changed in months is still correct, and some
    feeds (ECB DFR) only publish change-points — so age of the last observation is
    not staleness here. A live feed that returned a value is ``ok``; a hand-set
    value is ``manual``; only a missing value is ``broken``. (Economic series get
    the age-based freshness check separately, in Data Health.)
    """
    if rate.is_fallback:
        return "manual"
    return "broken" if rate.rate is None else "ok"


def _policy_for(entry: dict, api_key: str) -> PolicyRate:
    """Resolve a board entry's policy rate.

    G10 banks come from the live central-bank feeds; Brazil and Argentina come
    from their national override series (BCB Selic / BCRA deposit proxy), from
    which the current level, last-change date and 3/6/12m changes are derived with
    the same helpers.
    """
    ccy = entry["currency"]
    code = entry.get("country")
    if code in ("BR", "AR"):
        country = config.COUNTRY_BY_CODE[code]
        series = metric_series(country, "policy_rate", api_key)
        if not series.empty:
            return PolicyRate(
                currency=ccy, bank=country.central_bank,
                rate=round(float(series.iloc[-1]), 4), rate_lower=None,
                as_of=series.index[-1], last_change=cb._last_change(series),
                chg_3m=cb._change_over(series, 3), chg_6m=cb._change_over(series, 6),
                chg_12m=cb._change_over(series, 12),
                source=SOURCE_LABEL.get((code, "policy_rate"), "national"),
            )
    return cb.policy_rate(ccy, api_key)


def build_board(api_key: str) -> pd.DataFrame:
    """Assemble the central-bank board as a DataFrame (one row per bank)."""
    guidance = _load_yaml(str(config.CB_GUIDANCE_YAML))
    calendar = _load_yaml(str(config.CB_CALENDAR_YAML))
    today = pd.Timestamp.now().normalize()

    rows: list[dict] = []
    for entry in config.CB_BOARD:
        ccy = entry["currency"]
        pr = _policy_for(entry, api_key)
        country = (config.COUNTRY_BY_CODE.get(entry["country"])
                   if entry.get("country") else None)
        bank = pr.bank if not pr.is_fallback else (
            country.central_bank if country else entry.get("bank", ccy))
        target = country.inflation_target if country else entry.get("target", 2.0)

        cpi = _cpi_latest(entry, api_key)
        stance = metrics.classify_stance(pr.chg_6m, cpi, target)
        real = metrics.real_rate(pr.rate, cpi)
        nxt, days = next_meeting(calendar.get(ccy, []), today)

        expected = None
        if entry.get("two_year") and pr.rate is not None:
            _, y2 = fred.latest(get_series(entry["two_year"], api_key, None))
            if y2 is not None:
                expected = round(y2 - pr.rate, 2)

        guide = guidance.get(ccy, {})
        rate_disp = ("n/a" if pr.rate is None
                     else f"{pr.rate_lower:.2f}–{pr.rate:.2f}"
                     if pr.rate_lower is not None else f"{pr.rate:.2f}")

        rows.append({
            "Bank": bank,
            "CCY": ccy,
            "Policy %": rate_disp,
            "Rate": pr.rate,
            "Last change": pr.last_change.date().isoformat() if pr.last_change is not None else "n/a",
            "Δ3m": pr.chg_3m,
            "Δ6m": pr.chg_6m,
            "Δ12m": pr.chg_12m,
            "Stance": stance,
            "Guidance": str(guide.get("guidance", "—")).title(),
            "CPI %": round(cpi, 2) if cpi is not None else None,
            "Real %": round(real, 2) if real is not None else None,
            "2Y−policy": expected,
            "Next meeting": nxt.date().isoformat() if nxt is not None else "n/a",
            "Days": days if days is not None else None,
            "Note": guide.get("note", ""),
            "Source": pr.source,
            "Freshness": _freshness(pr, today),
        })
    return pd.DataFrame(rows)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_board(api_key: str) -> pd.DataFrame:
    """Cached central-bank board (one network fan-out per cache lifetime)."""
    return build_board(api_key)
