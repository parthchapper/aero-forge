"""Multi-level (2:1 nested) lattice builder of the viewer's LBM flow view, in JS.

Levels 0 (finest) .. L-1 (coarsest) share one origin; level k has cells of h0 * 2^k. The finest
level covers a sparse *zone* (a mask), each coarser level covers that zone plus `nt` transition
cells, rounded to whole parent cells, and the coarsest covers the whole box. Each level stores
only its cells, in a compact order: cells of the interior first, then the *ring* (the children of
the parent cells on the edge of the refined region). Ring cells are not computed: they are filled
from the next coarser level (space and time interpolation, rescaled non-equilibrium part).
Cells whose parent has all 26 neighbours refined are overwritten from their children (restriction).

Per level the builder gives: `lo`, `dims` (its bounding box, in level cells), `map` (box index ->
compact index, bit 31 = solid, 0xFFFFFFFF = absent), `coord` (compact index -> x | y << 10 |
z << 20 in box-local cells, bit 31 = solid), `n`, `nInt`, `rest` (compact indices of the cells
restricted from the finer level) and `Q` (the mask of this level's cells covered by the finer
level, over its box)."""

LEVELS_JS = r"""
const LBM_NONE = 0xFFFFFFFF;

function lbmCoarsen(m) {
  const bx = m.dims[0], by = m.dims[1], bz = m.dims[2], qx = bx >> 1, qy = by >> 1, qz = bz >> 1;
  const q = new Uint8Array(qx * qy * qz);
  for (let z = 0; z < bz; z++) for (let y = 0; y < by; y++) for (let x = 0; x < bx; x++)
    if (m.mask[(z * by + y) * bx + x]) q[((z >> 1) * qy + (y >> 1)) * qx + (x >> 1)] = 1;
  return {lo: m.lo.map(v => v >> 1), dims: [qx, qy, qz], mask: q};
}

function lbmRefine(q) {
  const bx = q.dims[0] * 2, by = q.dims[1] * 2, bz = q.dims[2] * 2, qx = q.dims[0], qy = q.dims[1];
  const m = new Uint8Array(bx * by * bz);
  for (let z = 0; z < bz; z++) for (let y = 0; y < by; y++) for (let x = 0; x < bx; x++)
    m[(z * by + y) * bx + x] = q.mask[((z >> 1) * qy + (y >> 1)) * qx + (x >> 1)];
  return {lo: q.lo.map(v => v * 2), dims: [bx, by, bz], mask: m};
}

function lbmDilateAxis(a, dims, axis, r) {
  const st = [1, dims[0], dims[0] * dims[1]], len = dims[axis], s = st[axis];
  const o1 = (axis + 1) % 3, o2 = (axis + 2) % 3, out = new Uint8Array(a.length);
  for (let p = 0; p < dims[o1]; p++) for (let q = 0; q < dims[o2]; q++) {
    const base = p * st[o1] + q * st[o2];
    let last = -1e9;
    for (let i = 0; i < len; i++) {
      if (a[base + i * s]) last = i;
      if (i - last <= r) out[base + i * s] = 1;
    }
    last = 1e9;
    for (let i = len - 1; i >= 0; i--) {
      if (a[base + i * s]) last = i;
      if (last - i <= r) out[base + i * s] = 1;
    }
  }
  return out;
}

// q grown by r cells in every direction, clipped to [limLo, limHi) (even numbers) per axis
function lbmGrow(q, r, limLo, limHi) {
  const lo = [], hi = [];
  for (let a = 0; a < 3; a++) {
    lo.push(Math.max(limLo[a], q.lo[a] - r - ((q.lo[a] - r) & 1)));
    hi.push(Math.min(limHi[a], q.lo[a] + q.dims[a] + r + ((q.lo[a] + q.dims[a] + r) & 1)));
  }
  const dims = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
  let m = new Uint8Array(dims[0] * dims[1] * dims[2]);
  for (let z = 0; z < q.dims[2]; z++) for (let y = 0; y < q.dims[1]; y++)
    for (let x = 0; x < q.dims[0]; x++) {
      if (!q.mask[(z * q.dims[1] + y) * q.dims[0] + x]) continue;
      const g = [x + q.lo[0] - lo[0], y + q.lo[1] - lo[1], z + q.lo[2] - lo[2]];
      if (g[0] >= 0 && g[1] >= 0 && g[2] >= 0 && g[0] < dims[0] && g[1] < dims[1]
        && g[2] < dims[2]) m[(g[2] * dims[1] + g[1]) * dims[0] + g[0]] = 1;
    }
  for (let a = 0; a < 3; a++) m = lbmDilateAxis(m, dims, a, r);
  return {lo, dims, mask: m};
}

// 0 = absent, 1 = on the edge of the refined region, 2 = deep inside it
function lbmEdges(q) {
  const [bx, by, bz] = q.dims, e = new Uint8Array(q.mask.length);
  for (let z = 0; z < bz; z++) for (let y = 0; y < by; y++) for (let x = 0; x < bx; x++) {
    const c = (z * by + y) * bx + x;
    if (!q.mask[c]) continue;
    let inner = 2;
    for (let k = 0; k < 27 && inner === 2; k++) {
      const xx = x + (k % 3) - 1, yy = y + (((k / 3) | 0) % 3) - 1, zz = z + ((k / 9) | 0) - 1;
      const inside = xx >= 0 && yy >= 0 && zz >= 0 && xx < bx && yy < by && zz < bz;
      if (!inside || !q.mask[(zz * by + yy) * bx + xx]) inner = 1;
    }
    e[c] = inner;
  }
  return e;
}
"""

COMPACT_JS = r"""
// Compact one level: R (region mask over its box), ring flags per cell, optional solid mask.
function lbmCompact(R, ring, solid) {
  const [bx, by, bz] = R.dims, nb = bx * by * bz, map = new Uint32Array(nb).fill(LBM_NONE);
  let nInt = 0, n = 0;
  for (let c = 0; c < nb; c++) if (R.mask[c]) { n++; if (!ring || !ring[c]) nInt++; }
  const coord = new Uint32Array(n);
  let a = 0, b = nInt;
  for (let z = 0; z < bz; z++) for (let y = 0; y < by; y++) for (let x = 0; x < bx; x++) {
    const c = (z * by + y) * bx + x;
    if (!R.mask[c]) continue;
    const id = ring && ring[c] ? b++ : a++, sol = solid && solid[c] ? 1 : 0;
    map[c] = (id | (sol << 31)) >>> 0;
    coord[id] = (x | (y << 10) | (z << 20) | (sol << 31)) >>> 0;
  }
  return {lo: R.lo, dims: R.dims, map, coord, n, nInt};
}

function lbmRingFlags(R, e) {      // children of edge parents (e over the parent box)
  const [bx, by, bz] = R.dims, qx = bx >> 1, qy = by >> 1, ring = new Uint8Array(R.mask.length);
  for (let z = 0; z < bz; z++) for (let y = 0; y < by; y++) for (let x = 0; x < bx; x++)
    ring[(z * by + y) * bx + x] = e[((z >> 1) * qy + (y >> 1)) * qx + (x >> 1)] === 1 ? 1 : 0;
  return ring;
}

// restriction list: compact indices (in the coarser level) of the cells deep inside the refined
// region, whose value is rebuilt from their eight children
function lbmRestList(coarse, q, e) {
  const [qx, qy, qz] = q.dims, out = [];
  for (let z = 0; z < qz; z++) for (let y = 0; y < qy; y++) for (let x = 0; x < qx; x++) {
    if (e[(z * qy + y) * qx + x] !== 2) continue;
    const gx = x + q.lo[0] - coarse.lo[0], gy = y + q.lo[1] - coarse.lo[1];
    const gz = z + q.lo[2] - coarse.lo[2];
    out.push(coarse.map[(gz * coarse.dims[1] + gy) * coarse.dims[0] + gx] & 0x7FFFFFFF);
  }
  return Uint32Array.from(out);
}
"""

BUILD_JS = r"""
// spec: {nc: coarsest box cells [3], L: levels, zone: {lo, dims, mask} on the finest grid (even
// lo and dims), solid: Uint8Array over the zone box, nt: transition cells, marginLo / marginHi:
// per-axis coarsest cells kept free of refinement at the box walls (margin: the same on all)}
function lbmBuild(spec) {
  const L = spec.L, nc = spec.nc, nt = spec.nt;
  const mLo = spec.marginLo || [0, 1, 2].map(() => spec.margin);
  const mHi = spec.marginHi || [0, 1, 2].map(() => spec.margin);
  const regions = [], qs = [], es = [];
  let R = spec.zone;
  for (let k = 0; k < L - 1; k++) {
    const q = lbmCoarsen(R);
    regions.push(lbmRefine(q)); qs.push(q); es.push(lbmEdges(q));
    const sc = 2 ** (L - 2 - k), lim = nc.map(v => v * sc);   // cells of level k + 1
    if (k + 1 === L - 1) {
      R = {lo: [0, 0, 0], dims: nc.slice(), mask: new Uint8Array(nc[0] * nc[1] * nc[2]).fill(1)};
    } else {
      R = lbmGrow(q, nt, mLo.map(v => v * sc), lim.map((v, a) => v - mHi[a] * sc));
    }
  }
  regions.push(R);
  const levels = regions.map((r, k) => {
    for (const d of r.dims) if (d > 1023) throw new Error("level " + k + " box over 1023 cells");
    const ring = k < L - 1 ? lbmRingFlags(r, es[k]) : null;
    return lbmCompact(r, ring, k === 0 ? spec.solid : null);
  });
  for (let k = 0; k < L - 1; k++) {
    levels[k + 1].rest = lbmRestList(levels[k + 1], qs[k], es[k]);
    levels[k + 1].Q = qs[k];
  }
  levels[0].rest = new Uint32Array(0);
  return {L, nc, levels, cellsPerLevel: levels.map(l => l.n)};
}
"""


def levels_js() -> str:
    """The whole builder, ready for Node (exports below) or the page."""
    return LEVELS_JS + COMPACT_JS + BUILD_JS
