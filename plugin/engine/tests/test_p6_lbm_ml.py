"""P6 multi-level LBM (nested 2:1 levels): the level builder and the JS CPU reference, in Node.

Mass across the interfaces, and a cylinder wake against an all-fine run of the same flow (the
wake crosses the refinement interface). The GPU shaders are compared with this reference in
test_p6_lbm_ml_gpu."""

from pathlib import Path

import pytest
from lbm_harness import node_path, run_node

from aeroforge.lbm_js_ml_cpu import ml_cpu_module_js

needs_node = pytest.mark.skipif(node_path() is None, reason="Node is not installed")

BUILD = """
const {lbmBuild, lbmMlCpu} = require("./ml.js");
const zone = (lo, dims) => ({lo, dims, mask: new Uint8Array(dims[0] * dims[1] * dims[2]).fill(1)});
"""


@needs_node
def test_levels_are_nested_and_the_ring_and_restriction_sets_are_consistent(tmp_path: Path) -> None:
    main = (
        BUILD
        + """
const z = zone([20, 12, 12], [24, 8, 8]);
const B = lbmBuild({nc: [16, 8, 8], L: 3, zone: z, solid: new Uint8Array(24 * 8 * 8),
  nt: 2, margin: 2});
const out = {n: B.cellsPerLevel, nInt: B.levels.map(l => l.nInt),
  rest: B.levels.map(l => l.rest.length)};
out.ringOk = B.levels.every((l, k) => k === B.L - 1 ? l.nInt === l.n : l.nInt < l.n);
out.fineInZone = B.levels[0].n === 24 * 8 * 8;
console.log(JSON.stringify(out));
"""
    )
    r = run_node(tmp_path, {"ml.js": ml_cpu_module_js()}, main)
    assert r["ringOk"] and r["fineInZone"]
    assert r["rest"][0] == 0 and r["rest"][1] > 0 and r["rest"][2] > 0
    assert r["n"][2] == 16 * 8 * 8  # the coarsest level is the whole box


@needs_node
def test_mass_is_kept_across_the_refinement_interfaces(tmp_path: Path) -> None:
    main = (
        BUILD
        + """
const B = lbmBuild({nc: [16, 8, 8], L: 3, zone: zone([20, 12, 12], [24, 8, 8]),
  solid: new Uint8Array(24 * 8 * 8), nt: 2, margin: 2});
const bump = (k, x, y, z) => {
  const h = 2 ** k, r2 = (x + .5 - 32 / h) ** 2 + (y + .5 - 16 / h) ** 2 + (z + .5 - 16 / h) ** 2;
  return {rho: 1 + 0.01 * Math.exp(-r2 * h * h / 18), u: [0, 0, 0]};
};
const S = lbmMlCpu(B, {u: [0, 0, 0], tau0: 0.55, smag: 0, closed: true, init: bump});
for (let i = 0; i < 3; i++) S.step();
const m0 = S.mass(); let worst = 0;
for (let i = 0; i < 40; i++) { S.step(); worst = Math.max(worst, Math.abs(S.mass() / m0 - 1)); }
console.log(JSON.stringify({worst}));
"""
    )
    assert run_node(tmp_path, {"ml.js": ml_cpu_module_js()}, main, timeout=120)["worst"] < 1e-4


@pytest.mark.slow
@needs_node
def test_a_cylinder_wake_crossing_the_interface_follows_the_all_fine_run(tmp_path: Path) -> None:
    main = (
        BUILD
        + """
const U = [0.08, 0, 0], base = {u: U, smag: 0.1, sponge: 3, spongeK: 0.15};
const cyl = (lo, dims) => {
  const m = new Uint8Array(dims[0] * dims[1] * dims[2]);
  for (let z = 0; z < dims[2]; z++) for (let y = 0; y < dims[1]; y++)
    for (let x = 0; x < dims[0]; x++)
      if ((x + lo[0] + .5 - 24) ** 2 + (y + lo[1] + .5 - 16) ** 2 <= 9 && z + lo[2] >= 8
        && z + lo[2] < 16) m[(z * dims[1] + y) * dims[0] + x] = 1;
  return m;
};
const zl = [16, 8, 8], zd = [40, 16, 8], full = [64, 32, 24];
const B2 = lbmBuild({nc: [32, 16, 12], L: 2, zone: zone(zl, zd), solid: cyl(zl, zd),
  nt: 2, margin: 2});
const B1 = lbmBuild({nc: full, L: 1, zone: zone([0, 0, 0], full), solid: cyl([0, 0, 0], full),
  nt: 2, margin: 2});
const ml = lbmMlCpu(B2, {...base, tau0: 0.52}), un = lbmMlCpu(B1, {...base, tau0: 0.54, sponge: 6});
for (let i = 0; i < 100; i++) { ml.step(); un.step(); un.step(); }
let e = 0, n = 0, rear = 0;
for (let x = 30; x < 56; x += 2) {
  const a = ml.macro(0, x, 16, 12).u[0], b = un.macro(0, x, 16, 12).u[0];
  e += (a - b) ** 2; n += b * b;
}
const front = ml.macro(0, 20, 16, 12).rho, back = ml.macro(0, 29, 16, 12).rho;
const wake = ml.macro(0, 29, 16, 12).u[0];
console.log(JSON.stringify({rel: Math.sqrt(e / n), front, back, wake}));
"""
    )
    r = run_node(tmp_path, {"ml.js": ml_cpu_module_js()}, main, timeout=300)
    assert r["rel"] < 0.15, r  # measured about 0.10 here
    assert r["front"] > r["back"] and r["wake"] < 0.02, r  # stagnation ahead, wake behind
