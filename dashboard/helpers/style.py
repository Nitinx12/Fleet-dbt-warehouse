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


@lru_cache(maxsize=2)
def _font_data_uri(name: str) -> str:
    payload = (_FONTS / name).read_bytes()
    return f"data:font/woff2;base64,{base64.b64encode(payload).decode('ascii')}"


@lru_cache(maxsize=2)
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
.fw-side-title {{ font-size: var(--fw-size-section-title); font-weight: var(--fw-weight-section-title); }}
.fw-side-heading {{ font-size: var(--fw-size-card-label); font-weight: var(--fw-weight-card-label); text-transform: uppercase; letter-spacing: var(--fw-track-label); color: var(--fw-text-secondary); }}
.fw-side-divider {{ height: 1px; margin: var(--fw-space-unit) 0; background: var(--fw-border); }}
.fw-purpose {{ margin-bottom: var(--fw-space-unit); font-size: var(--fw-size-body); color: var(--fw-text-secondary); }}
.fw-alert {{ display: flex; align-items: center; gap: var(--fw-space-unit); padding: 10px var(--fw-space-card-padding); border: var(--fw-space-border) solid var(--fw-border); border-radius: var(--fw-space-radius); font-size: var(--fw-size-caption); }}
.fw-alert-warn {{ background: var(--fw-warn-bg); border-color: var(--fw-warn); }}
.fw-alert-glyph {{ color: var(--fw-warn); }}
.fw-filter-row {{ display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: var(--fw-space-unit); }}
.fw-filter-label {{ font-size: var(--fw-size-card-label); font-weight: var(--fw-weight-card-label); text-transform: uppercase; letter-spacing: var(--fw-track-label); color: var(--fw-text-secondary); }}
.fw-section-head {{ display: flex; align-items: flex-start; justify-content: space-between; gap: var(--fw-space-unit); margin-bottom: var(--fw-space-unit); }}
.fw-section-titles {{ min-width: 0; }}
.fw-section-titles .fw-section-title {{ margin: 0; }}
.fw-section-sub {{ font-size: var(--fw-size-caption); color: var(--fw-text-muted); }}
.fw-hint {{ white-space: nowrap; cursor: help; }}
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
.fw-kpi-head {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; }}
.fw-kpi-head-start {{ display: inline-flex; align-items: center; gap: 6px; min-width: 0; }}
.fw-kpi-ico {{ font-size: var(--fw-size-body); color: var(--fw-accent); }}
.fw-kpi-label {{ font-size: var(--fw-size-card-label); font-weight: var(--fw-weight-card-label); text-transform: uppercase; letter-spacing: var(--fw-track-label); color: var(--fw-text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.fw-kpi-flag {{ display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; border-radius: 50%; background: var(--fw-surface-raised); color: var(--fw-accent); font-size: var(--fw-size-caption); }}
.fw-kpi-help {{ display: inline-flex; align-items: center; justify-content: center; flex: 0 0 16px; width: 16px; height: 16px; border: 1px solid var(--fw-border); border-radius: 50%; font-size: var(--fw-size-caption); color: var(--fw-text-muted); cursor: help; }}
.fw-kpi-value-row {{ display: flex; align-items: baseline; gap: 4px; margin: 6px 0; }}
.fw-kpi-value {{ font-size: var(--fw-size-kpi-value); font-weight: var(--fw-weight-kpi-value); line-height: 1.1; white-space: normal; overflow-wrap: anywhere; }}
.fw-kpi-value--text {{ font-size: var(--fw-size-body); }}
.fw-kpi-empty {{ color: var(--fw-text-muted); }}
.fw-kpi-pill {{ display: inline-flex; align-items: center; padding: 4px 10px; border-radius: 999px; font-size: var(--fw-size-kpi-value); font-weight: var(--fw-weight-kpi-value); background: var(--fw-surface-raised); }}
.fw-kpi-pill--ok {{ background: var(--fw-ok-bg); }}
.fw-kpi-pill--warn {{ background: var(--fw-warn-bg); }}
.fw-kpi-pill--fail {{ background: var(--fw-fail-bg); }}
.fw-kpi-pill--info {{ background: var(--fw-info-bg); }}
.fw-kpi-unit {{ font-size: var(--fw-size-body); color: var(--fw-text-secondary); }}
.fw-kpi-progress {{ height: 6px; margin-bottom: 6px; border-radius: 999px; background: var(--fw-surface-raised); overflow: hidden; }}
.fw-kpi-progress-bar {{ height: 100%; border-radius: inherit; background: var(--fw-unknown); }}
.fw-kpi-progress-bar--ok {{ background: var(--fw-ok); }}
.fw-kpi-progress-bar--warn {{ background: var(--fw-warn); }}
.fw-kpi-progress-bar--fail {{ background: var(--fw-fail); }}
.fw-kpi-progress-bar--info {{ background: var(--fw-info); }}
.fw-kpi-sub {{ font-size: var(--fw-size-caption); color: var(--fw-text-secondary); }}
.fw-kpi-meta {{ display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 6px; }}
.fw-kpi-trend {{ display: block; margin-top: 6px; }}
.fw-kpi-breakdown {{ margin-top: 6px; font-size: var(--fw-size-caption); color: var(--fw-text-secondary); }}
.fw-kpi-breakdown summary {{ cursor: pointer; }}
.fw-kpi-changed {{ background: var(--fw-info-bg); }}
.fw-kpi-stale {{ border-color: var(--fw-warn); }}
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
    """Emit the cached stylesheet on every Streamlit rerun."""
    import streamlit as streamlit_module

    selected = mode or (
        "dark" if streamlit_module.get_option("theme.base") == "dark" else "light"
    )
    st.html(build_style(selected))
