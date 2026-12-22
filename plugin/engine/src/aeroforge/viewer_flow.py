"""Streamlines of the viewer's Wind tunnel tab (P6, fixed after the user gate).

The first P6 page integrated through the tunnel file's coarse velocity grid (cells of 0.1-0.2 m
round a 2 m airplane). Trilinear interpolation over cells that size smooths the tip vortex and
the downwash away, so every streamline came out straight and parallel. The page now computes the
velocity exactly, as the VLM does: freestream plus every panel's horseshoe vortex (Biot-Savart,
the same smoothed kernel and core radius as asb's `calculate_induced_velocity_horseshoe`), and
seeds lines where the flow turns: across the span close to the wing plane, and rings round each
tip. At cruise the induced flow of a small airplane is a few per cent of the freestream (the flat
VLM wake does not roll up into concentrated tip vortices), so the page can draw the induced part
exaggerated (a labelled selector; x1 is the computed flow) and colours the lines by up-wash.
Older tunnel files without vortices fall back to the grid."""

FLOW_JS = r"""
// ---- velocity: freestream + horseshoe vortices (exact, as the VLM), else the coarse grid ----
const vinf0 = Math.hypot(...T.freestream_ms), vmax = T.speed_clamp * vinf0;
const VX = T.vort ? (() => {
  const n = T.vort.l.length / 3, L = new Float64Array(T.vort.l), R = new Float64Array(T.vort.r);
  return {n, L, R, core2: T.vort.core * T.vort.core};
})() : null;
function sinv(x) { return x / (x * x + VX.core2); }  // asb's smoothed 1/x
function horseshoes(f, p, out) {  // adds the induced velocity of every horseshoe at p
  const [ux, uy, uz] = f.tr, G = f.g, L = VX.L, R = VX.R;
  let sx = 0, sy = 0, sz = 0;
  for (let i = 0; i < VX.n; i++) {
    const g = G[i]; if (g === 0) continue;
    const ax = p[0] - L[3 * i], ay = p[1] - L[3 * i + 1], az = p[2] - L[3 * i + 2];
    const bx = p[0] - R[3 * i], by = p[1] - R[3 * i + 1], bz = p[2] - R[3 * i + 2];
    const na = Math.sqrt(ax * ax + ay * ay + az * az), nb = Math.sqrt(bx * bx + by * by + bz * bz);
    const ia = sinv(na), ib = sinv(nb);
    const t1 = (ia + ib) * sinv(na * nb + ax * bx + ay * by + az * bz);
    const t2 = ia * sinv(na - (ax * ux + ay * uy + az * uz));
    const t3 = ib * sinv(nb - (bx * ux + by * uy + bz * uz));
    const k = g / (4 * Math.PI);
    sx += k * ((ay * bz - az * by) * t1 + (ay * uz - az * uy) * t2 - (by * uz - bz * uy) * t3);
    sy += k * ((az * bx - ax * bz) * t1 + (az * ux - ax * uz) * t2 - (bz * ux - bx * uz) * t3);
    sz += k * ((ax * by - ay * bx) * t1 + (ax * uy - ay * ux) * t2 - (bx * uy - by * ux) * t3);
  }
  out[0] += sx; out[1] += sy; out[2] += sz;
}
const gx = T.grid.x, gy = T.grid.y, gz = T.grid.z, NY = gy.length, NZ = gz.length;
function cell(g, v) {
  if (v < g[0] || v > g[g.length - 1]) return null;
  let lo = 0, hi = g.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (g[m] <= v) lo = m; else hi = m; }
  return [lo, (v - g[lo]) / (g[lo + 1] - g[lo])];
}
function gridVelocity(V, p) {  // trilinear in the coarse grid; null outside it
  const cx = cell(gx, p[0]), cy = cell(gy, p[1]), cz = cell(gz, p[2]);
  if (!cx || !cy || !cz) return null;
  const out = [0, 0, 0];
  for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) for (let k = 0; k < 2; k++) {
    const w = (i ? cx[1] : 1 - cx[1]) * (j ? cy[1] : 1 - cy[1]) * (k ? cz[1] : 1 - cz[1]);
    const o = (((cx[0] + i) * NY + cy[0] + j) * NZ + cz[0] + k) * 3;
    for (let a = 0; a < 3; a++) out[a] += w * V[o + a];
  }
  return out;
}
function induced(f, p) {  // induced velocity at p (exact, or grid minus freestream); null outside
  if (VX && f.g) { const out = [0, 0, 0]; horseshoes(f, p, out); return out; }
  const v = gridVelocity(f.v, p);
  return v && v.map((c, a) => c - T.freestream_ms[a]);
}
function velocity(f, p, k) {  // freestream + k x induced, speed clamped; null outside the grid
  const w = induced(f, p); if (!w) return null;
  const base = f.vinf || T.freestream_ms, out = [0, 1, 2].map(a => base[a] + k * w[a]);
  const s = Math.hypot(...out);
  if (s > vmax) for (let a = 0; a < 3; a++) out[a] *= vmax / s;
  return out;
}
// ---- the box the lines live in, the seeds, the fixed RK4 step ----
const lo3 = [0, 1, 2].map(a => Math.min(...T.corners.map(c => Math.min(c[a], c[3 + a], c[6 + a],
  c[9 + a]))));
const hi3 = [0, 1, 2].map(a => Math.max(...T.corners.map(c => Math.max(c[a], c[3 + a], c[6 + a],
  c[9 + a]))));
const cRef = T.c_ref_m, halfSpan = (hi3[1] - lo3[1]) / 2;
const midY = (hi3[1] + lo3[1]) / 2, midZ = (hi3[2] + lo3[2]) / 2;
const seedX = lo3[0] - T.seed_back_chords * cRef;
const box = VX ? [[seedX - cRef, hi3[0] + T.wake_spans * 2 * halfSpan],
  [midY - 1.6 * halfSpan, midY + 1.6 * halfSpan], [midZ - halfSpan, midZ + halfSpan]]
  : [[gx[0], gx[gx.length - 1]], [gy[0], gy[NY - 1]], [gz[0], gz[NZ - 1]]];
const stepLen = VX ? T.step_chords * cRef
  : T.step_cells * Math.min(gx[1] - gx[0], gy[1] - gy[0], gz[1] - gz[0]);
const maxSteps = Math.min(T.max_steps, Math.ceil(1.5 * (box[0][1] - box[0][0]) / stepLen));
const inBox = p => p.every((v, a) => v >= box[a][0] && v <= box[a][1]);
const seeds = [];
{
  const [nY, nZ] = T.seed_grid, zHalf = T.seed_z_chords * cRef + (hi3[2] - lo3[2]) / 2;
  for (let i = 0; i < nY; i++) for (let j = 0; j < nZ; j++)
    seeds.push([seedX, midY + (i / (nY - 1) * 2 - 1) * 1.15 * halfSpan,
      midZ + (nZ > 1 ? j / (nZ - 1) * 2 - 1 : 0) * zHalf]);
  // rings of seeds round each tip, upstream, so the lines wrap round the tip vortex
  for (const side of [-1, 1]) {
    let tip = null;
    T.corners.forEach(c => { for (let k = 0; k < 4; k++) {
      const q = [c[3 * k], c[3 * k + 1], c[3 * k + 2]];
      if (!tip || side * q[1] > side * tip[1]) tip = q; } });
    for (let k = 0; k < T.tip_seeds; k++) {
      const t = 2 * Math.PI * k / T.tip_seeds, r = T.tip_ring_chords * cRef;
      seeds.push([seedX, tip[1] + r * Math.cos(t), tip[2] + r * Math.sin(t)]);
    }
  }
}
function rk4(f, p, k) {  // one step along v/|v| of fixed length; null when the flow leaves
  const dir = q => { const v = velocity(f, q, k); if (!v) return null;
    const s = Math.hypot(...v); return s < 1e-9 ? null : v.map(c => c / s); };
  const add = (q, d, h) => [q[0] + h * d[0], q[1] + h * d[1], q[2] + h * d[2]];
  const k1 = dir(p); if (!k1) return null;
  const k2 = dir(add(p, k1, stepLen / 2)); if (!k2) return null;
  const k3 = dir(add(p, k2, stepLen / 2)); if (!k3) return null;
  const k4 = dir(add(p, k3, stepLen)); if (!k4) return null;
  const q = [0, 1, 2].map(a => p[a] + stepLen / 6 * (k1[a] + 2 * k2[a] + 2 * k3[a] + k4[a]));
  return inBox(q) ? q : null;
}
function upwash(f, p) {  // induced velocity across the freestream, up positive [m/s] (true scale)
  const w = induced(f, p), V = f.vinf || T.freestream_ms, s = Math.hypot(V[0], V[2]);
  return w ? (-V[2] * w[0] + V[0] * w[2]) / s : 0;
}
function traceLines(f, stop, k) {  // [[points], [up-wash at each]] per seed, induced flow x k
  return seeds.map(s => {
    const pts = [s], up = [upwash(f, s)];
    let p = s;
    for (let n = 0; n < maxSteps; n++) {
      const q = rk4(f, p, k);
      if (!q || stop(q)) break;
      pts.push(q); up.push(upwash(f, q));
      p = q;
    }
    return [pts, up];
  });
}
"""
