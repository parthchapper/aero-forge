"""JS of the LBM flow view that turns the airplane's triangles into a solid mask and sizes the box.

Pure functions (no DOM), so Node can test them. Meshes are {pos: Float32Array of world xyz,
idx: Uint32Array | null}. A cell is solid when its centre is inside a mesh (parity of the
crossings of a ray along x, per mesh so overlapping parts do not cancel) or within `skin` cells
of a triangle (so sheets thinner than a cell still block the flow)."""

VOXEL_JS = r"""
function lbmBounds(meshes) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (const m of meshes) for (let i = 0; i < m.pos.length; i++) {
    lo[i % 3] = Math.min(lo[i % 3], m.pos[i]); hi[i % 3] = Math.max(hi[i % 3], m.pos[i]);
  }
  return {lo, hi};
}
// the box: ahead chords upstream, behind spans downstream, side spans on every other side; cells
// are cubes of side h, about `cells` of them
function lbmDomain(bb, cfg, cRef, cells) {
  const span = bb.hi[1] - bb.lo[1];
  const lo = [bb.lo[0] - cfg.ahead_chords * cRef, bb.lo[1] - cfg.side_spans * span,
    bb.lo[2] - cfg.side_spans * span];
  const hi = [bb.hi[0] + cfg.behind_spans * span, bb.hi[1] + cfg.side_spans * span,
    bb.hi[2] + cfg.side_spans * span];
  const L = [0, 1, 2].map(a => hi[a] - lo[a]);
  let h = Math.cbrt(L[0] * L[1] * L[2] / cells), n;
  for (;;) {
    n = L.map(l => Math.max(8, Math.ceil(l / h)));
    if (n[0] * n[1] * n[2] <= cells * 1.02) break;
    h *= 1.01;
  }
  return {h, n, lo, hi: [0, 1, 2].map(a => lo[a] + n[a] * h)};
}
function lbmTriangles(m) {
  const T = m.idx ? m.idx.length / 3 : m.pos.length / 9, v = k => m.idx ? m.idx[k] : k;
  const out = [];
  for (let t = 0; t < T; t++) {
    const a = v(3 * t) * 3, b = v(3 * t + 1) * 3, c = v(3 * t + 2) * 3;
    out.push([[m.pos[a], m.pos[a + 1], m.pos[a + 2]], [m.pos[b], m.pos[b + 1], m.pos[b + 2]],
      [m.pos[c], m.pos[c + 1], m.pos[c + 2]]]);
  }
  return out;
}
function lbmFillParity(tris, d, out) {  // inside by the parity of x-crossings per (y, z) column
  const [nx, ny, nz] = d.n, h = d.h, cols = new Map(), e = 1e-3 * h;
  for (const [a, b, c] of tris) {
    const det = (b[1] - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (b[2] - a[2]);
    if (Math.abs(det) < 1e-18) continue;
    const j0 = Math.max(0, Math.ceil((Math.min(a[1], b[1], c[1]) - d.lo[1]) / h - 0.5));
    const j1 = Math.min(ny - 1, Math.floor((Math.max(a[1], b[1], c[1]) - d.lo[1]) / h - 0.5));
    const k0 = Math.max(0, Math.ceil((Math.min(a[2], b[2], c[2]) - d.lo[2]) / h - 0.5));
    const k1 = Math.min(nz - 1, Math.floor((Math.max(a[2], b[2], c[2]) - d.lo[2]) / h - 0.5));
    for (let k = k0; k <= k1; k++) for (let j = j0; j <= j1; j++) {
      const py = d.lo[1] + (j + 0.5) * h + e, pz = d.lo[2] + (k + 0.5) * h + 1.7 * e;
      const u = ((py - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (pz - a[2])) / det;
      const w = ((b[1] - a[1]) * (pz - a[2]) - (py - a[1]) * (b[2] - a[2])) / det;
      if (u < 0 || w < 0 || u + w > 1) continue;
      const key = k * ny + j;
      if (!cols.has(key)) cols.set(key, []);
      cols.get(key).push(a[0] + u * (b[0] - a[0]) + w * (c[0] - a[0]));
    }
  }
  for (const [key, xs] of cols) {
    xs.sort((p, q) => p - q);
    for (let s = 0; s + 1 < xs.length; s += 2) {
      const i0 = Math.max(0, Math.ceil((xs[s] - d.lo[0]) / h - 0.5));
      const i1 = Math.min(nx - 1, Math.floor((xs[s + 1] - d.lo[0]) / h - 0.5));
      for (let i = i0; i <= i1; i++) out[key * nx + i] = 1;
    }
  }
}
function lbmDist2(p, [a, b, c]) {  // squared distance from p to triangle abc (Ericson)
  const sub = (u, v) => [u[0] - v[0], u[1] - v[1], u[2] - v[2]];
  const dot = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  const ab = sub(b, a), ac = sub(c, a), ap = sub(p, a), d1 = dot(ab, ap), d2 = dot(ac, ap);
  const at = (s, t) => [a[0] + s * ab[0] + t * ac[0], a[1] + s * ab[1] + t * ac[1],
    a[2] + s * ab[2] + t * ac[2]];
  let q;
  if (d1 <= 0 && d2 <= 0) q = a;
  else {
    const bp = sub(p, b), d3 = dot(ab, bp), d4 = dot(ac, bp);
    const cp = sub(p, c), d5 = dot(ab, cp), d6 = dot(ac, cp);
    const vc = d1 * d4 - d3 * d2, vb = d5 * d2 - d1 * d6, va = d3 * d6 - d5 * d4;
    if (d3 >= 0 && d4 <= d3) q = b;
    else if (vc <= 0 && d1 >= 0 && d3 <= 0) q = at(d1 / (d1 - d3), 0);
    else if (d6 >= 0 && d5 <= d6) q = c;
    else if (vb <= 0 && d2 >= 0 && d6 <= 0) q = at(0, d2 / (d2 - d6));
    else if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) {
      const w = (d4 - d3) / ((d4 - d3) + (d5 - d6)); q = at(1 - w, w);
    } else { const den = 1 / (va + vb + vc); q = at(vb * den, vc * den); }
  }
  const r = sub(p, q); return dot(r, r);
}
function lbmSkin(tris, d, skin, out) {  // cells within skin * h of any triangle
  const [nx, ny, nz] = d.n, h = d.h, r2 = (skin * h) ** 2;
  for (const t of tris) {
    const lo = [0, 1, 2].map(a => Math.min(t[0][a], t[1][a], t[2][a]) - skin * h);
    const hi = [0, 1, 2].map(a => Math.max(t[0][a], t[1][a], t[2][a]) + skin * h);
    const c0 = [0, 1, 2].map(a => Math.max(0, Math.ceil((lo[a] - d.lo[a]) / h - 0.5)));
    const c1 = [nx - 1, ny - 1, nz - 1].map(
      (m, a) => Math.min(m, Math.floor((hi[a] - d.lo[a]) / h - 0.5)));
    for (let k = c0[2]; k <= c1[2]; k++) for (let j = c0[1]; j <= c1[1]; j++)
      for (let i = c0[0]; i <= c1[0]; i++) {
        if (out[(k * ny + j) * nx + i]) continue;
        const p = [d.lo[0] + (i + 0.5) * h, d.lo[1] + (j + 0.5) * h, d.lo[2] + (k + 0.5) * h];
        if (lbmDist2(p, t) <= r2) out[(k * ny + j) * nx + i] = 1;
      }
  }
}
function lbmVoxelize(meshes, d, skin) {  // Uint32Array, 1 = solid
  const out = new Uint32Array(d.n[0] * d.n[1] * d.n[2]);
  for (const m of meshes) {
    const tris = lbmTriangles(m);
    lbmFillParity(tris, d, out);
    lbmSkin(tris, d, skin, out);
  }
  return out;
}
"""
