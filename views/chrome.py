"""Shared page chrome: the top menu, the hero header, and the footer.

Layout-only helpers reused across the v3 shell. The menu returns the resolved
FRED key; private gating mirrors the legacy app so the deploy behaves identically.
"""

from __future__ import annotations

import streamlit as st

import config

BUILD_MARKER = "build: macro-intel v3.4 (modular 3-tab — all legacy features folded in)"


def render_menu() -> str:
    """Render the top-right ``☰ Menu`` popover and return the resolved FRED key.

    Returns:
        The API key to use (popover input takes precedence over the env key).
    """
    with st.popover("☰  Menu", use_container_width=True):
        st.markdown("**🔑 FRED API key**")
        st.caption(
            "Free key from "
            "[fredaccount.stlouisfed.org](https://fredaccount.stlouisfed.org/apikeys). "
            "Used only in your session; nothing is stored."
        )
        user_key = st.text_input(
            "FRED API key", type="password", label_visibility="collapsed",
            placeholder="Paste your free FRED API key…", key="fred_key_input",
        )
        if st.button("🔄 Refresh data", use_container_width=True):
            st.cache_data.clear()
            st.toast("Cache cleared — pulling fresh data.")
            st.rerun()

        if config.APP_MODE != "local" and config.PRIVATE_PASSWORD:
            st.divider()
            st.markdown("**🔒 Private access**")
            if st.session_state.get("private_unlocked"):
                st.caption("Unlocked for this session.")
            else:
                pw = st.text_input(
                    "Private password", type="password",
                    label_visibility="collapsed",
                    placeholder="Private password…", key="private_pw",
                )
                if pw and pw == config.PRIVATE_PASSWORD:
                    st.session_state["private_unlocked"] = True
                    st.rerun()
                elif pw:
                    st.caption("Incorrect password.")
    return (user_key or "").strip() or (config.FRED_API_KEY or "")


def private_access() -> bool:
    """Whether the private section is unlocked (local mode or session password)."""
    if config.APP_MODE == "local":
        return True
    return bool(st.session_state.get("private_unlocked"))


def render_hero() -> None:
    """Render the hero header band."""
    st.markdown(
        f"""
        <div style="margin: 0 0 0.6rem 0;">
          <div style="color:{config.COLOR_ACCENT}; font-weight:700; font-size:0.78rem;
                      letter-spacing:0.09em; text-transform:uppercase;">
            Pre-open macro cockpit
          </div>
          <h1 style="margin:0.15rem 0 0.15rem 0; font-size:2.35rem;">
            Macro Intelligence
          </h1>
          <div style="color:{config.COLOR_TEXT_SEC}; font-size:0.95rem;
                      margin-bottom:0.3rem;">
            by <b style="color:{config.COLOR_TEXT};">Cristopher Astur</b>
          </div>
          <div style="color:{config.COLOR_TEXT_SEC}; font-size:1.02rem;">
            Monetary-policy divergence, real rates, carry-vs-USD & yield curves —
            G10 + key emerging markets.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def window_control(key: str, default: str = "5Y") -> int | None:
    """Render a contextual history-window segmented control.

    Args:
        key: Unique Streamlit widget key (windows are per-section, not global).
        default: Default window label.

    Returns:
        The number of years for the chosen window, or ``None`` for ``Max``.
    """
    label = st.segmented_control(
        "History window", options=list(config.WINDOW_YEARS.keys()),
        default=default, key=key,
    )
    return config.WINDOW_YEARS.get(label or default, config.WINDOW_YEARS[default])


def palette_picker(key: str) -> tuple[str, ...]:
    """Render a color-palette dropdown for comparison charts.

    Args:
        key: Unique Streamlit widget key.

    Returns:
        The tuple of hex colors for the selected palette.
    """
    name = st.selectbox("Chart colors", list(config.PALETTES), key=key)
    return config.PALETTES[name]


def render_footer() -> None:
    """Render the bottom footer with Data & Info and Contact columns."""
    st.divider()
    left, right = st.columns(2)
    with left:
        st.markdown(
            """
            <div class="mi-footer">
              <div class="mi-foot-h">Data &amp; Info</div>
              Sources: <a href="https://fred.stlouisfed.org/">FRED</a>,
              <a href="https://www.frankfurter.app/">Frankfurter</a>/ECB,
              <a href="https://www.abs.gov.au/">ABS</a> (AU),
              <a href="https://www.bcb.gov.br/">BCB</a> &amp;
              <a href="https://www.ibge.gov.br/">IBGE</a> (BR),
              <a href="https://www.statcan.gc.ca/">StatCan</a> (CA),
              <a href="https://www.ssb.no/en">SSB</a> (NO),
              <a href="https://www.ons.gov.uk/">ONS</a> (UK),
              <a href="https://datos.gob.ar/">INDEC</a> &amp;
              <a href="https://argentinadatos.com/">ArgentinaDatos</a> (AR),
              <a href="https://www.e-stat.go.jp/">e-Stat</a> (JP),
              <a href="https://sdmx.oecd.org/">OECD</a> (NZ).<br>
              Portfolio project for educational purposes — <b>not financial advice</b>.
            </div>
            """,
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            f"""
            <div class="mi-footer">
              <div class="mi-foot-h">Contact</div>
              Built by <b>Cristopher Astur</b> · UBA Economist<br>
              <a href="mailto:asturcristopher@gmail.com">asturcristopher@gmail.com</a><br>
              Related:
              <a href="https://macro-sentiment-dashboard.streamlit.app/">Fed Sentiment</a> ·
              <a href="https://inflacion-nowcast.streamlit.app/">Inflación Nowcast</a>
              <div style="opacity:0.5; margin-top:0.4rem; font-size:0.75rem;">{BUILD_MARKER}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
