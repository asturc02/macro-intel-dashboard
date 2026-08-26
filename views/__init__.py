"""Presentation layer for the Macro Intelligence dashboard (v3 architecture).

Each module renders one part of the UI and depends only on :mod:`data_engine`
and :mod:`config` — never the reverse. ``theme`` holds the shared design system,
``chrome`` the menu/footer, and ``executive`` / ``carry_fx`` / ``country`` the
three top-level tabs.
"""
