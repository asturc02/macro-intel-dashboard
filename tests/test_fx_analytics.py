"""Unit tests for the pure FX-vs-rates analytics core."""

from __future__ import annotations

import numpy as np
import pandas as pd

from core import fx_analytics as fa


def _daily(values: list[float], start: str = "2023-01-02") -> pd.Series:
    idx = pd.bdate_range(start=start, periods=len(values))
    return pd.Series(values, index=idx, dtype="float64")


def _monthly(values: list[float], start: str = "2022-01-31") -> pd.Series:
    idx = pd.period_range(start=start, periods=len(values), freq="M").to_timestamp(how="end")
    return pd.Series(values, index=idx.normalize(), dtype="float64")


# --- divergence_matrix ------------------------------------------------------

def test_divergence_matrix_basic():
    m = fa.divergence_matrix({"USD": 4.25, "EUR": 2.50, "JPY": 0.50})
    assert m.loc["USD", "EUR"] == 1.75
    assert m.loc["EUR", "USD"] == -1.75
    assert m.loc["USD", "USD"] == 0.0
    # Anti-symmetry everywhere.
    assert np.allclose(m.values, -m.values.T)


def test_divergence_matrix_missing_leg_is_nan():
    m = fa.divergence_matrix({"USD": 4.25, "BRL": None})
    assert pd.isna(m.loc["USD", "BRL"])
    assert pd.isna(m.loc["BRL", "USD"])
    assert m.loc["USD", "USD"] == 0.0


def test_divergence_matrix_preserves_order():
    rates = {"AUD": 4.85, "USD": 4.25, "EUR": 2.50}
    m = fa.divergence_matrix(rates)
    assert list(m.index) == ["AUD", "USD", "EUR"]
    assert list(m.columns) == ["AUD", "USD", "EUR"]


# --- to_month_end -----------------------------------------------------------

def test_to_month_end_takes_last_of_month():
    s = _daily([1, 2, 3, 4, 5], start="2023-01-30")  # spans Jan/Feb
    me = fa.to_month_end(s)
    # Each index is a month-end timestamp; one value per month.
    assert all(ts == ts + pd.offsets.MonthEnd(0) for ts in me.index)
    assert len(me) == len(me.index.to_period("M").unique())


def test_to_month_end_dedupes_and_sorts():
    idx = pd.to_datetime(["2023-03-15", "2023-03-15", "2023-01-10"])
    s = pd.Series([9.0, 7.0, 1.0], index=idx)
    me = fa.to_month_end(s)
    assert me.iloc[0] == 1.0  # January sorted first
    # Duplicate March date keeps the last value (7.0).
    assert me.iloc[-1] == 7.0


def test_to_month_end_empty():
    assert fa.to_month_end(pd.Series(dtype="float64")).empty


# --- ols_beta ---------------------------------------------------------------

def test_ols_beta_recovers_known_slope():
    x = pd.Series(np.arange(24, dtype="float64"))
    y = 2.0 * x + 1.0  # perfect line, slope 2
    out = fa.ols_beta(y, x)
    assert out["beta"] == 2.0
    assert out["r2"] == 1.0
    assert out["n"] == 24


def test_ols_beta_too_few_obs():
    x = pd.Series([1.0, 2.0, 3.0])
    y = pd.Series([1.0, 2.0, 3.0])
    out = fa.ols_beta(y, x)
    assert out["beta"] is None and out["r2"] is None
    assert out["n"] == 3


def test_ols_beta_constant_x_is_none():
    x = pd.Series([5.0] * 10)
    y = pd.Series(np.arange(10, dtype="float64"))
    out = fa.ols_beta(y, x)
    assert out["beta"] is None
    assert out["n"] == 10


def test_ols_beta_aligns_on_index():
    x = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0], index=list("abcdefg"))
    y = pd.Series([2.0, 4.0, 6.0, 8.0, 10.0, 12.0], index=list("abcdef"))
    out = fa.ols_beta(y, x)
    assert out["n"] == 6  # only overlapping index labels
    assert out["beta"] == 2.0


# --- differential -----------------------------------------------------------

def test_differential_aligns_overlap():
    foreign = _monthly([3.0, 3.2, 3.4], start="2023-01-31")
    base = _monthly([4.0, 4.1, 4.2, 4.3], start="2023-01-31")
    d = fa.differential(foreign, base)
    assert len(d) == 3
    assert round(float(d.iloc[0]), 2) == -1.0


def test_differential_empty_on_no_overlap():
    foreign = _monthly([3.0], start="2020-01-31")
    base = _monthly([4.0], start="2024-01-31")
    assert fa.differential(foreign, base).empty


# --- monthly_appreciation_vs_diff ------------------------------------------

def test_monthly_appreciation_sign_and_alignment():
    # Foreign currency strengthens every month (fewer units per USD) while the
    # differential widens every month, over enough months to fit a beta.
    levels = [100.0 * (0.98 ** k) for k in range(10)]   # strictly falling
    diffs = [1.0 + 0.2 * k for k in range(10)]          # strictly widening
    fx_level = _monthly(levels, start="2023-01-31")
    diff = _monthly(diffs, start="2023-01-31")
    appr, dchg = fa.monthly_appreciation_vs_diff(fx_level, diff)
    assert len(appr) == len(dchg) == 9
    assert (appr > 0).all()      # level fell -> appreciation positive
    assert (dchg > 0).all()      # differential widened
    beta = fa.ols_beta(appr, dchg)
    assert beta["beta"] is not None and beta["n"] == 9


def test_monthly_appreciation_empty_when_short():
    appr, dchg = fa.monthly_appreciation_vs_diff(
        _monthly([100.0]), _monthly([1.0]))
    assert appr.empty and dchg.empty
