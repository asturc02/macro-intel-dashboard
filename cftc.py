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
