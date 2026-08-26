# 🌐 Macro Intelligence, Carry Trade & Yield-Curve Dashboard

> A pre-open **macro cockpit** for G10 + key emerging markets: monetary-policy
> divergence, real rates, carry-vs-USD, a volatility-adjusted carry ranking,
> spread **z-scores**, a growth×inflation **regime map**, the US yield curve with
> its **10Y-2Y inversion** signal, US **leading indicators**, a free **economic
> calendar**, **CFTC positioning** with an optional AI-written desk note, and a
> **country deep-dive** — all from **free** public data, on an iOS-styled dark
> dashboard organised into three tabs.

### 🔗 Live demo → **https://macrointeldashboard.streamlit.app/**

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://macrointeldashboard.streamlit.app/)

![Dashboard screenshot placeholder](docs/screenshot.png)
<!-- Replace docs/screenshot.png with a real screenshot once running. -->

---

## ✨ Three tabs

| Tab | Inside |
|-----|--------|
| **📋 Executive Overview** | **Board** — a read-only cross-country table (policy, real rate, CPI, **real GDP YoY**, unemployment, 10Y, 10Y-vs-US) with hawk/dove KPIs and CSV export · **Regime map** — a growth×inflation quadrant · **US calendar** — upcoming releases with Add-to-Google-Calendar + `.ics` · **Data health** — which series resolved, source & vintage. |
| **💱 Carry & FX Analytics** | **Carry** — real-rate bar, carry-vs-vol scatter, and the cross-currency **carry-pair "implied Sharpe"** ranking · **Spread z-scores** — key macro spreads as standard-deviations-from-normal, with a visual explainer · **🔒 Positioning (COT)** *(private)* — CFTC Leveraged-Fund positioning + a deterministic institutional **COT report** with an optional, strictly grounded **Claude** narrative. |
| **🌍 Country Deep-Dive** | **Single country** — current-value tiles + themed sub-panels (rates/prices/labour, yield curve, growth & external) per economy · **Compare metrics** — overlay any metric across economies with a normalize-to-z-score toggle · **US leading** — jobless claims, payrolls, and core-PCE/PCE/PPI/CPI gauges. |

---

## 🧱 Architecture

```
   app.py                     3-tab shell (layout only)
     │  composes
     ├── views/               presentation — one module per surface
     │     theme · chrome · executive · carry_fx · zscores · positioning
     │     regime · calendar_view · health · country · timeseries · leading
     │        │ depends on
     └── data_engine/         data + quant assembly (single source)
           cache.py  ── cached access to ↓
           snapshot.py ── cross-country snapshot + macro-summary
                    │
   fred · fx · national · abs_au · cftc      keyless / BYO-key clients
   metrics · cot_analytics                   pure quant logic
   config.py                                 country/series registry + theme
```

**Separation of concerns:** UI lives only in `views/` + `app.py`; all data
access and quant assembly live in `data_engine/`, which wraps the source clients
(`fred`, `fx`, `national`, `abs_au`, `cftc`) and the pure logic (`metrics`,
`cot_analytics`). Every network failure or missing series degrades gracefully to
`n/a`; cold-start fetches are **fanned out across a thread pool** for a fast first
load, and the weekly CFTC feed loads on demand. *(The earlier single-file build
is kept as `app_legacy.py` for reference and is no longer run.)*

---

## 📊 Data sources (all free, no paid feeds)

| Data | Source |
|------|--------|
| Policy rates, CPI, unemployment, 10Y yields, GDP (G10 + EM) | **FRED** (St. Louis Fed / OECD) |
| US Treasury par curve, 10Y-2Y & 10Y-3M spreads | **FRED** (daily) |
| US leading indicators (claims, payrolls, PCE, PPI) | **FRED** |
| Economic-calendar release dates | **FRED** release schedule |
| FX rates & realized volatility | **Frankfurter** (ECB reference rates, no key) |
| Current national CPI / policy / unemployment (where FRED froze) | **ABS** (AU), **BCB + IBGE** (BR), **StatCan** (CA), **SSB** (NO), **ONS** (UK), **e-Stat** (JP), **OECD** (NZ), **INDEC + ArgentinaDatos** (AR) |
| CFTC positioning (COT) | **CFTC** Public Reporting (Socrata TFF + Legacy, no key) |

> International coverage is intentionally **broad but shallow**. Because FRED's
> OECD-sourced series froze several pre-computed rates/CPI (~2024–25), policy
> rates for non-US/EA economies use money-market proxies and some CPI prints lag
> ~1yr; Brazil/Argentina policy & curves have no clean free series. The **Data
> Health** tab flags every gap and vintage rather than inventing numbers.

---

## 🚀 Setup

```bash
git clone https://github.com/asturc02/macro-intel-dashboard.git
cd macro-intel-dashboard
python -m venv .venv
.venv\Scripts\activate         # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
cp .env.example .env           # then set FRED_API_KEY=...
```

Get a **free FRED API key** in ~30 seconds at
[fredaccount.stlouisfed.org/apikeys](https://fredaccount.stlouisfed.org/apikeys).
You can also paste it into the app's **☰ Menu** instead of using `.env`.

```bash
streamlit run app.py
```

---

## ☁️ Deploy to Streamlit Community Cloud

1. Push this repo to GitHub.
2. On [share.streamlit.io](https://share.streamlit.io), create a new app pointing
   at `app.py`.
3. Under **Advanced settings → Secrets**, add `FRED_API_KEY = "..."`.
4. Deploy — no code changes required.

---

## 🛠️ Skills demonstrated

- **Quantitative macro** — real rates, monetary divergence, carry vs base
  currency, volatility-adjusted carry, spread z-scores, growth×inflation regimes,
  curve inversion, leading indicators, and CFTC positioning analytics.
- **API integration** — resilient REST clients for a dozen free sources (FRED,
  Frankfurter/ECB, ABS, BCB, IBGE, StatCan, SSB, ONS, e-Stat, OECD, INDEC/
  ArgentinaDatos, CFTC), with defensive parsing and graceful degradation.
- **AI integration** — an optional **Claude** strategist narrative on the COT
  report, grounded strictly in the deterministic figures (the model adds no
  numbers), built on the Anthropic SDK with lazy import + graceful fallback.
- **Data engineering** — pandas time-series, YoY transforms, realized-vol and
  rolling-z estimation, cached parallel fan-out, and an on-demand weekly feed.
- **Python architecture** — a `views/` + `data_engine/` package split, type
  hints, Google-style docstrings, environment-based config, and BYO-key security.

---

## 👤 Author

**Cristopher Astur** — Freelance Economist | UBA | Python · SQL · AI Integrations

---

## ⚠️ Disclaimer

Portfolio project for educational purposes. Nothing here is financial advice.
Classifications and rankings are transparent, rule-based interpretations of
public data.
