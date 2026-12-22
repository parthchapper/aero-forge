"""Helpers of the LBM flow view's tests: run JS in Node, and run the WGSL kernels in a headless
Chrome or Edge (WebGPU) against the JS CPU reference. Nothing here is imported by the engine."""

import json
import queue
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from aeroforge.lbm_js_cpu import CPU_JS, cpu_module_js
from aeroforge.lbm_js_voxel import VOXEL_JS
from aeroforge.lbm_lattice import js_lattice
from aeroforge.lbm_wgsl import solver_wgsl
from aeroforge.lbm_wgsl_view import SPRITES, VOLUME

BROWSERS = (
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
)


def node_path() -> str | None:
    """The Node executable, or None."""
    return shutil.which("node")


def run_node(folder: Path, modules: dict[str, str], main: str, timeout: float = 90) -> dict:
    """Write the modules and the main script into folder, run it, return its JSON stdout."""
    for name, text in modules.items():
        (folder / name).write_text(text, encoding="utf-8")
    (folder / "main.js").write_text(main, encoding="utf-8")
    done = subprocess.run(
        [node_path() or "node", "main.js"],
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if done.returncode:
        raise AssertionError(done.stderr[-2000:])
    return json.loads(done.stdout.strip().splitlines()[-1])


def cpu_modules() -> dict[str, str]:
    """cpu.js (the CPU kernel) as a Node module."""
    return {"cpu.js": cpu_module_js()}


def voxel_modules() -> dict[str, str]:
    """voxel.js (voxeliser and box sizing) as a Node module."""
    exports = "\nmodule.exports = {lbmBounds, lbmDomain, lbmVoxelize};\n"
    return {"voxel.js": VOXEL_JS + exports}


def browser_path() -> str | None:
    """A Chrome or Edge executable that exists, or None."""
    return next((b for b in BROWSERS if Path(b).is_file()), None)


GPU_MAIN = r"""
const out = [], log = s => out.push(String(s));
function done() { console.log("HARNESS_BEGIN\n" + out.join("\n") + "\nHARNESS_END"); }
(async () => { try {
  if (!navigator.gpu) { log("NOGPU"); return done(); }
  const ad = await navigator.gpu.requestAdapter();
  if (!ad) { log("NOADAPTER"); return done(); }
  const dev = await ad.requestDevice();
  dev.onuncapturederror = e => log("UNCAPTURED " + e.error.message);
  for (const k of ["solver", "volume", "sprites"]) {
    const m = dev.createShaderModule({code: LBM_WGSL[k]}), i = await m.getCompilationInfo();
    log(k + " errors: " + i.messages.filter(x => x.type === "error")
      .map(x => "L" + x.lineNum + " " + x.message).join(" | "));
  }
  const nx = 32, ny = 16, nz = 16, n = nx * ny * nz, solid = new Uint32Array(n);
  for (let z = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++)
    if ((x - 8) ** 2 + (y - 8) ** 2 <= 4) solid[(z * ny + y) * nx + x] = 1;
  const cfg = {nx, ny, nz, tau0: 0.51, smag: 0.12, u: [0.06, 0, 0.01], sponge: 6, spongeK: 0.15,
    solid};
  const sm = dev.createShaderModule({code: LBM_WGSL.solver});
  const cp = e => dev.createComputePipeline({layout: "auto", compute: {module: sm, entryPoint: e}});
  const P = {init: cp("init"), step: cp("stream_collide"), mom: cp("moments"),
    fields: cp("fields"), adv: cp("advect")};
  const vm = dev.createShaderModule({code: LBM_WGSL.volume});
  const pm = dev.createShaderModule({code: LBM_WGSL.sprites}), one = {srcFactor: "one",
    dstFactor: "one-minus-src-alpha"};
  const rp = (m, t) => dev.createRenderPipeline({layout: "auto", vertex: {module: m,
    entryPoint: "vs"}, fragment: {module: m, entryPoint: "fs", targets: t},
    primitive: {topology: "triangle-list"}});
  rp(vm, [{format: "bgra8unorm"}]);
  rp(pm, [{format: "bgra8unorm", blend: {color: one, alpha: one}}]);
  const S = GPUBufferUsage.STORAGE, D = GPUBufferUsage.COPY_DST, C = GPUBufferUsage.COPY_SRC;
  const mk = (sz, u) => dev.createBuffer({size: sz, usage: u});
  const par = mk(48, GPUBufferUsage.UNIFORM | D), fA = mk(19 * 4 * n, S | C);
  const fB = mk(19 * 4 * n, S | C), sol = mk(4 * n, S | D), mac = mk(16 * n, S | C);
  const tex = () => dev.createTexture({size: [nx, ny, nz], dimension: "3d", format: "rgba16float",
    usage: GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.TEXTURE_BINDING});
  const tA = tex(), tV = tex(), pts = mk(16 * 64, S | D), tr = mk(32, GPUBufferUsage.UNIFORM | D);
  dev.queue.writeBuffer(sol, 0, solid);
  const pb = new ArrayBuffer(48); new Uint32Array(pb).set([nx, ny, nz, 6]);
  new Float32Array(pb).set([0.06, 0, 0.01, 0.51, 0.12, 0.15, 1 / (1.5 * 0.0037), 7.3 / 0.06], 4);
  dev.queue.writeBuffer(par, 0, pb);
  const smp = dev.createSampler({magFilter: "linear", minFilter: "linear"});
  const e = (b, r) => ({binding: b, resource: r}), bf = x => ({buffer: x});
  const bg = (p, en) => dev.createBindGroup({layout: p.getBindGroupLayout(0), entries: en});
  const G = {init: bg(P.init, [e(0, bf(par)), e(2, bf(fA))]),
    sA: bg(P.step, [e(0, bf(par)), e(1, bf(fA)), e(2, bf(fB)), e(3, bf(sol))]),
    sB: bg(P.step, [e(0, bf(par)), e(1, bf(fB)), e(2, bf(fA)), e(3, bf(sol))]),
    mA: bg(P.mom, [e(0, bf(par)), e(1, bf(fA)), e(3, bf(sol)), e(5, bf(mac))]),
    fl: bg(P.fields, [e(0, bf(par)), e(3, bf(sol)), e(5, bf(mac)), e(6, tA.createView()),
      e(7, tV.createView())]),
    ad: bg(P.adv, [e(0, bf(par)), e(8, bf(pts)), e(9, tV.createView()), e(10, smp),
      e(11, bf(tr))])};
  const enc = dev.createCommandEncoder();
  let p = enc.beginComputePass(); const dsp = () => p.dispatchWorkgroups(nx / 4, ny / 4, nz / 4);
  p.setPipeline(P.init); p.setBindGroup(0, G.init); dsp();
  const STEPS = 60; p.setPipeline(P.step);  // an even number of steps: the latest is fA
  for (let s = 0; s < STEPS; s++) { p.setBindGroup(0, s % 2 ? G.sB : G.sA); dsp(); }
  p.end(); p = enc.beginComputePass(); p.setPipeline(P.mom); p.setBindGroup(0, G.mA); dsp();
  p.setPipeline(P.fields); p.setBindGroup(0, G.fl); dsp();
  p.setPipeline(P.adv); p.setBindGroup(0, G.ad); p.dispatchWorkgroups(1); p.end();
  const rd = dev.createBuffer({size: 19 * 4 * n, usage: GPUBufferUsage.COPY_DST
    | GPUBufferUsage.MAP_READ});
  enc.copyBufferToBuffer(fA, 0, rd, 0, 19 * 4 * n);
  dev.queue.submit([enc.finish()]); await dev.queue.onSubmittedWorkDone();
  await rd.mapAsync(GPUMapMode.READ); const g = new Float32Array(rd.getMappedRange().slice(0));
  const cpu = lbmCpu(cfg); for (let s = 0; s < STEPS; s++) cpu.step();
  const c = cpu.populations(); let md = 0, bad = 0;
  for (let i = 0; i < c.length; i++) {
    if (solid[i % n]) continue;
    const d = Math.abs(g[i] - c[i]); if (!(d <= md)) md = d; if (isNaN(g[i])) bad++;
  }
  log("GPU_VS_CPU steps=" + STEPS + " maxdiff=" + md + " nan=" + bad);
} catch (err) { log("EXC " + err.message); } done(); })();
"""


def gpu_page() -> str:
    """The harness page: shaders, lattice, CPU kernel and the comparison script."""
    shaders = json.dumps({"solver": solver_wgsl(), "volume": VOLUME, "sprites": SPRITES})
    return (
        f"<!doctype html><script>const LBM_WGSL = {shaders};\n{js_lattice()}{CPU_JS}{GPU_MAIN}"
        "</script>"
    )


def _pump(stream, sink: queue.Queue) -> None:  # noqa: ANN001
    for line in iter(stream.readline, ""):
        sink.put(line)


def run_gpu_harness(folder: Path, timeout: float = 60, html: str | None = None) -> list[str] | None:
    """Run the harness page in headless Chrome/Edge; its report lines, or None if no browser."""
    exe = browser_path()
    if exe is None:
        return None
    page = folder / "harness.html"
    page.write_text(html or gpu_page(), encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as prof:
        cmd = [exe, "--headless=new", "--enable-unsafe-webgpu", "--enable-features=Vulkan,WebGPU"]
        cmd += ["--enable-logging=stderr", "--v=0", f"--user-data-dir={prof}", page.as_uri()]
        proc = subprocess.Popen(
            cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace"
        )
        lines: queue.Queue = queue.Queue()
        threading.Thread(target=_pump, args=(proc.stderr, lines), daemon=True).start()
        text = ""
        try:
            while "HARNESS_END" not in text:
                text += lines.get(timeout=timeout)
        except queue.Empty:
            return None
        finally:
            proc.kill()
    body = text.split("HARNESS_BEGIN", 1)[1].split("HARNESS_END", 1)[0]
    return [ln for ln in body.splitlines() if ln.strip()]
