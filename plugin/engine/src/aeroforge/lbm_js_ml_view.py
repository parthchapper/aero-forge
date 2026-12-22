"""JS of the multi-level LBM flow view that draws it and stores it: the field tiers (one texture
pair per level 1..3), the camera in the wind-aligned frame, the render pass (volume, then tracer
sprites that hide behind the airplane through the depth the volume writes), the tracer seeds, and
the flow cache (quantised, gzipped; to IndexedDB when the browser allows it and to a file).

Runs in the viewer's module script (sees `T`, `THREE`, `camera`, `view`, `lbm`, `LBMCFG`)."""

VIEW_JS = r"""
function lbmTiersOf(gpu, R) {  // the solver's textures with their place in the aligned frame
  const tiers = [];
  for (let k = 1; k < R.B.L; k++) {
    const l = R.B.levels[k], h = R.plan.hf * 2 ** k, g = gpu.gl[k];
    tiers.push({A: g.tex[0], V: g.tex[1], h, dims: l.dims.slice(),
      org: [0, 1, 2].map(a => R.plan.lo[a] + l.lo[a] * h)});
  }
  return tiers;
}

function lbmAlignMat(alpha) {
  const a = alpha * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
  return new THREE.Matrix4().set(c, 0, s, 0, 0, 1, 0, 0, -s, 0, c, 0, 0, 0, 0, 1);
}

function lbmSliceX() {  // the slice plane: behind the trailing edge of the outer wing tip
  const t = lbm.geo.tips.reduce((a, b) => Math.abs(b.y) > Math.abs(a.y) ? b : a);
  return t.x1 + LBMCFG.slice_chords * T.c_ref_m;
}

function lbmWriteView() {  // camera and tiers -> the render uniform; returns nothing
  const G = lbm.geo, F = new Float32Array(88), Rm = lbmAlignMat(G.alpha);
  camera.updateMatrixWorld();
  const cam = Rm.clone().multiply(camera.matrixWorld);
  const vp = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix,
    camera.matrixWorldInverse).multiply(Rm.clone().transpose());
  F.set(camera.projectionMatrixInverse.elements, 0); F.set(cam.elements, 16);
  F.set(vp.elements, 32);
  F.set([...G.lo, T.c_ref_m, ...G.hi, 0], 48);  // lo.w = reference chord
  const flags = (lbm.showP ? 1 : 0) + (lbm.showV ? 2 : 0) + (lbm.showW ? 4 : 0);
  F.set([LBMCFG.cp_range, lbm.opacity, lbm.vortThr, flags], 56);
  F.set([LBMCFG.ray_steps, LBMCFG.cp_floor, lbmSliceX(), LBMCFG.slice_range], 60);
  lbm.tiers.forEach((t, i) => F.set([...t.org, t.h, ...t.dims, 1], 64 + 8 * i));
  lbm.device.queue.writeBuffer(lbm.ub, 0, F);
  const c = lbm.canvas;
  lbm.device.queue.writeBuffer(lbm.spb, 0, new Float32Array(
    [LBMCFG.sprite_px / c.width, LBMCFG.sprite_px / c.height, 0, 0]));
  lbm.vp = vp; lbm.F = F;
}

function lbmWriteTracers() {
  const G = lbm.geo, b = new Float32Array(72), seeds = G.tips.slice(0, 16);
  b.set([LBMCFG.tracer_step_m, lbm.frame, LBMCFG.tracer_age, seeds.length], 0);
  b.set([G.bb.lo[1] * 0.95, G.bb.hi[1] * 0.95, G.bb.lo[2] - 0.03, G.bb.hi[2] + 0.03], 4);
  seeds.forEach((t, i) => b.set([t.x1 - 0.3 * t.chord, t.y, t.z,
    LBMCFG.tip_chord_frac * t.chord * 0.8], 8 + 4 * i));
  lbm.device.queue.writeBuffer(lbm.trb, 0, b);
}

function lbmBindView() {  // bind groups of the three passes for the current tiers
  const dev = lbm.device, e = (binding, resource) => ({binding, resource}), bf = b => ({buffer: b});
  const v = lbm.tiers.map(t => t.A.createView()), w = lbm.tiers.map(t => t.V.createView());
  const bg = (p, en) => dev.createBindGroup({layout: p.getBindGroupLayout(0), entries: en});
  lbm.bgVol = bg(lbm.PV.volume, [e(0, bf(lbm.ub)), e(1, v[0]), e(2, v[1]), e(3, v[2]),
    e(4, w[0]), e(5, w[1]), e(6, w[2])]);
  lbm.bgSpr = bg(lbm.PV.sprites, [e(0, bf(lbm.ub)), e(1, bf(lbm.pts)), e(2, bf(lbm.spd)),
    e(3, bf(lbm.spb))]);
  lbm.bgAdv = bg(lbm.PV.advect, [e(0, bf(lbm.ub)), e(1, bf(lbm.pts)), e(2, bf(lbm.spd)),
    e(3, bf(lbm.trb)), e(4, w[0]), e(5, w[1]), e(6, w[2])]);
}

function lbmRender() {
  const dev = lbm.device, enc = dev.createCommandEncoder();
  lbmWriteView();
  if (lbm.showT) {
    lbmWriteTracers();
    const pass = enc.beginComputePass(); pass.setPipeline(lbm.PV.advect);
    pass.setBindGroup(0, lbm.bgAdv); pass.dispatchWorkgroups(Math.ceil(LBMCFG.tracers / 64));
    pass.end(); lbm.frame++;
  }
  const r = enc.beginRenderPass({
    colorAttachments: [{view: lbm.ctx.getCurrentTexture().createView(),
      clearValue: {r: 0, g: 0, b: 0, a: 0}, loadOp: "clear", storeOp: "store"}],
    depthStencilAttachment: {view: lbm.depth.createView(), depthClearValue: 1,
      depthLoadOp: "clear", depthStoreOp: "store"}});
  r.setPipeline(lbm.PV.volume); r.setBindGroup(0, lbm.bgVol); r.draw(3);
  if (lbm.showT) {
    r.setPipeline(lbm.PV.sprites); r.setBindGroup(0, lbm.bgSpr); r.draw(6, LBMCFG.tracers);
  }
  r.end(); dev.queue.submit([enc.finish()]);
}

async function lbmViewPipelines() {  // render + tracer pipelines (once per device)
  const dev = lbm.device, fmt = lbm.fmt, S = LBM_WGSL;
  const mod = async (code, name) => lbmCompile(dev, code, name);
  const vm = await mod(S.volume, "volume"), pm = await mod(S.sprites, "sprites");
  const am = await mod(S.advect, "tracer");
  const one = {srcFactor: "one", dstFactor: "one-minus-src-alpha"};
  const mk = (m, depth) => dev.createRenderPipeline({layout: "auto",
    vertex: {module: m, entryPoint: "vs"},
    fragment: {module: m, entryPoint: "fs", targets: [{format: fmt, blend: {color: one,
      alpha: one}}]},
    primitive: {topology: "triangle-list"},
    depthStencil: {format: "depth24plus", depthWriteEnabled: depth.write,
      depthCompare: depth.cmp}});
  lbm.PV = {volume: mk(vm, {write: true, cmp: "always"}),
    sprites: mk(pm, {write: false, cmp: "less"}),
    advect: dev.createComputePipeline({layout: "auto",
      compute: {module: am, entryPoint: "advect"}})};
  const U = GPUBufferUsage, mkb = (n, u) => dev.createBuffer({size: n, usage: u | U.COPY_DST});
  lbm.ub = mkb(352, U.UNIFORM); lbm.spb = mkb(16, U.UNIFORM); lbm.trb = mkb(288, U.UNIFORM);
  lbm.pts = mkb(16 * LBMCFG.tracers, U.STORAGE); lbm.spd = mkb(4 * LBMCFG.tracers, U.STORAGE);
}

function lbmResetTracers() {  // w = -1 marks "not born yet": the first frame spreads them out
  const p = new Float32Array(4 * LBMCFG.tracers).fill(0);
  for (let i = 0; i < LBMCFG.tracers; i++) p[4 * i + 3] = -1;
  lbm.device.queue.writeBuffer(lbm.pts, 0, p); lbm.frame = 0;
}

function lbmShowTiers(tiers, geo) {  // the field to draw: from the solver or from a saved flow
  lbm.tiers = tiers; lbm.geo = geo; lbmBindView(); lbmResetTracers();
  lbm.haveField = true; lbm.dirty = true; window.lbmActive = true; lines.visible = false;
}
"""

CACHE_JS = r"""
const _f32 = new Float32Array(1), _u32 = new Uint32Array(_f32.buffer);
function lbmH2F(h) {
  const e = (h >> 10) & 31, m = h & 1023, s = h & 0x8000 ? -1 : 1;
  if (e === 0) return s * m * 5.960464477539063e-8;
  return e === 31 ? (m ? NaN : s * Infinity) : s * 2 ** (e - 15) * (1 + m / 1024);
}
function lbmF2H(x) {
  _f32[0] = x; const b = _u32[0], s = (b >>> 16) & 0x8000;
  let e = ((b >>> 23) & 255) - 112, m = b & 0x7FFFFF;
  if (e <= 0) { if (e < -10) return s; m |= 0x800000; return s | (m >> (14 - e)); }
  return e >= 31 ? s | 0x7C00 : s | (e << 10) | (m >> 13);
}

async function lbmReadTex(tex, dims) {  // rgba16float 3D texture -> Uint16Array (w * h * d * 4)
  const dev = lbm.device, bpr = Math.ceil(dims[0] * 8 / 256) * 256, size = bpr * dims[1] * dims[2];
  const rd = dev.createBuffer({size, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
  const enc = dev.createCommandEncoder();
  enc.copyTextureToBuffer({texture: tex}, {buffer: rd, bytesPerRow: bpr, rowsPerImage: dims[1]},
    dims);
  dev.queue.submit([enc.finish()]); await rd.mapAsync(GPUMapMode.READ);
  const raw = new Uint16Array(rd.getMappedRange().slice(0)), out = new Uint16Array(
    dims[0] * dims[1] * dims[2] * 4), rw = bpr / 2;
  for (let r = 0; r < dims[1] * dims[2]; r++)
    out.set(raw.subarray(r * rw, r * rw + dims[0] * 4), r * dims[0] * 4);
  rd.destroy(); return out;
}

// 7 bytes per texel: cp (int8, +-1.5), vorticity (uint8, 0..20), speed (uint8, 0..2), state,
// u / U (3 x int8, +-2)
async function lbmPackTier(t) {
  const a = await lbmReadTex(t.A, t.dims), v = await lbmReadTex(t.V, t.dims), n = a.length / 4;
  const q = new Uint8Array(7 * n), c8 = (x, s) => Math.max(-127, Math.min(127, Math.round(
    x / s * 127))) & 255, u8 = (x, s) => Math.max(0, Math.min(255, Math.round(x / s * 255)));
  for (let i = 0; i < n; i++) {
    const A = [0, 1, 2, 3].map(k => lbmH2F(a[4 * i + k])), V = [0, 1, 2].map(
      k => lbmH2F(v[4 * i + k]));
    q.set([c8(A[0], 1.5), u8(A[1], 20), u8(A[2], 2), Math.round(A[3]), c8(V[0], 2), c8(V[1], 2),
      c8(V[2], 2)], 7 * i);
  }
  return q;
}

function lbmUnpackTier(q, t) {  // quantised -> two rgba16float textures
  const dev = lbm.device, n = q.length / 7, a = new Uint16Array(4 * n), v = new Uint16Array(4 * n);
  const s8 = (b, s) => (b > 127 ? b - 256 : b) / 127 * s;
  for (let i = 0; i < n; i++) {
    const o = 7 * i, st = q[o + 3];
    a.set([lbmF2H(s8(q[o], 1.5)), lbmF2H(q[o + 1] / 255 * 20), lbmF2H(q[o + 2] / 255 * 2),
      lbmF2H(st)], 4 * i);
    v.set([lbmF2H(s8(q[o + 4], 2)), lbmF2H(s8(q[o + 5], 2)), lbmF2H(s8(q[o + 6], 2)),
      lbmF2H(st)], 4 * i);
  }
  const mk = data => {
    const tex = dev.createTexture({size: t.dims, dimension: "3d", format: "rgba16float",
      usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST});
    dev.queue.writeTexture({texture: tex}, data, {bytesPerRow: t.dims[0] * 8,
      rowsPerImage: t.dims[1]}, t.dims);
    return tex;
  };
  return {...t, A: mk(a), V: mk(v)};
}

async function lbmGzip(buf, mode) {  // "compress" | "decompress"
  const S = mode === "compress" ? new CompressionStream("gzip") : new DecompressionStream("gzip");
  return new Response(new Blob([buf]).stream().pipeThrough(S)).arrayBuffer();
}

async function lbmPack() {  // the settled flow as one ArrayBuffer
  const G = lbm.geo, parts = [];
  for (const t of lbm.tiers) parts.push(await lbmPackTier(t));
  const head = JSON.stringify({v: 1, finalist: T.finalist, alpha: G.alpha, lo: G.lo, hi: G.hi,
    tips: G.tips, bb: G.bb, hf: G.hf, steps: lbm.steps, info: lbm.info, re: lbm.re,
    tiers: lbm.tiers.map(t => ({org: t.org, dims: t.dims, h: t.h}))});
  const hb = new TextEncoder().encode(head), total = parts.reduce((s, p) => s + p.length, 0);
  const out = new Uint8Array(4 + hb.length + total);
  new DataView(out.buffer).setUint32(0, hb.length, true); out.set(hb, 4);
  let o = 4 + hb.length; for (const p of parts) { out.set(p, o); o += p.length; }
  return lbmGzip(out, "compress");
}

async function lbmUnpack(gz) {  // -> {geo, tiers, steps, info} with textures on the device
  const buf = new Uint8Array(await lbmGzip(gz, "decompress"));
  const hl = new DataView(buf.buffer, buf.byteOffset).getUint32(0, true);
  const h = JSON.parse(new TextDecoder().decode(buf.subarray(4, 4 + hl)));
  let o = 4 + hl; const tiers = [];
  for (const t of h.tiers) {
    const n = 7 * t.dims[0] * t.dims[1] * t.dims[2];
    tiers.push(lbmUnpackTier(buf.subarray(o, o + n), t)); o += n;
  }
  return {geo: {alpha: h.alpha, lo: h.lo, hi: h.hi, tips: h.tips, bb: h.bb, hf: h.hf}, tiers,
    steps: h.steps, info: h.info, finalist: h.finalist, re: h.re};
}

function lbmIdb() {
  return new Promise((ok, no) => {
    const r = indexedDB.open("aeroforge-lbm", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("flows");
    r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
  });
}
async function lbmIdbPut(key, data) {
  const db = await lbmIdb();
  return new Promise((ok, no) => {
    const tx = db.transaction("flows", "readwrite"); tx.objectStore("flows").put(data, key);
    tx.oncomplete = () => ok(true); tx.onerror = () => no(tx.error);
  });
}
async function lbmIdbGet(key) {
  const db = await lbmIdb();
  return new Promise((ok, no) => {
    const rq = db.transaction("flows").objectStore("flows").get(key);
    rq.onsuccess = () => ok(rq.result || null); rq.onerror = () => no(rq.error);
  });
}
const lbmKey = alpha => T.finalist + "|" + (+alpha).toFixed(2) + "|L" + LBMCFG.levels
  + (lbmReTarget() > 0 ? "|Re" + lbmReTarget() : "");
"""


def view_js() -> str:
    """Render, tiers and cache source."""
    return VIEW_JS + CACHE_JS
