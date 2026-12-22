"""P6 multi-level LBM: the WGSL kernels (compact cells, ring fill, restriction) against the JS CPU
reference after a few steps, in a headless Chrome or Edge with WebGPU. Skipped without a GPU."""

import json
import re
from pathlib import Path

import pytest
from lbm_harness import browser_path, run_gpu_harness

from aeroforge.lbm_js_ml_cpu import ml_cpu_module_js
from aeroforge.lbm_js_ml_gpu import ml_gpu_js
from aeroforge.lbm_wgsl_ml import ml_wgsl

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
  const info = await dev.createShaderModule({code: LBM_ML_WGSL}).getCompilationInfo();
  log("errors: " + info.messages.filter(x => x.type === "error")
    .map(x => "L" + x.lineNum + " " + x.message).join(" | "));
  const cyl = (lo, dims) => {
    const m = new Uint8Array(dims[0] * dims[1] * dims[2]);
    for (let z = 0; z < dims[2]; z++) for (let y = 0; y < dims[1]; y++)
      for (let x = 0; x < dims[0]; x++)
        if ((x + lo[0] + .5 - 24) ** 2 + (y + lo[1] + .5 - 16) ** 2 <= 9 && z + lo[2] >= 8
          && z + lo[2] < 16) m[(z * dims[1] + y) * dims[0] + x] = 1;
    return m;
  };
  const zl = [16, 8, 8], zd = [40, 16, 8];
  const B = lbmBuild({nc: [32, 16, 12], L: 2, zone: {lo: zl, dims: zd,
    mask: new Uint8Array(40 * 16 * 8).fill(1)}, solid: cyl(zl, zd), nt: 2, margin: 2});
  const cfg = {u: [0.08, 0, 0.01], tau0: 0.52, smag: 0.1, sponge: 3, spongeK: 0.15, closed: false,
    cpScale: 1 / (1.5 * 0.0065), vortScale: [1, 1], maxBytes: 0, reg: REG};
  const gpu = lbmMlGpu(dev, B, cfg, LBM_ML_WGSL), cpu = lbmMlCpu(B, cfg);
  const STEPS = 12;
  await gpu.run(STEPS); for (let s = 0; s < STEPS; s++) cpu.step();
  for (let k = 0; k < 2; k++) {
    const g = await gpu.populations(k), c = cpu.populations(k), n = B.levels[k].n;
    let md = 0, bad = 0;
    for (let i = 0; i < c.length; i++) {
      if (B.levels[k].coord[i % n] >>> 31) continue;
      const d = Math.abs(g[i] - c[i]); if (!(d <= md)) md = d; if (isNaN(g[i])) bad++;
    }
    log("GPU_VS_CPU level=" + k + " steps=" + STEPS + " maxdiff=" + md + " nan=" + bad);
  }
  await gpu.fields();
  const mac = await gpu.macro(0); let finite = 0;
  for (const v of mac) if (!isFinite(v)) finite++;
  log("MAC nonfinite=" + finite);
} catch (err) { log("EXC " + err.message); } done(); })();
"""


def page(reg: int = 0) -> str:
    """The harness page: modules, WGSL and the comparison script (reg: regularised collision)."""
    code = json.dumps(ml_wgsl())
    return (
        f"<!doctype html><script>const REG = {reg}; const LBM_ML_WGSL = {code};\n"
        f"{ml_cpu_module_js().rsplit('module.exports', 1)[0]}{ml_gpu_js()}{MAIN}</script>"
    )


@pytest.mark.slow
@pytest.mark.parametrize("reg", [0, 1], ids=["bgk", "regularised"])
def test_the_multilevel_shaders_match_the_cpu_reference(tmp_path: Path, reg: int) -> None:
    if browser_path() is None:
        pytest.skip("no Chrome or Edge")
    report = run_gpu_harness(tmp_path, html=page(reg))
    if report is None or any(ln in ("NOGPU", "NOADAPTER") for ln in report):
        pytest.skip("the browser has no WebGPU adapter here")
    text = "\n".join(report)
    assert "EXC" not in text and "UNCAPTURED" not in text, text
    assert "errors: \n" in text + "\n", text
    for k in ("0", "1"):
        m = re.search(rf"GPU_VS_CPU level={k} steps=\d+ maxdiff=(\S+) nan=(\d+)", text)
        assert m, text
        assert float(m.group(1)) < 5e-4 and m.group(2) == "0", text
    assert "MAC nonfinite=0" in text, text
