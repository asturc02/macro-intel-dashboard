"""Configuration, constants, and the country/series registry.

Central place for the FRED API key (read from the environment or Streamlit
secrets — never hardcoded), the map of G10 + emerging-market economies to their
FRED series IDs, monetary-policy targets, and UI theme colors. Consumed by the
``fred``, ``fx``, ``metrics``, and ``app`` modules.

Series-ID note
--------------
International macro series come mostly from the OECD "Main Economic Indicators"
collection mirrored on FRED, which uses consistent naming:

* ``IRLTLT01<CC>M156N`` — 10-year government bond yield (monthly, %)
* ``IRSTCB01<CC>M156N`` — central-bank / immediate policy rate (monthly, %)
* ``CPALTT01<CC>M659N`` — CPI, all items, YoY % (monthly; some countries Q)
* ``LRHUTTTT<CC>M156S`` — harmonized unemployment rate (monthly, % SA)

Coverage is intentionally broad but shallow: where a country lacks a clean free
series the dashboard degrades gracefully to ``n/a`` rather than failing. The
built-in **Data Health** panel shows exactly which series resolved.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from this module's directory explicitly, so the key is found even
# when Streamlit is launched from a different working directory.
load_dotenv(Path(__file__).resolve().parent / ".env")

# --- Secrets (environment / Streamlit secrets only) -------------------------
# FRED API keys are free (https://fredaccount.stlouisfed.org/apikeys). Read from
# the environment here; the app also accepts a key pasted into the sidebar so it
# runs on Streamlit Cloud without committing anything.
FRED_API_KEY: str | None = os.getenv("FRED_API_KEY")

# Optional free e-Stat (Japan Statistics Bureau) application ID. When present,
# Japan CPI is pulled live from e-Stat; when absent, JP falls back to the
# (lagging) World-Bank series. Register at https://www.e-stat.go.jp/api/.
ESTAT_APP_ID: str | None = os.getenv("ESTAT_APP_ID")

# --- Private section gating -------------------------------------------------
# Two independent ways to unlock the private "🔒 Private" tab:
#  * APP_MODE=local  — set only in the local .env (never in Streamlit Cloud
#    secrets), so private tools appear automatically on your own machine.
#  * PRIVATE_PASSWORD — when set (env locally, Streamlit secrets online), a
#    password field in the top Menu unlocks the private tab for this session.
# With neither set, the private tab simply never renders (safe default).
APP_MODE: str = (os.getenv("APP_MODE") or "cloud").strip().lower()
PRIVATE_PASSWORD: str | None = os.getenv("PRIVATE_PASSWORD")

# Optional Anthropic API key — enables the COT report's optional "✨ Polish with
# Claude" AI narrative (Phase 2). Absent → the report stays fully rule-based.
ANTHROPIC_API_KEY: str | None = os.getenv("ANTHROPIC_API_KEY")

# --- FRED API ---------------------------------------------------------------
FRED_BASE_URL: str = "https://api.stlouisfed.org/fred/series/observations"
FRED_RELEASE_DATES_URL: str = "https://api.stlouisfed.org/fred/release/dates"
REQUEST_TIMEOUT_SECONDS: int = 20

# --- Economic calendar: key US releases (FRED release IDs) ------------------
# FRED publishes forward-looking release dates for these. Free data gives the
# schedule (dates) but not consensus/forecast numbers. (name, release_id, tier).
KEY_RELEASES: tuple[tuple[str, int, str], ...] = (
    ("Employment Situation (NFP + unemployment)", 50, "High"),
    ("Consumer Price Index (CPI)", 10, "High"),
    ("Personal Income & Outlays (PCE)", 54, "High"),
    ("Gross Domestic Product (GDP)", 53, "High"),
    ("Producer Price Index (PPI)", 46, "Medium"),
    ("Jobless Claims (weekly)", 180, "Medium"),
)

# --- FX (Frankfurter, ECB-sourced, no key) ----------------------------------
FRANKFURTER_BASE_URL: str = "https://api.frankfurter.app"

# --- CFTC Commitments of Traders (TFF, Leveraged Funds; no key) -------------
# Weekly speculative positioning from the CFTC Socrata API. The Traders in
# Financial Futures (TFF) futures-only dataset; we isolate the Leveraged-Funds
# category (hedge funds / CTAs). ISO currency -> exact CFTC contract_market_name.
# NZD has no reportable COT contract, so it is absent.
CFTC_TFF_URL: str = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
# CFTC Legacy (futures-only) — used for the ICE US Dollar Index, which has no TFF
# contract; the report reads its non-commercial category as the spec proxy.
CFTC_LEGACY_URL: str = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
USD_INDEX_CONTRACT: str = "USD INDEX - ICE FUTURES U.S."
COT_CONTRACTS: dict[str, str] = {
    "EUR": "EURO FX",
    "JPY": "JAPANESE YEN",
    "GBP": "BRITISH POUND",
    "AUD": "AUSTRALIAN DOLLAR",
    "NZD": "NZ DOLLAR",
    "CAD": "CANADIAN DOLLAR",
    "BRL": "BRAZILIAN REAL",
    "CHF": "SWISS FRANC",
    "MXN": "MEXICAN PESO",
}
# Carry-trade legs for the report's stress index.
COT_FUNDERS: tuple[str, ...] = ("JPY", "CHF", "EUR")
COT_TARGETS: tuple[str, ...] = ("BRL", "MXN", "AUD")

# --- Caching ----------------------------------------------------------------
BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
CACHE_TTL_SECONDS: int = 60 * 60 * 6  # 6h: macro series update slowly.

# --- Monetary-policy stance thresholds --------------------------------------
# Rule-based, transparent classification (no LLM needed): combine the 6-month
# change in the policy rate with the gap between CPI YoY and the inflation
# target. Deterministic and defensible in an interview.
STANCE_RATE_DELTA: float = 0.10   # pp move over 6m that counts as tightening/easing
STANCE_CPI_GAP: float = 1.00      # pp above/below target that adds hawk/dove pressure

HAWK: str = "Hawk"
NEUTRAL: str = "Neutral"
DOVE: str = "Dove"

# --- Macro regime quadrant (growth momentum x inflation momentum) -----------
# Momentum = change over ~1 year: right = growth accelerating, up = inflation
# rising. The four regimes follow the classic growth/inflation quadrant model.
GOLDILOCKS: str = "Goldilocks"    # growth up, inflation down/stable
OVERHEATING: str = "Overheating"  # growth up, inflation up
STAGFLATION: str = "Stagflation"  # growth down, inflation up
CONTRACTION: str = "Contraction"  # growth down, inflation down
REGIME_COLORS: dict[str, str] = {
    GOLDILOCKS: "#10B981",   # emerald — benign
    OVERHEATING: "#F59E0B",  # amber — hot
    STAGFLATION: "#EF4444",  # rose — worst
    CONTRACTION: "#60A5FA",  # blue — cooling / reflation
}

# --- US Treasury par curve (daily, very reliable) ---------------------------
# Maturity label -> FRED series ID. Used by the Yield Curve module for the deep,
# guaranteed-solid US curve and the 10Y-2Y inversion signal.
US_CURVE: dict[str, str] = {
    "3M": "DGS3MO",
    "1Y": "DGS1",
    "2Y": "DGS2",
    "5Y": "DGS5",
    "10Y": "DGS10",
    "20Y": "DGS20",
    "30Y": "DGS30",
}
US_CURVE_ORDER: tuple[str, ...] = ("3M", "1Y", "2Y", "5Y", "10Y", "20Y", "30Y")

# Ready-made spread series (daily) for the inversion / recession indicators.
SPREAD_10Y_2Y: str = "T10Y2Y"
SPREAD_10Y_3M: str = "T10Y3M"

# --- Trade-weighted US dollar indices (FRED, daily, free) -------------------
# The ICE "DXY" is a licensed index with no free series; the Federal Reserve's
# own trade-weighted dollar indices are the free, official equivalent. Each
# entry: (label, FRED series ID, note). Jan-2006 = 100.
DOLLAR_INDICES: tuple[tuple[str, str, str], ...] = (
    ("Broad", "DTWEXBGS",
     "Nominal broad US dollar index — all trading partners (Fed H.10)."),
    ("Advanced economies", "DTWEXAFEGS",
     "Major advanced-economy currencies (Fed H.10) — closest to the ICE DXY."),
)

# --- Rate-differential ↔ FX panel (Section 2D) ------------------------------
# Window (years) of monthly history used for the 10Y-vs-US differential z-score
# and the appreciation-vs-rate-diff beta regression.
FX_RATE_WINDOW_YEARS: int = 3
# Calendar days of daily FX history to pull for the monthly beta regression
# (~3y + buffer). Frankfurter serves business-daily ECB reference rates.
FX_HISTORY_DAYS: int = 1200

# --- Z-score spread monitor -------------------------------------------------
# Key macro spreads whose richness/cheapness we gauge with a rolling z-score:
# how many standard deviations the current level sits from its own recent
# history. Each entry: (label, kind, ref, note).
#   kind "fred": ``ref`` is a ready-made FRED spread series ID (daily).
#   kind "diff": ``ref`` is a (code_a, code_b) pair -> 10Y[a] − 10Y[b] (monthly).
# Curve-slope spreads use daily FRED series; cross-country 10Y gaps are built
# from the monthly international yields already in the registry. The z-score
# code infers each series' frequency, so the 3-year window is comparable.
ZSCORE_WINDOW_YEARS: int = 3
SPREADS: tuple[tuple[str, str, object, str], ...] = (
    ("US 10Y − 2Y (curve slope)", "fred", "T10Y2Y",
     "Term-structure slope. Inversion (negative) has preceded US recessions."),
    ("US 10Y − 3M (curve slope)", "fred", "T10Y3M",
     "Near-term slope — the Fed's preferred recession gauge."),
    ("US 10Y − Bund 10Y", "diff", ("US", "EA"),
     "US–Germany 10Y gap — a core driver of EUR/USD."),
    ("US 10Y − JGB 10Y", "diff", ("US", "JP"),
     "US–Japan 10Y gap — drives USD/JPY and yen-funded carry."),
    ("US 10Y − Gilt 10Y", "diff", ("US", "GB"),
     "US–UK 10Y gap — a GBP/USD rate driver."),
    ("AU 10Y − JGB 10Y", "diff", ("AU", "JP"),
     "The classic AUD/JPY carry-trade rate spread."),
)


class Country:
    """Static description of one economy and its FRED series IDs.

    Attributes:
        code: Short display code (e.g. ``"US"``).
        name: Human-readable country/area name.
        currency: ISO currency code (e.g. ``"USD"``).
        central_bank: Name of the monetary authority.
        inflation_target: Central-bank inflation target, in percent.
        policy_rate: FRED series ID for the policy rate. For most non-US/EA
            economies this is a money-market proxy (3-month interbank or the
            immediate/overnight rate), since the exact target rate is not
            published as a current free FRED series — labeled as such in the UI.
        cpi_yoy: FRED series ID for CPI. Either an already-computed YoY series or
            a price *index* (see ``cpi_is_index``).
        unemployment: FRED series ID for the unemployment rate.
        y10: FRED series ID for the 10-year government bond yield.
        gdp_qoq: FRED series ID for real GDP QoQ growth (OECD ``NAEXKP01..Q657S``,
            annualized for display). ``None`` where no current free series exists.
        cpi_is_index: When ``True``, ``cpi_yoy`` points at a price index and YoY
            must be computed from it (used for US/EA, whose live series are
            indices rather than pre-computed growth rates).
        is_emerging: Flag used to visually group EM economies apart from G10.
    """

    def __init__(
        self,
        code: str,
        name: str,
        currency: str,
        central_bank: str,
        inflation_target: float,
        policy_rate: str | None,
        cpi_yoy: str | None,
        unemployment: str | None,
        y10: str | None,
        gdp_qoq: str | None = None,
        cpi_is_index: bool = False,
        is_emerging: bool = False,
    ) -> None:
        self.code = code
        self.name = name
        self.currency = currency
        self.central_bank = central_bank
        self.inflation_target = inflation_target
        self.policy_rate = policy_rate
        self.cpi_yoy = cpi_yoy
        self.unemployment = unemployment
        self.y10 = y10
        self.gdp_qoq = gdp_qoq
        self.cpi_is_index = cpi_is_index
        self.is_emerging = is_emerging


# G10 + key emerging markets. Germany (DE) stands in for the euro area's bond
# market (the Bund is the EUR benchmark); the ECB policy rate is used for EUR.
# Series IDs below were validated live against FRED. Because the OECD "MEI"
# collection froze many pre-computed rate/CPI series on FRED (~2024-25), current
# free coverage is: 10Y yields & unemployment (fresh, all G10); US/EA policy &
# CPI (fresh); other G10 policy via money-market proxies (fresh); other G10 CPI
# via OECD growth series (lag ~1yr); EM policy/curve largely unavailable. The
# Data Health tab surfaces the exact vintage of every cell.
COUNTRIES: tuple[Country, ...] = (
    Country(
        code="US", name="United States", currency="USD",
        central_bank="Federal Reserve", inflation_target=2.0,
        policy_rate="DFEDTARU",           # Fed funds target, upper bound (daily)
        cpi_yoy="CPIAUCSL", cpi_is_index=True,   # index -> YoY computed (live)
        unemployment="UNRATE",
        y10="IRLTLT01USM156N",
        gdp_qoq="NAEXKP01USQ657S",
    ),
    Country(
        code="EA", name="Euro Area", currency="EUR",
        central_bank="ECB", inflation_target=2.0,
        policy_rate="ECBDFR",             # ECB deposit facility rate (key rate)
        cpi_yoy="CP0000EZ19M086NEST", cpi_is_index=True,  # Eurostat HICP index
        unemployment="LRHUTTTTDEM156S",   # Germany proxy (live)
        y10="IRLTLT01DEM156N",            # Bund 10Y (EUR benchmark)
        gdp_qoq="NAEXKP01DEQ657S",
    ),
    Country(
        code="JP", name="Japan", currency="JPY",
        central_bank="Bank of Japan", inflation_target=2.0,
        policy_rate="IR3TIB01JPM156N",    # 3m interbank (policy proxy)
        cpi_yoy="FPCPITOTLZGJPN",         # World Bank annual CPI YoY (live-ish)
        unemployment="LRHUTTTTJPM156S",
        y10="IRLTLT01JPM156N",
        gdp_qoq="NAEXKP01JPQ657S",
    ),
    Country(
        code="GB", name="United Kingdom", currency="GBP",
        central_bank="Bank of England", inflation_target=2.0,
        policy_rate="IRSTCI01GBM156N",    # immediate rate (Bank Rate proxy)
        cpi_yoy="CPALTT01GBM659N",
        unemployment="LRHUTTTTGBM156S",
        y10="IRLTLT01GBM156N",
        gdp_qoq="NAEXKP01GBQ657S",
    ),
    Country(
        code="AU", name="Australia", currency="AUD",
        central_bank="Reserve Bank of Australia", inflation_target=2.5,
        policy_rate="IRSTCI01AUM156N",    # immediate rate (cash rate proxy)
        cpi_yoy="CPALTT01AUQ659N",        # quarterly
        unemployment="LRHUTTTTAUM156S",
        y10="IRLTLT01AUM156N",
        gdp_qoq="NAEXKP01AUQ657S",
    ),
    Country(
        code="NZ", name="New Zealand", currency="NZD",
        central_bank="RBNZ", inflation_target=2.0,
        policy_rate="IR3TIB01NZM156N",    # 3m interbank (OCR proxy)
        cpi_yoy="FPCPITOTLZGNZL",         # World Bank annual (OECD quarterly froze 2023)
        unemployment="LRHUTTTTNZQ156S",   # quarterly
        y10="IRLTLT01NZM156N",
        gdp_qoq="NAEXKP01NZQ657S",
    ),
    Country(
        code="CA", name="Canada", currency="CAD",
        central_bank="Bank of Canada", inflation_target=2.0,
        policy_rate="IR3TIB01CAM156N",    # 3m interbank (policy proxy)
        cpi_yoy="CPALTT01CAM659N",
        unemployment="LRHUTTTTCAM156S",
        y10="IRLTLT01CAM156N",
        gdp_qoq="NAEXKP01CAQ657S",
    ),
    Country(
        code="NO", name="Norway", currency="NOK",
        central_bank="Norges Bank", inflation_target=2.0,
        policy_rate="IRSTCI01NOM156N",    # immediate rate (policy proxy)
        cpi_yoy="CPALTT01NOM659N",
        unemployment="LRHUTTTTNOM156S",
        y10="IRLTLT01NOM156N",
        gdp_qoq="NAEXKP01NOQ657S",
    ),
    # --- Emerging markets (free-data gaps expected; shown honestly as n/a) ---
    Country(
        code="BR", name="Brazil", currency="BRL",
        central_bank="Banco Central do Brasil", inflation_target=3.0,
        policy_rate=None,                 # Selic not on free FRED; n/a
        cpi_yoy="FPCPITOTLZGBRA",         # World Bank annual CPI YoY
        unemployment=None,                # no live free series; n/a
        y10=None,                         # no clean free curve; n/a
        gdp_qoq="NAEXKP01BRQ657S",
        is_emerging=True,
    ),
    Country(
        code="AR", name="Argentina", currency="ARS",
        central_bank="BCRA", inflation_target=0.0,
        policy_rate=None,                 # no clean free series; n/a
        cpi_yoy="FPCPITOTLZGARG",         # World Bank annual CPI %, best-effort
        unemployment=None,
        y10=None,
        is_emerging=True,
    ),
)

# Flag emoji per economy, for the country deep-dive header.
FLAGS: dict[str, str] = {
    "US": "🇺🇸", "EA": "🇪🇺", "JP": "🇯🇵", "GB": "🇬🇧", "AU": "🇦🇺",
    "NZ": "🇳🇿", "CA": "🇨🇦", "NO": "🇳🇴", "BR": "🇧🇷", "AR": "🇦🇷",
}

# Fast lookup by code.
COUNTRY_BY_CODE: dict[str, Country] = {c.code: c for c in COUNTRIES}
BASE_COUNTRY: str = "US"  # carry / differentials are measured against the USD leg

# --- Central-bank board registry (Section 2A) -------------------------------
# One entry per bank, in display order: the full G10 plus BRL and ARS. Where a
# COUNTRIES entry already exists it is reused (``country`` code) for CPI/target;
# CHF and SEK are board-only for now (their own bank/target/CPI series), to be
# promoted to full COUNTRIES entries in a later coverage step. ``two_year`` is a
# daily 2Y-yield FRED series for the expected-path proxy (2Y − policy); only the
# US has a clean free daily 2Y, so the others are ``None`` (shown n/a).
CB_BOARD: tuple[dict, ...] = (
    {"currency": "USD", "country": "US", "two_year": "DGS2"},
    {"currency": "EUR", "country": "EA"},
    {"currency": "GBP", "country": "GB"},
    {"currency": "JPY", "country": "JP"},
    {"currency": "CHF", "country": None, "bank": "Swiss National Bank",
     "target": 1.0, "cpi_series": "CPALTT01CHM659N"},
    {"currency": "CAD", "country": "CA"},
    {"currency": "AUD", "country": "AU"},
    {"currency": "NZD", "country": "NZ"},
    {"currency": "NOK", "country": "NO"},
    {"currency": "SEK", "country": None, "bank": "Sveriges Riksbank",
     "target": 2.0, "cpi_series": "CPALTT01SEM659N"},
    {"currency": "BRL", "country": "BR"},
    {"currency": "ARS", "country": "AR"},
)

# Hand-maintained central-bank YAMLs (Section 2A/2F).
CB_GUIDANCE_YAML: Path = BASE_DIR / "config" / "cb_guidance.yaml"
CB_CALENDAR_YAML: Path = BASE_DIR / "config" / "cb_calendar.yaml"

# --- Carry-pair monitor (Module A+) -----------------------------------------
# Classic FX carry pairs: go long the (usually higher-yielding) base leg funded
# by shorting the quote leg. Each entry is a (long_code, short_code) pair of
# country codes; the display name uses each leg's ISO currency (e.g. AU/JP →
# "AUD/JPY"). Carry = policy[long] − policy[short]; risk = annualized realized
# vol of the cross rate; Carry/Vol = a transparent risk-adjusted ("implied
# Sharpe") ranking. Orientation is the conventional market quote, so a negative
# carry (e.g. EUR/CAD, where CAD out-yields EUR) is shown honestly rather than
# flipped. Both legs must have a resolvable policy rate and be Frankfurter-quoted
# (so ARS, unsupported by the ECB feed, is excluded).
CARRY_PAIRS: tuple[tuple[str, str], ...] = (
    ("AU", "JP"),   # AUD/JPY — the textbook carry trade
    ("NZ", "JP"),   # NZD/JPY
    ("BR", "JP"),   # BRL/JPY — high-yield EM funded in yen
    ("GB", "JP"),   # GBP/JPY
    ("US", "JP"),   # USD/JPY — the macro bellwether
    ("EA", "CA"),   # EUR/CAD
)

# --- Time-series explorer -------------------------------------------------
METRIC_LABELS: dict[str, str] = {
    "policy_rate": "Policy Rate (%)",
    "cpi_yoy": "CPI YoY (%)",
    "core_cpi": "Core CPI YoY (%)",
    "unemployment": "Unemployment (%)",
    "y10": "10Y Gov. Bond Yield (%)",
    "gdp_yoy": "GDP YoY (%)",
}

# Core CPI (ex food & energy) YoY. code -> (series_id, is_index). ``is_index``
# means the series is a price index and YoY is computed from it; otherwise the
# series is already a YoY growth rate. Only the US core is current on FRED
# (CPILFESL, updated monthly); the OECD "CPI less food & energy" YoY series for
# the euro area, UK, Canada and Norway froze ~2025 (same MEI freeze as headline)
# — still useful for history. Economies with no free core series are omitted and
# the explorer simply skips that line.
CORE_CPI: dict[str, tuple[str, bool]] = {
    "US": ("CPILFESL", True),        # US core CPI index -> YoY (current)
    "EA": ("CPGRLE01DEM659N", False),  # Germany core CPI YoY (proxy for EA)
    "GB": ("CPGRLE01GBM659N", False),
    "CA": ("CPGRLE01CAM659N", False),
    "NO": ("CPGRLE01NOM659N", False),
}
WINDOW_YEARS: dict[str, int | None] = {"1Y": 1, "2Y": 2, "5Y": 5, "Max": None}

# --- US leading / expectation indicators ------------------------------------
# Directional, high-frequency US series watched ahead of the big releases. All
# are current and free on FRED. Each row: (label, series_id, transform, note).
# Transforms: "level_k" latest level in thousands; "mom_diff_k" month-over-month
# change (net additions) in thousands; "yoy" year-over-year % from an index.
LEADING_EMPLOYMENT: tuple[tuple[str, str, str, str], ...] = (
    ("Initial jobless claims", "ICSA", "level_k",
     "Weekly · first-time filers. Rising = labor market softening."),
    ("Continued claims", "CCSA", "level_k",
     "Weekly · still collecting benefits. Trend > level."),
    ("Net payrolls (MoM)", "PAYEMS", "mom_diff_k",
     "Monthly · change in nonfarm payrolls (jobs added)."),
)
LEADING_INFLATION: tuple[tuple[str, str, str, str], ...] = (
    ("Core PCE", "PCEPILFE", "yoy",
     "The Fed's preferred inflation gauge — prioritized over CPI."),
    ("Headline PCE", "PCEPI", "yoy", "Total PCE inflation, YoY."),
    ("PPI (final demand)", "PPIFIS", "yoy",
     "Producer/pipeline prices — often lead consumer inflation."),
    ("CPI (headline)", "CPIAUCSL", "yoy", "Shown for comparison with PCE."),
)

# --- Theme (GetVision-aligned iOS dark system) ------------------------------
# Deep-navy layered surfaces, a single teal brand accent used sparingly, and
# jewel-tone data colors (emerald/rose/amber/violet). Depth comes from surface
# layering (base -> raised -> elevated), not heavy borders or shadows.
COLOR_BG: str = "#0A0E1A"        # base app background
COLOR_RAISED: str = "#151B2C"    # card surface
COLOR_ELEVATED: str = "#1E263D"  # raised card / hover / muted bars
COLOR_ACCENT: str = "#1F8579"    # brand teal (CTAs, active, hero lines)
COLOR_HAWK: str = "#EF4444"      # rose   — restrictive / hawkish
COLOR_DOVE: str = "#10B981"      # emerald — accommodative / dovish
COLOR_NEUTRAL: str = "#6B7488"   # slate — neutral / tertiary
COLOR_TEXT: str = "#E7ECF3"      # primary text
COLOR_TEXT_SEC: str = "#9AA6B8"  # secondary text
COLOR_GRID: str = "rgba(255,255,255,0.06)"
# Qualitative jewel-tone palette for multi-country overlays.
PALETTE: tuple[str, ...] = (
    "#1F8579", "#10B981", "#8B5CF6", "#F59E0B", "#EF4444",
    "#22D3EE", "#60A5FA", "#F472B6", "#4ADE80", "#FBBF24",
)

# User-selectable palettes for comparison charts (color-customization dropdown).
PALETTES: dict[str, tuple[str, ...]] = {
    "Teal & Jewel": PALETTE,
    "Colorblind-safe": (
        "#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9",
        "#D55E00", "#F0E442", "#999999", "#000000", "#8DD3C7",
    ),
    "Vivid": (
        "#EF4444", "#F59E0B", "#10B981", "#3B82F6", "#8B5CF6",
        "#EC4899", "#22D3EE", "#84CC16", "#F97316", "#A855F7",
    ),
    "Mono Teal": (
        "#0B3D3A", "#125E57", "#1F8579", "#2FA694", "#54C3B0",
        "#8AD9CC", "#B7E8DF", "#5EEAD4", "#0E7490", "#99F6E4",
    ),
}
