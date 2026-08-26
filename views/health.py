"""Data Health panel — which series resolved, with source & vintage."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import config
import fred
import utils
from data_engine import NATIONAL_OVERRIDES, SOURCE_LABEL, metric_series


def render(api_key: str, snap: pd.DataFrame | None = None) -> None:
    """Render the Data Health table.

    Args:
        api_key: Resolved FRED key.
        snap: Unused; kept for signature parity with the other views.
    """
    st.markdown("###### Data health — series coverage, source & vintage")
    st.caption(
        "Every configured data series (FRED + national/official sources) and "
        "whether it resolved, with its source and latest date. ‘n/a’ = no free "
        "series exists for that cell. Transparency by design."
    )
    rows = []
    fields = [
        ("Policy rate", "policy_rate"),
        ("CPI YoY", "cpi_yoy"),
        ("Unemployment", "unemployment"),
        ("10Y yield", "y10"),
        ("Real GDP QoQ", "gdp_qoq"),
    ]
    for c in config.COUNTRIES:
        for label, attr in fields:
            has_override = (c.code, attr) in NATIONAL_OVERRIDES
            sid = getattr(c, attr)
            if not has_override and not sid:
                rows.append({"Economy": c.name, "Metric": label,
                             "Series ID": "—", "Latest": "n/a", "Value": "n/a"})
                continue
            series = metric_series(c, attr, api_key)
            source = SOURCE_LABEL.get((c.code, attr), sid)
            d, v = fred.latest(series)
            rows.append({
                "Economy": c.name, "Metric": label, "Series ID": source,
                "Latest": d.date().isoformat() if d is not None else "n/a",
                "Value": utils.fmt(v),
            })
    df = pd.DataFrame(rows)
    ok = (df["Value"] != "n/a").sum()
    st.metric("Series resolved", f"{ok} / {len(df)}")
    st.dataframe(df, use_container_width=True, hide_index=True)
