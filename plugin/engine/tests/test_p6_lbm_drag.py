"""P6 multi-level LBM, validation: the drag of a sphere at Re = 20 on the finest level (the
multi-level GPU solver in headless Chrome or Edge), force by momentum exchange on the solid links.

Published value: Schiller-Naumann, Cd = 24 / Re (1 + 0.15 Re^0.687) = 2.61 at Re = 20 (Clift,
Grace and Weber measure about 2.6). The test allows 20 %. The sphere has 12 fine cells across, the
coarse level (2x) takes the rest of the box, so the wake crosses the refinement interface. The box
is open, 12 diameters wide and 13 long with the sphere 5 diameters from the inlet.

Measured on this GPU: Cd 2.94 here (+12 %), 2.94 with all cells fine (so the level coupling adds
under 1 %); a box half as wide with the sphere 2.3 diameters from the inlet gave 3.15 (+21 %),
so the remaining excess is the open boundaries (a blockage-like effect), not the scheme."""

import json
import re
from pathlib import Path

import pytest
from lbm_harness import browser_path, run_gpu_harness

from aeroforge.lbm_js_ml_cpu import ml_cpu_module_js
from aeroforge.lbm_js_ml_gpu import ml_gpu_js
from aeroforge.lbm_wgsl_ml import ml_wgsl

CD_PUBLISHED = 24 / 20 * (1 + 0.15 * 20**0.687)

MAIN = r"""
const out = [], log = s => out.push(String(s));
function done() { console.log("HARNESS_BEGIN\n" + out.join("\n") + "\nHARNESS_END"); }
(async () => { try {
  if (!navigator.gpu) { log("NOGPU"); return done(); }
  const ad = await navigator.gpu.requestAdapter();
  if (!ad) { log("NOADAPTER"); return done(); }
  const dev = await ad.requestDevice({requiredLimits: {
    maxStorageBufferBindingSize: ad.limits.maxStorageBufferBindingSize,
    maxBufferSize: ad.limits.maxBufferSize}});
  dev.onuncapturederror = e => log("UNCAPTURED " + e.error.message);
  const zl = [40, 48, 48], zd = [56, 48, 48], c = [64, 72, 72], r = 6, rows = new Set();
  const solid = new Uint8Array(zd[0] * zd[1] * zd[2]);
  for (let z = 0; z < zd[2]; z++) for (let y = 0; y < zd[1]; y++) for (let x = 0; x < zd[0]; x++) {
    const d = (x + zl[0] + .5 - c[0]) ** 2 + (y + zl[1] + .5 - c[1]) ** 2
      + (z + zl[2] + .5 - c[2]) ** 2;
    if (d <= r * r) { solid[(z * zd[1] + y) * zd[0] + x] = 1; rows.add(y + "," + z); }
  }
  const B = lbmBuild({nc: [80, 72, 72], L: 2, zone: {lo: zl, dims: zd,
    mask: new Uint8Array(zd[0] * zd[1] * zd[2]).fill(1)}, solid, nt: 2,
    marginLo: [2, 6, 6], marginHi: [6, 6, 6]});
  // acoustic scaling: the lattice viscosity doubles per finer level
  const u = 0.05, nu = u * 2 * r / 20, tauF = 3 * nu + 0.5, tau0 = (tauF - 0.5) / 2 + 0.5;
  const cfg = {u: [u, 0, 0], tau0, smag: 0, sponge: 4, spongeK: 0.15, closed: false,
    cpScale: 1, vortScale: [1, 1], maxBytes: 0};
  const gpu = lbmMlGpu(dev, B, cfg, LBM_ML_WGSL), cds = [];
  for (let s = 0; s < 60; s++) {
    await gpu.run(100);
    if (s >= 40) cds.push(lbmForce(B, await gpu.populations(0))[0] / (0.5 * u * u * rows.size));
  }
  log("CD " + (cds.reduce((a, b) => a + b, 0) / cds.length) + " spread "
    + (Math.max(...cds) - Math.min(...cds)) + " tauF " + tauF);
} catch (err) { log("EXC " + err.message); } done(); })();
"""


def page() -> str:
    code = json.dumps(ml_wgsl())
    return (
        f"<!doctype html><script>const LBM_ML_WGSL = {code};\n"
        f"{ml_cpu_module_js().rsplit('module.exports', 1)[0]}{ml_gpu_js()}{MAIN}</script>"
    )


@pytest.mark.slow
def test_sphere_drag_at_re20_is_within_20_percent_of_the_published_value(tmp_path: Path) -> None:
    if browser_path() is None:
        pytest.skip("no Chrome or Edge")
    report = run_gpu_harness(tmp_path, timeout=240, html=page())
    if report is None or any(ln in ("NOGPU", "NOADAPTER") for ln in report):
        pytest.skip("the browser has no WebGPU adapter here")
    text = "\n".join(report)
    assert "EXC" not in text and "UNCAPTURED" not in text, text
    m = re.search(r"CD (\S+) spread (\S+)", text)
    assert m, text
    cd = float(m.group(1))
    assert abs(cd / CD_PUBLISHED - 1) < 0.20, f"Cd {cd:.3f} against {CD_PUBLISHED:.3f}\n{text}"
    assert float(m.group(2)) < 0.05 * cd  # settled
