"""Data-validation and freshness layer.

Every series shown in the dashboard is run through :func:`validate_series`, which
flags the four failure modes the audit called out:

1. **future-dated** observations (e.g. BR Selic's forward-effective Copom row);
2. **stale** series — older than their expected cadence plus a release lag;
3. values **outside sane bounds** (a bad parse or unit error);
4. a **day-over-day jump** beyond a threshold (a likely glitch).

The result carries a traffic-light ``status`` (``ok`` / ``late`` / ``broken``) and
human-readable messages, which the Data Health tab lists and the KPI cards turn
into a freshness chip. :func:`drop_future` is the companion fixer that clamps a
series to today (used for the Selic feed at the source).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

# Expected spacing between observations, in days, by cadence.
CADENCE_DAYS: dict[str, int] = {
    "daily": 1, "weekly": 7, "monthly": 31, "quarterly": 93, "annual": 366,
}

OK: str = "ok"
LATE: str = "late"
BROKEN: str = "broken"


@dataclass
class Check:
    """Outcome of validating one series.

    Attributes:
        status: ``ok`` (fresh & sane), ``late`` (stale or a soft warning), or
            ``broken`` (future-dated, out of bounds, dead, or empty).
        as_of: Latest observation date, or ``None`` when empty.
        age_days: Days between ``as_of`` and ``today``, or ``None``.
        value: Latest value, or ``None``.
        messages: Human-readable reasons for any non-``ok`` status.
    """

    status: str = OK
    as_of: pd.Timestamp | None = None
    age_days: int | None = None
    value: float | None = None
    messages: list[str] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        return self.status == OK


def _escalate(current: str, new: str) -> str:
    """Return the more severe of two statuses."""
    order = {OK: 0, LATE: 1, BROKEN: 2}
    return current if order[current] >= order[new] else new


def drop_future(series: pd.Series, today: pd.Timestamp | None = None) -> pd.Series:
    """Drop observations dated after ``today`` (fixes forward-effective feeds)."""
    if series.empty:
        return series
    today = (today or pd.Timestamp.now()).normalize()
    return series[series.index <= today]


def validate_series(
    series: pd.Series,
    *,
    cadence: str = "monthly",
    lag_days: int = 20,
    bounds: tuple[float, float] | None = None,
    max_jump: float | None = None,
    today: pd.Timestamp | None = None,
) -> Check:
    """Validate a date-indexed Series and return a :class:`Check`.

    Args:
        series: Date-indexed numeric Series (ascending).
        cadence: Expected update cadence (key of :data:`CADENCE_DAYS`).
        lag_days: Typical release lag after the reference period.
        bounds: Optional ``(low, high)`` sane range for the latest value.
        max_jump: Optional max absolute change vs the previous observation.
        today: Reference "now" (defaults to the system clock, normalized).

    Returns:
        A :class:`Check`. Empty input is ``broken``.
    """
    today = (today or pd.Timestamp.now()).normalize()

    if series is None or series.empty:
        return Check(status=BROKEN, messages=["no data returned"])

    # Sort defensively and read the latest by position: ``loc[max]`` would return
    # a Series (not a scalar) when the index has duplicate dates.
    series = series.sort_index()
    as_of = series.index[-1]
    last_val = series.iloc[-1]
    value = float(last_val) if pd.notna(last_val) else None
    age_days = int((today - as_of.normalize()).days)
    check = Check(status=OK, as_of=as_of, age_days=age_days, value=value)

    # 1. Future-dated.
    if as_of.normalize() > today:
        check.status = _escalate(check.status, BROKEN)
        check.messages.append(f"future-dated observation ({as_of.date()})")

    # 2. Staleness vs cadence + lag.
    expected = CADENCE_DAYS.get(cadence, 31) + lag_days
    if 0 <= age_days > expected:
        sev = BROKEN if age_days > 3 * expected else LATE
        check.status = _escalate(check.status, sev)
        check.messages.append(
            f"stale: {age_days}d old (expected ≤ {expected}d for {cadence})")

    # 3. Sane bounds.
    if bounds is not None and value is not None:
        lo, hi = bounds
        if value < lo or value > hi:
            check.status = _escalate(check.status, BROKEN)
            check.messages.append(f"value {value} outside [{lo}, {hi}]")

    # 4. Period-over-period jump.
    if max_jump is not None and value is not None and len(series) >= 2:
        prev = series.iloc[-2]
        if pd.notna(prev) and abs(value - float(prev)) > max_jump:
            check.status = _escalate(check.status, LATE)
            check.messages.append(
                f"jump of {value - float(prev):+.2f} vs previous (> {max_jump})")

    return check
