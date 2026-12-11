"""Tests for the central-bank policy-rate providers (no network).

Live fetchers are monkeypatched; the YAML fallback reads the real local file.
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


def test_live_success(monkeypatch) -> None:
    # Distinctive value so the test can't pass by coinciding with the live rate.
    monkeypatch.setattr(cb, "fetch_ecb",
                        lambda: (1.23, pd.Timestamp("2026-09-16")))
    p = cb.policy_rate("EUR")
    assert p.is_fallback is False
    assert p.rate == 1.23
    assert p.as_of == pd.Timestamp("2026-09-16")
    assert p.source.startswith("ECB")


def test_live_failure_falls_back(monkeypatch) -> None:
    def boom() -> tuple[float, pd.Timestamp]:
        raise RuntimeError("feed down")
    monkeypatch.setattr(cb, "fetch_ecb", boom)
    # CHF is not in _LIVE, EUR is — force EUR's fetcher to fail -> YAML fallback.
    p = cb.policy_rate("EUR")
    assert p.is_fallback is True


def test_fed_range(monkeypatch) -> None:
    monkeypatch.setattr(cb, "fetch_fed",
                        lambda key: (4.0, 3.75, pd.Timestamp("2026-12-09")))
    p = cb.policy_rate("USD", api_key="dummy")
    assert p.rate == 4.0 and p.rate_lower == 3.75
    assert p.is_fallback is False


def test_unknown_currency_is_graceful() -> None:
    p = cb.policy_rate("XXX")
    assert p.is_fallback is True
    assert p.rate is None  # not in YAML -> graceful None, never raises
