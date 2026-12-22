"""P6 multi-level LBM: the planner (refinement zone, fine cell, budget) on a synthetic two-surface
airplane, in Node. The real airplane's numbers are in CHANGELOG; this checks the rules:
fine cell = thickness / 4 when it fits, coarsened (never below 3 cells through the thickness)
when the memory budget or the time budget says so, and the zone follows the silhouette."""

from pathlib import Path

import pytest
from lbm_harness import node_path, run_node

from aeroforge.lbm_js_levels import levels_js
from aeroforge.lbm_js_voxel import VOXEL_JS
from aeroforge.lbm_js_zone import zone_js
from aeroforge.lbm_lattice import js_lattice

needs_node = pytest.mark.skipif(node_path() is None, reason="Node is not installed")

EXPORTS = "\nmodule.exports = {lbmAlign, lbmPlan, lbmZoneBuild, lbmResolve, lbmEstimate};\n"
MODULE = js_lattice() + VOXEL_JS + levels_js() + zone_js() + EXPORTS

MAIN = r"""
const Z = require("./zone.js");
function box(name, x0, x1, y0, y1, z0, z1) {  // an axis-aligned slab as 12 triangles
  const p = [];
  for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) p.push(x, y, z);
  const q = [0, 1, 3, 0, 3, 2, 4, 6, 7, 4, 7, 5, 0, 4, 5, 0, 5, 1, 2, 3, 7, 2, 7, 6,
    0, 2, 6, 0, 6, 4, 1, 5, 7, 1, 7, 3];
  return {name, pos: new Float32Array(p), idx: Uint32Array.from(q)};
}
const wing = box("surface0", 0.0, 0.15, -0.5, 0.5, -0.006, 0.006);  // t = 12 mm, chord 0.15
const tail = box("surface1", 0.5, 0.6, -0.2, 0.2, 0.0, 0.004);
const cfg = {levels: 4, nt: 6, buffer_m: 0.01, tip_chord_frac: 0.1, zone_ahead_chords: 0.2,
  zone_behind_spans: 1.0, tube_behind_spans: 1.5, ahead_chords: 1.0, behind_spans: 2.0,
  side_spans: 0.6, c_ref: 0.15, est_ps: 0.002, t_min: 0.012, target_cells: 4, min_cells: 3,
  mem_bytes: 4e9, buf_bytes: 4e9, max_minutes: 60, u_in: 0.06, passes: 2, mlups: 100,
  bytes_per_cell: 184, skin_cells: 0.5, sponge_cells: 8};
const rot = Z.lbmAlign([wing, tail], 5);
"""


@needs_node
def test_the_fine_cell_is_a_quarter_of_the_thickness_when_the_budget_allows(tmp_path: Path) -> None:
    main = (
        MAIN
        + """
const R = Z.lbmResolve(rot, cfg);
console.log(JSON.stringify({hf: R.plan.hf, tips: R.plan.tips.length, cells: R.B.cellsPerLevel,
  fine: R.B.levels[0].n, solid: R.B.levels[0].coord.filter(c => c >>> 31).length,
  ok: R.ex.ok, mb: R.ex.bytes / 1e6}));
"""
    )
    r = run_node(tmp_path, {"zone.js": MODULE}, main, timeout=120)
    assert r["hf"] == pytest.approx(0.012 / 4, rel=0.03)
    assert r["tips"] == 4  # two tips on each of the two full surfaces
    assert r["ok"] and r["solid"] > 0 and len(r["cells"]) == 4


@needs_node
def test_a_small_memory_budget_coarsens_the_fine_cell_but_not_below_three_cells(
    tmp_path: Path,
) -> None:
    main = (
        MAIN
        + """
const tight = Z.lbmResolve(rot, {...cfg, mem_bytes: 1e9});
const none = Z.lbmResolve(rot, {...cfg, mem_bytes: 5e8});
console.log(JSON.stringify({tight: tight.plan.hf, tightMB: tight.ex.bytes / 1e6,
  tightOk: tight.ex.ok, none: none.plan.hf, noneOk: none.ex.ok}));
"""
    )
    r = run_node(tmp_path, {"zone.js": MODULE}, main, timeout=180)
    assert 0.003 < r["tight"] <= 0.012 / 3 * 1.0001 and r["tightOk"] and r["tightMB"] <= 1000
    assert r["none"] == pytest.approx(0.012 / 3, rel=1e-3) and not r["noneOk"]  # floor, reported


@needs_node
def test_the_zone_is_a_thin_slab_round_the_wings_and_runs_downstream(tmp_path: Path) -> None:
    main = (
        MAIN
        + """
const plan = Z.lbmPlan(rot, cfg), Zb = Z.lbmZoneBuild(rot, plan, cfg), d = Zb.zone.dims;
const used = Zb.zone.mask.reduce((a, v) => a + v, 0);
const boxCells = plan.nc.map(v => v * plan.hc / plan.hf).reduce((a, v) => a * v, 1);
console.log(JSON.stringify({dims: d, frac: used / boxCells, hf: plan.hf}));
"""
    )
    r = run_node(tmp_path, {"zone.js": MODULE}, main, timeout=120)
    assert 0 < r["frac"] < 0.1  # a thin slab round the wings, a few % of the whole box
    assert r["dims"][0] * r["hf"] > 1.0  # 0.2 chord ahead to a span behind the trailing edge
