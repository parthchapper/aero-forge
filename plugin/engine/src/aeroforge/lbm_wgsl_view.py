"""WGSL render shaders of the viewer's LBM flow view.

`VOLUME` ray-marches the 3D field texture (pressure coefficient, vorticity, speed, solid) from the
three.js camera's own matrices into a transparent canvas laid over the scene: pressure as a
translucent heat-scale volume (cold = low, hot = high), an optional vorticity-magnitude
isosurface, and the voxelised airplane as a faint grey. `SPRITES` draws the tracer particles as
small camera-facing squares. Output is premultiplied alpha."""

VOLUME = """
struct R {
  inv_proj: mat4x4<f32>, cam: mat4x4<f32>,
  dmin: vec4<f32>, dmax: vec4<f32>,
  a: vec4<f32>,  // cp range, opacity, vorticity threshold, flags (1 pressure, 2 vorticity)
  b: vec4<f32>,  // ray steps, cell size, 0, 0
  texel: vec4<f32>,  // 1 / cells per axis; the share of the scale around zero left clear
}
@group(0) @binding(0) var<uniform> V: R;
@group(0) @binding(1) var tex: texture_3d<f32>;
@group(0) @binding(2) var samp: sampler;

struct VOut { @builtin(position) pos: vec4<f32>, @location(0) ndc: vec2<f32> }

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
  let a = (V.dmin.xyz - ro) * inv;
  let b = (V.dmax.xyz - ro) * inv;
  let lo = min(a, b);
  let hi = max(a, b);
  return vec2<f32>(max(max(lo.x, lo.y), max(lo.z, 0.0)), min(min(hi.x, hi.y), hi.z));
}

fn vort_normal(tc: vec3<f32>) -> vec3<f32> {
  let e = V.texel.xyz;
  let g = vec3<f32>(
    textureSampleLevel(tex, samp, tc + vec3<f32>(e.x, 0.0, 0.0), 0.0).y
      - textureSampleLevel(tex, samp, tc - vec3<f32>(e.x, 0.0, 0.0), 0.0).y,
    textureSampleLevel(tex, samp, tc + vec3<f32>(0.0, e.y, 0.0), 0.0).y
      - textureSampleLevel(tex, samp, tc - vec3<f32>(0.0, e.y, 0.0), 0.0).y,
    textureSampleLevel(tex, samp, tc + vec3<f32>(0.0, 0.0, e.z), 0.0).y
      - textureSampleLevel(tex, samp, tc - vec3<f32>(0.0, 0.0, e.z), 0.0).y);
  return -normalize(g + vec3<f32>(1e-6));
}

@fragment
fn fs(fi: VOut) -> @location(0) vec4<f32> {
  let pn = V.inv_proj * vec4<f32>(fi.ndc, 1.0, 1.0);
  let vd = pn.xyz / pn.w;
  let rd = normalize((V.cam * vec4<f32>(vd, 0.0)).xyz);
  let ro = V.cam[3].xyz;
  let hit = box_hit(ro, rd);
  if (hit.y <= hit.x) { return vec4<f32>(0.0); }
  let steps = i32(V.b.x);
  let dt = (hit.y - hit.x) / f32(steps);
  let flags = u32(V.a.w);
  var col = vec3<f32>(0.0);
  var alpha = 0.0;
  var prev = -1.0;
  for (var k = 0; k < steps; k++) {
    let p = ro + rd * (hit.x + (f32(k) + 0.5) * dt);
    let tc = (p - V.dmin.xyz) / (V.dmax.xyz - V.dmin.xyz);
    let s = textureSampleLevel(tex, samp, tc, 0.0);
    var sa = 0.0;
    var c = vec3<f32>(0.0);
    if (s.w > 0.5) {
      sa = 0.05; c = vec3<f32>(0.55, 0.60, 0.70);
    } else if ((flags & 1u) != 0u) {
      let v = clamp(s.x / V.a.x, -1.0, 1.0);
      sa = 1.0 - exp(-V.a.y * smoothstep(V.texel.w, 0.9, abs(v)) * dt / V.b.y);
      c = heat(v);
    }
    col += (1.0 - alpha) * sa * c;
    alpha += (1.0 - alpha) * sa;
    if ((flags & 2u) != 0u && k > 0 && (prev - V.a.z) * (s.y - V.a.z) < 0.0 && s.w < 0.5) {
      let n = vort_normal(tc);
      let shade = 0.35 + 0.65 * abs(dot(n, rd));
      col += (1.0 - alpha) * 0.75 * shade * vec3<f32>(0.25, 0.90, 0.45);
      alpha += (1.0 - alpha) * 0.75;
    }
    prev = s.y;
    if (alpha > 0.97) { break; }
  }
  return vec4<f32>(col, alpha);
}
"""

SPRITES = """
struct Sp { view_proj: mat4x4<f32>, dmin: vec4<f32>, size: vec4<f32> }  // size: h, half w, half h
@group(0) @binding(0) var<uniform> D: Sp;
@group(0) @binding(1) var<storage, read> pts: array<vec4<f32>>;

@vertex
fn vs(@builtin(vertex_index) vi: u32, @builtin(instance_index) ii: u32)
    -> @builtin(position) vec4<f32> {
  var q = array<vec2<f32>, 6>(vec2<f32>(-1.0, -1.0), vec2<f32>(1.0, -1.0), vec2<f32>(-1.0, 1.0),
    vec2<f32>(-1.0, 1.0), vec2<f32>(1.0, -1.0), vec2<f32>(1.0, 1.0));
  let world = D.dmin.xyz + (pts[ii].xyz + 0.5) * D.size.x;
  var clip = D.view_proj * vec4<f32>(world, 1.0);
  clip = vec4<f32>(clip.xy + q[vi] * D.size.yz * clip.w, clip.zw);
  return clip;
}

@fragment
fn fs() -> @location(0) vec4<f32> { return vec4<f32>(0.9, 0.85, 0.35, 0.9); }
"""
