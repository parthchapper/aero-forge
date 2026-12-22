"""WGSL compute kernels of the viewer's LBM flow view: D3Q19, BGK collision with Smagorinsky
subgrid viscosity, pull streaming into a second buffer, float32.

Boundaries: the x = 0 layer is the velocity inlet (equilibrium at the slider's alpha); every other
face of the box is open (a population that would come from outside is taken from the nearest
cell: zero gradient) with a sponge layer relaxing toward the freestream; solid cells bounce back
(halfway). Cells are indexed (z * ny + y) * nx + x; populations are stored SoA: f[i * n + cell].

Display kernels: `moments` writes (u, rho) per cell, `fields` turns that into two 3D textures
(pressure coefficient, vorticity, speed, solid) and (u / u_in, solid); `advect` moves tracers.
TODO (later phase, not now): a 2:1 nested grid, finer near the drone, with the coarse box feeding
its faces."""

from aeroforge.lbm_lattice import wgsl_lattice

PARAMS = """
struct Params {
  nx: u32, ny: u32, nz: u32, sponge: u32,
  ux: f32, uy: f32, uz: f32, tau0: f32,
  smag: f32, sponge_k: f32, cp_scale: f32, vort_scale: f32,
}
@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var<storage, read> fin: array<f32>;
@group(0) @binding(2) var<storage, read_write> fout: array<f32>;
@group(0) @binding(3) var<storage, read> solid: array<u32>;
@group(0) @binding(5) var<storage, read_write> mac: array<vec4<f32>>;
@group(0) @binding(6) var tex_a: texture_storage_3d<rgba16float, write>;
@group(0) @binding(7) var tex_v: texture_storage_3d<rgba16float, write>;

fn cell(x: i32, y: i32, z: i32) -> u32 {
  return u32((z * i32(P.ny) + y) * i32(P.nx) + x);
}
fn feq(i: u32, rho: f32, u: vec3<f32>) -> f32 {
  let eu = dot(vec3<f32>(E[i]), u);
  return W[i] * rho * (1.0 + 3.0 * eu + 4.5 * eu * eu - 1.5 * dot(u, u));
}
"""

STEP = """
fn sponge_weight(x: i32, y: i32, z: i32) -> f32 {
  let d = min(min(i32(P.nx) - 1 - x, min(y, i32(P.ny) - 1 - y)), min(z, i32(P.nz) - 1 - z));
  if (d >= i32(P.sponge)) { return 0.0; }
  let s = 1.0 - f32(d) / f32(P.sponge);
  return P.sponge_k * s * s;
}

@compute @workgroup_size(4, 4, 4)
fn init(@builtin(global_invocation_id) g: vec3<u32>) {
  if (g.x >= P.nx || g.y >= P.ny || g.z >= P.nz) { return; }
  let c = cell(i32(g.x), i32(g.y), i32(g.z));
  let n = P.nx * P.ny * P.nz;
  for (var i = 0u; i < 19u; i++) {
    fout[i * n + c] = feq(i, 1.0, vec3<f32>(P.ux, P.uy, P.uz));
  }
}

@compute @workgroup_size(4, 4, 4)
fn stream_collide(@builtin(global_invocation_id) g: vec3<u32>) {
  if (g.x >= P.nx || g.y >= P.ny || g.z >= P.nz) { return; }
  let x = i32(g.x); let y = i32(g.y); let z = i32(g.z);
  let c = cell(x, y, z);
  if (solid[c] != 0u) { return; }
  let n = P.nx * P.ny * P.nz;
  let uin = vec3<f32>(P.ux, P.uy, P.uz);
  if (x == 0) {
    for (var i = 0u; i < 19u; i++) { fout[i * n + c] = feq(i, 1.0, uin); }
    return;
  }
  var f: array<f32, 19>;
  for (var i = 0u; i < 19u; i++) {
    let sx = min(x - E[i].x, i32(P.nx) - 1);
    let sy = clamp(y - E[i].y, 0, i32(P.ny) - 1);
    let sz = clamp(z - E[i].z, 0, i32(P.nz) - 1);
    let s = cell(sx, sy, sz);
    if (solid[s] != 0u) { f[i] = fin[OPP[i] * n + c]; } else { f[i] = fin[i * n + s]; }
  }
  var rho = 0.0;
  var m = vec3<f32>(0.0);
  for (var i = 0u; i < 19u; i++) { rho += f[i]; m += f[i] * vec3<f32>(E[i]); }
  let u = m / rho;
  var pd = vec3<f32>(0.0);  // Pi_xx, Pi_yy, Pi_zz of the non-equilibrium part
  var po = vec3<f32>(0.0);  // Pi_xy, Pi_xz, Pi_yz
  for (var i = 0u; i < 19u; i++) {
    let q = f[i] - feq(i, rho, u);
    let e = vec3<f32>(E[i]);
    pd += e * e * q;
    po += vec3<f32>(e.x * e.y, e.x * e.z, e.y * e.z) * q;
  }
  let qn = sqrt(dot(pd, pd) + 2.0 * dot(po, po));
  let tau = 0.5 * (P.tau0 + sqrt(P.tau0 * P.tau0
    + 18.0 * 1.41421356 * P.smag * P.smag * qn / rho));
  let sw = sponge_weight(x, y, z);
  for (var i = 0u; i < 19u; i++) {
    var fo = f[i] - (f[i] - feq(i, rho, u)) / tau;
    if (sw > 0.0) { fo = mix(fo, feq(i, 1.0, uin), sw); }
    fout[i * n + c] = fo;
  }
}
"""

FIELDS = """
@compute @workgroup_size(4, 4, 4)
fn moments(@builtin(global_invocation_id) g: vec3<u32>) {
  if (g.x >= P.nx || g.y >= P.ny || g.z >= P.nz) { return; }
  let c = cell(i32(g.x), i32(g.y), i32(g.z));
  let n = P.nx * P.ny * P.nz;
  if (solid[c] != 0u) { mac[c] = vec4<f32>(0.0, 0.0, 0.0, 1.0); return; }
  var rho = 0.0;
  var m = vec3<f32>(0.0);
  for (var i = 0u; i < 19u; i++) {
    let f = fin[i * n + c];
    rho += f; m += f * vec3<f32>(E[i]);
  }
  mac[c] = vec4<f32>(m / rho, rho);
}

fn vel_at(x: i32, y: i32, z: i32) -> vec3<f32> {
  let p = vec3<i32>(clamp(x, 0, i32(P.nx) - 1), clamp(y, 0, i32(P.ny) - 1),
    clamp(z, 0, i32(P.nz) - 1));
  return mac[cell(p.x, p.y, p.z)].xyz;
}

@compute @workgroup_size(4, 4, 4)
fn fields(@builtin(global_invocation_id) g: vec3<u32>) {
  if (g.x >= P.nx || g.y >= P.ny || g.z >= P.nz) { return; }
  let x = i32(g.x); let y = i32(g.y); let z = i32(g.z);
  let c = cell(x, y, z);
  let uin = length(vec3<f32>(P.ux, P.uy, P.uz));
  let s = f32(solid[c] != 0u);
  let a = mac[c];
  let dvx = vel_at(x + 1, y, z) - vel_at(x - 1, y, z);
  let dvy = vel_at(x, y + 1, z) - vel_at(x, y - 1, z);
  let dvz = vel_at(x, y, z + 1) - vel_at(x, y, z - 1);
  let w = 0.5 * vec3<f32>(dvy.z - dvz.y, dvz.x - dvx.z, dvx.y - dvy.x);
  let cp = (a.w - 1.0) * P.cp_scale * (1.0 - s);
  let p = vec3<i32>(x, y, z);
  textureStore(tex_a, p, vec4<f32>(cp, length(w) * P.vort_scale * (1.0 - s),
    length(a.xyz) / uin, s));
  textureStore(tex_v, p, vec4<f32>(a.xyz / uin, s));
}
"""

TRACERS = """
struct Tr { dt: f32, frame: u32, max_age: f32, pad: f32, box: vec4<f32> }
@group(0) @binding(8) var<storage, read_write> pts: array<vec4<f32>>;
@group(0) @binding(9) var tex_vs: texture_3d<f32>;
@group(0) @binding(10) var samp: sampler;
@group(0) @binding(11) var<uniform> TR: Tr;

fn pcg(v: u32) -> u32 {
  let s = v * 747796405u + 2891336453u;
  let w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
  return (w >> 22u) ^ w;
}
fn rnd(v: u32) -> f32 { return f32(pcg(v)) / 4294967295.0; }

@compute @workgroup_size(64)
fn advect(@builtin(global_invocation_id) g: vec3<u32>) {
  if (g.x >= arrayLength(&pts)) { return; }
  let dims = vec3<f32>(f32(P.nx), f32(P.ny), f32(P.nz));
  var p = pts[g.x];
  let v = textureSampleLevel(tex_vs, samp, (p.xyz + 0.5) / dims, 0.0);
  let inside = all(p.xyz > vec3<f32>(1.0)) && all(p.xyz < dims - 2.0);
  if (!inside || v.w > 0.5 || p.w > TR.max_age) {
    let k = g.x * 4u + TR.frame * 9781u;
    p = vec4<f32>(2.0, mix(TR.box.x, TR.box.y, rnd(k + 1u)),
      mix(TR.box.z, TR.box.w, rnd(k + 2u)), 0.0);
    if (TR.frame == 0u) {
      p.x = mix(2.0, dims.x - 3.0, rnd(k + 3u));
      p.w = rnd(k + 4u) * TR.max_age;
    }
  } else {
    let mid = textureSampleLevel(tex_vs, samp, (p.xyz + 0.5 * v.xyz * TR.dt + 0.5) / dims, 0.0);
    p = vec4<f32>(p.xyz + mid.xyz * TR.dt, p.w + 1.0);
  }
  pts[g.x] = p;
}
"""


def solver_wgsl() -> str:
    """The whole compute module: lattice tables, params and bindings, kernels."""
    return wgsl_lattice() + PARAMS + STEP + FIELDS + TRACERS
