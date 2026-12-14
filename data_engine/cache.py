"""Cached data-access layer: FRED, FX, and national-source series.

Every function here is either a thin ``@st.cache_data`` wrapper around a pure
HTTP client or the national-override dispatch table. Keeping them in one module
lets both the UI and :mod:`data_engine.snapshot` share the same cache entries.

This mirrors the data layer that currently lives in the legacy ``app.py``; it is
the canonical home going forward.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import streamlit as st

import abs_au
import cftc
import config
import fred
import fx
import national
from providers import central_banks


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_series(series_id: str | None, api_key: str, start: str | None) -> pd.Series:
    """Cached wrapper around :func:`fred.fetch_series`.

    Args:
        series_id: FRED series ID (``None``/empty returns an empty Series).
        api_key: Resolved FRED key (part of the cache key).
        start: Optional ISO start date.

    Returns:
        A date-indexed float Series (possibly empty).
    """
    if not series_id:
        return pd.Series(dtype="float64")
    return fred.fetch_series(series_id, api_key=api_key, start=start)


def metric_series(
    country: config.Country, metric: str, api_key: str, start: str | None = None
) -> pd.Series:
    """Return a display-ready series for a country metric.

    Handles the index-vs-YoY distinction: for economies whose CPI series is a
    price index (``cpi_is_index``), YoY is computed from full history and then
    sliced to the requested window, so short windows still yield a valid YoY.

    Args:
        country: The economy.
        metric: One of ``policy_rate`` / ``cpi_yoy`` / ``unemployment`` / ``y10``.
        api_key: Resolved FRED key.
        start: Optional ISO lower bound for the window.

    Returns:
        A date-indexed Series in display units (possibly empty).
    """
    override = NATIONAL_OVERRIDES.get((country.code, metric))
    series = override() if override is not None else pd.Series(dtype="float64")
    if series.empty:
        sid = getattr(country, metric)
        if sid and metric == "cpi_yoy" and country.cpi_is_index:
            series = fred.to_yoy(get_series(sid, api_key, None))
        elif sid:
            series = get_series(sid, api_key, start)
    if start and not series.empty:
        series = series[series.index >= pd.Timestamp(start)]
    return series


def explorer_series(
    country: config.Country, metric_key: str, api_key: str, start: str | None = None
) -> pd.Series:
    """Resolve any Time-Series Explorer metric, including the derived ones.

    Extends :func:`metric_series` with two computed metrics: ``gdp_yoy`` (YoY GDP
    compounded from the live QoQ series) and ``core_cpi`` (core CPI YoY from
    :data:`config.CORE_CPI`). Both are derived from full history then sliced.

    Args:
        country: The economy.
        metric_key: A key of :data:`config.METRIC_LABELS`.
        api_key: Resolved FRED key.
        start: Optional ISO lower bound for the window.

    Returns:
        A date-indexed Series in display units (possibly empty).
    """
    if metric_key == "gdp_yoy":
        qoq = get_series(country.gdp_qoq, api_key, None) if country.gdp_qoq else pd.Series(dtype="float64")
        series = fred.compound_yoy(qoq)
    elif metric_key == "core_cpi":
        spec = config.CORE_CPI.get(country.code)
        if spec is None:
            series = pd.Series(dtype="float64")
        else:
            sid, is_index = spec
            raw = get_series(sid, api_key, None)
            series = fred.to_yoy(raw) if is_index else raw
    else:
        return metric_series(country, metric_key, api_key, start)
    if start and not series.empty:
        series = series[series.index >= pd.Timestamp(start)]
    return series


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_release_dates(release_id: int, api_key: str) -> list[str]:
    """Cached wrapper around :func:`fred.fetch_release_dates`."""
    return fred.fetch_release_dates(release_id, api_key=api_key)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_fx_vol(currency: str) -> float | None:
    """Cached annualized realized FX volatility versus USD (percent)."""
    return fx.annualized_vol(currency)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_cross_vol(base: str, quote: str) -> float | None:
    """Cached annualized realized volatility of a ``base``/``quote`` cross rate."""
    return fx.cross_vol(base, quote)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_cross_spot(base: str, quote: str) -> float | None:
    """Cached latest spot for a ``base``/``quote`` cross rate (units of quote)."""
    s = fx.fetch_cross(base, quote, days=10)
    return float(s.iloc[-1]) if not s.empty else None


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_au_cpi_yoy() -> pd.Series:
    """Cached Australian CPI YoY from the ABS national feed (no key needed)."""
    return abs_au.fetch_cpi_yoy()


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_cot(contract: str) -> pd.DataFrame:
    """Cached CFTC leveraged-fund positioning history for one TFF contract."""
    return cftc.fetch_leveraged_positioning(contract)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_cot_full(contract: str) -> pd.DataFrame:
    """Cached full-category (Lev/AM/Dealer) TFF positioning for the report."""
    return cftc.fetch_tff_full(contract)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_usd_index() -> pd.DataFrame:
    """Cached ICE US Dollar Index positioning (Legacy non-commercial proxy)."""
    return cftc.fetch_usd_index()


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_usd_pair(currency: str) -> pd.Series:
    """Cached recent daily USD/<currency> spot series (for the Tue→now delta)."""
    return fx.fetch_usd_pair(currency, days=30)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_fx_history(currency: str, days: int = config.FX_HISTORY_DAYS) -> pd.Series:
    """Cached multi-year daily USD/<currency> spot history (for the FX beta panel).

    Units of ``currency`` per 1 USD; empty for USD or on failure.
    """
    return fx.fetch_usd_pair(currency, days=days)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def get_cb_history(currency: str, api_key: str = "") -> pd.Series:
    """Cached actual policy-rate history from a central bank's own feed.

    Keyless for EUR/GBP/CAD/NOK/SEK; the FRED key is only needed for USD. Returns
    empty on failure, so :func:`metric_series` falls back to the OECD proxy.
    """
    return central_banks.policy_rate_history(currency, api_key or None)


@st.cache_data(ttl=config.CACHE_TTL_SECONDS, show_spinner=False)
def _nat(name: str) -> pd.Series:
    """Cached dispatch to a national-source function by name."""
    return {
        "br_selic": national.br_selic,
        "br_ipca_yoy": national.br_ipca_yoy,
        "br_unemployment": national.br_unemployment,
        "ca_cpi_yoy": national.ca_cpi_yoy,
        "ca_unemployment": national.ca_unemployment,
        "no_cpi_yoy": national.no_cpi_yoy,
        "gb_cpi_yoy": national.gb_cpi_yoy,
        "ar_cpi_yoy": national.ar_cpi_yoy,
        "ar_policy_rate": national.ar_policy_rate,
        "ar_unemployment": national.ar_unemployment,
        "jp_cpi_yoy": national.jp_cpi_yoy,
        "nz_cpi_yoy": national.nz_cpi_yoy,
        "au_cpi_yoy": national.au_cpi_yoy,
    }[name]()


# (country_code, metric) -> a zero-arg callable returning the override Series.
# These replace stale/missing FRED series with authoritative national sources.
NATIONAL_OVERRIDES: dict[tuple[str, str], object] = {
    # Actual policy rates from each central bank's own feed (keyless), replacing
    # the lagging OECD monthly proxies. US stays on DFEDTARU (already actual);
    # JP/AU/NZ have no free history feed (patched at the current level in the
    # snapshot from config/cb_rates.yaml).
    ("EA", "policy_rate"): lambda: get_cb_history("EUR"),
    ("GB", "policy_rate"): lambda: get_cb_history("GBP"),
    ("CA", "policy_rate"): lambda: get_cb_history("CAD"),
    ("NO", "policy_rate"): lambda: get_cb_history("NOK"),
    ("AU", "cpi_yoy"): lambda: _nat("au_cpi_yoy"),
    ("BR", "policy_rate"): lambda: _nat("br_selic"),
    ("BR", "cpi_yoy"): lambda: _nat("br_ipca_yoy"),
    ("BR", "unemployment"): lambda: _nat("br_unemployment"),
    ("CA", "cpi_yoy"): lambda: _nat("ca_cpi_yoy"),
    ("CA", "unemployment"): lambda: _nat("ca_unemployment"),
    ("NO", "cpi_yoy"): lambda: _nat("no_cpi_yoy"),
    ("GB", "cpi_yoy"): lambda: _nat("gb_cpi_yoy"),
    ("AR", "cpi_yoy"): lambda: _nat("ar_cpi_yoy"),
    ("AR", "policy_rate"): lambda: _nat("ar_policy_rate"),
    ("AR", "unemployment"): lambda: _nat("ar_unemployment"),
    ("NZ", "cpi_yoy"): lambda: _nat("nz_cpi_yoy"),
    ("JP", "cpi_yoy"): lambda: _nat("jp_cpi_yoy"),
}

# Human-readable source labels for the Data Health panel.
SOURCE_LABEL: dict[tuple[str, str], str] = {
    ("EA", "policy_rate"): "ECB Data Portal (DFR)",
    ("GB", "policy_rate"): "BoE IADB (IUDBEDR)",
    ("CA", "policy_rate"): "BoC Valet (V39079)",
    ("NO", "policy_rate"): "Norges Bank (KPRA)",
    ("AU", "cpi_yoy"): "OECD SDMX (ABS dataflow dead)",
    ("BR", "policy_rate"): "BCB Selic (SGS 432, future-clamped)",
    ("BR", "cpi_yoy"): "IBGE IPCA",
    ("BR", "unemployment"): "IBGE PNAD mensal (6381)",
    ("CA", "cpi_yoy"): "StatCan (v41690973)",
    ("CA", "unemployment"): "StatCan LFS (v2062815)",
    ("NO", "cpi_yoy"): "OECD SDMX (SSB 03013 retired)",
    ("GB", "cpi_yoy"): "ONS (D7G7)",
    ("AR", "cpi_yoy"): "INDEC (datos.gob.ar)",
    ("AR", "policy_rate"): "BCRA 30d deposit (ArgentinaDatos)",
    ("AR", "unemployment"): "INDEC EPH (datos.gob.ar)",
    ("NZ", "cpi_yoy"): "OECD SDMX",
}
if config.ESTAT_APP_ID:  # label JP as e-Stat only when it will actually be used
    SOURCE_LABEL[("JP", "cpi_yoy")] = "e-Stat (0003427113)"


def warm_cache(api_key: str) -> None:
    """Pre-fetch all snapshot/health series and FX vols in parallel.

    FRED latency is highly variable; fetching ~50 series sequentially can take
    over a minute cold. Fanning the requests out across a thread pool turns that
    into roughly one round-trip. Each call populates the same ``st.cache_data``
    entries the rest of the app reads. Safe because the workers do pure HTTP.

    Args:
        api_key: Resolved FRED key.
    """
    series_ids: set[str] = set(config.US_CURVE.values())
    series_ids.update({config.SPREAD_10Y_2Y, config.SPREAD_10Y_3M})
    for c in config.COUNTRIES:
        for attr in ("policy_rate", "cpi_yoy", "unemployment", "y10", "gdp_qoq"):
            sid = getattr(c, attr)
            if sid:
                series_ids.add(sid)
    for label, sid, transform, note in (
        config.LEADING_EMPLOYMENT + config.LEADING_INFLATION
    ):
        series_ids.add(sid)
    for sid, _is_index in config.CORE_CPI.values():  # core CPI (explorer metric)
        series_ids.add(sid)
    currencies = [c.currency for c in config.COUNTRIES if c.currency != "USD"]

    with ThreadPoolExecutor(max_workers=10) as pool:
        for sid in series_ids:
            pool.submit(get_series, sid, api_key, None)
        for ccy in currencies:
            pool.submit(get_fx_vol, ccy)
        for long_c, short_c in config.CARRY_PAIRS:  # cross-pair vol & spot
            base = config.COUNTRY_BY_CODE[long_c].currency
            quote = config.COUNTRY_BY_CODE[short_c].currency
            pool.submit(get_cross_vol, base, quote)
            pool.submit(get_cross_spot, base, quote)
        for _name, rid, _tier in config.KEY_RELEASES:
            pool.submit(get_release_dates, rid, api_key)
        nat_names = ["br_selic", "br_ipca_yoy", "br_unemployment", "ca_cpi_yoy",
                     "ca_unemployment", "no_cpi_yoy", "gb_cpi_yoy", "ar_cpi_yoy",
                     "ar_policy_rate", "ar_unemployment", "nz_cpi_yoy", "au_cpi_yoy"]
        if config.ESTAT_APP_ID:
            nat_names.append("jp_cpi_yoy")
        for nat_name in nat_names:
            pool.submit(_nat, nat_name)
        for cb_ccy in ("EUR", "GBP", "CAD", "NOK"):  # actual CB rate histories
            pool.submit(get_cb_history, cb_ccy)
        for _label, sid, _note in config.DOLLAR_INDICES:  # dollar indices (daily)
            pool.submit(get_series, sid, api_key, None)
        for c in config.COUNTRIES:  # multi-year FX history for the rate-diff beta
            if c.currency != "USD" and not c.is_emerging:
                pool.submit(get_fx_history, c.currency)
