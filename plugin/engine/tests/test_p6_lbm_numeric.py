"""P6 (LBM scope change): the numerics of the flow view that can be checked off the GPU, in Node,
and the WGSL kernels against them when a browser with a GPU is there.

The CPU reference (lbm_js_cpu) is the same D3Q19 BGK + Smagorinsky kernel as the shader on a small
box; the voxeliser and the box sizing are the page's own functions."""

import re
from pathlib import Path

import pytest
from lbm_harness import (
    browser_path,
    cpu_modules,
    node_path,
    run_gpu_harness,
    run_node,
    voxel_modules,
)
from test_p6_viewer import TABLE, tunnel_file

from aeroforge.viewer import viewer_html

needs_node = pytest.mark.skipif(node_path() is None, reason="Node is not installed")

BOX = """
const {lbmCpu} = require("./cpu.js");
function box(closed, sponge) {
  const nx = 32, ny = 16, nz = 16, n = nx * ny * nz, solid = new Uint32Array(n);
  for (let z = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) {
    const c = (z * ny + y) * nx + x;
    if ((x - 8) ** 2 + (y - 8) ** 2 <= 4) solid[c] = 1;  // cylinder, diameter 4, axis z
    if (closed && (x === 0 || y === 0 || z === 0 || x === nx - 1 || y === ny - 1
      || z === nz - 1)) solid[c] = 1;
  }
  return lbmCpu({nx, ny, nz, tau0: 0.51, smag: 0.12, u: [0.06, 0, 0], sponge, spongeK: 0.15,
    solid});
}
"""


@needs_node
def test_mass_is_kept_in_a_closed_box_with_a_cylinder(tmp_path: Path) -> None:
    main = (
        BOX
        + """
const a = box(true, 0), m0 = a.mass();
for (let s = 0; s < 300; s++) a.step();
console.log(JSON.stringify({drift: (a.mass() - m0) / m0}));
"""
    )
    drift = run_node(tmp_path, cpu_modules(), main)["drift"]
    assert abs(drift) < 1e-4


@needs_node
def test_a_cylinder_makes_a_wake(tmp_path: Path) -> None:
    main = (
        BOX
        + """
const b = box(false, 6);
for (let s = 0; s < 800; s++) b.step();
const front = b.macro(5, 8, 8), rear = b.macro(12, 8, 8), wake = b.macro(14, 8, 8);
const side = b.macro(8, 13, 8), up = b.macro(14, 6, 8), down = b.macro(14, 10, 8);
console.log(JSON.stringify({front: front.rho, rear: rear.rho, wake: wake.u[0], side: side.u[0],
  uy_up: up.u[1], uy_down: down.u[1], finite: isFinite(front.rho + rear.rho + wake.u[0])}));
"""
    )
    r = run_node(tmp_path, cpu_modules(), main)
    assert r["finite"]
    assert r["front"] - r["rear"] > 0.01  # stagnation ahead, suction behind
    assert r["wake"] < 0.2 * 0.06  # the speed behind the cylinder is mostly gone
    assert r["side"] > 0.06  # the flow speeds up round it
    assert r["uy_up"] > 0 > r["uy_down"]  # and closes in behind: the wake is two-sided


SPHERE = """
const V = require("./voxel.js");
function sphere(r, nu, nv, c) {
  const pos = [], idx = [];
  for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) {
    const th = Math.PI * i / nu, ph = 2 * Math.PI * j / nv;
    pos.push(c[0] + r * Math.sin(th) * Math.cos(ph), c[1] + r * Math.sin(th) * Math.sin(ph),
      c[2] + r * Math.cos(th));
  }
  for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) {
    const a = i * (nv + 1) + j, b = a + nv + 1;
    idx.push(a, b, a + 1, a + 1, b, b + 1);
  }
  return {pos: new Float32Array(pos), idx: new Uint32Array(idx)};
}
const dom = {n: [40, 40, 40], lo: [-1, -1, -1], h: 0.05};
const count = s => s.reduce((a, v) => a + v, 0);
"""


@needs_node
def test_the_voxeliser_fills_a_sphere_and_a_thin_sheet(tmp_path: Path) -> None:
    main = (
        SPHERE
        + """
const one = count(V.lbmVoxelize([sphere(0.5, 24, 48, [0, 0, 0])], dom, 0));
const two = count(V.lbmVoxelize([sphere(0.5, 24, 48, [0, 0, 0]),
  sphere(0.5, 24, 48, [0, 0, 0])], dom, 0));
const sheet = {pos: new Float32Array([-0.3, -0.3, 0.003, 0.3, -0.3, 0.003, 0.3, 0.3, 0.003,
  -0.3, 0.3, 0.003]), idx: new Uint32Array([0, 1, 2, 0, 2, 3])};
const s = V.lbmVoxelize([sheet], dom, 0.5);
let zs = new Set(); for (let k = 0; k < 40; k++) for (let c = 0; c < 1600; c++)
  if (s[k * 1600 + c]) zs.add(k);
console.log(JSON.stringify({one, two, sheet: count(s), layers: [...zs]}));
"""
    )
    r = run_node(tmp_path, voxel_modules(), main)
    exact = 4 / 3 * 3.14159265 * 0.5**3 / 0.05**3
    assert r["one"] == pytest.approx(exact, rel=0.04)
    assert r["two"] == r["one"]  # parts overlap: parity is per mesh, they do not cancel
    assert 100 < r["sheet"] < 400 and len(r["layers"]) <= 2  # a sheet thinner than a cell blocks


@needs_node
def test_the_box_is_tight_and_fits_the_cell_budget(tmp_path: Path) -> None:
    main = """
const V = require("./voxel.js");
const bb = {lo: [0.05, -0.56, -0.03], hi: [1.06, 0.56, 0.17]}, c = 0.155;
const cfg = {ahead_chords: 1.0, behind_spans: 2.0, side_spans: 0.6};
const d = V.lbmDomain(bb, cfg, c, 1500000), span = 1.12;
console.log(JSON.stringify({cells: d.n[0] * d.n[1] * d.n[2], h: d.h, lo: d.lo, hi: d.hi}));
const small = V.lbmDomain(bb, cfg, c, 200000);
console.log(JSON.stringify({cells: d.n[0] * d.n[1] * d.n[2], small: small.n[0] * small.n[1]
  * small.n[2], h: d.h, lo: d.lo, hi: d.hi, span}));
"""
    r = run_node(tmp_path, voxel_modules(), main)
    assert r["cells"] <= 1.5e6 * 1.02 and r["small"] <= 200_000 * 1.02
    assert r["lo"][0] == pytest.approx(0.05 - 0.155)  # one chord ahead
    assert r["lo"][1] == pytest.approx(-0.56 - 0.6 * r["span"])  # 0.6 span to the side
    assert r["lo"][2] == pytest.approx(-0.03 - 0.6 * r["span"])  # and below
    h = r["h"]
    assert 1.06 + 2 * r["span"] <= r["hi"][0] <= 1.06 + 2 * r["span"] + h * 1.01  # 2 spans behind


@needs_node
def test_the_page_script_parses(tmp_path: Path) -> None:
    html = viewer_html("t", b"glb", TABLE, tunnel=tunnel_file())
    script = re.findall(r'<script type="module">(.*?)</script>', html, re.S)[-1]
    (tmp_path / "page.mjs").write_text(script, encoding="utf-8")
    import subprocess

    done = subprocess.run(
        [node_path() or "node", "--check", "page.mjs"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-1500:]


@pytest.mark.slow
@pytest.mark.skipif(browser_path() is None, reason="no Chrome or Edge")
def test_the_shaders_compile_and_match_the_cpu_reference(tmp_path: Path) -> None:
    report = run_gpu_harness(tmp_path)
    if report is None or any(ln in ("NOGPU", "NOADAPTER") for ln in report):
        pytest.skip("the browser has no WebGPU adapter here")
    text = "\n".join(report)
    assert "EXC" not in text and "UNCAPTURED" not in text, text
    for kind in ("solver", "volume", "sprites"):
        assert f"{kind} errors: \n" in text + "\n" or f"{kind} errors:" in text
        assert not re.search(rf"{kind} errors: \S", text), text
    m = re.search(r"GPU_VS_CPU steps=(\d+) maxdiff=(\S+) nan=(\d+)", text)
    assert m, text
    assert float(m.group(2)) < 1e-4 and m.group(3) == "0"
