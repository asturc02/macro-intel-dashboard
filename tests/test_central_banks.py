"""Tests for the central-bank policy-rate providers (no network).

Live history fetchers are monkeypatched; the YAML fallback reads the real file.
"""

from __future__ import annotations

import pandas as pd

from providers import central_banks as cb


def test_yaml_fallback_for_blocked_bank() -> None:
    """JPY has no live feed, so it must come from config/cb_rates.yaml."""
    p = cb.policy_rate("JPY")
    assert p.is_fallback is True
    assert p.rate is not None
    assert p.bank == "Bank of Japan"
    assert p.chg_3m is None  # no history -> no deltas


def test_live_success(monkeypatch) -> None:
    hist = pd.Series([1.0, 1.23],
                     index=pd.to_datetime(["2026-06-01", "2026-09-16"]))
    monkeypatch.setattr(cb, "fetch_ecb_history", lambda: hist)
    p = cb.policy_rate("EUR")
    assert p.is_fallback is False
    assert p.rate == 1.23
    assert p.last_change == pd.Timestamp("2026-09-16")
    assert p.source.startswith("ECB")


def test_live_failure_falls_back(monkeypatch) -> None:
    def boom() -> pd.Series:
        raise RuntimeError("feed down")
    monkeypatch.setattr(cb, "fetch_ecb_history", boom)
    p = cb.policy_rate("EUR")
    assert p.is_fallback is True


def test_fed_range(monkeypatch) -> None:
    def fake_fred(series_id: str, api_key: str) -> pd.Series:
        idx = pd.to_datetime(["2026-07-01", "2026-09-17"])
        top = 4.0 if series_id == "DFEDTARU" else 3.75
        return pd.Series([top - 0.25, top], index=idx)
    monkeypatch.setattr(cb, "fetch_fred_history", fake_fred)
    p = cb.policy_rate("USD", api_key="dummy")
    assert p.rate == 4.0 and p.rate_lower == 3.75
    assert p.is_fallback is False


def test_unknown_currency_is_graceful() -> None:
    p = cb.policy_rate("XXX")
    assert p.is_fallback is True
    assert p.rate is None


def test_last_change_and_deltas() -> None:
    idx = pd.date_range("2026-01-01", periods=12, freq="MS")
    vals = [2.0] * 6 + [2.25] * 3 + [2.5] * 3  # changes at month 7 and month 10
    s = pd.Series(vals, index=idx)
    assert cb._last_change(s) == idx[9]          # 2026-10-01
    assert cb._change_over(s, 3) == 0.25         # 2.5 now vs 2.25 three months back
    assert cb._change_over(s, 12) is None        # not enough history before start
