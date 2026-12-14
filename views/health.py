"""Data Health panel — coverage, source, vintage, and a validation pass.

Runs :func:`core.validation.validate_series` over every configured series and
surfaces the result: a traffic-light status per cell, a summary count, and an
explicit list of every stale / future-dated / out-of-bounds failure. A separate
section shows the freshness of the live central-bank rate feeds behind the board.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import config
import fred
import utils
from core import validation as v
from data_engine import NATIONAL_OVERRIDES, SOURCE_LABEL, metric_series
from data_engine.cb_board import get_board

# attr -> (cadence, release-lag days, sane bounds). Bounds are deliberately wide
# (ARS inflation/rates run very high) — the live signals are future dates and
# staleness, not tight range policing.
_RULES: dict[str, tuple[str, int, tuple[float, float]]] = {
    "policy_rate": ("monthly", 45, (-5.0, 400.0)),
    "cpi_yoy": ("monthly", 50, (-30.0, 600.0)),
    "unemployment": ("monthly", 80, (0.0, 60.0)),
    "y10": ("monthly", 35, (-5.0, 200.0)),  # yields should be daily; flag the OECD lag
    "gdp_qoq": ("quarterly", 130, (-40.0, 40.0)),
}
_DOT = {v.OK: "🟢", v.LATE: "🟠", v.BROKEN: "🔴"}
_FRESH_DOT = {"ok": "🟢", "manual": "⚪", "late": "🟠", "broken": "🔴"}

_FIELDS = [
    ("Policy rate", "policy_rate"), ("CPI YoY", "cpi_yoy"),
    ("Unemployment", "unemployment"), ("10Y yield", "y10"),
    ("Real GDP QoQ", "gdp_qoq"),
]


def render(api_key: str, snap: pd.DataFrame | None = None) -> None:
    """Render the Data Health table with a validation pass."""
    st.markdown("###### Data health — coverage, source, vintage & validation")
    st.caption(
        "Every configured series (FRED + national/official) is fetched and run "
        "through the validation layer: it flags future-dated, stale (cadence + "
        "release lag), and out-of-bounds observations. ‘n/a’ = no free series "
        "exists for that cell (a genuine gap, not a failure)."
    )

    rows: list[dict] = []
    failures: list[str] = []
    for c in config.COUNTRIES:
        for label, attr in _FIELDS:
            has_override = (c.code, attr) in NATIONAL_OVERRIDES
            sid = getattr(c, attr)
            if not has_override and not sid:
                rows.append({"Economy": c.name, "Metric": label, "Source": "—",
                             "Latest": "n/a", "Value": "n/a", "Age (d)": None,
                             "Status": "— n/a"})
                continue

            series = metric_series(c, attr, api_key)
            cadence, lag, bounds = _RULES[attr]
            check = v.validate_series(series, cadence=cadence, lag_days=lag,
                                      bounds=bounds)
            d, val = fred.latest(series)
            rows.append({
                "Economy": c.name, "Metric": label,
                "Source": SOURCE_LABEL.get((c.code, attr), sid),
                "Latest": d.date().isoformat() if d is not None else "n/a",
                "Value": utils.fmt(val),
                "Age (d)": check.age_days,
                "Status": f"{_DOT.get(check.status, '🔴')} {check.status}",
            })
            if check.status != v.OK:
                failures.append(f"**{c.name} · {label}** ({check.status}) — "
                                f"{'; '.join(check.messages)}")

    df = pd.DataFrame(rows)
    resolved = int((df["Value"] != "n/a").sum())
    broken = sum(1 for r in rows if r["Status"].endswith(v.BROKEN))
    late = sum(1 for r in rows if r["Status"].endswith(v.LATE))
    ok = sum(1 for r in rows if r["Status"].endswith(v.OK))

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Series resolved", f"{resolved} / {len(df)}")
    k2.metric("🟢 OK", ok)
    k3.metric("🟠 Late", late)
    k4.metric("🔴 Broken", broken)

    if failures:
        with st.expander(f"⚠️ {len(failures)} series need attention", expanded=True):
            for msg in failures:
                st.markdown(f"- {msg}")

    st.dataframe(df, use_container_width=True, hide_index=True, height=440)

    # --- Central-bank rate feeds (the board's live sources) ------------------
    st.markdown("###### Central-bank policy-rate feeds")
    st.caption(
        "Freshness of the **actual** policy-rate feeds behind the Central banks "
        "tab. (The Executive board's policy column still uses the OECD proxy "
        "series above — swapping it to these live feeds is the next step.)"
    )
    board = get_board(api_key)
    if not board.empty:
        feeds = board[["CCY", "Bank", "Source", "Last change", "Freshness"]].copy()
        feeds["Freshness"] = feeds["Freshness"].map(
            lambda s: f"{_FRESH_DOT.get(s, '⚪')} {s}")
        st.dataframe(feeds, use_container_width=True, hide_index=True)
