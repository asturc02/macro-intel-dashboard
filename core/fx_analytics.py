"""Pure FX-vs-rates analytics: divergence matrix and rate-differential sensitivity.

No network or UI. Given already-fetched rate levels and price series, these
functions compute the pairwise policy-rate divergence matrix and the historical
sensitivity (beta) of a currency's spot return to changes in its rate
differential versus the base currency. Deterministic and unit-tested.

Sign convention
---------------
``fetch_usd_pair`` returns units of the foreign currency per 1 USD, so a *rising*
line means the foreign currency is *weakening*. We therefore define foreign-
currency **appreciation** as the negative percent change of that level, so a
positive rate-differential beta reads the economically intuitive way: a wider
foreign-minus-US yield gap tends to go with foreign-currency appreciation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def divergence_matrix(rates: dict[str, float | None]) -> pd.DataFrame:
    """Pairwise rate-differential matrix.

    Cell ``[row, col]`` is ``rates[row] - rates[col]`` in percentage points: how
    much more the row currency yields than the column currency. The diagonal is
    ``0``; any pair with a missing leg is ``NaN``.

    Args:
        rates: Mapping of label (e.g. currency code) to its rate in percent.

    Returns:
        A square DataFrame indexed and columned by ``rates`` keys (insertion
        order preserved).
    """
    codes = list(rates)
    data: dict[str, list[float]] = {}
    for col in codes:
        column: list[float] = []
        for row in codes:
            a, b = rates[row], rates[col]
            if a is None or b is None or pd.isna(a) or pd.isna(b):
                column.append(np.nan)
            else:
                column.append(round(float(a) - float(b), 2))
        data[col] = column
    return pd.DataFrame(data, index=codes)


def to_month_end(series: pd.Series) -> pd.Series:
    """Collapse a date-indexed series to one month-end observation per month.

    Sorts, drops duplicate dates (keeping the last), then takes the last value in
    each calendar month. Robust across pandas versions (no resample-alias churn)
    and safe for mixed daily/monthly inputs.

    Args:
        series: A date-indexed numeric series (possibly empty).

    Returns:
        A month-end-indexed series (empty when the input is empty).
    """
    if series is None or series.empty:
        return pd.Series(dtype="float64")
    s = series.sort_index()
    s = s[~s.index.duplicated(keep="last")]
    grouped = s.groupby(pd.DatetimeIndex(s.index).to_period("M")).last()
    grouped.index = grouped.index.to_timestamp(how="end").normalize()
    return grouped.dropna()


def monthly_appreciation_vs_diff(
    fx_level: pd.Series, diff_level: pd.Series
) -> tuple[pd.Series, pd.Series]:
    """Monthly foreign-currency appreciation (%) and rate-diff change (pp), aligned.

    Both inputs are collapsed to month-end, then inner-joined on their overlapping
    months. ``fx_level`` is units of the foreign currency per USD, so appreciation
    is ``-pct_change``. ``diff_level`` is the foreign-minus-US yield differential;
    its month-over-month change is returned.

    Args:
        fx_level: Daily/periodic USD/<ccy> level (foreign units per USD).
        diff_level: The foreign-minus-US rate differential level (pp).

    Returns:
        ``(appreciation_pct, diff_change_pp)`` — aligned and NaN-free; both empty
        when the overlap is too short to difference.
    """
    empty = (pd.Series(dtype="float64"), pd.Series(dtype="float64"))
    fx_m = to_month_end(fx_level)
    diff_m = to_month_end(diff_level)
    if len(fx_m) < 2 or len(diff_m) < 2:
        return empty
    appreciation = -fx_m.pct_change() * 100.0
    diff_change = diff_m.diff()
    joined = pd.concat([appreciation, diff_change], axis=1, join="inner").dropna()
    if joined.empty:
        return empty
    return joined.iloc[:, 0], joined.iloc[:, 1]


def ols_beta(y: pd.Series, x: pd.Series, min_obs: int = 6) -> dict[str, float | int | None]:
    """OLS slope of ``y`` on ``x`` with R², Pearson correlation, and sample size.

    Args:
        y: Dependent series (e.g. monthly appreciation %).
        x: Explanatory series (e.g. monthly rate-diff change, pp).
        min_obs: Minimum aligned observations required to report a fit.

    Returns:
        ``{"beta", "r2", "corr", "n"}``. ``beta``/``r2``/``corr`` are ``None`` when
        there are fewer than ``min_obs`` aligned points or ``x``/``y`` is constant;
        ``n`` always reflects the aligned sample size.
    """
    pair = pd.concat([y, x], axis=1, join="inner").dropna()
    n = int(len(pair))
    if n < min_obs:
        return {"beta": None, "r2": None, "corr": None, "n": n}
    yv = pair.iloc[:, 0].to_numpy(dtype="float64")
    xv = pair.iloc[:, 1].to_numpy(dtype="float64")
    if np.std(xv) == 0.0 or np.std(yv) == 0.0:
        return {"beta": None, "r2": None, "corr": None, "n": n}
    slope, _intercept = np.polyfit(xv, yv, 1)
    corr = float(np.corrcoef(xv, yv)[0, 1])
    return {
        "beta": round(float(slope), 2),
        "r2": round(corr * corr, 2),
        "corr": round(corr, 2),
        "n": n,
    }


def differential(foreign_y: pd.Series, base_y: pd.Series) -> pd.Series:
    """Foreign-minus-base yield differential, aligned on overlapping dates (pp).

    Args:
        foreign_y: The foreign economy's yield series.
        base_y: The base (US) yield series.

    Returns:
        A date-indexed differential series (empty when there is no overlap).
    """
    if foreign_y is None or base_y is None or foreign_y.empty or base_y.empty:
        return pd.Series(dtype="float64")
    joined = pd.concat([foreign_y, base_y], axis=1, join="inner").dropna()
    if joined.empty:
        return pd.Series(dtype="float64")
    return (joined.iloc[:, 0] - joined.iloc[:, 1]).astype("float64")
