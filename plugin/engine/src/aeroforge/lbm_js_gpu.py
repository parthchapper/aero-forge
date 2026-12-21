"""JS of the LBM flow view that talks to WebGPU: device, buffers, pipelines, bind groups, uniforms.

It runs in the viewer's module script, so it sees `T` (the tunnel payload), `THREE`, `scene`,
`camera`, `meshes`, `parts` and `view`. `LBM_WGSL` (the shader sources) is put in front by
viewer_lbm. Everything is created once, lazily, when the Wind tunnel tab is first opened;
any failure ends in lbmFallback (a message; the streamline view stays)."""

GPU_JS = r"""
const LBMCFG = T.lbm;
const lbm = {ok: false, tried: false, running: true, visible: false, steps: 0, par: 0,
  K: LBMCFG.steps_per_frame, sps: 0, dirty: true, dir: [1, 0, 0], frame: 0, settleFrom: 0,
  showP: true, showV: false, showT: false, opacity: LBMCFG.opacity, vortThr: LBMCFG.vort_threshold};
window.__lbm = lbm;  // debug handle: state, camera and controls
lbm.camera = camera; lbm.controls = controls;
const lbmEl = id => document.getElementById(id);
function lbmNote(text, bad) {
  const e = lbmEl("lbm-msg"); e.textContent = text; e.style.display = text ? "" : "none";
  e.classList.toggle("bad", !!bad);
}
function lbmFallback(why) {
  lbm.ok = false; window.lbmActive = false; lines.visible = true;
  lbmNote(why + " Showing the VLM streamlines instead.", true);
  lbmEl("lbm-body").style.display = "none";
  if (lbm.canvas) lbm.canvas.style.display = "none";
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
    out.push({pos, idx: g.index ? Uint32Array.from(g.index.array) : null});
  }
  return out;
}
async function lbmCompile(dev, code, name) {  // a module, with its errors shown by line
  const mod = dev.createShaderModule({code});
  const info = await mod.getCompilationInfo();
  const bad = info.messages.filter(m => m.type === "error");
  if (bad.length) throw new Error(name + " shader: " + bad.map(m => m.lineNum + ": " + m.message)
    .join("; "));
  return mod;
}
async function lbmPipelines(dev, fmt) {
  const sm = await lbmCompile(dev, LBM_WGSL.solver, "solver");
  const vm = await lbmCompile(dev, LBM_WGSL.volume, "volume");
  const pm = await lbmCompile(dev, LBM_WGSL.sprites, "sprite");
  const cp = e => dev.createComputePipeline({layout: "auto", compute: {module: sm, entryPoint: e}});
  const one = {srcFactor: "one", dstFactor: "one-minus-src-alpha"};
  const rp = (m, targets) => dev.createRenderPipeline({layout: "auto",
    vertex: {module: m, entryPoint: "vs"}, fragment: {module: m, entryPoint: "fs", targets},
    primitive: {topology: "triangle-list"}});
  return {init: cp("init"), step: cp("stream_collide"), mom: cp("moments"), fields: cp("fields"),
    adv: cp("advect"), volume: rp(vm, [{format: fmt}]),
    sprites: rp(pm, [{format: fmt, blend: {color: one, alpha: one}}])};
}
function lbmBuffers(dev, d, solid) {
  const n = d.n[0] * d.n[1] * d.n[2], S = GPUBufferUsage.STORAGE, D = GPUBufferUsage.COPY_DST;
  const mk = (size, usage) => dev.createBuffer({size, usage});
  const tex = () => dev.createTexture({size: d.n, dimension: "3d", format: "rgba16float",
    usage: GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.TEXTURE_BINDING});
  const B = {n, par: mk(48, GPUBufferUsage.UNIFORM | D), fA: mk(19 * 4 * n, S),
    fB: mk(19 * 4 * n, S),
    solid: mk(4 * n, S | D), mac: mk(16 * n, S | GPUBufferUsage.COPY_SRC), texA: tex(), texV: tex(),
    pts: mk(16 * LBMCFG.tracers, S | D), tr: mk(32, GPUBufferUsage.UNIFORM | D),
    view: mk(208, GPUBufferUsage.UNIFORM | D), spr: mk(96, GPUBufferUsage.UNIFORM | D)};
  dev.queue.writeBuffer(B.solid, 0, solid);
  return B;
}
function lbmBinds(dev, P, B) {
  const e = (binding, r) => ({binding, resource: r}), b = x => ({buffer: x});
  const smp = dev.createSampler({magFilter: "linear", minFilter: "linear"});
  const bg = (pipe, entries) => dev.createBindGroup({layout: pipe.getBindGroupLayout(0), entries});
  const par = e(0, b(B.par)), tA = B.texA.createView(), tV = B.texV.createView();
  const step = (i, o) => bg(P.step, [par, e(1, b(i)), e(2, b(o)), e(3, b(B.solid))]);
  const mom = i => bg(P.mom, [par, e(1, b(i)), e(3, b(B.solid)), e(5, b(B.mac))]);
  return {init: bg(P.init, [par, e(2, b(B.fA))]), stepA: step(B.fA, B.fB), stepB: step(B.fB, B.fA),
    momA: mom(B.fA), momB: mom(B.fB),
    fields: bg(P.fields, [par, e(3, b(B.solid)), e(5, b(B.mac)), e(6, tA), e(7, tV)]),
    adv: bg(P.adv, [par, e(8, b(B.pts)), e(9, tV), e(10, smp), e(11, b(B.tr))]),
    volume: bg(P.volume, [e(0, b(B.view)), e(1, tA), e(2, smp)]),
    sprites: bg(P.sprites, [e(0, b(B.spr)), e(1, b(B.pts))])};
}
function lbmWriteParams() {  // solver uniforms: size, inlet velocity at the slider's alpha, tuning
  const d = lbm.dom, u = LBMCFG.u_in, buf = new ArrayBuffer(48);
  new Uint32Array(buf).set([d.n[0], d.n[1], d.n[2], LBMCFG.sponge_cells]);
  new Float32Array(buf).set([u * lbm.dir[0], u * lbm.dir[1], u * lbm.dir[2], LBMCFG.tau,
    LBMCFG.smagorinsky, LBMCFG.sponge_strength, 1 / (1.5 * u * u), T.c_ref_m / d.h / u], 4);
  lbm.device.queue.writeBuffer(lbm.B.par, 0, buf);
}
function lbmWriteView() {  // camera -> ray-march and sprite uniforms, tracer step
  const d = lbm.dom, q = lbm.device.queue, F = new Float32Array(52);
  camera.updateMatrixWorld();
  F.set(camera.projectionMatrixInverse.elements, 0); F.set(camera.matrixWorld.elements, 16);
  F.set([...d.lo, 0, ...d.hi, 0], 32);
  F.set([LBMCFG.cp_range, lbm.opacity, lbm.vortThr, (lbm.showP ? 1 : 0) + (lbm.showV ? 2 : 0)], 40);
  F.set([LBMCFG.ray_steps, d.h, 0, 0, 1 / d.n[0], 1 / d.n[1], 1 / d.n[2],
    LBMCFG.cp_floor], 44);
  q.writeBuffer(lbm.B.view, 0, F);
  const vp = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix,
    camera.matrixWorldInverse);
  const S = new Float32Array(24), c = lbm.canvas;
  S.set(vp.elements, 0); S.set([...d.lo, 0, d.h, LBMCFG.sprite_px / c.width,
    LBMCFG.sprite_px / c.height, 0], 16);
  q.writeBuffer(lbm.B.spr, 0, S);
}
function lbmWriteTracers(K) {
  const b = new ArrayBuffer(32), d = lbm.dom, bb = lbm.bb, span = bb.hi[1] - bb.lo[1];
  const m = 0.15 * span;
  new Float32Array(b).set([LBMCFG.u_in * K * LBMCFG.tracer_speedup, 0, LBMCFG.tracer_age, 0,
    (bb.lo[1] - m - d.lo[1]) / d.h, (bb.hi[1] + m - d.lo[1]) / d.h,
    (bb.lo[2] - m - d.lo[2]) / d.h, (bb.hi[2] + m - d.lo[2]) / d.h]);
  new Uint32Array(b)[1] = lbm.frame;
  lbm.device.queue.writeBuffer(lbm.B.tr, 0, b);
}
async function lbmReadMac() {  // (u, rho) per cell back to the CPU: debugging and tests
  const dev = lbm.device, bytes = 16 * lbm.B.n;
  const rd = dev.createBuffer({size: bytes,
    usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
  const enc = dev.createCommandEncoder(); enc.copyBufferToBuffer(lbm.B.mac, 0, rd, 0, bytes);
  dev.queue.submit([enc.finish()]); await rd.mapAsync(GPUMapMode.READ);
  const out = new Float32Array(rd.getMappedRange().slice(0)); rd.destroy(); return out;
}
lbm.readMac = lbmReadMac;
async function lbmSetup() {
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
  const cap = Math.min(lim.maxStorageBufferBindingSize, lim.maxBufferSize)
    * LBMCFG.budget_fraction / (19 * 4);
  const ms = lbmSceneMeshes();
  if (!ms.length) return lbmFallback("The airplane's mesh is not loaded.");
  lbm.bb = lbmBounds(ms);
  lbm.dom = lbmDomain(lbm.bb, LBMCFG, T.c_ref_m, Math.min(LBMCFG.cells, cap));
  const solid = lbmVoxelize(ms, lbm.dom, LBMCFG.skin_cells);
  const fmt = navigator.gpu.getPreferredCanvasFormat();
  lbm.device = dev; lbm.fmt = fmt; lbm.P = await lbmPipelines(dev, fmt);
  lbm.B = lbmBuffers(dev, lbm.dom, solid); lbm.G = lbmBinds(dev, lbm.P, lbm.B);
  const pass = (lbm.bb.hi[0] - lbm.bb.lo[0]) + (lbm.bb.hi[1] - lbm.bb.lo[1]);  // airplane + wake
  lbm.settleSteps = LBMCFG.settle_passes * pass / lbm.dom.h / LBMCFG.u_in;
  return true;
}
"""
