"""WGSL render shaders of the multi-level LBM flow view (all in the wind-aligned frame, metres).

The field lives in one 3D texture pair per level 1..3 (level 0, the finest, is only used through
its solid flag): `A` = (pressure coefficient, vorticity c / U, speed / U, state) and `V` = (u / U,
state), state 0 = no cell, 1 = fluid, 2 = solid. A sample takes the finest level that has a cell
at the point (nearest cell: the levels differ by 2x, a blend would smear the interfaces).

`VOLUME` ray-marches pressure as a translucent heat-scale volume and the vorticity-magnitude
isosurface, stops at the airplane (its pixels stay the lit three.js model underneath) and writes
that hit's depth so `SPRITES` (tracers, coloured by speed) hide behind it. `ADVECT` moves the
tracers through the velocity textures and seeds them at the wing and tail tips."""

COMMON = """
struct Tier { org: vec4<f32>, dims: vec4<f32> }  // org.w = cell size; dims.w = 1 when present
struct R {
  inv_proj: mat4x4<f32>, cam: mat4x4<f32>, vp: mat4x4<f32>,
  lo: vec4<f32>, hi: vec4<f32>,
  a: vec4<f32>,  // cp range, opacity, vorticity level, flags (1 pressure, 2 vorticity, 4 slice)
  b: vec4<f32>,  // ray steps, cp floor, slice x, slice range (omega_x c / U at full colour)
  t: array<Tier, 3>,
}
@group(0) @binding(0) var<uniform> V: R;

fn tier_cell(i: i32, p: vec3<f32>) -> vec3<i32> {
  let q = (p - V.t[i].org.xyz) / V.t[i].org.w;
  if (V.t[i].dims.w < 0.5 || any(q < vec3<f32>(0.0)) || any(q >= V.t[i].dims.xyz)) {
    return vec3<i32>(-1);
  }
  return vec3<i32>(q);
}
"""

VOLUME = (
    COMMON
    + """
@group(0) @binding(1) var ta0: texture_3d<f32>;
@group(0) @binding(2) var ta1: texture_3d<f32>;
@group(0) @binding(3) var ta2: texture_3d<f32>;
@group(0) @binding(4) var tv0: texture_3d<f32>;
@group(0) @binding(5) var tv1: texture_3d<f32>;
@group(0) @binding(6) var tv2: texture_3d<f32>;

fn vel(p: vec3<f32>) -> vec4<f32> {  // u / U and state, from the finest tier that has the point
  var c = tier_cell(0, p);
  if (c.x >= 0) { let s = textureLoad(tv0, c, 0); if (s.w > 0.5) { return s; } }
  c = tier_cell(1, p);
  if (c.x >= 0) { let s = textureLoad(tv1, c, 0); if (s.w > 0.5) { return s; } }
  c = tier_cell(2, p);
  if (c.x >= 0) { let s = textureLoad(tv2, c, 0); if (s.w > 0.5) { return s; } }
  return vec4<f32>(0.0);
}

fn tier_h(p: vec3<f32>) -> f32 {
  for (var i = 0; i < 3; i++) {
    let c = tier_cell(i, p);
    if (c.x >= 0) { return V.t[i].org.w; }
  }
  return 0.0;
}

// streamwise vorticity omega_x c / U = (dw/dy - dv/dz) c / U by central differences of one cell
fn omega_x(p: vec3<f32>) -> f32 {
  let h = tier_h(p);
  if (h <= 0.0) { return 0.0; }
  let o = vel(p);
  var yp = vel(p + vec3<f32>(0.0, h, 0.0));
  var ym = vel(p - vec3<f32>(0.0, h, 0.0));
  var zp = vel(p + vec3<f32>(0.0, 0.0, h));
  var zm = vel(p - vec3<f32>(0.0, 0.0, h));
  if (yp.w != 1.0) { yp = o; }
  if (ym.w != 1.0) { ym = o; }
  if (zp.w != 1.0) { zp = o; }
  if (zm.w != 1.0) { zm = o; }
  return ((yp.z - ym.z) - (zp.y - zm.y)) / (2.0 * h) * V.lo.w;
}

fn diverge(v: f32) -> vec3<f32> {  // -1 blue, 0 white, +1 red
  let t = clamp(v, -1.0, 1.0);
  return select(mix(vec3<f32>(1.0), vec3<f32>(0.10, 0.30, 0.90), -t),
    mix(vec3<f32>(1.0), vec3<f32>(0.90, 0.15, 0.10), t), t > 0.0);
}

fn lookup(p: vec3<f32>) -> vec4<f32> {
  var c = tier_cell(0, p);
  if (c.x >= 0) { let s = textureLoad(ta0, c, 0); if (s.w > 0.5) { return s; } }
  c = tier_cell(1, p);
  if (c.x >= 0) { let s = textureLoad(ta1, c, 0); if (s.w > 0.5) { return s; } }
  c = tier_cell(2, p);
  if (c.x >= 0) { let s = textureLoad(ta2, c, 0); if (s.w > 0.5) { return s; } }
  return vec4<f32>(0.0);
}

struct VOut { @builtin(position) pos: vec4<f32>, @location(0) ndc: vec2<f32> }
struct FOut { @location(0) color: vec4<f32>, @builtin(frag_depth) depth: f32 }

@vertex
fn vs(@builtin(vertex_index) i: u32) -> VOut {
  var c = array<vec2<f32>, 3>(vec2<f32>(-1.0, -1.0), vec2<f32>(3.0, -1.0), vec2<f32>(-1.0, 3.0));
  var o: VOut;
  o.pos = vec4<f32>(c[i], 0.0, 1.0);
  o.ndc = c[i];
  return o;
}

fn heat(v: f32) -> vec3<f32> {  // v in [-1, 1]: blue, cyan, grey, yellow, red
  let t = clamp(v * 0.5 + 0.5, 0.0, 1.0);
  let c0 = vec3<f32>(0.05, 0.15, 0.80);
  let c1 = vec3<f32>(0.10, 0.75, 0.90);
  let c2 = vec3<f32>(0.80, 0.80, 0.80);
  let c3 = vec3<f32>(0.98, 0.80, 0.10);
  let c4 = vec3<f32>(0.90, 0.10, 0.05);
  if (t < 0.25) { return mix(c0, c1, t * 4.0); }
  if (t < 0.5) { return mix(c1, c2, (t - 0.25) * 4.0); }
  if (t < 0.75) { return mix(c2, c3, (t - 0.5) * 4.0); }
  return mix(c3, c4, (t - 0.75) * 4.0);
}

fn box_hit(ro: vec3<f32>, rd: vec3<f32>) -> vec2<f32> {
  let inv = 1.0 / rd;
  let a = (V.lo.xyz - ro) * inv;
  let b = (V.hi.xyz - ro) * inv;
  let lo = min(a, b);
  let hi = max(a, b);
  return vec2<f32>(max(max(lo.x, lo.y), max(lo.z, 0.0)), min(min(hi.x, hi.y), hi.z));
}

fn vort_normal(p: vec3<f32>) -> vec3<f32> {
  let e = 0.006;
  let g = vec3<f32>(
    lookup(p + vec3<f32>(e, 0.0, 0.0)).y - lookup(p - vec3<f32>(e, 0.0, 0.0)).y,
    lookup(p + vec3<f32>(0.0, e, 0.0)).y - lookup(p - vec3<f32>(0.0, e, 0.0)).y,
    lookup(p + vec3<f32>(0.0, 0.0, e)).y - lookup(p - vec3<f32>(0.0, 0.0, e)).y);
  return -normalize(g + vec3<f32>(1e-6));
}

fn jitter(p: vec2<f32>) -> f32 {
  return fract(52.9829189 * fract(dot(p, vec2<f32>(0.06711056, 0.00583715))));
}

@fragment
fn fs(fi: VOut) -> FOut {
  var out: FOut;
  out.color = vec4<f32>(0.0);
  out.depth = 1.0;
  let pn = V.inv_proj * vec4<f32>(fi.ndc, 1.0, 1.0);
  let rd = normalize((V.cam * vec4<f32>(pn.xyz / pn.w, 0.0)).xyz);
  let ro = V.cam[3].xyz;
  let hit = box_hit(ro, rd);
  if (hit.y <= hit.x) { return out; }
  let steps = i32(V.b.x);
  let dt = (hit.y - hit.x) / f32(steps);
  let flags = u32(V.a.w);
  var col = vec3<f32>(0.0);
  var alpha = 0.0;
  var prev = -1.0;
  var pp = ro + rd * hit.x;
  let j = jitter(fi.pos.xy);
  for (var k = 0; k < steps; k++) {
    let p = ro + rd * (hit.x + (f32(k) + j) * dt);
    let s = lookup(p);
    if (s.w > 1.5) {
      let clip = V.vp * vec4<f32>(p, 1.0);
      out.depth = clamp(clip.z / clip.w * 0.5 + 0.5, 0.0, 1.0);
      break;
    }
    if ((flags & 4u) != 0u && (pp.x - V.b.z) * (p.x - V.b.z) < 0.0) {
      let w = omega_x(p) / V.b.w;
      let sa = 0.92 * smoothstep(0.03, 0.25, abs(w));
      col += (1.0 - alpha) * sa * diverge(w);
      alpha += (1.0 - alpha) * sa;
    }
    pp = p;
    // the sponge and the inlet are not flow: fade the pressure out towards the box faces
    let dface = min(min(p.x - V.lo.x, V.hi.x - p.x), min(min(p.y - V.lo.y, V.hi.y - p.y),
      min(p.z - V.lo.z, V.hi.z - p.z)));
    let edge = smoothstep(0.0, 1.0, (dface - 2.0 * V.t[2].org.w) / (8.0 * V.t[2].org.w));
    if ((flags & 1u) != 0u) {
      let v = clamp(s.x / V.a.x, -1.0, 1.0) * edge;
      let sa = 1.0 - exp(-V.a.y * smoothstep(V.b.y, 0.9, abs(v)) * dt / 0.02);
      col += (1.0 - alpha) * sa * heat(v);
      alpha += (1.0 - alpha) * sa;
    }
    if ((flags & 2u) != 0u && k > 0 && edge > 0.5 && (prev - V.a.z) * (s.y - V.a.z) < 0.0) {
      let shade = 0.35 + 0.65 * abs(dot(vort_normal(p), rd));
      col += (1.0 - alpha) * 0.75 * shade * vec3<f32>(0.25, 0.90, 0.45);
      alpha += (1.0 - alpha) * 0.75;
    }
    prev = s.y;
    if (alpha > 0.97) { break; }
  }
  out.color = vec4<f32>(col, alpha);
  return out;
}
"""
)

SPRITES = (
    COMMON
    + """
struct Sp { size: vec4<f32> }  // half width, half height (clip units)
@group(0) @binding(1) var<storage, read> pts: array<vec4<f32>>;
@group(0) @binding(2) var<storage, read> spd: array<f32>;
@group(0) @binding(3) var<uniform> SP: Sp;

struct SOut { @builtin(position) pos: vec4<f32>, @location(0) col: vec3<f32>,
  @location(1) uv: vec2<f32> }

fn speed_colour(s: f32) -> vec3<f32> {  // |V| / V_inf: purple, blue, teal, green, yellow
  let t = clamp(s / 1.4, 0.0, 1.0);
  let c0 = vec3<f32>(0.27, 0.00, 0.33);
  let c1 = vec3<f32>(0.23, 0.32, 0.55);
  let c2 = vec3<f32>(0.13, 0.57, 0.55);
  let c3 = vec3<f32>(0.37, 0.79, 0.38);
  let c4 = vec3<f32>(0.99, 0.91, 0.14);
  if (t < 0.25) { return mix(c0, c1, t * 4.0); }
  if (t < 0.5) { return mix(c1, c2, (t - 0.25) * 4.0); }
  if (t < 0.75) { return mix(c2, c3, (t - 0.5) * 4.0); }
  return mix(c3, c4, (t - 0.75) * 4.0);
}

@vertex
fn vs(@builtin(vertex_index) vi: u32, @builtin(instance_index) ii: u32) -> SOut {
  var q = array<vec2<f32>, 6>(vec2<f32>(-1.0, -1.0), vec2<f32>(1.0, -1.0), vec2<f32>(-1.0, 1.0),
    vec2<f32>(-1.0, 1.0), vec2<f32>(1.0, -1.0), vec2<f32>(1.0, 1.0));
  var o: SOut;
  var clip = V.vp * vec4<f32>(pts[ii].xyz, 1.0);
  if (pts[ii].w < 0.0) { clip = vec4<f32>(2.0, 2.0, 2.0, 1.0); }  // not born yet
  o.pos = vec4<f32>(clip.xy + q[vi] * SP.size.xy * clip.w, clip.zw);
  o.col = speed_colour(spd[ii]);
  o.uv = q[vi];
  return o;
}

@fragment
fn fs(i: SOut) -> @location(0) vec4<f32> {
  if (dot(i.uv, i.uv) > 1.0) { discard; }
  return vec4<f32>(i.col * 0.95, 0.95);
}
"""
)

ADVECT = (
    COMMON
    + """
struct Tr {
  a: vec4<f32>,  // step per frame in metres at the free-stream speed, frame, max age, seeds
  c: vec4<f32>,  // inlet y min, y max, z min, z max
  seeds: array<vec4<f32>, 16>,  // tip x, y, z, radius
}
@group(0) @binding(1) var<storage, read_write> pts: array<vec4<f32>>;
@group(0) @binding(2) var<storage, read_write> spd: array<f32>;
@group(0) @binding(3) var<uniform> TR: Tr;
@group(0) @binding(4) var tv0: texture_3d<f32>;
@group(0) @binding(5) var tv1: texture_3d<f32>;
@group(0) @binding(6) var tv2: texture_3d<f32>;

fn pcg(v: u32) -> u32 {
  let s = v * 747796405u + 2891336453u;
  let w = ((s >> ((s >> 28u) + 4u)) ^ s) * 277803737u;
  return (w >> 22u) ^ w;
}
fn rnd(v: u32) -> f32 { return f32(pcg(v)) / 4294967295.0; }

fn vel(p: vec3<f32>) -> vec4<f32> {  // (u / U, state)
  var c = tier_cell(0, p);
  if (c.x >= 0) { let s = textureLoad(tv0, c, 0); if (s.w > 0.5) { return s; } }
  c = tier_cell(1, p);
  if (c.x >= 0) { let s = textureLoad(tv1, c, 0); if (s.w > 0.5) { return s; } }
  c = tier_cell(2, p);
  if (c.x >= 0) { let s = textureLoad(tv2, c, 0); if (s.w > 0.5) { return s; } }
  return vec4<f32>(0.0);
}

fn spawn(k: u32) -> vec3<f32> {
  let ns = u32(TR.a.w);
  if (ns > 0u && rnd(k + 1u) < 0.6) {
    let sd = TR.seeds[pcg(k + 2u) % ns];
    let r = sd.w * sqrt(rnd(k + 3u));
    let a = 6.2831853 * rnd(k + 4u);
    return vec3<f32>(sd.x, sd.y + r * cos(a), sd.z + r * sin(a));
  }
  let y = mix(TR.c.x, TR.c.y, rnd(k + 5u));
  return vec3<f32>(V.lo.x + 0.03, y, mix(TR.c.z, TR.c.w, rnd(k + 6u)));
}

@compute @workgroup_size(64)
fn advect(@builtin(global_invocation_id) g: vec3<u32>) {
  if (g.x >= arrayLength(&pts)) { return; }
  var p = pts[g.x];
  let frame = u32(TR.a.y);
  let k = g.x * 16u + frame * 9781u;
  let v = vel(p.xyz);
  let outside = any(p.xyz < V.lo.xyz + 0.02) || any(p.xyz > V.hi.xyz - 0.35);
  if (p.w < 0.0 || outside || v.w > 1.5 || v.w < 0.5 || p.w > TR.a.z) {
    var q = spawn(k);
    var age = 0.0;
    if (p.w < 0.0) {  // first frame: spread over the box so the picture is not empty at start
      q.x = mix(V.lo.x + 0.03, V.hi.x - 0.4, rnd(k + 7u));
      age = rnd(k + 8u) * TR.a.z;
    }
    pts[g.x] = vec4<f32>(q, age);
    spd[g.x] = 1.0;
    return;
  }
  let mid = vel(p.xyz + 0.5 * v.xyz * TR.a.x);
  pts[g.x] = vec4<f32>(p.xyz + mid.xyz * TR.a.x, p.w + 1.0);
  spd[g.x] = length(mid.xyz);
}
"""
)
