"""Central-bank board view (Section 2A + 2F).

Renders the assembled board as a dense, colour-scored table (hawkish = warm,
dovish = cool), a KPI strip, an upcoming-meetings list with a countdown and an
.ics export. All data comes from :func:`data_engine.cb_board.get_board`.
"""

from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pandas as pd
import streamlit as st

import config
from data_engine.cb_board import get_board

_ART = timezone(timedelta(hours=-3))  # Argentina time (UTC-3)
_WARM = "rgba(239,68,68,0.18)"   # hawkish / hiking
_COOL = "rgba(16,185,129,0.18)"  # dovish / cutting
_FRESH_DOT = {"ok": "🟢", "manual": "⚪", "broken": "🔴", "late": "🟠"}

_DISPLAY = ["Bank", "CCY", "Policy %", "Last change", "Δ3m", "Δ6m", "Δ12m",
            "Stance", "Guidance", "CPI %", "Real %", "2Y−policy",
            "Next meeting", "Days", "Fresh"]


def _tint_change(val: object) -> str:
    """Warm for hikes, cool for cuts (policy-change columns)."""
    if val is None or pd.isna(val):
        return ""
    if val > 0:
        return f"background-color: {_WARM}"
    if val < 0:
        return f"background-color: {_COOL}"
    return ""


def _tint_stance(val: object) -> str:
    s = str(val)
    if s == config.HAWK:
        return f"background-color: {_WARM}"
    if s == config.DOVE:
        return f"background-color: {_COOL}"
    return ""


def _kpis(df: pd.DataFrame) -> None:
    hawks = int((df["Stance"] == config.HAWK).sum())
    doves = int((df["Stance"] == config.DOVE).sum())
    upcoming = df.dropna(subset=["Days"]).sort_values("Days")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Hawkish banks", hawks)
    c2.metric("Dovish banks", doves)
    if not upcoming.empty:
        nxt = upcoming.iloc[0]
        c3.metric("Next decision", f"{nxt['CCY']} · {int(nxt['Days'])}d",
                  nxt["Next meeting"])
    live = int((df["Freshness"] == "ok").sum())
    c4.metric("Live rate feeds", f"{live}/{len(df)}")


def _ics(meetings: list[tuple[str, str, str]]) -> bytes:
    """Build a minimal all-day VCALENDAR for the upcoming meetings."""
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//Macro Intelligence//CB Calendar//EN"]
    for ccy, bank, date in meetings:
        d = date.replace("-", "")
        lines += ["BEGIN:VEVENT", f"UID:{ccy}-{d}@macro-intel",
                  f"DTSTAMP:{now}", f"DTSTART;VALUE=DATE:{d}",
                  f"SUMMARY:{ccy} — {bank} rate decision", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines).encode("utf-8")


def render(api_key: str) -> None:
    """Render the central-bank board tab."""
    st.caption(
        "One row per bank: the **actual** policy rate (not an OECD proxy), when it "
        "last changed, the 3/6/12-month path, stance, hand-set guidance, next "
        "meeting, and an expected-path proxy (2Y − policy; US only for now). "
        "Hawkish/hiking = warm, dovish/cutting = cool."
    )
    df = get_board(api_key)
    if df.empty:
        st.info("Central-bank board unavailable right now.")
        return

    _kpis(df)
    st.write("")

    view = df.copy()
    view["Fresh"] = view["Freshness"].map(lambda s: f"{_FRESH_DOT.get(s, '⚪')} {s}")
    styler = (
        view[_DISPLAY].style
        .map(_tint_change, subset=["Δ3m", "Δ6m", "Δ12m"])
        .map(_tint_stance, subset=["Stance"])
        .format({"Δ3m": "{:+.2f}", "Δ6m": "{:+.2f}", "Δ12m": "{:+.2f}",
                 "CPI %": "{:.2f}", "Real %": "{:.2f}", "2Y−policy": "{:+.2f}",
                 "Days": "{:.0f}"}, na_rep="n/a")
    )
    st.dataframe(styler, use_container_width=True, hide_index=True, height=460)

    st.download_button(
        "⬇️  Board (CSV)",
        df.to_csv(index=False).encode("utf-8"),
        file_name="central_bank_board.csv", mime="text/csv",
    )

    # --- Upcoming meetings (Section 2F) --------------------------------------
    st.markdown("##### 📅 Upcoming decisions")
    st.caption("Dates from the maintained calendar YAML. Times aren't published "
               "there yet, so only dates are shown (ART = UTC−3).")
    upcoming = df.dropna(subset=["Days"]).sort_values("Days")
    if upcoming.empty:
        st.info("No upcoming meetings in the calendar — update config/cb_calendar.yaml.")
        return
    meet_tbl = upcoming[["CCY", "Bank", "Next meeting", "Days", "Guidance"]].copy()
    meet_tbl.columns = ["CCY", "Bank", "Date", "Days until", "Guidance"]
    st.dataframe(meet_tbl, use_container_width=True, hide_index=True)

    meetings = [(r["CCY"], r["Bank"], r["Next meeting"])
                for _, r in upcoming.iterrows()]
    st.download_button(
        "⬇️  Add to calendar (.ics)", _ics(meetings),
        file_name="cb_meetings.ics", mime="text/calendar",
    )
