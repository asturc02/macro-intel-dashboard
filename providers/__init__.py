"""Data-source providers.

One module per source family. Each provider function is pure (no Streamlit, no
caching) and either returns a tidy result or raises; callers in
:mod:`data_engine.cache` add caching, and :mod:`core.validation` adds freshness
and sanity checks. This keeps sources swappable and unit-testable with recorded
fixtures (no network in tests).
"""
