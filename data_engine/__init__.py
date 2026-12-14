"""Data engine for the Macro Intelligence dashboard (v3 architecture).

This package is the single home for data access and quant assembly, separated
from the Streamlit UI (which lives in ``views/`` and ``app_v3.py``). It wraps the
existing keyless/national/FRED clients (``fred``, ``fx``, ``national``, ``abs_au``,
``cftc``) behind cached functions and builds the cross-country snapshot.

During the incremental v3 migration the legacy flat app (``app.py``) still owns
its own copies of these functions; as each tab migrates into ``views/`` it will
switch to importing from here, and the legacy copies get retired.
"""

from __future__ import annotations

from data_engine.cache import (
    NATIONAL_OVERRIDES,
    SOURCE_LABEL,
    explorer_series,
    get_au_cpi_yoy,
    get_cot,
    get_cot_full,
    get_cross_spot,
    get_cross_vol,
    get_fx_history,
    get_fx_vol,
    get_release_dates,
    get_series,
    get_usd_index,
    get_usd_pair,
    metric_series,
    warm_cache,
)
from data_engine.snapshot import (
    build_macro_summary,
    build_snapshot,
    clean_stance,
    num,
)

__all__ = [
    "NATIONAL_OVERRIDES",
    "SOURCE_LABEL",
    "build_macro_summary",
    "build_snapshot",
    "clean_stance",
    "explorer_series",
    "get_au_cpi_yoy",
    "get_cot",
    "get_cot_full",
    "get_cross_spot",
    "get_cross_vol",
    "get_fx_history",
    "get_fx_vol",
    "get_release_dates",
    "get_series",
    "get_usd_index",
    "get_usd_pair",
    "metric_series",
    "num",
    "warm_cache",
]
