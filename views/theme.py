"""Shared design system: global CSS and the Plotly figure styler.

The iOS/GetVision-aligned look (deep-navy surfaces, teal accent, rounded layered
cards, segmented-control tabs) lives here so every view renders consistently and
``app_v3.py`` stays layout-only.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

import config

_SF = ('-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", '
       '"Segoe UI", Roboto, Helvetica, Arial, sans-serif')

GLOBAL_CSS = """
<style>
  :root {
    --bg: #0A0E1A; --raised: #151B2C; --elevated: #1E263D;
    --accent: #1F8579; --text: #E7ECF3; --text2: #9AA6B8;
    --hair: rgba(255,255,255,0.06);
    --sf: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text",
          "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  }
  html, body, .stApp, [class*="css"] { font-family: var(--sf); }
  .stApp { background: var(--bg); }
  .block-container { padding-top: 2.4rem; max-width: min(1720px, 96vw); }

  h1 { font-weight: 700; letter-spacing: -0.02em; }
  h2, h3 { font-weight: 650; letter-spacing: -0.01em; }
  [data-testid="stCaptionContainer"], .stCaption { color: var(--text2); }

  [data-testid="stMetric"] {
    background: var(--raised); border: 1px solid var(--hair);
    border-radius: 18px; padding: 1rem 1.15rem;
    box-shadow: 0 1px 2px rgba(0,0,0,0.25);
  }
  [data-testid="stMetricLabel"] p {
    font-size: 0.72rem; font-weight: 600; letter-spacing: 0.02em;
    text-transform: uppercase; color: var(--text2);
  }
  [data-testid="stMetricValue"] {
    font-variant-numeric: tabular-nums; font-weight: 700;
    letter-spacing: -0.02em;
  }

  [data-testid="stPlotlyChart"] {
    background: var(--raised); border: 1px solid var(--hair);
    border-radius: 18px; padding: 0.6rem 0.7rem;
    box-shadow: 0 1px 2px rgba(0,0,0,0.25);
  }

  [data-testid="stDataFrame"] {
    border-radius: 16px; overflow: hidden; border: 1px solid var(--hair);
  }

  .stTabs [data-baseweb="tab-list"] {
    gap: 4px; background: var(--raised); padding: 5px;
    border-radius: 14px; border: 1px solid var(--hair);
  }
  .stTabs [data-baseweb="tab"] {
    height: 38px; border-radius: 10px; padding: 0 18px;
    color: var(--text2); font-weight: 600; font-size: 0.9rem;
  }
  .stTabs [data-baseweb="tab"]:hover { color: var(--text); }
  .stTabs [aria-selected="true"] {
    background: var(--accent) !important; color: #fff !important;
  }
  .stTabs [data-baseweb="tab-highlight"],
  .stTabs [data-baseweb="tab-border"] { background: transparent !important; }

  .stButton > button {
    border-radius: 999px; border: 0; background: var(--accent);
    color: #fff; font-weight: 600; padding: 0.5rem 1.1rem;
    transition: filter 0.15s ease;
  }
  .stButton > button:hover { filter: brightness(1.08); color: #fff; }

  [data-testid="stSegmentedControl"] button[aria-checked="true"],
  [data-baseweb="segmented-control"] [aria-checked="true"] {
    background: var(--accent) !important; color: #fff !important;
  }

  [data-baseweb="select"] > div, .stTextInput input,
  [data-baseweb="input"] {
    border-radius: 12px !important; background: var(--raised) !important;
  }
  [data-baseweb="tag"] { background: var(--accent) !important; border-radius: 8px !important; }

  [data-testid="stSidebar"] { background: #0C1120; border-right: 1px solid var(--hair); }
  [data-testid="stSidebar"] .stButton > button { width: 100%; }

  [data-testid="stHeader"] { background: transparent; }

  [data-testid="stSidebar"],
  [data-testid="stSidebarCollapsedControl"],
  [data-testid="collapsedControl"] { display: none !important; }

  [data-testid="stPopover"] button {
    border-radius: 999px; border: 1px solid var(--hair);
    background: var(--raised); color: var(--text); font-weight: 600;
  }
  [data-testid="stPopover"] button:hover { background: var(--elevated); }

  .mi-footer { color: var(--text2); font-size: 0.85rem; line-height: 1.6; }
  .mi-footer a { color: var(--accent); text-decoration: none; }
  .mi-foot-h { color: var(--text); font-weight: 700; font-size: 0.72rem;
               letter-spacing: 0.06em; text-transform: uppercase;
               margin-bottom: 0.35rem; }
</style>
"""


def inject_theme() -> None:
    """Inject the global stylesheet. Call once, right after ``set_page_config``."""
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def style_fig(fig: go.Figure, height: int = 420) -> go.Figure:
    """Apply the shared dark theme to a Plotly figure.

    Args:
        fig: The figure to style.
        height: Pixel height.

    Returns:
        The same figure, restyled in place.
    """
    has_title = bool(fig.layout.title.text)
    y2 = getattr(fig.layout, "yaxis2", None)
    has_y2 = bool(y2 is not None and y2.title and y2.title.text)
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin=dict(l=10, r=70 if has_y2 else 26, t=58 if has_title else 16, b=10),
        font=dict(family=_SF, color=config.COLOR_TEXT_SEC, size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=1, xanchor="right",
                    font=dict(color=config.COLOR_TEXT_SEC)),
        hovermode="x unified",
        hoverlabel=dict(bgcolor=config.COLOR_ELEVATED, font_size=12,
                        font_family=_SF, bordercolor="rgba(0,0,0,0)"),
        colorway=list(config.PALETTE),
    )
    if has_title:
        fig.update_layout(title=dict(
            text=fig.layout.title.text, x=0, xanchor="left", y=0.97, yanchor="top",
            font=dict(family=_SF, color=config.COLOR_TEXT, size=15),
        ))
    fig.update_xaxes(gridcolor=config.COLOR_GRID, zeroline=False,
                     linecolor=config.COLOR_GRID)
    fig.update_yaxes(gridcolor=config.COLOR_GRID, zeroline=False,
                     linecolor=config.COLOR_GRID)
    if has_y2:
        fig.update_layout(yaxis2=dict(
            title=dict(text=y2.title.text,
                       font=dict(family=_SF, color=config.COLOR_TEXT_SEC, size=13)),
            tickfont=dict(color=config.COLOR_TEXT_SEC),
        ))
    return fig
