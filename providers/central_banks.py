"""Central-bank policy-rate providers — the *actual* rate, not an OECD proxy.

Each ``fetch_*`` hits one central bank's own free feed and returns
``(rate, as_of)`` where ``as_of`` is the date the rate last changed (or the last
observation). :func:`policy_rate` is the dispatcher the app calls: it tries the
live feed and, for banks with no free programmatic feed (BoJ, RBA, RBNZ, and SNB
until a parser lands), falls back to the hand-maintained ``config/cb_rates.yaml``.

Live feeds
----------
* **USD** FRED ``DFEDTARU``/``DFEDTARL`` (target range; needs the FRED key)
* **EUR** ECB Data Portal ``FM/B.U2.EUR.4F.KR.DFR.LEV`` (deposit facility rate)
* **GBP** Bank of England IADB ``IUDBEDR`` (Bank Rate)
* **CAD** Bank of Canada Valet ``V39079`` (overnight target)
* **NOK** Norges Bank ``IR/B.KPRA.SD.R`` (key policy rate)
* **SEK** Riksbank SWEA ``SECBREPOEFF`` (policy rate)

All feeds are free and keyless except the Fed (free FRED key).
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

_UA: dict[str, str] = {"User-Agent": "Mozilla/5.0"}
_TIMEOUT: int = 25
_CB_RATES_YAML: Path = config.BASE_DIR / "config" / "cb_rates.yaml"


@dataclass
class PolicyRate:
    """One central bank's current policy rate.

    Attributes:
        currency: ISO currency code (``"USD"``).
        bank: Human-readable central-bank name.
        rate: Policy rate in percent (upper bound for the Fed range), or ``None``.
        rate_lower: Lower bound of the target range (Fed only), else ``None``.
        as_of: Date the rate was last set/observed, or ``None``.
        source: Short label of where the value came from.
        is_fallback: ``True`` when served from the manual YAML, not a live feed.
    """

    currency: str
    bank: str
    rate: float | None
    rate_lower: float | None
    as_of: pd.Timestamp | None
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


# --- Individual live feeds --------------------------------------------------
def fetch_fed(api_key: str) -> tuple[float, float, pd.Timestamp]:
    """Fed funds target *range*: returns ``(upper, lower, as_of)`` in percent."""
    def _one(sid: str) -> tuple[float, pd.Timestamp]:
        resp = _get("https://api.stlouisfed.org/fred/series/observations",
                    params={"series_id": sid, "api_key": api_key,
                            "file_type": "json", "sort_order": "desc", "limit": 1})
        obs = resp.json()["observations"][0]
        return float(obs["value"]), pd.Timestamp(obs["date"])
    upper, as_of = _one("DFEDTARU")
    lower, _ = _one("DFEDTARL")
    return upper, lower, as_of


def fetch_ecb() -> tuple[float, pd.Timestamp]:
    """ECB deposit facility rate (the effective policy rate since 2022)."""
    resp = _get("https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV",
                params={"lastNObservations": 1},
                headers={"Accept": "text/csv", "User-Agent": "Mozilla/5.0"})
    row = list(csv.DictReader(io.StringIO(resp.text)))[-1]
    return float(row["OBS_VALUE"]), pd.Timestamp(row["TIME_PERIOD"])


def fetch_boe() -> tuple[float, pd.Timestamp]:
    """Bank of England Bank Rate, from the IADB CSV export (series IUDBEDR)."""
    url = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"
           "?csv.x=yes&SeriesCodes=IUDBEDR&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
           "&Datefrom=01/Jan/2015&Dateto=now")
    resp = _get(url)
    rows = [r for r in csv.reader(io.StringIO(resp.text)) if len(r) >= 2 and r[1].strip()]
    date_str, value = rows[-1][0], rows[-1][1]
    return float(value), pd.Timestamp(pd.to_datetime(date_str, format="%d %b %Y"))


def fetch_boc() -> tuple[float, pd.Timestamp]:
    """Bank of Canada overnight rate target (Valet series V39079)."""
    resp = _get("https://www.bankofcanada.ca/valet/observations/V39079/json",
                params={"recent": 5})
    obs = resp.json()["observations"][-1]
    return float(obs["V39079"]["v"]), pd.Timestamp(obs["d"])


def fetch_norges() -> tuple[float, pd.Timestamp]:
    """Norges Bank key policy rate (dataflow IR, series B.KPRA.SD.R)."""
    resp = _get("https://data.norges-bank.no/api/data/IR/B.KPRA.SD.R",
                params={"format": "sdmx-json", "lastNObservations": 1})
    payload = resp.json()
    # Norges returns SDMX-JSON with a singular ``structure`` (not ``structures``).
    struct = (payload["data"].get("structure")
              or (payload["data"].get("structures") or [None])[0])
    periods = [v["id"] for v in struct["dimensions"]["observation"][0]["values"]]
    series = next(iter(payload["data"]["dataSets"][0]["series"].values()))
    idx, val = next(iter(series["observations"].items()))
    return float(val[0]), pd.Timestamp(periods[int(idx)])


def fetch_riksbank() -> tuple[float, pd.Timestamp]:
    """Riksbank policy rate (SWEA series SECBREPOEFF)."""
    resp = _get("https://api.riksbank.se/swea/v1/Observations/Latest/SECBREPOEFF")
    data = resp.json()
    return float(data["value"]), pd.Timestamp(data["date"])


# currency -> (bank name, fetcher function *name*, source label). The name is
# resolved from the module at call time so tests can monkeypatch the fetcher.
_LIVE = {
    "EUR": ("ECB", "fetch_ecb", "ECB Data Portal (DFR)"),
    "GBP": ("Bank of England", "fetch_boe", "BoE IADB (IUDBEDR)"),
    "CAD": ("Bank of Canada", "fetch_boc", "BoC Valet (V39079)"),
    "NOK": ("Norges Bank", "fetch_norges", "Norges Bank (KPRA)"),
    "SEK": ("Riksbank", "fetch_riksbank", "Riksbank SWEA (SECBREPOEFF)"),
}


@lru_cache(maxsize=1)
def _fallback_table() -> dict:
    """Load and cache the manual fallback YAML (empty dict if missing)."""
    try:
        with open(_CB_RATES_YAML, encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError):
        return {}


def _from_yaml(currency: str) -> PolicyRate:
    """Build a PolicyRate from the manual fallback table."""
    row = _fallback_table().get(currency, {})
    as_of = pd.Timestamp(row["as_of"]) if row.get("as_of") else None
    return PolicyRate(
        currency=currency, bank=row.get("bank", currency),
        rate=row.get("rate"), rate_lower=None, as_of=as_of,
        source=f"manual ({config.BASE_DIR.name}/config/cb_rates.yaml)",
        is_fallback=True,
    )


def policy_rate(currency: str, api_key: str | None = None) -> PolicyRate:
    """Return the current policy rate for ``currency``.

    Tries the live central-bank feed; on any failure (or for banks with no free
    feed) falls back to ``config/cb_rates.yaml``. Never raises — an all-unknown
    result (``rate=None``) is the graceful floor.

    Args:
        currency: ISO currency code.
        api_key: FRED key (only needed for USD).

    Returns:
        A :class:`PolicyRate`.
    """
    if currency == "USD":
        if api_key:
            try:
                upper, lower, as_of = fetch_fed(api_key)
                return PolicyRate("USD", "Federal Reserve", upper, lower, as_of,
                                  "FRED (DFEDTARU/DFEDTARL)")
            except Exception:
                pass
        return _from_yaml("USD")

    if currency in _LIVE:
        bank, fetcher_name, label = _LIVE[currency]
        try:
            rate, as_of = globals()[fetcher_name]()
            return PolicyRate(currency, bank, rate, None, as_of, label)
        except Exception:
            return _from_yaml(currency)

    # No live feed wired (JPY, AUD, NZD, CHF) -> manual table.
    return _from_yaml(currency)
