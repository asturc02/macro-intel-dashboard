"""Central-bank policy-rate providers — the *actual* rate, not an OECD proxy.

Each ``fetch_*_history`` returns the full date-indexed policy-rate series from one
central bank's own free feed; :func:`policy_rate_history` dispatches by currency
and :func:`policy_rate` derives the current level, the date it last *changed*, and
3/6/12-month changes from that history. Banks with no free programmatic feed
(BoJ, RBA, RBNZ, and SNB until a parser lands) fall back to the hand-maintained
``config/cb_rates.yaml`` (a single current value; deltas then show n/a).

Live feeds
----------
* **USD** FRED ``DFEDTARU`` (upper) + ``DFEDTARL`` (lower) — target range
* **EUR** ECB Data Portal ``FM/B.U2.EUR.4F.KR.DFR.LEV`` (deposit facility rate)
* **GBP** Bank of England IADB ``IUDBEDR`` (Bank Rate)
* **CAD** Bank of Canada Valet ``V39079`` (overnight target)
* **NOK** Norges Bank ``IR/B.KPRA.SD.R`` (key policy rate)
* **SEK** Riksbank SWEA ``SECBREPOEFF`` (policy rate)
"""

from __future__ import annotations

import csv
import io
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd
import requests
import yaml

import config
from core.validation import drop_future

_UA: dict[str, str] = {"User-Agent": "Mozilla/5.0"}
_TIMEOUT: int = 25
_CB_RATES_YAML: Path = config.BASE_DIR / "config" / "cb_rates.yaml"


@dataclass
class PolicyRate:
    """One central bank's current policy rate and recent trajectory.

    Attributes:
        currency: ISO currency code.
        bank: Human-readable central-bank name.
        rate: Current policy rate in percent (upper bound for the Fed), or ``None``.
        rate_lower: Lower bound of the target range (Fed only), else ``None``.
        as_of: Latest observation date, or ``None``.
        last_change: Date the rate last *changed*, or ``None``.
        chg_3m / chg_6m / chg_12m: Cumulative change (pp) over the window, or ``None``.
        source: Short label of where the value came from.
        is_fallback: ``True`` when served from the manual YAML, not a live feed.
    """

    currency: str
    bank: str
    rate: float | None
    rate_lower: float | None
    as_of: pd.Timestamp | None
    last_change: pd.Timestamp | None
    chg_3m: float | None
    chg_6m: float | None
    chg_12m: float | None
    source: str
    is_fallback: bool = False


def _get(url: str, *, params: dict | None = None, headers: dict | None = None,
         retries: int = 2) -> requests.Response:
    """GET with a timeout and simple backoff; raises on final failure."""
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, params=params, headers=headers or _UA,
                                timeout=_TIMEOUT)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last = exc
            time.sleep(0.5 * (attempt + 1))
    raise last  # type: ignore[misc]


def _series(pairs: list[tuple[pd.Timestamp, float]]) -> pd.Series:
    """Build an ascending, future-clamped Series from (date, value) pairs."""
    if not pairs:
        return pd.Series(dtype="float64")
    s = pd.Series({d: v for d, v in pairs}).sort_index()
    return drop_future(s)


# --- Live history feeds ------------------------------------------------------
def fetch_fred_history(series_id: str, api_key: str) -> pd.Series:
    """Full daily history of a FRED series (ascending)."""
    resp = _get("https://api.stlouisfed.org/fred/series/observations",
                params={"series_id": series_id, "api_key": api_key,
                        "file_type": "json", "observation_start": "2010-01-01"})
    pairs = [(pd.Timestamp(o["date"]), float(o["value"]))
             for o in resp.json()["observations"] if o["value"] not in (".", "")]
    return _series(pairs)


def fetch_ecb_history() -> pd.Series:
    """ECB deposit facility rate history (the effective policy rate)."""
    resp = _get("https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV",
                headers={"Accept": "text/csv", "User-Agent": "Mozilla/5.0"})
    rows = csv.DictReader(io.StringIO(resp.text))
    pairs = [(pd.Timestamp(r["TIME_PERIOD"]), float(r["OBS_VALUE"]))
             for r in rows if r.get("OBS_VALUE")]
    return _series(pairs)


def fetch_boe_history() -> pd.Series:
    """Bank of England Bank Rate history (IADB series IUDBEDR)."""
    url = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"
           "?csv.x=yes&SeriesCodes=IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
           "&Datefrom=01/Jan/2010&Dateto=now")
    resp = _get(url)
    pairs = []
    for row in csv.reader(io.StringIO(resp.text)):
        if len(row) >= 2 and row[1].strip():
            try:
                pairs.append((pd.Timestamp(pd.to_datetime(row[0], format="%d %b %Y")),
                              float(row[1])))
            except (ValueError, TypeError):
                continue
    return _series(pairs)


def fetch_boc_history() -> pd.Series:
    """Bank of Canada overnight rate target history (Valet V39079)."""
    resp = _get("https://www.bankofcanada.ca/valet/observations/V39079/json",
                params={"start_date": "2010-01-01"})
    pairs = []
    for o in resp.json()["observations"]:
        try:
            pairs.append((pd.Timestamp(o["d"]), float(o["V39079"]["v"])))
        except (KeyError, ValueError, TypeError):
            continue
    return _series(pairs)


def fetch_norges_history() -> pd.Series:
    """Norges Bank key policy-rate history (dataflow IR, series B.KPRA.SD.R)."""
    resp = _get("https://data.norges-bank.no/api/data/IR/B.KPRA.SD.R",
                params={"format": "sdmx-json", "startPeriod": "2010-01-01"})
    payload = resp.json()
    struct = (payload["data"].get("structure")
              or (payload["data"].get("structures") or [None])[0])
    periods = [v["id"] for v in struct["dimensions"]["observation"][0]["values"]]
    series = next(iter(payload["data"]["dataSets"][0]["series"].values()))
    pairs = [(pd.Timestamp(periods[int(i)]), float(v[0]))
             for i, v in series["observations"].items() if v and v[0] is not None]
    return _series(pairs)


def fetch_riksbank_history() -> pd.Series:
    """Riksbank policy-rate history (SWEA series SECBREPOEFF)."""
    resp = _get("https://api.riksbank.se/swea/v1/Observations/SECBREPOEFF/2010-01-01")
    pairs = [(pd.Timestamp(o["date"]), float(o["value"])) for o in resp.json()]
    return _series(pairs)


# currency -> (bank, history fetcher *name*, source label)
_LIVE = {
    "EUR": ("ECB", "fetch_ecb_history", "ECB Data Portal (DFR)"),
    "GBP": ("Bank of England", "fetch_boe_history", "BoE IADB (IUDBEDR)"),
    "CAD": ("Bank of Canada", "fetch_boc_history", "BoC Valet (V39079)"),
    "NOK": ("Norges Bank", "fetch_norges_history", "Norges Bank (KPRA)"),
    "SEK": ("Riksbank", "fetch_riksbank_history", "Riksbank SWEA (SECBREPOEFF)"),
}


@lru_cache(maxsize=1)
def _fallback_table() -> dict:
    try:
        with open(_CB_RATES_YAML, encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError):
        return {}


# --- Derived helpers ---------------------------------------------------------
def _last_change(series: pd.Series) -> pd.Timestamp | None:
    """Date the value last differed from the previous observation."""
    if series.empty:
        return None
    changed = series[series.ne(series.shift(1)) & series.shift(1).notna()]
    return changed.index[-1] if not changed.empty else series.index[0]


def _change_over(series: pd.Series, months: int) -> float | None:
    """Cumulative change (pp) over the trailing ``months`` window."""
    if series.empty:
        return None
    last_date = series.index[-1]
    ref = series.loc[:last_date - pd.DateOffset(months=months)]
    if ref.empty:
        return None
    return round(float(series.iloc[-1] - ref.iloc[-1]), 4)


def policy_rate_history(currency: str, api_key: str | None = None) -> pd.Series:
    """Return the policy-rate history Series for ``currency`` (empty on failure)."""
    try:
        if currency == "USD":
            return fetch_fred_history("DFEDTARU", api_key) if api_key else pd.Series(dtype="float64")
        if currency in _LIVE:
            return globals()[_LIVE[currency][1]]()
    except Exception:
        return pd.Series(dtype="float64")
    return pd.Series(dtype="float64")


def _from_yaml(currency: str) -> PolicyRate:
    row = _fallback_table().get(currency, {})
    as_of = pd.Timestamp(row["as_of"]) if row.get("as_of") else None
    return PolicyRate(
        currency=currency, bank=row.get("bank", currency), rate=row.get("rate"),
        rate_lower=None, as_of=as_of, last_change=as_of,
        chg_3m=None, chg_6m=None, chg_12m=None,
        source="manual (config/cb_rates.yaml)", is_fallback=True,
    )


def policy_rate(currency: str, api_key: str | None = None) -> PolicyRate:
    """Return the current policy rate + trajectory for ``currency``.

    Derives current level, last-change date and 3/6/12m changes from the live
    history; falls back to ``config/cb_rates.yaml`` when no live feed exists or a
    fetch fails. Never raises.
    """
    hist = policy_rate_history(currency, api_key)
    if hist.empty:
        return _from_yaml(currency)

    bank = ("Federal Reserve" if currency == "USD"
            else _LIVE.get(currency, (currency,))[0])
    label = ("FRED (DFEDTARU/DFEDTARL)" if currency == "USD"
             else _LIVE[currency][2])
    lower = None
    if currency == "USD" and api_key:
        try:
            low_hist = fetch_fred_history("DFEDTARL", api_key)
            lower = float(low_hist.iloc[-1]) if not low_hist.empty else None
        except Exception:
            lower = None

    return PolicyRate(
        currency=currency, bank=bank, rate=round(float(hist.iloc[-1]), 4),
        rate_lower=lower, as_of=hist.index[-1], last_change=_last_change(hist),
        chg_3m=_change_over(hist, 3), chg_6m=_change_over(hist, 6),
        chg_12m=_change_over(hist, 12), source=label,
    )
