"""JS of the LBM flow view that plans the multi-level grid for one angle of attack (Node-testable).

The lattice is wind-aligned: the geometry is rotated by -alpha, so the inlet is plain +x and the
flow along the zone. The finest level covers the *zone*: the airplane's frontal silhouette
(projected on the plane normal to the wind), grown by `buffer_m`, extruded from `zone_ahead_chords`
upstream of the nose to `zone_behind_spans` downstream of the trailing edge, plus a tube around
each wing and tail tip that runs on downstream. Planning estimates cells, memory and the time to
settle per candidate fine cell, and takes the finest one inside the budget (never coarser than
t / min_cells_thickness)."""

ZONE_JS = r"""
function lbmAlign(meshes, alphaDeg) {  // wind along +x, z up; the airplane's own frame is rotated
  const a = alphaDeg * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a);
  return meshes.map(m => {
    const p = new Float32Array(m.pos.length);
    for (let i = 0; i < p.length; i += 3) {
      const x = m.pos[i], y = m.pos[i + 1], z = m.pos[i + 2];
      p[i] = x * ca + z * sa; p[i + 1] = y; p[i + 2] = -x * sa + z * ca;
    }
    return {pos: p, idx: m.idx, name: m.name};
  });
}

// the silhouette on the (y, z) plane: org = [y0, z0], cell ps, dims = [w, h]; sheets seen edge-on
// still mark their cells
function lbmRaster(meshes, org, ps, dims) {
  const [w, h] = dims, mask = new Uint8Array(w * h);
  for (const m of meshes) for (const t of lbmTriangles(m)) {
    const P = t.map(v => [(v[1] - org[0]) / ps, (v[2] - org[1]) / ps]);
    const [a, b, c] = P, det = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
    const i0 = Math.max(0, Math.floor(Math.min(a[0], b[0], c[0]) - 0.5));
    const i1 = Math.min(w - 1, Math.ceil(Math.max(a[0], b[0], c[0]) + 0.5));
    const j0 = Math.max(0, Math.floor(Math.min(a[1], b[1], c[1]) - 0.5));
    const j1 = Math.min(h - 1, Math.ceil(Math.max(a[1], b[1], c[1]) + 0.5));
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
      if (Math.abs(det) < 1e-9) { mask[j * w + i] = 1; continue; }
      const u = ((i + 0.5 - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (j + 0.5 - a[1])) / det;
      const v = ((b[0] - a[0]) * (j + 0.5 - a[1]) - (i + 0.5 - a[0]) * (b[1] - a[1])) / det;
      if (u >= -0.4 && v >= -0.4 && u + v <= 1.4) mask[j * w + i] = 1;
    }
  }
  return mask;
}

function lbmDistance(mask, w, h) {  // chamfer distance to the mask, in cells
  const D = new Float32Array(w * h);
  for (let k = 0; k < w * h; k++) D[k] = mask[k] ? 0 : 1e9;
  const r2 = Math.SQRT2;
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
    const k = j * w + i; let v = D[k];
    if (i > 0) v = Math.min(v, D[k - 1] + 1);
    if (j > 0) v = Math.min(v, D[k - w] + 1);
    if (i > 0 && j > 0) v = Math.min(v, D[k - w - 1] + r2);
    if (i < w - 1 && j > 0) v = Math.min(v, D[k - w + 1] + r2);
    D[k] = v;
  }
  for (let j = h - 1; j >= 0; j--) for (let i = w - 1; i >= 0; i--) {
    const k = j * w + i; let v = D[k];
    if (i < w - 1) v = Math.min(v, D[k + 1] + 1);
    if (j < h - 1) v = Math.min(v, D[k + w] + 1);
    if (i < w - 1 && j < h - 1) v = Math.min(v, D[k + w + 1] + r2);
    if (i > 0 && j < h - 1) v = Math.min(v, D[k + w - 1] + r2);
    D[k] = v;
  }
  return D;
}

// the wing and tail tips: the extreme y points of every lifting surface and the top of a fin
function lbmTips(rot, span) {
  const tips = [];
  for (const m of rot) {
    if (m.name && !/^surface/.test(m.name)) continue;
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9], P = m.pos;
    for (let i = 0; i < P.length; i += 3) for (let a = 0; a < 3; a++) {
      lo[a] = Math.min(lo[a], P[i + a]); hi[a] = Math.max(hi[a], P[i + a]);
    }
    const ext = [0, 1, 2].map(a => hi[a] - lo[a]);
    if (ext[1] < 0.05 * span && ext[2] < 0.05 * span) continue;
    let ends = ext[1] >= ext[2] ? [[1, lo[1]], [1, hi[1]]] : [[2, hi[2]]];
    if (ext[1] >= ext[2] && Math.min(Math.abs(lo[1]), Math.abs(hi[1])) < 0.1 * span)  // half wing
      ends = [ends.reduce((a, b) => (Math.abs(b[1]) > Math.abs(a[1]) ? b : a))];
    for (const [ax, v] of ends) {
      let x0 = 1e9, x1 = -1e9, y = 0, z = 0, n = 0;
      for (let i = 0; i < P.length; i += 3) if (Math.abs(P[i + ax] - v) < 0.04 * ext[ax]) {
        x0 = Math.min(x0, P[i]); x1 = Math.max(x1, P[i]); y += P[i + 1]; z += P[i + 2]; n++;
      }
      if (n) tips.push({x0, x1, y: ax === 1 ? v : y / n, z: ax === 2 ? v : z / n, chord: x1 - x0});
    }
  }
  return tips;
}
"""

PLAN_JS = r"""
// cross-section area of the silhouette grown by r metres (mask on a grid of ps metres)
function lbmGrownArea(D, ps, r) {
  let c = 0; const rp = r / ps;
  for (let k = 0; k < D.length; k++) if (D[k] <= rp) c++;
  return c * ps * ps;
}

// cells per level, bytes and settle minutes for fine cell hf; S = {D, ps} from the raster
function lbmEstimate(S, g, hf, cfg) {
  const L = cfg.levels, nt = cfg.nt, rows = [];
  let covered = 0, cells = 0, work = 0;
  for (let k = 0; k < L; k++) {
    const h = hf * 2 ** k; let grow = cfg.buffer_m;
    for (let j = 1; j <= k; j++) grow += nt * hf * 2 ** j;
    const full = k === L - 1;
    const len = Math.min(g.zoneLen + 2 * (grow - cfg.buffer_m), g.box[0]);
    const vol = full ? g.box[0] * g.box[1] * g.box[2] : lbmGrownArea(S.D, S.ps, grow) * len
      + g.tips * Math.PI * (cfg.tip_r + grow) ** 2 * g.tubeLen;
    const own = Math.max(0, vol - covered); covered = Math.max(covered, vol);
    const n = own / h ** 3; cells += n; work += n / 2 ** k;
    rows.push({k, h, cells: Math.round(n)});
  }
  const bytes = cells * cfg.bytes_per_cell, uin = cfg.u_in;
  const fineSteps = cfg.passes * g.passLen / (uin * hf);
  const minutes = fineSteps * work / (cfg.mlups * 1e6) / 60;
  return {rows, cells, bytes, fineSteps, passLen: g.passLen, minutes,
    level0Bytes: rows[0].cells * 76};
}

// the finest hf from t / target_cells up to t / min_cells that fits the budget
function lbmPlanFine(S, g, cfg) {
  const t = cfg.t_min, lo = t / cfg.target_cells, hi = t / cfg.min_cells;
  let hf = lo, est = null;
  for (;;) {
    est = lbmEstimate(S, g, hf, cfg);
    const ok = est.bytes <= cfg.mem_bytes && est.level0Bytes <= cfg.buf_bytes
      && est.minutes <= cfg.max_minutes;
    if (ok || hf >= hi * 0.9999) return {hf, est, ok, target: lo};
    hf = Math.min(hi, hf * 1.04);
  }
}
"""

BUILD_JS = r"""
// the plan for one alpha: box in the wind frame, fine cell, estimates; cfg: constants + limits
function lbmPlan(rot, cfg, hForce) {
  const bb = lbmBounds(rot), span = bb.hi[1] - bb.lo[1], cRef = cfg.c_ref;
  const lo = [bb.lo[0] - cfg.ahead_chords * cRef, bb.lo[1] - cfg.side_spans * span,
    bb.lo[2] - cfg.side_spans * span];
  const box = [bb.hi[0] + cfg.behind_spans * span - lo[0], span * (1 + 2 * cfg.side_spans),
    bb.hi[2] - bb.lo[2] + 2 * cfg.side_spans * span];
  const ps = cfg.est_ps, dims = [Math.ceil(box[1] / ps), Math.ceil(box[2] / ps)];
  const D = lbmDistance(lbmRaster(rot, [lo[1], lo[2]], ps, dims), dims[0], dims[1]);
  const tips = lbmTips(rot, span);
  const tipChord = tips.reduce((s, t) => s + t.chord, 0) / Math.max(1, tips.length);
  const tubeLen = (cfg.tube_behind_spans - cfg.zone_behind_spans) * span;
  const g = {box, tips: tips.length, tubeLen,
    zoneLen: bb.hi[0] - bb.lo[0] + cfg.zone_ahead_chords * cRef + cfg.zone_behind_spans * span,
    passLen: bb.hi[0] - bb.lo[0] + span};
  const c2 = {...cfg, tip_r: cfg.tip_chord_frac * tipChord};
  const pick = hForce ? {hf: hForce, est: lbmEstimate({D, ps}, g, hForce, c2), ok: true,
    target: hForce} : lbmPlanFine({D, ps}, g, c2);
  const hc = pick.hf * 2 ** (cfg.levels - 1);
  return {hf: pick.hf, hc, hMax: cfg.t_min / cfg.min_cells, L: cfg.levels, lo, bb, span, tips,
    tipChord, ok: pick.ok,
    target: pick.target, est: pick.est, nc: box.map(l => Math.ceil(l / hc)),
    fits: pick.est.bytes <= cfg.mem_bytes, box};
}

// the finest level's zone mask and the solid cells, on the global fine grid of the plan
function lbmZoneBuild(rot, plan, cfg) {
  const hf = plan.hf, n0 = plan.nc.map(v => v * 2 ** (plan.L - 1)), bb = plan.bb, span = plan.span;
  const cell = (v, a) => (v - plan.lo[a]) / hf;
  const sil = lbmRaster(rot, [plan.lo[1], plan.lo[2]], hf, [n0[1], n0[2]]);
  // the buffer plus the ring (2 cells) and 1 more: solid never sits in the ring
  const D = lbmDistance(sil, n0[1], n0[2]), rb = cfg.buffer_m / hf + 3;
  const i0 = Math.floor(cell(bb.lo[0] - cfg.zone_ahead_chords * cfg.c_ref, 0));
  const i1 = Math.ceil(cell(bb.hi[0] + cfg.zone_behind_spans * span, 0));
  const tEnd = Math.ceil(cell(bb.hi[0] + cfg.tube_behind_spans * span, 0));
  const tubes = plan.tips.map(t => ({y: cell(t.y, 1), z: cell(t.z, 2),
    x0: Math.floor(cell(t.x0, 0)),
    r: (cfg.tip_chord_frac * t.chord + cfg.buffer_m) / hf + 3}));
  const inTube = (j, k, T) => (j + 0.5 - T.y) ** 2 + (k + 0.5 - T.z) ** 2 <= T.r * T.r;
  const lo = [i0, n0[1], n0[2]], hi = [tEnd, 0, 0];
  for (let k = 0; k < n0[2]; k++) for (let j = 0; j < n0[1]; j++) {
    if (D[k * n0[1] + j] > rb && !tubes.some(T => inTube(j, k, T))) continue;
    lo[1] = Math.min(lo[1], j); hi[1] = Math.max(hi[1], j + 1);
    lo[2] = Math.min(lo[2], k); hi[2] = Math.max(hi[2], k + 1);
  }
  for (let a = 0; a < 3; a++) { lo[a] -= lo[a] & 1; hi[a] += hi[a] & 1; }
  const dims = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]], mask = new Uint8Array(
    dims[0] * dims[1] * dims[2]);
  for (let k = 0; k < dims[2]; k++) for (let j = 0; j < dims[1]; j++) {
    const gj = j + lo[1], gk = k + lo[2], base = (k * dims[1] + j) * dims[0];
    if (D[gk * n0[1] + gj] <= rb) mask.fill(1, base + i0 - lo[0], base + i1 - lo[0]);
    for (const T of tubes) if (inTube(gj, gk, T))
      mask.fill(1, base + T.x0 - lo[0], base + tEnd - lo[0]);
  }
  const org = [0, 1, 2].map(a => plan.lo[a] + lo[a] * hf);
  const solid = lbmVoxelize(rot, {n: dims, h: hf, lo: org}, cfg.skin_cells);
  return {zone: {lo, dims, mask}, solid, n0};
}
"""

RESOLVE_JS = r"""
// exact size of a built level set: bytes on the GPU, settle minutes, largest population buffer
function lbmExact(B, plan, cfg) {
  let bytes = 0, work = 0;
  B.levels.forEach((l, k) => {
    bytes += l.n * (2 * 76 + 16 + 4) + l.map.length * 4 + (k ? l.map.length * 16 : 0);
    work += l.n / 2 ** k;
  });
  const fineSteps = cfg.passes * plan.est.passLen / (cfg.u_in * plan.hf);
  const minutes = fineSteps * work / (cfg.mlups * 1e6) / 60, l0 = B.levels[0].n * 76;
  return {bytes, minutes, fineSteps, level0Bytes: l0, work,
    ok: bytes <= cfg.mem_bytes && l0 <= cfg.buf_bytes && minutes <= cfg.max_minutes};
}

// plan, build, count, and coarsen the fine cell (up to t / min_cells) until the budget holds
function lbmResolve(rot, cfg, onTry) {
  let plan = lbmPlan(rot, cfg);
  const sp = cfg.sponge_cells;
  for (;;) {
    const zb = lbmZoneBuild(rot, plan, cfg);
    const B = lbmBuild({nc: plan.nc, L: plan.L, zone: zb.zone, solid: zb.solid, nt: cfg.nt,
      marginLo: [3, sp + 3, sp + 3], marginHi: [sp + 3, sp + 3, sp + 3]});
    const ex = lbmExact(B, plan, cfg);
    if (onTry) onTry(plan, ex);
    if (ex.ok || plan.hf >= plan.hMax * 0.9999) return {plan, zb, B, ex};
    plan = lbmPlan(rot, cfg, Math.min(plan.hMax, plan.hf * 1.05));
  }
}
"""


def zone_js() -> str:
    """The zone and planning source (needs the voxeliser's lbmTriangles)."""
    return ZONE_JS + PLAN_JS + BUILD_JS + RESOLVE_JS
