"""P6 multi-level LBM: the render and tracer shaders of the page (volume ray-march, sprites,
advection) compile in a headless Chrome or Edge with WebGPU. Skipped without a GPU."""

import json
import re
from pathlib import Path

import pytest
from lbm_harness import browser_path, run_gpu_harness

from aeroforge.lbm_wgsl_ml_view import ADVECT, SPRITES, VOLUME

MAIN = r"""
const out = [], log = s => out.push(String(s));
function done() { console.log("HARNESS_BEGIN\n" + out.join("\n") + "\nHARNESS_END"); }
(async () => { try {
  if (!navigator.gpu) { log("NOGPU"); return done(); }
  const ad = await navigator.gpu.requestAdapter();
  if (!ad) { log("NOADAPTER"); return done(); }
  const dev = await ad.requestDevice();
  for (const k of Object.keys(SRC)) {
    const info = await dev.createShaderModule({code: SRC[k]}).getCompilationInfo();
    log(k + " errors: " + info.messages.filter(x => x.type === "error")
      .map(x => "L" + x.lineNum + " " + x.message).join(" | "));
  }
} catch (err) { log("EXC " + err.message); } done(); })();
"""


@pytest.mark.slow
def test_the_render_and_tracer_shaders_compile(tmp_path: Path) -> None:
    if browser_path() is None:
        pytest.skip("no Chrome or Edge")
    src = json.dumps({"volume": VOLUME, "sprites": SPRITES, "advect": ADVECT})
    report = run_gpu_harness(
        tmp_path, html=f"<!doctype html><script>const SRC = {src};\n{MAIN}</script>"
    )
    if report is None or any(ln in ("NOGPU", "NOADAPTER") for ln in report):
        pytest.skip("the browser has no WebGPU adapter here")
    text = "\n".join(report)
    assert "EXC" not in text, text
    for kind in ("volume", "sprites", "advect"):
        assert f"{kind} errors:" in text and not re.search(rf"{kind} errors: \S", text), text
