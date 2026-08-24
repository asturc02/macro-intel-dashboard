"""CFTC Commitments of Traders (COT) client — Traders in Financial Futures.

Fetches weekly futures positioning from the CFTC's free Socrata "Public Reporting
Environment" API (no key required). We use the **Traders in Financial Futures
(TFF)** report and isolate the **Leveraged Funds** category — hedge funds and CTAs,
i.e. the speculative money whose positioning drives FX carry trades.

Positioning is reported every Tuesday and released the following Friday. No
Streamlit or UI logic here; failures degrade to an empty DataFrame so the rest of
the dashboard is unaffected.
"""

from __future__ import annotations

import pandas as pd
import requests

import config

_HEADERS: dict[str, str] = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
_T: int = max(30, config.REQUEST_TIMEOUT_SECONDS)
_COLUMNS: tuple[str, ...] = ("long", "short", "oi", "net", "net_pct_oi")


def _empty() -> pd.DataFrame:
    """Return an empty positioning DataFrame with the expected columns."""
    return pd.DataFrame(columns=list(_COLUMNS))


def fetch_leveraged_positioning(
    contract_market_name: str, weeks: int = 209
) -> pd.DataFrame:
    """Fetch Leveraged-Funds positioning history for one TFF contract.

    Args:
        contract_market_name: Exact CFTC ``contract_market_name`` (e.g.
            ``"JAPANESE YEN"``); see :data:`config.COT_CONTRACTS`.
        weeks: Number of most-recent weekly reports to request (~209 ≈ 4 years).

    Returns:
        A date-indexed DataFrame (ascending) with columns ``long``, ``short``,
        ``oi`` (open interest), ``net`` (long − short) and ``net_pct_oi`` (net as
        a percentage of open interest). Empty on any failure.
    """
    params = {
        "$select": ("report_date_as_yyyy_mm_dd,lev_money_positions_long,"
                    "lev_money_positions_short,open_interest_all"),
        "$where": f"contract_market_name='{contract_market_name}'",
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$limit": weeks,
    }
    try:
        rows = requests.get(config.CFTC_TFF_URL, params=params,
                            headers=_HEADERS, timeout=_T).json()
    except (requests.RequestException, ValueError):
        return _empty()
    if not isinstance(rows, list):
        return _empty()

    records: list[tuple] = []
    for r in rows:
        try:
            date = pd.Timestamp(r["report_date_as_yyyy_mm_dd"])
            long = float(r["lev_money_positions_long"])
            short = float(r["lev_money_positions_short"])
            oi = float(r["open_interest_all"])
        except (KeyError, TypeError, ValueError):
            continue
        records.append((date, long, short, oi))
    if not records:
        return _empty()

    df = pd.DataFrame(records, columns=["date", "long", "short", "oi"]).set_index("date")
    df = df.sort_index()
    df["net"] = df["long"] - df["short"]
    df["net_pct_oi"] = (df["net"] / df["oi"].where(df["oi"] != 0) * 100.0)
    return df


_FULL_COLUMNS: tuple[str, ...] = (
    "lev_net", "am_net", "dealer_net", "oi",
)


def _empty_full() -> pd.DataFrame:
    """Empty full-category positioning DataFrame."""
    return pd.DataFrame(columns=list(_FULL_COLUMNS))


def fetch_tff_full(contract_market_name: str, weeks: int = 300) -> pd.DataFrame:
    """Fetch all TFF trader categories for one contract (report generator).

    Args:
        contract_market_name: Exact CFTC ``contract_market_name``.
        weeks: Weekly reports to request (~300 ≈ 5.7 years, covers 3Y & 5Y).

    Returns:
        Date-indexed (ascending) DataFrame with net positions ``lev_net`` (Leveraged
        Funds), ``am_net`` (Asset Managers), ``dealer_net`` (Dealers) and ``oi``
        (open interest). Empty on failure.
    """
    params = {
        "$select": ("report_date_as_yyyy_mm_dd,lev_money_positions_long,"
                    "lev_money_positions_short,asset_mgr_positions_long,"
                    "asset_mgr_positions_short,dealer_positions_long_all,"
                    "dealer_positions_short_all,open_interest_all"),
        "$where": f"contract_market_name='{contract_market_name}'",
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$limit": weeks,
    }
    try:
        rows = requests.get(config.CFTC_TFF_URL, params=params,
                            headers=_HEADERS, timeout=_T).json()
    except (requests.RequestException, ValueError):
        return _empty_full()
    if not isinstance(rows, list):
        return _empty_full()

    records: list[tuple] = []
    for r in rows:
        try:
            date = pd.Timestamp(r["report_date_as_yyyy_mm_dd"])
            lev = float(r["lev_money_positions_long"]) - float(r["lev_money_positions_short"])
            am = float(r["asset_mgr_positions_long"]) - float(r["asset_mgr_positions_short"])
            deal = float(r["dealer_positions_long_all"]) - float(r["dealer_positions_short_all"])
            oi = float(r["open_interest_all"])
        except (KeyError, TypeError, ValueError):
            continue
        records.append((date, lev, am, deal, oi))
    if not records:
        return _empty_full()
    df = pd.DataFrame(records,
                      columns=["date", "lev_net", "am_net", "dealer_net", "oi"])
    return df.set_index("date").sort_index()


def fetch_usd_index(weeks: int = 300) -> pd.DataFrame:
    """Fetch ICE US Dollar Index positioning from the CFTC Legacy report.

    The USD Index has no TFF contract, so the Legacy report is used: its
    **non-commercial** category is the large-speculator proxy (mapped to
    ``lev_net`` for a uniform schema) and **commercial** is mapped to
    ``dealer_net``. Asset-Manager detail is unavailable (``am_net`` is NaN). This
    Socrata resource holds ~2022→present, so USD 5Y ranges fall back to available
    history — flagged in the report.

    Returns:
        Same schema as :func:`fetch_tff_full` (``am_net`` all NaN). Empty on failure.
    """
    params = {
        "$select": ("report_date_as_yyyy_mm_dd,noncomm_positions_long_all,"
                    "noncomm_positions_short_all,comm_positions_long_all,"
                    "comm_positions_short_all,open_interest_all"),
        "$where": "market_and_exchange_names='USD INDEX - ICE FUTURES U.S.'",
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$limit": weeks,
    }
    try:
        rows = requests.get(config.CFTC_LEGACY_URL, params=params,
                            headers=_HEADERS, timeout=_T).json()
    except (requests.RequestException, ValueError):
        return _empty_full()
    if not isinstance(rows, list):
        return _empty_full()

    records: list[tuple] = []
    for r in rows:
        try:
            date = pd.Timestamp(r["report_date_as_yyyy_mm_dd"])
            spec = float(r["noncomm_positions_long_all"]) - float(r["noncomm_positions_short_all"])
            comm = float(r["comm_positions_long_all"]) - float(r["comm_positions_short_all"])
            oi = float(r["open_interest_all"])
        except (KeyError, TypeError, ValueError):
            continue
        records.append((date, spec, float("nan"), comm, oi))
    if not records:
        return _empty_full()
    df = pd.DataFrame(records,
                      columns=["date", "lev_net", "am_net", "dealer_net", "oi"])
    return df.set_index("date").sort_index()
