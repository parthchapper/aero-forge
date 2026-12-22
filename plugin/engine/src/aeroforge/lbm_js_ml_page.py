"""JS of the multi-level LBM flow view's page logic: state, the WebGPU device, the plan for the
current alpha (zone, levels, budget), the simulate / pause / reset loop with its numbers (cells per
level, memory, steps per second, time to settle), saving and loading the settled flow, and the two
hooks into the Wind tunnel tab (`tunnelframe`: the slider moved, `tunneltab`: shown or hidden).

Runs in the viewer's module script (sees `T`, `THREE`, `scene`, `camera`, `controls`, `meshes`,
`parts`, `view`, `lines`). Without WebGPU, or on any failure, lbmFallback shows a message and the
old streamline view stays; the Model tab is never touched."""

PAGE_JS = r"""
const LBMCFG = T.lbm;
const lbm = {ok: false, tried: false, visible: false, running: false, state: "idle", steps: 0,
  sps: 0, K: 1, showP: true, showV: false, showT: true, opacity: LBMCFG.opacity,
  vortThr: LBMCFG.vort_threshold, dirty: true, frame: 0, alpha: null, haveField: false,
  busy: false, seq: 0, exp: false};
window.__lbm = lbm;  // debug handle: state, camera, controls
lbm.camera = camera; lbm.controls = controls;
lbm.lines = lines; lbm.group = tunnelGroup; lbm.scene = scene;
const lbmEl = id => document.getElementById(id);
const lbmWait = ms => new Promise(r => setTimeout(r, ms));
function lbmNote(text, bad) {
  const e = lbmEl("lbm-msg"); e.textContent = text; e.style.display = text ? "" : "none";
  e.classList.toggle("bad", !!bad);
}
function lbmAirplane() {  // default: the model with the VLM panels and streamlines; with the
  // experimental flow on: the lit solid model with the LBM flow, or the VLM delta-Cp panels
  const on = lbm.visible, exp = on && lbm.exp && lbm.ok, solid = exp && !lbm.panels;
  for (const o of scene.children) {
    if (!o.isLight && o !== tunnelGroup) o.visible = exp ? solid : true;
  }
  tunnelGroup.visible = on && !solid;
  for (const n in meshes) {
    if (parts[n].kind === "internal") continue;
    const m = meshes[n].material; if (!m.userData.o) m.userData.o = [m.transparent, m.opacity];
    const [t, op] = solid ? [false, 1] : m.userData.o;
    m.transparent = t; m.opacity = op; m.needsUpdate = true;
  }
}
function lbmFallback(why) {
  lbm.ok = false; lbm.state = "off"; window.lbmActive = false; lines.visible = true;
  lbmNote(why + " Showing the VLM streamlines instead.", true);
  lbmEl("lbm-body").style.display = "none";
  if (lbm.canvas) lbm.canvas.style.display = "none";
  lbmAirplane();
}
function lbmSceneMeshes() {  // the airplane's triangles in world coordinates (no internals)
  const out = [], v = new THREE.Vector3();
  for (const name in meshes) {
    if (parts[name].kind === "internal") continue;
    const o = meshes[name]; o.updateWorldMatrix(true, false);
    const g = o.geometry, a = g.attributes.position, pos = new Float32Array(a.count * 3);
    for (let i = 0; i < a.count; i++) {
      v.fromBufferAttribute(a, i).applyMatrix4(o.matrixWorld); pos.set([v.x, v.y, v.z], i * 3);
    }
    out.push({name, pos, idx: g.index ? Uint32Array.from(g.index.array) : null});
  }
  return out;
}
function lbmThickness() {  // the thinnest lifting-surface section: thickness / chord x chord
  let t = Infinity;
  for (const name in parts) {
    const f = parts[name].fields;
    if (!/^surface/.test(name) || !f || !f.sections) continue;
    for (const s of f.sections) t = Math.min(t, f.tc * s.chord_m);
  }
  return Number.isFinite(t) ? t : 0.015;
}
async function lbmCompile(dev, code, name) {  // a module, with its errors shown by line
  const mod = dev.createShaderModule({code}), info = await mod.getCompilationInfo();
  const bad = info.messages.filter(m => m.type === "error");
  if (bad.length) throw new Error(name + " shader: " + bad.map(m => m.lineNum + ": " + m.message)
    .join("; "));
  return mod;
}
function lbmCfg() {  // the planner's inputs: the constants plus what this GPU allows
  const lim = lbm.limits;
  return {...LBMCFG, passes: LBMCFG.settle_passes, c_ref: T.c_ref_m, t_min: lbmThickness(),
    mem_bytes: LBMCFG.mem_mb * 1e6, buf_bytes: Math.min(lim.maxStorageBufferBindingSize,
      lim.maxBufferSize) * LBMCFG.budget_fraction};
}
function lbmCanvas() {  // transparent WebGPU canvas over the three.js one; the mouse passes through
  const c = document.createElement("canvas");
  c.style.cssText = "position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;"
    + "z-index:1;display:none";
  view.appendChild(c); lbm.canvas = c; lbm.ctx = c.getContext("webgpu");
  lbm.ctx.configure({device: lbm.device, format: lbm.fmt, alphaMode: "premultiplied"});
  lbmResize();
}
function lbmResize() {
  if (!lbm.canvas) return;
  const s = LBMCFG.render_scale * Math.min(window.devicePixelRatio || 1, 2);
  lbm.canvas.width = Math.max(2, Math.round(view.clientWidth * s));
  lbm.canvas.height = Math.max(2, Math.round(view.clientHeight * s));
  if (lbm.depth) lbm.depth.destroy();
  lbm.depth = lbm.device.createTexture({size: [lbm.canvas.width, lbm.canvas.height],
    format: "depth24plus", usage: GPUTextureUsage.RENDER_ATTACHMENT});
  lbm.dirty = true;
}
async function lbmDevice() {
  if (!navigator.gpu) {
    return lbmFallback("WebGPU is not available in this browser (use Chrome or Edge).");
  }
  const adapter = await navigator.gpu.requestAdapter();
  if (!adapter) return lbmFallback("The browser refused a GPU adapter for WebGPU.");
  const lim = adapter.limits, dev = await adapter.requestDevice({requiredLimits: {
    maxStorageBufferBindingSize: lim.maxStorageBufferBindingSize,
    maxBufferSize: lim.maxBufferSize}});
  dev.lost.then(i => lbmFallback("GPU device lost: " + i.message));
  dev.onuncapturederror = e => lbmNote("GPU error: " + e.error.message, true);
  lbm.device = dev; lbm.limits = lim; lbm.fmt = navigator.gpu.getPreferredCanvasFormat();
  lbm.adapterInfo = adapter.info ? (adapter.info.description || adapter.info.vendor) : "";
  await lbmViewPipelines(); lbmCanvas();
  lbm.meshes = lbmSceneMeshes();
  if (!lbm.meshes.length) return lbmFallback("The airplane's mesh is not loaded.");
  return true;
}
async function lbmForceNow() {  // lattice force on the airplane, as coefficients (debug and tests)
  const R = lbm.R, F = lbmForce(R.B, await lbm.gpu.populations(0));
  const S = T.s_ref_m2 / R.plan.hf ** 2, q = 0.5 * LBMCFG.u_in ** 2;
  return {F, cd: F[0] / (q * S), cy: F[1] / (q * S), cl: F[2] / (q * S)};
}
lbm.force = lbmForceNow;
function lbmReTarget() { return lbm.reTarget !== undefined ? lbm.reTarget : LBMCFG.re; }
function lbmTau0(hf) {  // base relaxation time of the coarsest level
  const L = LBMCFG.levels, re = lbmReTarget();
  if (!(re > 0)) return LBMCFG.tau;  // legacy: tau anchored at the coarsest level
  const tauFm = 3 * LBMCFG.u_in * (T.c_ref_m / hf) / re;  // fine level tau - 1/2
  return Math.max(LBMCFG.tau_min, 0.5 + tauFm / 2 ** (L - 1));
}
function lbmReOf(hf) {  // molecular Reynolds number on the reference chord, from the real tau
  const tauFm = (lbmTau0(hf) - 0.5) * 2 ** (LBMCFG.levels - 1);
  return LBMCFG.u_in * (T.c_ref_m / hf) / (tauFm / 3);
}
function lbmReLabel(re) {
  lbmEl("lbm-re").textContent = re > 0 ? "qualitative LBM, Re \u2248 " + Math.round(re)
    : "qualitative LBM, Re unknown";
}
async function lbmHealth() {  // per level: NaN count, max |u| / u_in, density range (debug)
  await lbm.gpu.fields(); const out = [];
  for (let k = 0; k < lbm.R.B.L; k++) {
    const m = await lbm.gpu.macro(k); let nan = 0, mu = 0, r0 = 9, r1 = 0;
    for (let i = 0; i < m.length; i += 4) {
      const u = Math.hypot(m[i], m[i + 1], m[i + 2]), r = m[i + 3];
      if (!(u === u) || !(r === r)) { nan++; continue; }
      if (u > mu) mu = u; if (r < r0) r0 = r; if (r > r1) r1 = r;
    }
    const lv = lbm.R.B.levels[k], low = [];
    for (let i = 0; i < m.length && low.length < 400; i += 4) if (m[i + 3] < 0.9) low.push(i / 4);
    out.push({k, nan, maxU: mu / LBMCFG.u_in, rho: [r0, r1], nLow: low.length,
      lowRing: low.filter(c => c >= lv.nInt).length,
      lowSolid: low.filter(c => lv.coord[c] >>> 31).length,
      first: low.slice(0, 3).map(c => [lv.coord[c] & 1023, (lv.coord[c] >> 10) & 1023,
        (lv.coord[c] >> 20) & 1023])});
  }
  return out;
}
lbm.health = lbmHealth;
function lbmPlanText(R) {
  const p = R.plan, mb = x => (x / 1e6).toFixed(x < 1e7 ? 2 : 1), cells = R.B.cellsPerLevel;
  const t = lbmThickness(), why = p.hf > p.target * 1.01
    ? "; target " + (p.target * 1000).toFixed(2) + " mm coarsened to fit the budget" : "";
  return "alpha " + lbm.alpha.toFixed(1) + " deg · cells per level (fine to coarse) "
    + cells.map(mb).join(" / ") + " M · fine cell " + (p.hf * 1000).toFixed(2) + " mm = "
    + (t / p.hf).toFixed(1) + " cells through the thinnest section (" + (t * 1000).toFixed(1)
    + " mm)" + why + " · memory " + (R.ex.bytes / 1e6).toFixed(0) + " MB of "
    + LBMCFG.mem_mb + " · tip tubes " + p.tips.length + " · estimated settle "
    + R.ex.minutes.toFixed(0) + " min (at " + LBMCFG.mlups + " M cell-updates/s, assumed)";
}
async function lbmPrepare(seq) {  // plan the grid for the current alpha; no GPU memory yet
  lbmDispose(); lbm.state = "planning"; lbm.R = null; lbm.haveAlpha = lbm.alpha;
  lbmNote("planning the grid for alpha " + lbm.alpha.toFixed(1) + " deg (zone, levels, budget)…");
  await lbmWait(30);
  if (seq !== undefined && seq !== lbm.seq) return;
  if (lbm.job) lbm.job.cancel();
  const t0 = performance.now(), job = lbm.job = lbmPlanJob(lbm.meshes, lbm.alpha, lbmCfg(),
    p => lbmNote("planning the grid: trying a fine cell of " + (p.hf * 1000).toFixed(2) + " mm ("
      + p.mb.toFixed(0) + " MB" + (p.ok ? ", fits)" : ", too big)")));
  try {
    const R = await job.promise;
    if (lbm.job !== job || (seq !== undefined && seq !== lbm.seq)) return;
    lbm.planMs = performance.now() - t0; lbm.R = R; lbm.re = lbmReOf(R.plan.hf);
    lbmReLabel(lbm.re); lbm.state = "ready";
    lbm.target = R.ex.fineSteps; lbm.info = lbmPlanText(R);
    lbmEl("lbm-plan").textContent = lbm.info; lbmNote("");
    lbmEl("lbm-sps").textContent = "press Simulate: the flow takes about " + R.ex.minutes.toFixed(0)
      + " min to settle on a GPU like this; the result is kept for reopening";
  } catch (err) { lbm.state = "idle"; lbmNote("Could not plan the grid: " + err.message, true); }
  lbmButtons();
}
function lbmDispose() {
  if (lbm.gpu) { lbm.gpu.destroy(); lbm.gpu = null; }
  if (lbm.tiers) for (const t of lbm.tiers) { t.A.destroy(); t.V.destroy(); }
  lbm.tiers = null; lbm.haveField = false; lbm.running = false; lbm.steps = 0; lbm.sps = 0;
}
async function lbmSimulate() {
  const R = lbm.R; if (!R) return;
  const p = R.plan, c = LBMCFG;
  lbmNote("allocating the levels on the GPU…"); await lbmWait(30);
  try {
    const cfg = {u: [c.u_in, 0, 0], tau0: lbmTau0(p.hf),
      smag: lbm.smag !== undefined ? lbm.smag : c.smagorinsky,
      reg: (lbm.reg !== undefined ? lbm.reg : LBMCFG.regularised) ? 1 : 0,
      sponge: c.sponge_cells,
      spongeK: c.sponge_strength, closed: false, cpScale: 1 / (1.5 * c.u_in ** 2),
      vortScale: R.B.levels.map((_, k) => T.c_ref_m / (p.hf * 2 ** k) / c.u_in), maxBytes: 0};
    lbm.cfg = cfg; lbm.gpu = lbmMlGpu(lbm.device, R.B, cfg, LBM_WGSL.solver);
    await lbm.device.queue.onSubmittedWorkDone();
  } catch (err) { lbmDispose(); lbm.state = "ready"; lbmNote("The GPU refused the levels: "
    + err.message + ". Lower viewer_lbm_mem_mb.", true); return; }
  lbm.steps = 0; lbm.sps = 0; lbm.K = 1; lbm.lastShow = 0; lbm.state = "running";
  lbm.running = true; lbm.t0 = performance.now(); lbmNote(""); lbmButtons();
  lbm.geo = {alpha: lbm.alpha, lo: p.lo, hi: p.lo.map((v, a) => v + p.nc[a] * p.hc), tips: p.tips,
    bb: p.bb, hf: p.hf};
  lbm.tiers = lbmTiersOf(lbm.gpu, R);
}
async function lbmSettled() {
  lbm.running = false; lbm.state = "settled"; await lbm.gpu.fields(); lbm.dirty = true;
  lbmButtons();
  try { await lbmIdbPut(lbmKey(lbm.alpha), await lbmPack()); lbm.saved = "kept in this browser"; }
  catch (e) { lbm.saved = "not kept in the browser (" + e.message + "); use Save flow"; }
}
function lbmStatus() {
  const L = LBMCFG.levels, fine = 2 ** (L - 1), s = lbmEl("lbm-sps");
  if (lbm.state === "running" || lbm.state === "settled") {
    const frac = Math.min(1, lbm.steps / lbm.target), left = lbm.sps > 0
      ? Math.max(0, (lbm.target - lbm.steps) / lbm.sps / 60) : NaN;
    s.textContent = lbm.sps.toFixed(0) + " fine steps/s (" + (lbm.sps * lbm.R.ex.work / 1e6)
      .toFixed(0) + " M cell-updates/s) · step " + lbm.steps + " of " + Math.round(lbm.target)
      + " (" + (100 * frac).toFixed(0) + " %) · "
      + (lbm.state === "settled" ? "settled in " + ((performance.now() - lbm.t0) / 60000).toFixed(1)
        + " min; " + (lbm.saved || "") : "settles in about " + (Number.isFinite(left)
        ? left.toFixed(0) : "?") + " min");
  }
  lbmEl("lbm-settle").textContent = lbm.state === "running" ? "settling: the flow has passed the "
    + "airplane " + (lbm.steps / lbm.target * LBMCFG.settle_passes).toFixed(1) + " of "
    + LBMCFG.settle_passes + " times; read the picture after that"
    : lbm.state === "settled" ? "settled (flow has passed the airplane "
      + LBMCFG.settle_passes + " times)" : lbm.state === "cached"
      ? "saved flow loaded: settled when it was saved" : "";
}
"""

LOOP_JS = r"""
async function lbmTick() {
  if (!lbm.visible || !lbm.ok || !lbm.exp) { lbm.looping = false; return; }
  lbm.looping = true;
  if (!lbm.busy) {
    lbm.busy = true;
    try {
      if (lbm.state === "running" && lbm.running) await lbmStep();
      if (lbm.haveField && (lbm.dirty || lbm.showT)) { lbmRender(); lbm.dirty = false; }
      lbmStatus();
    } catch (err) { lbmNote("The flow simulation stopped: " + err.message, true);
      lbm.running = false; }
    lbm.busy = false;
  }
  requestAnimationFrame(lbmTick);
}
async function lbmStep() {  // a batch of coarsest-level steps, then now and then the picture
  const t0 = performance.now(), K = lbm.K, per = 2 ** (LBMCFG.levels - 1);
  await lbm.gpu.run(K);
  const dt = performance.now() - t0, v = K * per * 1000 / dt;
  lbm.steps += K * per; lbm.sps = lbm.sps ? 0.7 * lbm.sps + 0.3 * v : v;
  lbm.K = Math.max(1, Math.min(LBMCFG.max_batch,
    Math.round(K * LBMCFG.batch_ms / dt)));
  const now = performance.now();
  if (lbm.steps >= lbm.target) await lbmSettled();
  else if (now - lbm.lastShow > LBMCFG.refresh_s * 1000 || !lbm.haveField) {
    await lbm.gpu.fields(); lbm.lastShow = performance.now();
    if (!lbm.haveField) lbmShowTiers(lbm.tiers, lbm.geo);
    lbm.dirty = true;
  }
}
function lbmButtons() {
  const on = (id, v) => { lbmEl(id).disabled = !v; };
  on("lbm-sim", lbm.state === "ready" || lbm.state === "settled" || lbm.state === "cached");
  on("lbm-run", lbm.state === "running" && !lbm.running);
  on("lbm-pause", lbm.state === "running" && lbm.running);
  on("lbm-save", lbm.haveField && lbm.tiers && lbm.state !== "running");
}
async function lbmLoadBuffer(gz, how, seq) {  // a saved flow: no solver, no planning
  lbmDispose(); lbm.state = "loading";
  const f = await lbmUnpack(gz);
  if (seq !== undefined && seq !== lbm.seq) {  // the slider moved on while this was decoding
    for (const t of f.tiers) { t.A.destroy(); t.V.destroy(); }
    return;
  }
  lbm.alpha = lbm.haveAlpha = f.geo.alpha; lbm.info = f.info || "";
  lbm.re = f.re || 0; lbmReLabel(lbm.re);
  lbm.steps = f.steps; lbm.target = f.steps; lbm.R = null; lbm.sps = 0;
  lbmShowTiers(f.tiers, f.geo); lbm.state = "cached";
  lbmEl("lbm-plan").textContent = lbm.info; lbmEl("lbm-sps").textContent = how
    + " (instant: no simulation needed); press Simulate to run it again";
  lbmNote(""); lbmButtons();
}
async function lbmSaveFile() {
  const blob = new Blob([await lbmPack()], {type: "application/gzip"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "aeroforge-flow-" + T.finalist + "-a" + lbm.alpha.toFixed(1) + ".lbmflow.gz";
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
async function lbmAlphaChanged() {  // the slider moved: a saved flow for it, or a new plan
  if (!lbm.ok || (lbm.haveAlpha === lbm.alpha && lbm.state !== "idle")) return;
  const seq = ++lbm.seq, alpha = lbm.alpha;  // a newer move cancels this one at each await
  lbm.running = false;
  while (lbm.busy) await lbmWait(50);
  let hit = null;
  try { hit = await lbmIdbGet(lbmKey(alpha)); } catch (e) { hit = null; }
  if (seq !== lbm.seq) return;
  if (hit) await lbmLoadBuffer(hit, "loaded the saved flow for alpha " + alpha.toFixed(1), seq);
  else { lbm.haveField = false; await lbmPrepare(seq); }
}
function lbmControls() {
  const on = (id, ev, fn) => lbmEl(id).addEventListener(ev, fn);
  on("lbm-sim", "click", () => { if (lbm.R) lbmSimulate(); else lbmPrepare().then(lbmSimulate); });
  on("lbm-run", "click", () => { lbm.running = true; lbmButtons(); });
  on("lbm-pause", "click", () => { lbm.running = false; lbmButtons(); });
  on("lbm-save", "click", lbmSaveFile);
  on("lbm-load", "change", async e => {
    const f = e.target.files[0];
    if (f) await lbmLoadBuffer(await f.arrayBuffer(), "loaded " + f.name);
  });
  on("lbm-panels", "change", e => { lbm.panels = e.target.checked; lbmAirplane(); });
  on("lbm-showw", "change", e => { lbm.showW = e.target.checked; lbm.dirty = true; });
  on("lbm-showp", "change", e => { lbm.showP = e.target.checked; lbm.dirty = true; });
  on("lbm-showv", "change", e => { lbm.showV = e.target.checked; lbm.dirty = true; });
  on("lbm-showt", "change", e => { lbm.showT = e.target.checked; lbm.dirty = true; });
  on("lbm-op", "input", e => { lbm.opacity = +e.target.value; lbm.dirty = true; });
  on("lbm-vt", "input", e => { lbm.vortThr = +e.target.value; lbm.dirty = true; });
  controls.addEventListener("change", () => { lbm.dirty = true; });
  window.addEventListener("resize", lbmResize);
}
async function lbmEnter() {
  if (!lbm.exp) {  // the experimental flow is off: nothing starts, the WebGPU device stays unused
    lbmAirplane(); if (lbm.canvas) lbm.canvas.style.display = "none"; return;
  }
  if (!lbm.tried) {
    lbm.tried = true; lbmNote("starting WebGPU…");
    try {
      if (await lbmDevice()) {
        lbmControls(); lbm.ok = true; window.lbmActive = true; lines.visible = false;
        await lbmAlphaChanged();
      }
    } catch (err) { lbmFallback("The flow simulation could not start: " + err.message + "."); }
  }
  if (!lbm.exp) {  // switched off while it was starting
    window.lbmActive = false; lines.visible = true; lbmAirplane(); return;
  }
  if (lbm.ok) { window.lbmActive = true; lines.visible = false; }
  lbmAirplane();
  if (lbm.ok) { lbm.canvas.style.display = lbm.visible ? "" : "none"; lbm.dirty = true;
    if (lbm.visible && !lbm.looping) lbmTick(); }
}
let lbmDebounce = 0;
window.addEventListener("tunnelframe", e => {
  lbm.alpha = e.detail.alpha;
  if (!lbm.ok || !lbm.exp) return;
  clearTimeout(lbmDebounce); lbmDebounce = setTimeout(lbmAlphaChanged, 700);
});
lbmEl("lbm-exp").addEventListener("change", e => {  // the "Experimental flow" switch
  lbm.exp = e.target.checked; lbmEl("lbm-wrap").style.display = lbm.exp ? "" : "none";
  if (lbm.exp) { lbmEnter(); return; }
  window.lbmActive = false; lines.visible = true; show(+slider.value);  // the VLM streamlines
  if (lbm.canvas) lbm.canvas.style.display = "none";
  lbmAirplane();
});
window.addEventListener("tunneltab", e => {
  lbm.visible = e.detail.on;
  if (e.detail.on) lbmEnter();
  else { lbmAirplane(); if (lbm.canvas) lbm.canvas.style.display = "none"; }
});
"""


def page_js() -> str:
    """State, planning, simulate loop and controls."""
    return PAGE_JS + LOOP_JS
