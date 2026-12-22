"""WebGPU driver of the multi-level LBM, in JS (page and tests): buffers per level, the kernels of
lbm_wgsl_ml, and the recursive step schedule that mirrors lbm_js_ml_cpu.

`lbmMlGpu(dev, B, cfg, code)`: B is the builder's result, cfg {u, tau0 (coarsest level), smag,
sponge, spongeK, closed, cpScale, vortScale (per level), maxBytes}. It returns {run(n),
populations(k), moments(), fields(), tex, info}; `run(n)` encodes n steps of the coarsest level
(2^(L-1) steps of the finest) in one pass and resolves when the GPU is done."""

ML_GPU_JS = r"""
function lbmMlUniform(B, k, cfg, w) {
  const l = B.levels[k], L = B.L, buf = new ArrayBuffer(128);
  const i32 = new Int32Array(buf), f32 = new Float32Array(buf), u32 = new Uint32Array(buf);
  const t = j => 0.5 + (cfg.tau0 - 0.5) * 2 ** (L - 1 - j);
  const sc = k < L - 1 ? (t(k) - 1) / (2 * (t(k + 1) - 1)) : 1;
  i32.set([l.lo[0], l.lo[1], l.lo[2], 0, l.dims[0], l.dims[1], l.dims[2], 0], 0);
  i32.set([B.nc[0], B.nc[1], B.nc[2], 0], 8);
  f32.set([cfg.u[0], cfg.u[1], cfg.u[2], cfg.spongeK], 12);
  u32.set([l.n, l.nInt, k === L - 1 ? 1 : 0, cfg.sponge], 16);
  f32.set([t(k), cfg.smag, cfg.closed ? 1 : 0, w], 20);
  f32.set([sc, 1 / sc, cfg.cpScale, cfg.vortScale[k]], 24);
  u32.set([k === 1 ? 1 : 0, l.rest.length, cfg.reg ? 1 : 0, 0], 28);
  return buf;
}

function lbmGroups(count) {
  const g = Math.max(1, Math.ceil(count / 64)), x = Math.min(g, 65535);
  return [x, Math.ceil(g / x)];
}

function lbmMlGpu(dev, B, cfg, code) {
  const L = B.L, lv = B.levels, U = GPUBufferUsage;
  const need = lv.reduce((s, l) => s + l.n * (2 * 19 * 4 + 16 + 4) + l.map.length * 4, 0);
  const lim = dev.limits;
  if (cfg.maxBytes && need > cfg.maxBytes) throw new Error("levels need " + need + " bytes");
  for (const l of lv) if (l.n * 76 > Math.min(lim.maxStorageBufferBindingSize, lim.maxBufferSize))
    throw new Error("a level's populations exceed the adapter's buffer limit");
  const mk = (size, usage) => dev.createBuffer({size: Math.max(16, size), usage});
  const ST = U.STORAGE | U.COPY_SRC | U.COPY_DST;
  const up = (arr, usage) => {
    const b = mk(arr.byteLength, usage | U.COPY_DST); dev.queue.writeBuffer(b, 0, arr); return b;
  };
  const gl = lv.map((l, k) => ({
    f: [mk(76 * l.n, ST), mk(76 * l.n, ST)], map: up(l.map, U.STORAGE),
    coord: up(l.coord, U.STORAGE), rest: up(l.rest, U.STORAGE), mac: mk(16 * l.n, ST),
    ub: [0.5, 1].map(w => up(new Uint8Array(lbmMlUniform(B, k, cfg, w)), U.UNIFORM)),
    par: 0, tex: null,
  }));
  const sm = dev.createShaderModule({code});
  const P = {};
  for (const e of ["init", "stream_collide", "fill_ring", "restrict_children", "moments", "fields"])
    P[e] = dev.createComputePipeline({layout: "auto", compute: {module: sm, entryPoint: e}});
  const cache = new Map(), bf = b => ({buffer: b}), ent = (b, r) => ({binding: b, resource: r});
  const bg = (name, key, entries) => {
    const id = name + key;
    if (!cache.has(id)) cache.set(id, dev.createBindGroup(
      {layout: P[name].getBindGroupLayout(0), entries}));
    return cache.get(id);
  };
  const fin = k => gl[k].f[gl[k].par], fout = k => gl[k].f[1 - gl[k].par];
  const disp = (pass, name, count, group) => {
    const [x, y] = lbmGroups(count);
    pass.setPipeline(P[name]); pass.setBindGroup(0, group); pass.dispatchWorkgroups(x, y);
  };
  const sc = (pass, k) => disp(pass, "stream_collide", lv[k].nInt, bg("stream_collide",
    k + ":" + gl[k].par, [ent(0, bf(gl[k].ub[1])), ent(3, bf(fin(k))), ent(4, bf(fout(k))),
      ent(5, bf(gl[k].map)), ent(6, bf(gl[k].coord))]));
  const ring = (pass, kf, s) => {
    const kc = kf + 1, n = lv[kf].n - lv[kf].nInt;
    disp(pass, "fill_ring", n, bg("fill_ring", kf + ":" + gl[kf].par + ":" + gl[kc].par + ":" + s, [
      ent(0, bf(gl[kf].ub[s])), ent(1, bf(gl[kc].ub[1])), ent(4, bf(fout(kf))),
      ent(6, bf(gl[kf].coord)), ent(7, bf(fin(kc))), ent(8, bf(fout(kc))),
      ent(9, bf(gl[kc].map))]));
  };
  const restrict = (pass, kf) => {
    const kc = kf + 1;
    if (!lv[kc].rest.length) return;
    disp(pass, "restrict_children", lv[kc].rest.length, bg("restrict_children",
      kf + ":" + gl[kf].par + ":" + gl[kc].par, [ent(0, bf(gl[kf].ub[1])), ent(1, bf(gl[kc].ub[1])),
        ent(3, bf(fin(kf))), ent(5, bf(gl[kf].map)), ent(8, bf(fout(kc))),
        ent(10, bf(gl[kc].coord)), ent(11, bf(gl[kc].rest))]));
  };
  const swap = k => { gl[k].par = 1 - gl[k].par; };
  function advance(pass, k) {
    sc(pass, k);
    if (k === 0) return;
    for (let s = 0; s < 2; s++) { advance(pass, k - 1); ring(pass, k - 1, s); swap(k - 1); }
    restrict(pass, k - 1);
  }
  const init = () => {
    const enc = dev.createCommandEncoder(), pass = enc.beginComputePass();
    for (let k = 0; k < L; k++) for (let s = 0; s < 2; s++) {
      disp(pass, "init", lv[k].n, bg("init", k + ":" + gl[k].par, [ent(0, bf(gl[k].ub[1])),
        ent(4, bf(fout(k)))]));
      swap(k);
    }
    pass.end(); dev.queue.submit([enc.finish()]);
  };
  init();
  const tex = k => dev.createTexture({size: lv[k].dims, dimension: "3d", format: "rgba16float",
    usage: GPUTextureUsage.STORAGE_BINDING | GPUTextureUsage.TEXTURE_BINDING
      | GPUTextureUsage.COPY_SRC});
  for (let k = 1; k < L; k++) gl[k].tex = [tex(k), tex(k)];
  return {
    L, gl, info: {bytes: need, cells: B.cellsPerLevel},
    run(n) {
      const enc = dev.createCommandEncoder(), pass = enc.beginComputePass();
      for (let i = 0; i < n; i++) { advance(pass, L - 1); swap(L - 1); }
      pass.end(); dev.queue.submit([enc.finish()]);
      return dev.queue.onSubmittedWorkDone();
    },
    // (u, rho) of every cell and the display textures of levels 1..L-1
    fields() {
      const enc = dev.createCommandEncoder(), pass = enc.beginComputePass();
      for (let k = 0; k < L; k++) disp(pass, "moments", lv[k].n, bg("moments", k + ":" + gl[k].par,
        [ent(0, bf(gl[k].ub[1])), ent(3, bf(fin(k))), ent(6, bf(gl[k].coord)),
          ent(12, bf(gl[k].mac))]));
      for (let k = 1; k < L; k++) disp(pass, "fields", lv[k].n, bg("fields", "" + k, [
        ent(0, bf(gl[k].ub[1])), ent(1, bf(gl[k - 1].ub[1])), ent(5, bf(gl[k].map)),
        ent(6, bf(gl[k].coord)), ent(9, bf(gl[k - 1].map)), ent(12, bf(gl[k].mac)),
        ent(13, gl[k].tex[0].createView()), ent(14, gl[k].tex[1].createView())]));
      pass.end(); dev.queue.submit([enc.finish()]);
      return dev.queue.onSubmittedWorkDone();
    },
    async populations(k) {
      const size = 76 * lv[k].n, rd = dev.createBuffer({size, usage: U.COPY_DST | U.MAP_READ});
      const enc = dev.createCommandEncoder(); enc.copyBufferToBuffer(fin(k), 0, rd, 0, size);
      dev.queue.submit([enc.finish()]); await rd.mapAsync(GPUMapMode.READ);
      const out = new Float32Array(rd.getMappedRange().slice(0)); rd.destroy(); return out;
    },
    async macro(k) {
      const size = 16 * lv[k].n, rd = dev.createBuffer({size, usage: U.COPY_DST | U.MAP_READ});
      const enc = dev.createCommandEncoder(); enc.copyBufferToBuffer(gl[k].mac, 0, rd, 0, size);
      dev.queue.submit([enc.finish()]); await rd.mapAsync(GPUMapMode.READ);
      const out = new Float32Array(rd.getMappedRange().slice(0)); rd.destroy(); return out;
    },
    destroy() {
      for (const g of gl) {
        for (const b of [...g.f, g.map, g.coord, g.rest, g.mac]) b.destroy();
        if (g.tex) for (const t of g.tex) t.destroy();
      }
    },
  };
}

function lbmForce(B, pops) {  // momentum exchange on the solid links of the finest level
  const l = B.levels[0], n = l.n, F = [0, 0, 0];
  for (let c = 0; c < l.nInt; c++) {
    if (l.coord[c] >>> 31) continue;
    const x = l.coord[c] & 1023, y = (l.coord[c] >> 10) & 1023, z = (l.coord[c] >> 20) & 1023;
    for (let i = 1; i < LBM_Q; i++) {
      const e = LBM_E[i], bx = x - e[0], by = y - e[1], bz = z - e[2];
      if (bx < 0 || by < 0 || bz < 0 || bx >= l.dims[0] || by >= l.dims[1] || bz >= l.dims[2])
        continue;
      const m = l.map[(bz * l.dims[1] + by) * l.dims[0] + bx];
      if (m === LBM_NONE || !(m >>> 31)) continue;
      const o = LBM_OPP[i], f = pops[o * n + c];
      for (let a = 0; a < 3; a++) F[a] += 2 * f * LBM_E[o][a];
    }
  }
  return F;
}
"""


def ml_gpu_js() -> str:
    """The driver source (needs lbm_js_levels' LBM_NONE only through the builder)."""
    return ML_GPU_JS
