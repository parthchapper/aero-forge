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
from aeroforge.lbm_js_levels import levels_js
from aeroforge.lbm_js_ml_gpu import ml_gpu_js
from aeroforge.lbm_js_ml_page import page_js
from aeroforge.lbm_js_ml_view import view_js
from aeroforge.lbm_js_voxel import VOXEL_JS
from aeroforge.lbm_js_worker import JOB_JS, worker_source
from aeroforge.lbm_js_zone import zone_js
from aeroforge.lbm_lattice import js_lattice
from aeroforge.lbm_wgsl_ml import ml_wgsl
from aeroforge.lbm_wgsl_ml_view import ADVECT, SPRITES, VOLUME

NOTE = (
    "LBM flow view is qualitative: lattice Reynolds number far below the real ~3e5, so its lift "
    "is about half of the VLM's; forces come from the VLM tunnel."
)
LEGEND = "pressure (shown as a heat scale)"
INTS = ("levels", "nt", "sponge_cells", "ray_steps", "tracers", "max_batch", "target_cells")
INTS += ("min_cells", "tracer_age", "settle_passes")
KEYS = (
    *("levels", "nt", "buffer_m", "tip_chord_frac", "zone_ahead_chords", "zone_behind_spans"),
    *("tube_behind_spans", "ahead_chords", "behind_spans", "side_spans", "est_ps"),
    *("target_cells", "min_cells", "mem_mb", "max_minutes", "mlups", "bytes_per_cell"),
    *("budget_fraction", "u_in", "tau", "smagorinsky", "sponge_cells", "sponge_strength"),
    *("skin_cells", "batch_ms", "max_batch", "refresh_s", "render_scale", "ray_steps"),
    *("cp_range", "opacity", "cp_floor", "vort_threshold", "tracers", "tracer_age"),
    *("tracer_step_m", "sprite_px", "settle_passes", "slice_range", "slice_chords", "re"),
    *("tau_min", "regularised"),
)

CSS = """
#lbm .note{margin:8px 12px;padding:8px;border:1px solid #d9a441;background:#fff7e6;font-size:12px}
#lbm .note.bad{border-color:#b3261e;background:#fdecea}
#lbm-exp-l{display:block;margin:8px 12px;font-size:13px}
#lbm-exp-l small{color:#6a5200}
#lbm-ctl{margin:4px 12px;font-size:12px}
#lbm-ctl button{font:inherit;padding:2px 10px;margin-right:4px}
#lbm-ctl label{display:block;margin:2px 0}
#lbm-ctl input[type=range]{width:55%;vertical-align:middle;margin:0 0 0 6px}
#lbm-leg{margin:4px 12px;height:12px;border:1px solid #b9bec9;
  background:linear-gradient(90deg,#0d26cc,#1ac0e6 25%,#ccc 50%,#facc1a 75%,#e61a0d)}
#lbm-legl{display:flex;justify-content:space-between;margin:0 12px;font-size:11px}
#lbm-leg2{margin:4px 12px;height:12px;border:1px solid #b9bec9;
  background:linear-gradient(90deg,#450054,#3b5290 25%,#21918c 50%,#5ec962 75%,#fde725)}
#lbm-sps,#lbm-settle,#lbm-plan{margin:2px 12px;font-size:12px;color:#444}
"""

SIDE = (
    '<div id="lbm"><label id="lbm-exp-l"><input type="checkbox" id="lbm-exp"> <b>Experimental '
    "flow</b> (LBM on the GPU) <small>qualitative, lift about half of VLM</small></label>"
    '<div id="lbm-wrap" style="display:none"><h2>Flow simulation (LBM, WebGPU) '
    '<small id="lbm-re" style="font-weight:normal"></small></h2>'
    '<div id="lbm-msg" class="note"></div>'
    '<div id="lbm-body"><div id="lbm-ctl"><button id="lbm-sim" disabled>Simulate</button>'
    '<button id="lbm-run" disabled>Run</button><button id="lbm-pause" disabled>Pause</button>'
    '<button id="lbm-save" disabled>Save flow</button>'
    '<label>Load flow <input type="file" id="lbm-load" accept=".gz,.lbmflow"></label>'
    '<label><input type="checkbox" id="lbm-panels"> VLM delta-Cp panels instead of the solid '
    "model</label>"
    '<label><input type="checkbox" id="lbm-showp" checked> pressure volume</label>'
    '<label><input type="checkbox" id="lbm-showv"> vorticity isosurface (tip vortices)</label>'
    '<label><input type="checkbox" id="lbm-showw"> streamwise vorticity slice, 1 chord behind '
    "the wing</label>"
    '<label><input type="checkbox" id="lbm-showt" checked> tracer particles (tip seeding)</label>'
    '<label>opacity<input type="range" id="lbm-op" min="0.02" max="0.6" step="0.01" '
    'value="__OP__"></label>'
    '<label>vorticity level<input type="range" id="lbm-vt" min="0.5" max="30" step="0.1" '
    'value="__VT__"></label></div>'
    '<div id="lbm-plan"></div><div id="lbm-sps"></div><div id="lbm-settle"></div>'
    f'<div style="margin:6px 12px 0;font-size:12px">{LEGEND}</div><div id="lbm-leg"></div>'
    '<div id="lbm-legl"><span>low (cold)</span><span>0</span><span>high (hot)</span></div>'
    '<div style="margin:6px 12px 0;font-size:12px">slice: streamwise vorticity '
    "&omega;x&middot;c/V&infin;, blue = negative, red = positive</div>"
    '<div style="margin:6px 12px 0;font-size:12px">tracer colour: speed |V| / V&infin;</div>'
    '<div id="lbm-leg2"></div><div id="lbm-legl"><span>0</span><span>0.7</span>'
    "<span>1.4 (free stream = 1)</span></div>"
    f'<div class="note">{NOTE}</div></div></div></div>'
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
    """The page script: shader sources, voxeliser, planner, levels, GPU driver, view and page."""
    shaders = {"solver": ml_wgsl(), "volume": VOLUME, "sprites": SPRITES, "advect": ADVECT}
    pieces = (js_lattice(), VOXEL_JS, levels_js(), zone_js(), ml_gpu_js(), view_js(), page_js())
    head = f"const LBM_WGSL = {json.dumps(shaders)};\n"
    head += f"const LBM_WORKER_SRC = {json.dumps(worker_source())};\n"
    return head + "\n".join((*pieces, JOB_JS))
