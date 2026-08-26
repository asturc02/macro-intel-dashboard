"""US economic calendar (free FRED release schedule) — folded into Executive."""

from __future__ import annotations

import datetime
from urllib.parse import quote

import pandas as pd
import streamlit as st

import config
from data_engine import get_release_dates


def _gcal_link(title: str, date_iso: str) -> str:
    """Build a Google Calendar 'add event' template URL for an all-day event."""
    start = date_iso.replace("-", "")
    end = (datetime.date.fromisoformat(date_iso) + datetime.timedelta(days=1)
           ).isoformat().replace("-", "")
    text = quote(f"{title} — US data release")
    details = quote("US macro data release date (FRED schedule). Free feed has "
                    "dates only, not consensus/forecast.")
    return (f"https://www.google.com/calendar/render?action=TEMPLATE&text={text}"
            f"&dates={start}/{end}&details={details}")


def _build_ics(events: list[tuple[str, str]]) -> str:
    """Build an iCalendar (.ics) document of all-day events."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//Macro Intelligence//US Calendar//EN", "CALSCALE:GREGORIAN"]
    for i, (title, date_iso) in enumerate(events):
        start = date_iso.replace("-", "")
        end = (datetime.date.fromisoformat(date_iso) + datetime.timedelta(days=1)
               ).isoformat().replace("-", "")
        lines += ["BEGIN:VEVENT", f"UID:{start}-{i}@macro-intel",
                  f"DTSTART;VALUE=DATE:{start}", f"DTEND;VALUE=DATE:{end}",
                  f"SUMMARY:{title} (US data)", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def render(api_key: str) -> None:
    """Render the US economic calendar.

    Args:
        api_key: Resolved FRED key.
    """
    st.markdown("###### US economic calendar")
    st.caption(
        "Upcoming release dates for the major US indicators, from FRED's official "
        "release schedule. The free feed provides the **dates**, not consensus / "
        "forecast numbers (those require a paid provider)."
    )
    today = datetime.date.today()
    today_iso = today.isoformat()

    rows: list[dict] = []
    ics_events: list[tuple[str, str]] = []
    for name, rid, tier in config.KEY_RELEASES:
        dates = sorted(d for d in get_release_dates(rid, api_key) if d >= today_iso)
        if not dates:
            continue
        nxt = dates[0]
        days = (datetime.date.fromisoformat(nxt) - today).days
        rows.append({
            "Release": name, "Next release": nxt, "In (days)": days,
            "Impact": tier, "Add to Google Calendar": _gcal_link(name, nxt),
        })
        ics_events.extend((name, d) for d in dates[:4])

    if not rows:
        st.info("No upcoming release dates resolved.")
        return

    df = pd.DataFrame(rows).sort_values("In (days)").reset_index(drop=True)
    st.dataframe(
        df, use_container_width=True, hide_index=True,
        column_config={
            "In (days)": st.column_config.NumberColumn("In (days)", format="%d d"),
            "Add to Google Calendar": st.column_config.LinkColumn(
                "Add to Google Calendar", display_text="📅 Add"),
        },
    )

    ics_events.sort(key=lambda e: e[1])
    st.download_button(
        "⬇️ Download .ics  (import into Google / Apple / Outlook)",
        data=_build_ics(ics_events), file_name="us_macro_calendar.ics",
        mime="text/calendar",
    )
    st.caption(
        "The .ics bundles the next few dates of each release. Google Calendar → "
        "Settings → Import & export → Import."
    )
