"""Unit tests for the validation/freshness layer (no network)."""

from __future__ import annotations

import pandas as pd

from core import validation as v

TODAY = pd.Timestamp("2026-12-11")


def _monthly(last: str, n: int = 24, value: float = 3.0) -> pd.Series:
    idx = pd.date_range(end=last, periods=n, freq="MS")
    return pd.Series([value] * n, index=idx)


def test_fresh_monthly_is_ok() -> None:
    s = _monthly("2026-11-01")
    check = v.validate_series(s, cadence="monthly", lag_days=20, today=TODAY)
    assert check.status == v.OK
    assert check.age_days == 40  # 2026-11-01 -> 2026-12-11


def test_future_date_is_broken() -> None:
    s = pd.Series([13.75], index=[pd.Timestamp("2027-01-27")])
    check = v.validate_series(s, cadence="daily", today=TODAY)
    assert check.status == v.BROKEN
    assert any("future" in m for m in check.messages)


def test_stale_series_flagged() -> None:
    late = v.validate_series(_monthly("2026-09-01"), cadence="monthly",
                             lag_days=20, today=TODAY)
    assert late.status == v.LATE  # ~101d old > 51d expected, < 3x
    dead = v.validate_series(_monthly("2025-01-01"), cadence="monthly",
                             lag_days=20, today=TODAY)
    assert dead.status == v.BROKEN  # ~1y old > 3x expected


def test_out_of_bounds() -> None:
    s = _monthly("2026-11-01", value=250.0)
    check = v.validate_series(s, cadence="monthly", bounds=(-5, 60), today=TODAY)
    assert check.status == v.BROKEN
    assert any("outside" in m for m in check.messages)


def test_jump_detected() -> None:
    idx = pd.date_range(end="2026-11-01", periods=3, freq="MS")
    s = pd.Series([3.0, 3.1, 20.0], index=idx)
    check = v.validate_series(s, cadence="monthly", max_jump=5.0, today=TODAY)
    assert check.status == v.LATE
    assert any("jump" in m for m in check.messages)


def test_empty_is_broken() -> None:
    check = v.validate_series(pd.Series(dtype="float64"), today=TODAY)
    assert check.status == v.BROKEN


def test_duplicate_latest_date_is_handled() -> None:
    # A duplicated max date must not raise (loc[max] would return a Series).
    idx = pd.to_datetime(["2026-10-01", "2026-11-01", "2026-11-01"])
    s = pd.Series([3.0, 3.1, 3.1], index=idx)
    check = v.validate_series(s, cadence="monthly", lag_days=20, today=TODAY)
    assert check.value == 3.1
    assert check.status == v.OK


def test_drop_future_clamps_to_today() -> None:
    idx = pd.to_datetime(["2026-12-01", "2026-12-10", "2027-01-27"])
    s = pd.Series([13.5, 13.75, 13.75], index=idx)
    clamped = v.drop_future(s, today=TODAY)
    assert clamped.index.max() == pd.Timestamp("2026-12-10")
    assert len(clamped) == 2
