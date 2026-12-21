"""The live LBM flow view in viewer.html's Wind tunnel tab (P6, user-requested scope change).

A 3D lattice Boltzmann simulation on the user's GPU (WebGPU): D3Q19, BGK with Smagorinsky
subgrid viscosity, a box tight round the airplane, the real shape voxelised in the page from the
GLB it already holds, pressure drawn as a translucent heat-scale volume. It replaces the
streamline view; without WebGPU the page says so and keeps the streamlines. The VLM numbers,
delta-Cp panels, alpha slider and plots are untouched: forces come from the VLM tunnel.

This module only assembles: the tuning numbers (constants.yaml, all assumed), the side panel,
the CSS and the page script made of the pieces in lbm_js_*.py and the WGSL in lbm_wgsl*.py."""

import json

from aeroforge.constants import number
from aeroforge.lbm_js_gpu import GPU_JS
from aeroforge.lbm_js_ui import UI_JS
from aeroforge.lbm_js_voxel import VOXEL_JS
from aeroforge.lbm_wgsl import solver_wgsl
from aeroforge.lbm_wgsl_view import SPRITES, VOLUME

NOTE = (
    "LBM flow view is qualitative: lattice Reynolds number far below the real ~3e5; "
    "forces come from the VLM tunnel."
)
LEGEND = "pressure (shown as a heat scale)"
INTS = ("cells", "sponge_cells", "ray_steps", "tracers", "max_steps_per_frame", "steps_per_frame")
KEYS = (
    *("cells", "budget_fraction", "u_in", "tau", "smagorinsky", "ahead_chords", "behind_spans"),
    *("side_spans", "sponge_cells", "sponge_strength", "skin_cells", "steps_per_frame"),
    *("max_steps_per_frame", "frame_ms", "render_scale", "ray_steps", "cp_range", "opacity"),
    *(
        "cp_floor",
        "vort_threshold",
        "tracers",
        "tracer_age",
        "tracer_speedup",
        "sprite_px",
        "settle_passes",
    ),
)

CSS = """
#lbm .note{margin:8px 12px;padding:8px;border:1px solid #d9a441;background:#fff7e6;font-size:12px}
#lbm .note.bad{border-color:#b3261e;background:#fdecea}
#lbm-ctl{margin:4px 12px;font-size:12px}
#lbm-ctl button{font:inherit;padding:2px 10px;margin-right:4px}
#lbm-ctl label{display:block;margin:2px 0}
#lbm-ctl input[type=range]{width:55%;vertical-align:middle;margin:0 0 0 6px}
#lbm-leg{margin:4px 12px;height:12px;border:1px solid #b9bec9;
  background:linear-gradient(90deg,#0d26cc,#1ac0e6 25%,#ccc 50%,#facc1a 75%,#e61a0d)}
#lbm-legl{display:flex;justify-content:space-between;margin:0 12px;font-size:11px}
#lbm-sps,#lbm-settle,#lbm-grid{margin:2px 12px;font-size:12px;color:#444}
"""

SIDE = (
    '<div id="lbm"><h2>Flow simulation (LBM, WebGPU)</h2><div id="lbm-msg" class="note"></div>'
    '<div id="lbm-body"><div id="lbm-ctl"><button id="lbm-run">Run</button>'
    '<button id="lbm-pause">Pause</button>'
    '<button id="lbm-reset">Reset</button>'
    '<label><input type="checkbox" id="lbm-showp" checked> pressure volume</label>'
    '<label><input type="checkbox" id="lbm-showv"> vorticity isosurface (tip vortices)</label>'
    '<label><input type="checkbox" id="lbm-showt"> tracer particles</label>'
    '<label>opacity<input type="range" id="lbm-op" min="0.02" max="0.6" step="0.01" '
    'value="__OP__"></label>'
    '<label>vorticity level<input type="range" id="lbm-vt" min="0.1" max="10" step="0.05" '
    'value="__VT__"></label></div>'
    '<div id="lbm-sps"></div><div id="lbm-settle"></div><div id="lbm-grid"></div>'
    f'<div style="margin:6px 12px 0;font-size:12px">{LEGEND}</div><div id="lbm-leg"></div>'
    '<div id="lbm-legl"><span>low (cold)</span><span>0</span><span>high (hot)</span></div>'
    f'<div class="note">{NOTE}</div></div></div>'
)


def lbm_config() -> dict[str, float | int]:
    """The tuning numbers the page script reads, from constants.yaml (all assumed there)."""
    return {
        k: int(number(f"viewer_lbm_{k}")) if k in INTS else number(f"viewer_lbm_{k}") for k in KEYS
    }


def lbm_side(cfg: dict) -> str:
    """The side-panel block, its sliders at the configured defaults."""
    return SIDE.replace("__OP__", str(cfg["opacity"])).replace("__VT__", str(cfg["vort_threshold"]))


def lbm_js() -> str:
    """The page script: shader sources, voxeliser, GPU driver, run loop and controls."""
    shaders = {"solver": solver_wgsl(), "volume": VOLUME, "sprites": SPRITES}
    return f"const LBM_WGSL = {json.dumps(shaders)};\n{VOXEL_JS}\n{GPU_JS}\n{UI_JS}"
