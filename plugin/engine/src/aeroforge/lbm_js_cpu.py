"""A JS CPU version of the same D3Q19 kernel as lbm_wgsl.step, for tests (never put in the page).

Same lattice tables (lbm_lattice), same boundaries and the same collision as the WGSL
`stream_collide`, on Float32Array storage. Tests run it in Node on a small box; with a GPU
available the shader is compared with it over a few steps."""

from aeroforge.lbm_lattice import js_lattice

CPU_JS = r"""
function lbmCpu(cfg) {
  const nx = cfg.nx, ny = cfg.ny, nz = cfg.nz, n = nx * ny * nz, u = cfg.u;
  let fin = new Float32Array(LBM_Q * n), fout = new Float32Array(LBM_Q * n);
  const solid = cfg.solid || new Uint32Array(n);
  const feq = (i, rho, v) => {
    const e = LBM_E[i], eu = e[0] * v[0] + e[1] * v[1] + e[2] * v[2];
    const uu = v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
    return LBM_W[i] * rho * (1 + 3 * eu + 4.5 * eu * eu - 1.5 * uu);
  };
  const cell = (x, y, z) => (z * ny + y) * nx + x;
  const spongeW = (x, y, z) => {
    const d = Math.min(nx - 1 - x, y, ny - 1 - y, z, nz - 1 - z);
    if (d >= cfg.sponge) return 0;
    const s = 1 - d / cfg.sponge; return cfg.spongeK * s * s;
  };
  for (let c = 0; c < n; c++) for (let i = 0; i < LBM_Q; i++) fin[i * n + c] = feq(i, 1, u);
  const f = new Float64Array(LBM_Q);
  function cellStep(x, y, z) {
    const c = cell(x, y, z);
    if (solid[c]) return;
    if (x === 0) { for (let i = 0; i < LBM_Q; i++) fout[i * n + c] = feq(i, 1, u); return; }
    for (let i = 0; i < LBM_Q; i++) {
      const e = LBM_E[i], sx = Math.min(x - e[0], nx - 1);
      const sy = Math.min(Math.max(y - e[1], 0), ny - 1);
      const sz = Math.min(Math.max(z - e[2], 0), nz - 1);
      const s = cell(sx, sy, sz);
      f[i] = solid[s] ? fin[LBM_OPP[i] * n + c] : fin[i * n + s];
    }
    let rho = 0; const m = [0, 0, 0];
    for (let i = 0; i < LBM_Q; i++) {
      rho += f[i]; for (let a = 0; a < 3; a++) m[a] += f[i] * LBM_E[i][a];
    }
    const v = m.map(q => q / rho), pd = [0, 0, 0], po = [0, 0, 0];
    for (let i = 0; i < LBM_Q; i++) {
      const q = f[i] - feq(i, rho, v), e = LBM_E[i];
      pd[0] += e[0] * e[0] * q; pd[1] += e[1] * e[1] * q; pd[2] += e[2] * e[2] * q;
      po[0] += e[0] * e[1] * q; po[1] += e[0] * e[2] * q; po[2] += e[1] * e[2] * q;
    }
    const dd = pd[0] ** 2 + pd[1] ** 2 + pd[2] ** 2, oo = po[0] ** 2 + po[1] ** 2 + po[2] ** 2;
    const qn = Math.sqrt(dd + 2 * oo);
    const tau = 0.5 * (cfg.tau0
      + Math.sqrt(cfg.tau0 ** 2 + 18 * Math.SQRT2 * cfg.smag ** 2 * qn / rho));
    const sw = spongeW(x, y, z);
    for (let i = 0; i < LBM_Q; i++) {
      let fo = f[i] - (f[i] - feq(i, rho, v)) / tau;
      if (sw > 0) fo += (feq(i, 1, u) - fo) * sw;
      fout[i * n + c] = fo;
    }
  }
  return {
    n, nx, ny, nz, cell,
    step() {
      for (let z = 0; z < nz; z++) for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++)
        cellStep(x, y, z);
      [fin, fout] = [fout, fin];
    },
    mass() {
      let s = 0;
      for (let c = 0; c < n; c++) if (!solid[c])
        for (let i = 0; i < LBM_Q; i++) s += fin[i * n + c];
      return s;
    },
    macro(x, y, z) {
      const c = cell(x, y, z); let rho = 0; const m = [0, 0, 0];
      for (let i = 0; i < LBM_Q; i++) {
        const q = fin[i * n + c]; rho += q; for (let a = 0; a < 3; a++) m[a] += q * LBM_E[i][a];
      }
      return {rho, u: m.map(q => q / rho)};
    },
    populations() { return fin; },
  };
}
"""


def cpu_module_js() -> str:
    """Lattice constants plus the CPU kernel, ready to run in Node (exports `lbmCpu`)."""
    return js_lattice() + CPU_JS + "\nmodule.exports = {lbmCpu, LBM_E, LBM_W, LBM_OPP};\n"
