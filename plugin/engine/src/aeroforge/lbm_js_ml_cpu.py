"""A JS CPU version of the multi-level LBM, for tests (never put in the page): the reference the
WGSL kernels are compared with, and what the mass and cylinder tests run.

Scheme (acoustic scaling, so lattice speeds are equal on all levels and a fine level takes two
steps per coarser step): a coarse step, then two fine steps whose ring is filled from the coarse
populations interpolated in space (trilinear) and time (linear between the coarse step's start
and end), with the non-equilibrium part rescaled by (tau_f - 1) / (2 (tau_c - 1)) (post-collision
populations), then the cells deep inside the refined region are rebuilt from their eight children
with the inverse factor. Base relaxation times: tau_k - 1/2 = (tau_coarsest - 1/2) 2^(L-1-k); the
Smagorinsky part is not in the rescaling (it acts on each level on its own)."""

from aeroforge.lbm_js_levels import levels_js
from aeroforge.lbm_lattice import js_lattice

ML_CPU_JS = r"""
function lbmMlCpu(B, cfg) {
  const L = B.L, Q = LBM_Q, u = cfg.u, lv = B.levels, closed = !!cfg.closed;
  const tau0 = lv.map((_, k) => 0.5 + (cfg.tau0 - 0.5) * 2 ** (L - 1 - k));
  let fin = lv.map(l => new Float32Array(Q * l.n)), fout = lv.map(l => new Float32Array(Q * l.n));
  const feq = (i, rho, v) => {
    const e = LBM_E[i], eu = e[0] * v[0] + e[1] * v[1] + e[2] * v[2];
    const uu = v[0] ** 2 + v[1] ** 2 + v[2] ** 2;
    return LBM_W[i] * rho * (1 + 3 * eu + 4.5 * eu * eu - 1.5 * uu);
  };
  const at = (l, c) => [(l.coord[c] & 1023) + l.lo[0], ((l.coord[c] >> 10) & 1023) + l.lo[1],
    ((l.coord[c] >> 20) & 1023) + l.lo[2]];
  const look = (l, x, y, z) => {
    const a = x - l.lo[0], b = y - l.lo[1], c = z - l.lo[2];
    if (a < 0 || b < 0 || c < 0) return LBM_NONE;
    if (a >= l.dims[0] || b >= l.dims[1] || c >= l.dims[2]) return LBM_NONE;
    return l.map[(c * l.dims[1] + b) * l.dims[0] + a];
  };
  const init = cfg.init || (() => ({rho: 1, u}));
  lv.forEach((l, k) => {
    for (let c = 0; c < l.n; c++) {
      const p = at(l, c), s = init(k, p[0], p[1], p[2]);
      for (let i = 0; i < Q; i++) fin[k][i * l.n + c] = fout[k][i * l.n + c] = feq(i, s.rho, s.u);
    }
  });
  const f = new Float64Array(Q);
  function streamCollide(k) {
    const l = lv[k], n = l.n, nn = l.dims, top = k === L - 1;
    for (let c = 0; c < l.nInt; c++) {
      if (l.coord[c] >>> 31) continue;
      const p = at(l, c);
      if (top && !closed && p[0] === 0) {
        for (let i = 0; i < Q; i++) fout[k][i * n + c] = feq(i, 1, u);
        continue;
      }
      for (let i = 0; i < Q; i++) {
        const e = LBM_E[i];
        let x = p[0] - e[0], y = p[1] - e[1], z = p[2] - e[2], out = false;
        if (top) {
          const cl = (v, m) => (v < 0 ? (out = true, 0) : v >= m ? (out = true, m - 1) : v);
          x = cl(x, nn[0]); y = cl(y, nn[1]); z = cl(z, nn[2]);
        }
        const m = look(l, x, y, z);
        if ((closed && out) || m === LBM_NONE || (m >>> 31)) f[i] = fin[k][LBM_OPP[i] * n + c];
        else f[i] = fin[k][i * n + (m & 0x7FFFFFFF)];
      }
      collide(k, c, p, top);
    }
  }
  function collide(k, c, p, top) {
    const n = lv[k].n, nn = lv[k].dims;
    let rho = 0; const m = [0, 0, 0];
    for (let i = 0; i < Q; i++) {
      rho += f[i]; for (let a = 0; a < 3; a++) m[a] += f[i] * LBM_E[i][a];
    }
    const v = m.map(q => q / rho), pd = [0, 0, 0], po = [0, 0, 0];
    for (let i = 0; i < Q; i++) {
      const q = f[i] - feq(i, rho, v), e = LBM_E[i];
      pd[0] += e[0] * e[0] * q; pd[1] += e[1] * e[1] * q; pd[2] += e[2] * e[2] * q;
      po[0] += e[0] * e[1] * q; po[1] += e[0] * e[2] * q; po[2] += e[1] * e[2] * q;
    }
    const dd = pd[0] ** 2 + pd[1] ** 2 + pd[2] ** 2, oo = po[0] ** 2 + po[1] ** 2 + po[2] ** 2;
    const qn = Math.sqrt(dd + 2 * oo), t0 = tau0[k];
    const tau = 0.5 * (t0 + Math.sqrt(t0 * t0 + 18 * Math.SQRT2 * cfg.smag ** 2 * qn / rho));
    let sw = 0;
    if (top && !closed) {
      const d = Math.min(nn[0] - 1 - p[0], p[1], nn[1] - 1 - p[1], p[2], nn[2] - 1 - p[2]);
      if (d < cfg.sponge) sw = cfg.spongeK * (1 - d / cfg.sponge) ** 2;
    }
    const tr = (pd[0] + pd[1] + pd[2]) / 3;
    for (let i = 0; i < Q; i++) {
      const e = LBM_E[i];
      // regularised: the non-equilibrium part is rebuilt from its second moment only
      const neq = cfg.reg ? 4.5 * LBM_W[i] * (e[0] * e[0] * pd[0] + e[1] * e[1] * pd[1]
        + e[2] * e[2] * pd[2] + 2 * (e[0] * e[1] * po[0] + e[0] * e[2] * po[1]
        + e[1] * e[2] * po[2]) - tr) : f[i] - feq(i, rho, v);
      let fo = feq(i, rho, v) + (1 - 1 / tau) * neq;
      if (sw > 0) fo += (feq(i, 1, u) - fo) * sw;
      fout[k][i * n + c] = fo;
    }
  }
  // moments of the populations of level k, compact cell c, at time weight w (fin -> fout)
  function momentsAt(k, c, w, out) {
    const n = lv[k].n; let rho = 0; const m = [0, 0, 0];
    for (let i = 0; i < Q; i++) {
      out[i] = (1 - w) * fin[k][i * n + c] + w * fout[k][i * n + c];
      rho += out[i]; for (let a = 0; a < 3; a++) m[a] += out[i] * LBM_E[i][a];
    }
    return {rho, u: m.map(q => q / rho)};
  }
  function fillRing(kf, w) {
    const kc = kf + 1, lf = lv[kf], lc = lv[kc], sc = (tau0[kf] - 1) / (2 * (tau0[kc] - 1));
    const p = new Float64Array(Q), acc = new Float64Array(Q), nf = lf.n;
    for (let c = lf.nInt; c < nf; c++) {
      const g = at(lf, c), X = g.map(v => (v + 0.5) / 2 - 0.5), i0 = X.map(Math.floor);
      let rho = 0; const um = [0, 0, 0]; acc.fill(0);
      for (let s = 0; s < 8; s++) {
        const a = [s & 1, (s >> 1) & 1, (s >> 2) & 1];
        const wt = a.reduce((q, ai, d) => q * (ai ? X[d] - i0[d] : 1 - X[d] + i0[d]), 1);
        const m = look(lc, i0[0] + a[0], i0[1] + a[1], i0[2] + a[2]);
        if (m === LBM_NONE) throw new Error("ring cell without a coarse neighbour");
        const mo = momentsAt(kc, m & 0x7FFFFFFF, w, p);
        rho += wt * mo.rho; for (let d = 0; d < 3; d++) um[d] += wt * mo.u[d];
        for (let i = 0; i < Q; i++) acc[i] += wt * (p[i] - feq(i, mo.rho, mo.u));
      }
      for (let i = 0; i < Q; i++) fout[kf][i * nf + c] = feq(i, rho, um) + sc * acc[i];
    }
  }
  function restrict(kf) {
    const kc = kf + 1, lf = lv[kf], lc = lv[kc], sf = (tau0[kc] - 1) * 2 / (tau0[kf] - 1);
    const p = new Float64Array(Q), nc = lc.n;
    for (const c of lc.rest) {
      const g = at(lc, c), acc = new Float64Array(Q);
      for (let s = 0; s < 8; s++) {
        const m = look(lf, 2 * g[0] + (s & 1), 2 * g[1] + ((s >> 1) & 1), 2 * g[2] + (s >> 2));
        const mo = momentsAt(kf, m & 0x7FFFFFFF, 0, p);
        for (let i = 0; i < Q; i++) {
          const q = feq(i, mo.rho, mo.u);
          acc[i] += (q + sf * (p[i] - q)) / 8;
        }
      }
      for (let i = 0; i < Q; i++) fout[kc][i * nc + c] = acc[i];
    }
  }
  const swap = k => { [fin[k], fout[k]] = [fout[k], fin[k]]; };
  function advance(k) {
    streamCollide(k);
    if (k === 0) return;
    for (let s = 0; s < 2; s++) { advance(k - 1); fillRing(k - 1, (s + 1) / 2); swap(k - 1); }
    restrict(k - 1);
  }
  return {
    step() { advance(L - 1); swap(L - 1); },
    // mass of the fluid, each level's cells weighted by their volume, covered cells left out
    mass() {
      let s = 0;
      lv.forEach((l, k) => {
        for (let c = 0; c < l.n; c++) {
          if (l.coord[c] >>> 31) continue;
          const p = at(l, c);
          if (k > 0 && lv[k].Q) {
            const q = lv[k].Q, a = p[0] - q.lo[0], b = p[1] - q.lo[1], d = p[2] - q.lo[2];
            if (a >= 0 && b >= 0 && d >= 0 && a < q.dims[0] && b < q.dims[1] && d < q.dims[2]
              && q.mask[(d * q.dims[1] + b) * q.dims[0] + a]) continue;
          }
          let r = 0; for (let i = 0; i < Q; i++) r += fin[k][i * l.n + c];
          s += r * 8 ** k;
        }
      });
      return s;
    },
    macro(k, x, y, z) {
      const m = look(lv[k], x, y, z), p = new Float64Array(Q);
      return momentsAt(k, m & 0x7FFFFFFF, 0, p);
    },
    populations(k) { return fin[k]; },
    tau0,
  };
}
"""


def ml_cpu_module_js() -> str:
    """Lattice constants, the builder and the CPU stepper, ready for Node."""
    exports = "\nmodule.exports = {lbmBuild, lbmMlCpu, LBM_E, LBM_W, LBM_OPP, LBM_NONE};\n"
    return js_lattice() + levels_js() + ML_CPU_JS + exports
