"""Single injected stylesheet for the Fleet Warehouse dashboard."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

import streamlit as st

from dashboard.helpers.theme import (
    FONT_MONO,
    FONT_UI,
    SPACING,
    TYPE_SCALE,
    token_set,
)

_FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


@lru_cache(maxsize=1)
def _font_data_uri(name: str) -> str:
    payload = (_FONTS / name).read_bytes()
    return f"data:font/woff2;base64,{base64.b64encode(payload).decode('ascii')}"


def build_style(mode: str | None = None) -> str:
    """Return one style element; all selectors are fw-prefixed."""
    colors = token_set(mode)
    variables = "\n".join(
        f"  --fw-{name.replace('_', '-')}: {value};" for name, value in colors.items()
    )
    sizes = "\n".join(
        f"  --fw-size-{role}: {spec['size']}px;\n"
        f"  --fw-weight-{role}: {spec['weight']};"
        for role, spec in TYPE_SCALE.items()
    )
    spacing = "\n".join(
        f"  --fw-space-{name}: {value}px;" for name, value in SPACING.items()
    )
    css = f"""
<style>
:root {{
{variables}
{sizes}
{spacing}
  --fw-font-ui: {FONT_UI};
  --fw-font-mono: {FONT_MONO};
  --fw-line-title: {TYPE_SCALE["page_title"]["line_height"]};
  --fw-track-label: {TYPE_SCALE["card_label"]["spacing"]}em;
}}
@font-face {{
  font-family: Inter;
  font-style: normal;
  font-weight: 100 900;
  font-display: swap;
  src: url("{_font_data_uri("Inter-latin.woff2")}") format("woff2");
}}
@font-face {{
  font-family: "JetBrains Mono";
  font-style: normal;
  font-weight: 100 800;
  font-display: swap;
  src: url("{_font_data_uri("JetBrainsMono-latin.woff2")}") format("woff2");
}}
div.fw-shell {{
  font-family: var(--fw-font-ui);
  color: var(--fw-text);
  max-width: 1400px;
  margin: 0 auto;
  padding: var(--fw-space-gap);
}}
.fw-page-title {{ font-size: var(--fw-size-page-title); font-weight: var(--fw-weight-page-title); line-height: var(--fw-line-title); letter-spacing: -0.01em; }}
.fw-section-title {{ font-size: var(--fw-size-section-title); font-weight: var(--fw-weight-section-title); margin: 0 0 var(--fw-space-unit); }}
.fw-card-label {{ font-size: var(--fw-size-card-label); font-weight: var(--fw-weight-card-label); text-transform: uppercase; letter-spacing: var(--fw-track-label); color: var(--fw-text-secondary); }}
.fw-body {{ font-size: var(--fw-size-body); font-weight: var(--fw-weight-body); line-height: 1.5; }}
.fw-caption {{ font-size: var(--fw-size-caption); font-weight: var(--fw-weight-caption); color: var(--fw-text-muted); }}
/* Streamlit has no public content-width API; this isolated selector centres the app. */
div[data-testid="stAppViewContainer"] > div.main > div.block-container {{ max-width: 1400px; padding-top: var(--fw-space-gap); padding-bottom: var(--fw-space-gap); }}
.fw-numeric {{ font-family: var(--fw-font-mono); font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1; }}
.fw-kpi-grid {{ display: grid; gap: var(--fw-space-gap); grid-template-columns: repeat(6, minmax(0, 1fr)); }}
.fw-kpi {{
  position: relative;
  overflow: hidden;
  box-sizing: border-box;
  min-height: 148px;
  padding: var(--fw-space-card-padding);
  border: var(--fw-space-border) solid var(--fw-border);
  border-radius: var(--fw-space-radius);
  background: var(--fw-surface);
  transition: background-color 200ms ease, border-color 200ms ease;
}}
.fw-kpi::before {{ content: ""; position: absolute; inset: 0 auto 0 0; width: 3px; background: var(--fw-accent, var(--fw-unknown)); }}
.fw-kpi-value {{ font-size: var(--fw-size-kpi-value); font-weight: var(--fw-weight-kpi-value); line-height: 1.1; white-space: normal; overflow-wrap: anywhere; }}
.fw-kpi-changed {{ background: var(--fw-info-bg); }}
.fw-delta {{ display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: var(--fw-size-caption); }}
.fw-delta-good {{ background: var(--fw-ok-bg); color: var(--fw-ok); }}
.fw-delta-bad {{ background: var(--fw-fail-bg); color: var(--fw-fail); }}
.fw-delta-neutral {{ background: var(--fw-surface-raised); color: var(--fw-text-secondary); }}
.fw-header-meta {{ display: flex; gap: var(--fw-space-unit); align-items: center; flex-wrap: wrap; }}
.fw-chip {{ display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px; background: var(--fw-surface-raised); color: var(--fw-text-secondary); font-size: var(--fw-size-caption); }}
.fw-state-pill {{ display: inline-flex; align-items: center; gap: 8px; padding: 5px 12px; border-radius: 999px; background: var(--fw-bg-tint, var(--fw-unknown-bg)); color: var(--fw-text); font-size: var(--fw-size-caption); font-weight: var(--fw-weight-card-label); letter-spacing: var(--fw-track-label); }}
.fw-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--fw-dot-color, var(--fw-unknown)); }}
.fw-live-dot {{ box-shadow: 0 0 0 0 var(--fw-ok); animation: fw-pulse 1.8s ease-out infinite; }}
.fw-stale-badge {{ background: var(--fw-warn-bg); color: var(--fw-text); }}
.fw-card {{ padding: var(--fw-space-card-padding); border: var(--fw-space-border) solid var(--fw-border); border-radius: var(--fw-space-radius); background: var(--fw-surface); }}
.fw-empty, .fw-error {{ display: flex; align-items: center; gap: var(--fw-space-unit); padding: var(--fw-space-card-padding); border: var(--fw-space-border) dashed var(--fw-border); border-radius: var(--fw-space-radius); color: var(--fw-text-secondary); }}
.fw-error {{ border-color: var(--fw-fail); }}
.fw-reason {{ font-family: var(--fw-font-mono); font-variant-numeric: tabular-nums; font-size: var(--fw-size-caption); color: var(--fw-text-muted); }}
.fw-skeleton {{ position: relative; overflow: hidden; min-height: 72px; border-radius: var(--fw-space-radius); background: var(--fw-surface-raised); }}
.fw-skeleton::after {{ content: ""; position: absolute; inset: 0; background: linear-gradient(90deg, transparent, var(--fw-border), transparent); animation: fw-shimmer 1.2s linear infinite; }}
.fw-activity-row {{ display: flex; align-items: center; gap: var(--fw-space-unit); padding: 6px 0; border-bottom: var(--fw-space-border) solid var(--fw-border); font-size: var(--fw-size-caption); }}
.fw-activity-row:last-child {{ border-bottom: 0; }}
.fw-numeric-table td.fw-num, .fw-numeric-table th.fw-num {{ text-align: right; font-family: var(--fw-font-mono); font-variant-numeric: tabular-nums; }}
.fw-focus:focus-visible, button:focus-visible, [role="switch"]:focus-visible {{ outline: 2px solid var(--fw-info); outline-offset: 2px; }}
@keyframes fw-pulse {{ 0% {{ box-shadow: 0 0 0 0 var(--fw-ok); }} 70% {{ box-shadow: 0 0 0 7px transparent; }} 100% {{ box-shadow: 0 0 0 0 transparent; }} }}
@keyframes fw-shimmer {{ from {{ transform: translateX(-100%); }} to {{ transform: translateX(100%); }} }}
@media (max-width: 1100px) {{ .fw-kpi-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }} }}
@media (max-width: 700px) {{ .fw-kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
@media (prefers-reduced-motion: reduce) {{ .fw-live-dot, .fw-skeleton::after {{ animation: none; }} .fw-kpi, .fw-state-pill {{ transition: none; }} }}
</style>
"""
    return css


def inject_style(mode: str | None = None) -> None:
    """Inject the stylesheet once per theme in the current session."""
    import streamlit as streamlit_module

    selected = mode or (
        "dark" if streamlit_module.get_option("theme.base") == "dark" else "light"
    )
    key = f"_fw_style_{selected}"
    if not st.session_state.get(key):
        st.html(build_style(selected))
        st.session_state[key] = True
