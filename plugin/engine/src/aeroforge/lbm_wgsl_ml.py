"""WGSL kernels of the multi-level LBM (see lbm_js_levels for the layout and lbm_js_ml_cpu for the
scheme they mirror). Every level has its own buffers: populations `f[i * n + c]` over the compact
cells, `lmap` (box index -> compact index | solid << 31), `lcoord` (compact index -> box-local
x | y << 10 | z << 20 | solid << 31). Kernels run over the compact cell list (a 2D dispatch of
64-thread groups), so absent cells cost nothing.

Bindings (an entry point only uses some): 0 this level `L`, 1 the other level `C` (the coarser
one for `fill_ring` and `restrict`, the finer one for `fields`), 3 `fin`, 4 `fout`, 5 `lmap`,
6 `lcoord`, 7 `cin` and 8 `cout` (coarser level's populations at the start and end of its step),
9 `cmap`, 10 `ccoord`, 11 `rest` (compact cells rebuilt from their children), 12 `mac` (velocity
and density per cell), 13 and 14 the display textures."""

from aeroforge.lbm_lattice import wgsl_lattice

LEVEL = """
const NONE: u32 = 0xFFFFFFFFu;
struct Lv {
  lo: vec4<i32>, dims: vec4<i32>, nc: vec4<i32>,
  u: vec4<f32>,      // inlet velocity, sponge strength
  cnt: vec4<u32>,    // cells, interior cells, is coarsest, sponge cells
  par: vec4<f32>,    // tau0, smagorinsky, closed box, time weight of the coarse state
  cpl: vec4<f32>,    // coarse -> fine factor, fine -> coarse factor, cp scale, vorticity scale
  flg: vec4<u32>,    // solid when any finer child is, cells rebuilt from children
}
@group(0) @binding(0) var<uniform> L: Lv;
@group(0) @binding(1) var<uniform> C: Lv;
@group(0) @binding(3) var<storage, read> fin: array<f32>;
@group(0) @binding(4) var<storage, read_write> fout: array<f32>;
@group(0) @binding(5) var<storage, read> lmap: array<u32>;
@group(0) @binding(6) var<storage, read> lcoord: array<u32>;
@group(0) @binding(7) var<storage, read> cin: array<f32>;
@group(0) @binding(8) var<storage, read_write> cout: array<f32>;
@group(0) @binding(9) var<storage, read> cmap: array<u32>;
@group(0) @binding(10) var<storage, read> ccoord: array<u32>;
@group(0) @binding(11) var<storage, read> rest: array<u32>;
@group(0) @binding(12) var<storage, read_write> mac: array<vec4<f32>>;
@group(0) @binding(13) var tex_a: texture_storage_3d<rgba16float, write>;
@group(0) @binding(14) var tex_v: texture_storage_3d<rgba16float, write>;

fn gid(g: vec3<u32>, nw: vec3<u32>) -> u32 { return g.x + g.y * nw.x * 64u; }
fn local(co: u32) -> vec3<i32> {
  return vec3<i32>(i32(co & 1023u), i32((co >> 10u) & 1023u), i32((co >> 20u) & 1023u));
}
fn look_l(p: vec3<i32>) -> u32 {
  let q = p - L.lo.xyz;
  if (any(q < vec3<i32>(0)) || any(q >= L.dims.xyz)) { return NONE; }
  return lmap[u32((q.z * L.dims.y + q.y) * L.dims.x + q.x)];
}
fn look_c(p: vec3<i32>) -> u32 {
  let q = p - C.lo.xyz;
  if (any(q < vec3<i32>(0)) || any(q >= C.dims.xyz)) { return NONE; }
  return cmap[u32((q.z * C.dims.y + q.y) * C.dims.x + q.x)];
}
fn feq(i: u32, rho: f32, u: vec3<f32>) -> f32 {
  let eu = dot(vec3<f32>(E[i]), u);
  return W[i] * rho * (1.0 + 3.0 * eu + 4.5 * eu * eu - 1.5 * dot(u, u));
}
"""

STEP = """
@compute @workgroup_size(64)
fn init(@builtin(global_invocation_id) g: vec3<u32>, @builtin(num_workgroups) nw: vec3<u32>) {
  let c = gid(g, nw);
  if (c >= L.cnt.x) { return; }
  for (var i = 0u; i < 19u; i++) { fout[i * L.cnt.x + c] = feq(i, 1.0, L.u.xyz); }
}

fn sponge_weight(p: vec3<i32>) -> f32 {
  let nc = L.nc.xyz;
  let d = min(min(nc.x - 1 - p.x, min(p.y, nc.y - 1 - p.y)), min(p.z, nc.z - 1 - p.z));
  if (d >= i32(L.cnt.w)) { return 0.0; }
  let s = 1.0 - f32(d) / f32(L.cnt.w);
  return L.u.w * s * s;
}

fn collide(c: u32, p: vec3<i32>, f: ptr<function, array<f32, 19>>) {
  var rho = 0.0;
  var m = vec3<f32>(0.0);
  for (var i = 0u; i < 19u; i++) { rho += (*f)[i]; m += (*f)[i] * vec3<f32>(E[i]); }
  let u = m / rho;
  var pd = vec3<f32>(0.0);
  var po = vec3<f32>(0.0);
  for (var i = 0u; i < 19u; i++) {
    let q = (*f)[i] - feq(i, rho, u);
    let e = vec3<f32>(E[i]);
    pd += e * e * q;
    po += vec3<f32>(e.x * e.y, e.x * e.z, e.y * e.z) * q;
  }
  let qn = sqrt(dot(pd, pd) + 2.0 * dot(po, po));
  let t0 = L.par.x;
  let tau = 0.5 * (t0 + sqrt(t0 * t0 + 18.0 * 1.41421356 * L.par.y * L.par.y * qn / rho));
  var sw = 0.0;
  if (L.cnt.z != 0u && L.par.z == 0.0) { sw = sponge_weight(p); }
  let tr = (pd.x + pd.y + pd.z) / 3.0;
  for (var i = 0u; i < 19u; i++) {
    let e = vec3<f32>(E[i]);
    // regularised (flag): the non-equilibrium part is rebuilt from its second moment only
    var neq = (*f)[i] - feq(i, rho, u);
    if (L.flg.z != 0u) {
      neq = 4.5 * W[i] * (dot(e * e, pd) + 2.0 * (e.x * e.y * po.x + e.x * e.z * po.y
        + e.y * e.z * po.z) - tr);
    }
    var fo = feq(i, rho, u) + (1.0 - 1.0 / tau) * neq;
    if (sw > 0.0) { fo = mix(fo, feq(i, 1.0, L.u.xyz), sw); }
    fout[i * L.cnt.x + c] = fo;
  }
}

@compute @workgroup_size(64)
fn stream_collide(@builtin(global_invocation_id) g: vec3<u32>,
    @builtin(num_workgroups) nw: vec3<u32>) {
  let c = gid(g, nw);
  if (c >= L.cnt.y) { return; }
  let co = lcoord[c];
  if ((co >> 31u) != 0u) { return; }
  let p = local(co) + L.lo.xyz;
  let n = L.cnt.x;
  let top = L.cnt.z != 0u;
  if (top && L.par.z == 0.0 && p.x == 0) {
    for (var i = 0u; i < 19u; i++) { fout[i * n + c] = feq(i, 1.0, L.u.xyz); }
    return;
  }
  var f: array<f32, 19>;
  for (var i = 0u; i < 19u; i++) {
    var q = p - E[i];
    var out = false;
    if (top) {
      let cl = clamp(q, vec3<i32>(0), L.dims.xyz - 1);
      out = any(cl != q);
      q = cl;
    }
    let m = look_l(q);
    if ((L.par.z != 0.0 && out) || m == NONE || (m >> 31u) != 0u) {
      f[i] = fin[OPP[i] * n + c];
    } else {
      f[i] = fin[i * n + (m & 0x7FFFFFFFu)];
    }
  }
  collide(c, p, &f);
}
"""

COUPLE = """
@compute @workgroup_size(64)
fn fill_ring(@builtin(global_invocation_id) g: vec3<u32>, @builtin(num_workgroups) nw: vec3<u32>) {
  let id = gid(g, nw);
  if (id >= L.cnt.x - L.cnt.y) { return; }
  let c = L.cnt.y + id;
  let p = local(lcoord[c]) + L.lo.xyz;
  let X = (vec3<f32>(p) + 0.5) * 0.5 - 0.5;
  let i0 = vec3<i32>(floor(X));
  let fr = X - floor(X);
  let nco = C.cnt.x;
  var acc: array<f32, 19>;
  var pp: array<f32, 19>;
  var rho = 0.0;
  var um = vec3<f32>(0.0);
  var wsum = 0.0;
  for (var s = 0; s < 8; s++) {
    let a = vec3<i32>(s & 1, (s >> 1) & 1, (s >> 2) & 1);
    let wv = select(1.0 - fr, fr, a == vec3<i32>(1));
    let wt = wv.x * wv.y * wv.z;
    let m = look_c(i0 + a);
    if (m == NONE || (m >> 31u) != 0u) { continue; }
    wsum += wt;
    let idx = m & 0x7FFFFFFFu;
    var r = 0.0;
    var mm = vec3<f32>(0.0);
    for (var i = 0u; i < 19u; i++) {
      pp[i] = mix(cin[i * nco + idx], cout[i * nco + idx], L.par.w);
      r += pp[i]; mm += pp[i] * vec3<f32>(E[i]);
    }
    let uu = mm / r;
    rho += wt * r; um += wt * uu;
    for (var i = 0u; i < 19u; i++) { acc[i] += wt * (pp[i] - feq(i, r, uu)); }
  }
  // a ring cell at the edge of the box has fewer coarse neighbours: renormalise the weights
  let iw = 1.0 / max(wsum, 1e-6);
  for (var i = 0u; i < 19u; i++) {
    fout[i * L.cnt.x + c] = feq(i, rho * iw, um * iw) + L.cpl.x * acc[i] * iw;
  }
}

@compute @workgroup_size(64)
fn restrict_children(@builtin(global_invocation_id) g: vec3<u32>,
    @builtin(num_workgroups) nw: vec3<u32>) {
  let r = gid(g, nw);
  if (r >= C.flg.y) { return; }
  let c = rest[r];
  let pc = local(ccoord[c]) + C.lo.xyz;
  let nf = L.cnt.x;
  var acc: array<f32, 19>;
  for (var s = 0; s < 8; s++) {
    let a = vec3<i32>(s & 1, (s >> 1) & 1, s >> 2);
    let m = look_l(2 * pc + a);
    let idx = m & 0x7FFFFFFFu;
    var rho = 0.0;
    var mm = vec3<f32>(0.0);
    for (var i = 0u; i < 19u; i++) {
      let q = fin[i * nf + idx];
      rho += q; mm += q * vec3<f32>(E[i]);
    }
    let u = mm / rho;
    for (var i = 0u; i < 19u; i++) {
      let e = feq(i, rho, u);
      acc[i] += (e + L.cpl.y * (fin[i * nf + idx] - e)) * 0.125;
    }
  }
  for (var i = 0u; i < 19u; i++) { cout[i * C.cnt.x + c] = acc[i]; }
}
"""

FIELDS = """
@compute @workgroup_size(64)
fn moments(@builtin(global_invocation_id) g: vec3<u32>, @builtin(num_workgroups) nw: vec3<u32>) {
  let c = gid(g, nw);
  if (c >= L.cnt.x) { return; }
  if ((lcoord[c] >> 31u) != 0u) { mac[c] = vec4<f32>(0.0, 0.0, 0.0, 1.0); return; }
  var rho = 0.0;
  var m = vec3<f32>(0.0);
  for (var i = 0u; i < 19u; i++) {
    let q = fin[i * L.cnt.x + c];
    rho += q; m += q * vec3<f32>(E[i]);
  }
  mac[c] = vec4<f32>(m / rho, rho);
}

fn vel_at(p: vec3<i32>, own: vec3<f32>) -> vec3<f32> {
  let m = look_l(p);
  if (m == NONE) { return own; }
  return mac[m & 0x7FFFFFFFu].xyz;
}

fn child_solid(p: vec3<i32>) -> bool {
  for (var s = 0; s < 8; s++) {
    let m = look_c(2 * p + vec3<i32>(s & 1, (s >> 1) & 1, s >> 2));
    if (m != NONE && (m >> 31u) != 0u) { return true; }
  }
  return false;
}

// display texels (box-local): (Cp, vorticity c / U, speed / U, state), (u / U, state);
// state 0 = no cell here, 1 = fluid, 2 = solid
@compute @workgroup_size(64)
fn fields(@builtin(global_invocation_id) g: vec3<u32>, @builtin(num_workgroups) nw: vec3<u32>) {
  let c = gid(g, nw);
  if (c >= L.cnt.x) { return; }
  let co = lcoord[c];
  let q = local(co);
  let p = q + L.lo.xyz;
  let uin = length(L.u.xyz);
  var solid = (co >> 31u) != 0u;
  if (L.flg.x != 0u && !solid) { solid = child_solid(p); }
  let a = mac[c];
  let ex = vec3<i32>(1, 0, 0);
  let ey = vec3<i32>(0, 1, 0);
  let ez = vec3<i32>(0, 0, 1);
  let dvx = vel_at(p + ex, a.xyz) - vel_at(p - ex, a.xyz);
  let dvy = vel_at(p + ey, a.xyz) - vel_at(p - ey, a.xyz);
  let dvz = vel_at(p + ez, a.xyz) - vel_at(p - ez, a.xyz);
  let w = 0.5 * vec3<f32>(dvy.z - dvz.y, dvz.x - dvx.z, dvx.y - dvy.x);
  let state = select(1.0, 2.0, solid);
  let cp = select((a.w - 1.0) * L.cpl.z, 0.0, solid);
  let vo = select(length(w) * L.cpl.w, 0.0, solid);
  textureStore(tex_a, q, vec4<f32>(cp, vo, length(a.xyz) / uin, state));
  textureStore(tex_v, q, vec4<f32>(a.xyz / uin, state));
}
"""


def ml_wgsl() -> str:
    """The whole compute module: lattice tables, level struct and bindings, kernels."""
    return wgsl_lattice() + LEVEL + STEP + COUPLE + FIELDS
