"""Tests for the central-bank board logic (no network)."""

from __future__ import annotations

import pandas as pd

import config
from data_engine import cb_board
from providers.central_banks import PolicyRate

TODAY = pd.Timestamp("2026-12-11")


def test_next_meeting_picks_earliest_future() -> None:
    dates = ["2026-11-01", "2026-12-16", "2027-01-27"]
    nxt, days = cb_board.next_meeting(dates, TODAY)
    assert nxt == pd.Timestamp("2026-12-16")
    assert days == 5


def test_next_meeting_all_past_or_empty() -> None:
    assert cb_board.next_meeting(["2026-01-01"], TODAY) == (None, None)
    assert cb_board.next_meeting([], TODAY) == (None, None)
    assert cb_board.next_meeting(["garbage"], TODAY) == (None, None)


def _pr(is_fallback: bool, as_of: str | None) -> PolicyRate:
    ts = pd.Timestamp(as_of) if as_of else None
    return PolicyRate("EUR", "ECB", 2.5, None, ts, ts, None, None, None,
                      "src", is_fallback=is_fallback)


def test_freshness_levels() -> None:
    # Manual (YAML) rate -> manual chip.
    assert cb_board._freshness(_pr(True, "2026-01-01"), TODAY) == "manual"
    # Live rate is ok even when the last change was months ago (ECB publishes
    # change-points only; an unchanged rate is still correct).
    assert cb_board._freshness(_pr(False, "2026-06-01"), TODAY) == "ok"
    # Live but no value -> broken.
    none_rate = PolicyRate("EUR", "ECB", None, None, None, None, None, None, None,
                           "src", is_fallback=False)
    assert cb_board._freshness(none_rate, TODAY) == "broken"


def test_yaml_files_load_all_banks() -> None:
    guidance = cb_board._load_yaml(str(config.CB_GUIDANCE_YAML))
    calendar = cb_board._load_yaml(str(config.CB_CALENDAR_YAML))
    board_ccys = {e["currency"] for e in config.CB_BOARD}
    assert board_ccys <= set(guidance)   # every bank has a guidance entry
    assert board_ccys <= set(calendar)   # every bank has a calendar entry
