# ruff: noqa: E501, RUF001
"""The wind tunnel page's HTML, styles and script (plan 4, T1 part B): the look and the controls of
the user's prototype. tunnel_page.py fills in __DATA__ (JSON) and __V__ (the three.js release)."""

PAGE_FILE = "wind_tunnel.html"

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wind tunnel</title>
<style>
:root{color-scheme:dark;--ink:#eef2f6;--dim:#a9b5c2;--line:#ffffff24;--panel:#141c26d9;--hot:#8fc1ff}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{overflow:hidden;color:var(--ink);font:15px/1.45 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif;
 background:radial-gradient(120% 90% at 50% 38%,#34424f 0%,#212c37 46%,#121920 100%)}
canvas{position:fixed;inset:0;width:100%;height:100%;display:block;touch-action:none}
.box{position:fixed;background:var(--panel);border:1px solid var(--line);border-radius:10px;backdrop-filter:blur(6px)}
#head{left:20px;top:18px;background:none;border:0;backdrop-filter:none;pointer-events:none}
h1{margin:0;font-size:21px;font-weight:600;letter-spacing:-.01em}
#state{color:var(--dim);margin-top:2px;font-variant-numeric:tabular-nums}
#views{right:18px;top:18px;padding:4px;display:flex;gap:2px}
button{font:inherit;color:var(--dim);background:none;border:0;border-radius:7px;padding:6px 12px;cursor:pointer}
button:hover{color:var(--ink)}
button[aria-pressed=true]{background:#ffffff1c;color:var(--ink)}
:focus-visible{outline:2px solid var(--hot);outline-offset:2px}
#foot{left:18px;right:18px;bottom:18px;padding:12px 18px;display:grid;grid-template-columns:minmax(210px,270px) 1fr auto;gap:28px;align-items:center}
.cap{color:var(--dim);font-size:13.5px}
#scales{display:grid;gap:8px}
.bar{height:10px;border-radius:5px;margin:6px 0 3px}
.ends{position:relative;height:20px;font-size:13.5px;font-variant-numeric:tabular-nums}
.ends span{position:absolute;white-space:nowrap;transform:translateX(-50%)}
.ends span:first-child{transform:none}
.ends span:last-child{transform:translateX(-100%)}
#angle{width:100%;margin:6px 0 2px;accent-color:#dfe7ef;cursor:pointer}
#ticks{position:relative;height:20px;font-size:13px;color:var(--dim);font-variant-numeric:tabular-nums}
#ticks span{position:absolute;transform:translateX(-50%);white-space:nowrap}
#ticks .now{color:var(--ink);font-weight:600}
#nums{display:flex;gap:24px;text-align:right}
#nums b{display:block;font-size:20px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
#show{position:fixed;left:20px;top:84px;display:flex;flex-direction:column;gap:2px;align-items:flex-start}
#show button{padding:4px 10px;margin-left:-10px;display:flex;align-items:center;gap:8px}
#show button::before{content:"";width:9px;height:9px;border-radius:50%;border:1.5px solid currentColor}
#show button[aria-pressed=true]{background:none}
#show button[aria-pressed=true]::before{background:var(--hot);border-color:var(--hot)}
#banner{position:fixed;left:0;right:0;top:0;padding:6px 20px;background:#b3261e;color:#fff;font-weight:600;font-size:14px;z-index:3}
#note{left:50%;top:18px;transform:translateX(-50%);margin:0;padding:10px 16px;max-width:min(460px,60vw);z-index:2}
.banned #head{top:44px}.banned #show{top:110px}.banned #views{top:44px}.banned details{top:92px}.banned #note{top:44px}
details{position:fixed;right:18px;top:66px;max-width:330px;text-align:right}
summary{cursor:pointer;color:var(--dim);list-style:none;padding:4px 12px}
summary::-webkit-details-marker{display:none}
details p{margin:4px 0 0;padding:12px 14px;text-align:left;font-size:14px;background:var(--panel);border:1px solid var(--line);border-radius:10px}
@media(max-width:820px){#foot{grid-template-columns:1fr;gap:12px;padding:12px 14px}#nums{justify-content:space-between;text-align:left}h1{font-size:18px}#views{left:14px;right:auto;top:74px}#views button{padding:5px 10px}#show{top:124px}details{top:14px;right:8px;max-width:80vw}}
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@__V__/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@__V__/examples/jsm/"}}</script>
</head>
<body>
<canvas id="c" aria-label="Aircraft in the wind tunnel. Drag to turn, scroll to zoom."></canvas>
<div id="head" class="box"><h1 id="name"></h1><div id="state"></div></div>
<div id="show" role="group" aria-label="What to show">
 <button data-show="lines" aria-pressed="true">Air lines</button>
 <button data-show="move" aria-pressed="true">Moving air</button>
 <button data-show="press" aria-pressed="false">Pressure on the skin</button>
 <button data-show="inside" aria-pressed="false" hidden>See inside the wings</button>
</div>
<div id="views" class="box" role="group" aria-label="View">
 <button data-view="quarter" aria-pressed="true">Front</button><button data-view="rear" aria-pressed="false">Rear</button><button data-view="side" aria-pressed="false">Side</button><button data-view="top" aria-pressed="false">Top</button><button data-view="joint" aria-pressed="false" hidden>Joint</button>
</div>
<div id="banner" hidden></div>
<p id="note" class="box" hidden></p>
<details><summary>What this leaves out</summary><p id="limits"></p></details>
<div id="foot" class="box">
 <div id="scales"></div>
 <div><label class="cap" for="angle">Nose angle to the wind</label><input id="angle" type="range" min="0" step="1"><div id="ticks"></div></div>
 <div id="nums"><div><b id="nL"></b><span class="cap">lift</span></div><div><b id="nD"></b><span class="cap">drag</span></div><div><b id="nR"></b><span class="cap">lift ÷ drag</span></div></div>
</div>
<script type="application/json" id="data">__DATA__</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {RoomEnvironment} from "three/addons/environments/RoomEnvironment.js";
const D = JSON.parse(document.getElementById("data").textContent), U = D.units || 8000, $ = s => document.querySelector(s);
const bytes = t => { const s = atob(t), a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a.buffer; };
const still = new URLSearchParams(location.search).has("still");
const [x0, x1, span, z0, z1] = D.box;

// ---- colour scales: two different pairs, so fast air is never mistaken for high pressure
const SPEED = {name: "Air speed, against the flight speed", stops: [[.75, "#2f7bf0"], [.88, "#8fc0ff"], [1, "#e9edf1"], [1.12, "#ffb072"], [1.25, "#f2452a"]], ends: ["0.75 ×", "same", "1.25 ×"]};
const PRESS = {name: "Pressure on the skin", stops: [[-1.5, "#6d2fd0"], [-.75, "#a883ee"], [0, "#f1f2f4"], [.5, "#74cda1"], [1, "#0c8f58"]], ends: ["pulls", "none", "pushes"]};
const css = s => { const a = s.stops[0][0], b = s.stops.at(-1)[0]; return "linear-gradient(90deg," + s.stops.map(([v, c]) => c + " " + (100 * (v - a) / (b - a)).toFixed(1) + "%").join(",") + ")"; };
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const vec = h => "vec3(" + rgb(h).map(v => v.toFixed(4)).join(",") + ")";

// ---- scene
const renderer = new THREE.WebGLRenderer({canvas: $("#c"), antialias: true, alpha: true, preserveDrawingBuffer: still});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(26, 1, .02, 60);
camera.up.set(0, 0, 1);
const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(new RoomEnvironment(), .04).texture;
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(x0 - .5 * span, -.55 * span, z1 + 1.5 * span); key.castShadow = true;
key.shadow.mapSize.set(2048, 2048); key.shadow.radius = 7; key.shadow.bias = -.0004; key.shadow.normalBias = .004;
Object.assign(key.shadow.camera, {left: -span, right: span, top: span, bottom: -span, near: .1, far: 5 * span});
key.target.position.set((x0 + x1) / 2, 0, 0); scene.add(key, key.target);
const soft = new THREE.HemisphereLight(0xe8f0fa, 0x6a7683, .9); soft.position.set(0, 0, 1); scene.add(soft);
// everything that flies sits in one group that tilts, so the wind always runs level
const tilt = new THREE.Group(), rig = new THREE.Group(), mid = [(x0 + x1) / 2, 0, (z0 + z1) / 2];
tilt.position.set(...mid); rig.position.set(...mid.map(v => -v)); tilt.add(rig); scene.add(tilt);
const floorZ = z0 - .2 * span;
const floor = new THREE.Mesh(new THREE.PlaneGeometry(8 * span, 8 * span), new THREE.ShadowMaterial({opacity: .42}));
floor.position.set((x0 + x1) / 2, 0, floorZ); floor.receiveShadow = true; scene.add(floor);
const grid = new THREE.Mesh(new THREE.PlaneGeometry(6 * span, 6 * span), new THREE.ShaderMaterial({transparent: true, depthWrite: false, uniforms: {r: {value: 2.1 * span}},
 vertexShader: "varying vec2 p;void main(){p=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
 fragmentShader: "varying vec2 p;uniform float r;void main(){vec2 g=abs(fract(p/.1-.5)-.5)/fwidth(p/.1);float a=1.-min(min(g.x,g.y),1.);gl_FragColor=vec4(1.,1.,1.,a*.075*smoothstep(r,.25*r,length(p)));}"}));
grid.position.set((x0 + x1) / 2, 0, floorZ + .001); scene.add(grid);

// ---- aircraft
const skin = new THREE.BufferGeometry(), nVert = bytes(D.pos).byteLength / 12;
skin.setAttribute("position", new THREE.BufferAttribute(new Float32Array(bytes(D.pos)), 3));
skin.setAttribute("normal", new THREE.BufferAttribute(new Int16Array(bytes(D.nrm)), 3, true));
skin.setAttribute("color", new THREE.BufferAttribute(new Float32Array(nVert * 3).fill(1), 3));
skin.setIndex(new THREE.BufferAttribute(new Uint32Array(bytes(D.tri)), 1));
const coef = new Float32Array(bytes(D.coef));
const paint = new THREE.MeshPhysicalMaterial({color: 0xf6f7f9, roughness: .5, clearcoat: .35, clearcoatRoughness: .4, envMapIntensity: .55, vertexColors: true, side: THREE.DoubleSide});
const body = new THREE.Mesh(skin, paint); body.castShadow = body.receiveShadow = true; rig.add(body);
const dark = new THREE.MeshStandardMaterial({color: 0x2b333c, roughness: .45, envMapIntensity: .7, side: THREE.DoubleSide});
for (const p of D.props) {
 const g = new THREE.Group(); g.position.set(...p.hub);
 for (const s of [1, -1]) {
  const v = p.blade.flat().flatMap(([x, y, z]) => [x, s * y, s * z]), n = p.blade[0].length, idx = [];
  for (let k = 0; k + 1 < p.blade.length; k++) for (let i = 0; i < n; i++) { const a = k * n + i, b = k * n + (i + 1) % n; idx.push(a, b, a + n, b, b + n, a + n); }
  const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(v, 3)); b.setIndex(idx); b.computeVertexNormals();
  const m = new THREE.Mesh(b, dark); m.castShadow = true; g.add(m);
 }
 const nose = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 16), dark); nose.scale.set(p.spinner[1], p.spinner[0], p.spinner[0]); g.add(nose);
 const r = Math.max(...p.blade.flat().map(q => Math.hypot(q[1], q[2])));
 const disc = new THREE.Mesh(new THREE.CircleGeometry(r, 48), new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: .07, side: THREE.DoubleSide, depthWrite: false}));
 disc.rotation.y = Math.PI / 2; g.add(disc); rig.add(g); (scene.userData.props ??= []).push(g);
}

// ---- air lines: tubes coloured by speed, with pulses that travel at the local speed
const st = SPEED.stops, ramp = "vec3 ramp(float v){vec3 c=" + vec(st[0][1]) + ";" + st.slice(1).map(([v, c], i) => `c=mix(c,${vec(c)},clamp((v-${st[i][0].toFixed(3)})/${(v - st[i][0]).toFixed(3)},0.,1.));`).join("") + "return c;}";
// air at flight speed is drawn faint, so what the aircraft does to it stands out; line ends fade away
const air = new THREE.ShaderMaterial({side: THREE.DoubleSide, transparent: true, depthWrite: false, uniforms: {t: {value: 0}, pulse: {value: still ? 0 : 1}},
 vertexShader: "attribute vec3 a;varying vec3 w;varying vec3 n;void main(){w=a;n=normalize(normalMatrix*normal);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
 fragmentShader: ramp + "varying vec3 w;varying vec3 n;uniform float t,pulse;void main(){float l=.74+.26*abs(normalize(n).z);float p=fract(w.y-t);float g=smoothstep(.78,.96,p)*(1.-smoothstep(.96,1.,p))*pulse;float k=.3+.7*smoothstep(.03,.13,abs(w.x-1.));gl_FragColor=vec4(mix(ramp(w.x)*l,vec3(1.),g*.6),w.z*min(1.,k+.55*g));}"});
const cache = [], SIDES = 6;
function tubes(f) {
 const P = new Int16Array(bytes(f.p)), V = new Uint8Array(bytes(f.v)), R = .00125 * span, total = V.length;
 const pos = new Float32Array(total * SIDES * 3), nor = new Float32Array(total * SIDES * 3), at = new Float32Array(total * SIDES * 3), idx = [], fade = U * .22 * span;
 let o = 0; const T = new THREE.Vector3(), N = new THREE.Vector3(), B = new THREE.Vector3(), A = new THREE.Vector3(), C = new THREE.Vector3();
 f.n.forEach((n, line) => {
  let time = (line * .61803) % 1; N.set(0, 0, 1);
  for (let i = 0; i < n; i++) {
   const k = o + i, a = Math.max(k - 1, o), b = Math.min(k + 1, o + n - 1);
   A.set(P[3 * a], P[3 * a + 1], P[3 * a + 2]); C.set(P[3 * b], P[3 * b + 1], P[3 * b + 2]); T.subVectors(C, A).normalize();
   N.addScaledVector(T, -N.dot(T)); if (N.lengthSq() < 1e-6) N.set(0, 1, 0).addScaledVector(T, -T.y); N.normalize(); B.crossVectors(T, N);
   if (i) time += Math.hypot(P[3 * k] - P[3 * k - 3], P[3 * k + 1] - P[3 * k - 2], P[3 * k + 2] - P[3 * k - 1]) / U / Math.max(V[k] / 100, .2) / (.34 * span);
   for (let s = 0; s < SIDES; s++) {
    const c = Math.cos(2 * Math.PI * s / SIDES), d = Math.sin(2 * Math.PI * s / SIDES), q = 3 * (k * SIDES + s);
    for (let e = 0; e < 3; e++) { const v = c * N.getComponent(e) + d * B.getComponent(e); nor[q + e] = v; pos[q + e] = P[3 * k + e] / U + R * v; }
    at[q] = V[k] / 100; at[q + 1] = time; at[q + 2] = Math.min(1, (P[3 * k] - P[3 * o]) / fade, (P[3 * (o + n - 1)] - P[3 * k]) / fade);
    if (i + 1 < n) { const u = k * SIDES + s, w = k * SIDES + (s + 1) % SIDES; idx.push(u, w, u + SIDES, w, w + SIDES, u + SIDES); }
   }
  }
  o += n;
 });
 const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.BufferAttribute(nor, 3)); g.setAttribute("a", new THREE.BufferAttribute(at, 3)); g.setIndex(idx);
 const pair = new THREE.Group(), right = new THREE.Mesh(g, air), left = new THREE.Mesh(g, air); left.scale.y = -1; pair.add(right); if (D.mirror) pair.add(left); return pair;
}

// ---- the wingtip joint of a docked aircraft (only docked.html has one)
const JOINT = {spar: 0x2d323b, fork: 0x2d323b, funnel: 0xe0a32e, hole: 0xe0a32e, latch: 0x2f9e57, bolt: 0x2f9e57, winch: 0xe2542c, cone: 0xe2542c, line: 0xb01e5a, pocket: 0x8659b5};
const inner = new THREE.Group(); inner.visible = false; rig.add(inner);
for (const p of D.joint ?? []) {
 const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(bytes(p.pos)), 3));
 g.setIndex(new THREE.BufferAttribute(new Uint32Array(bytes(p.tri)), 1)); g.computeVertexNormals();
 inner.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({color: JOINT[p.name] ?? 0xd7dbe2, roughness: .45, metalness: .2, side: THREE.DoubleSide})));
}
document.querySelectorAll('[data-show="inside"], [data-view="joint"]')
  .forEach(b => { if (D.joint) b.hidden = false; else b.remove(); });
let inside = false;
function seeThrough() { inner.visible = inside; Object.assign(paint, {transparent: inside, opacity: inside ? .22 : 1, depthWrite: !inside}); paint.needsUpdate = true; body.castShadow = !inside; }

// ---- state
let frame = 0, lines = D.air, moving = D.air && !matchMedia("(prefers-reduced-motion: reduce)").matches && !still, press = false, dirty = true;
if (!D.air) document.querySelectorAll('#show button:not([data-show="inside"]), #angle').forEach(b => { b.disabled = true; b.style.opacity = .45; });
for (const k of ["banner", "note"]) if (D[k]) { const e = $("#" + k); e.textContent = D[k]; e.hidden = false; }
if (D.banner) document.body.classList.add("banned");
const linear = PRESS.stops.map(([v, c]) => { const k = new THREE.Color(c); return [v, k.r, k.g, k.b]; });
function paintSkin() {
 const c = skin.attributes.color, a = c.array;
 if (!press) a.fill(1); else {
  const t = D.frames[frame].alpha * Math.PI / 180, cc = Math.cos(t) ** 2, cs = 2 * Math.cos(t) * Math.sin(t), ss = Math.sin(t) ** 2;
  for (let i = 0; i < nVert; i++) {
   const p = Math.min(1, Math.max(-1.5, 1 - coef[3 * i] * cc - coef[3 * i + 1] * cs - coef[3 * i + 2] * ss));
   let k = 1; while (k < linear.length - 1 && p > linear[k][0]) k++;
   const [v0, r0, g0, b0] = linear[k - 1], [v1, r1, g1, b1] = linear[k], f = (p - v0) / (v1 - v0);
   a[3 * i] = r0 + f * (r1 - r0); a[3 * i + 1] = g0 + f * (g1 - g0); a[3 * i + 2] = b0 + f * (b1 - b0);
  }
 }
 c.needsUpdate = true;
}
function refresh() {
 cache.forEach((g, i) => { if (g) g.visible = lines && i === frame; });
 if (lines && !cache[frame]) { cache[frame] = tubes(D.frames[frame]); rig.add(cache[frame]); }
 air.uniforms.pulse.value = moving ? 1 : 0; paintSkin();
 tilt.rotation.y = D.frames[frame].alpha * Math.PI / 180; soft.intensity = press ? 1.7 : .9; key.intensity = press ? 1.3 : 2.1;
 const f = D.frames[frame], k = D.q * D.s_ref, cruise = Math.abs(f.alpha - D.cruise) < .01;
 $("#state").textContent = `${D.speed.toFixed(1)} m/s, nose ${Math.abs(f.alpha).toFixed(1)}° ${f.alpha < 0 ? "down" : "up"}${cruise ? " (cruise)" : ""}`;
 const known = f.cl !== null; $("#nL").textContent = known ? (f.cl * k).toFixed(1) + " N" : "–"; $("#nD").textContent = known ? (f.cd * k).toFixed(2) + " N" : "–"; $("#nR").textContent = known ? f.l_over_d.toFixed(1) : "–";
 $("#scales").innerHTML = [lines && SPEED, press && PRESS].filter(Boolean).map(s => `<div><div class="cap">${s.name}</div><div class="bar" style="background:${css(s)}"></div><div class="ends">${s.ends.map((e, i) => `<span style="left:${[0, 100 * (s.stops[2][0] - s.stops[0][0]) / (s.stops[4][0] - s.stops[0][0]), 100][i]}%">${e}</span>`).join("")}</div></div>`).join("") || '<div class="cap">Plain model</div>';
 document.querySelectorAll("#ticks span").forEach((e, i) => e.classList.toggle("now", i === frame)); $("#angle").value = frame;
 for (const b of document.querySelectorAll("[data-show]")) b.setAttribute("aria-pressed", {lines, move: moving, press, inside}[b.dataset.show]);
 dirty = true;
}
$("#name").textContent = `${D.name}, ${D.finalist}`; document.title = `Wind tunnel: ${D.name}`;
$("#limits").textContent = `Smooth air only: this picture never shows the air letting go of the wing (stall), the propellers' wash is not in it, and the wake stays flat. Lift, drag and lift ÷ drag come from the engine's own checks.${D.air ? ` As a cross-check, this method's lift at cruise is ${Math.round(100 * D.own_cl / D.engine_cl)} % of the engine's.` : ""}`;
const range = $("#angle"); range.max = D.frames.length - 1; frame = D.frames.findIndex(f => Math.abs(f.alpha - D.cruise) < .01);
D.frames.forEach((f, i) => { const s = document.createElement("span"); s.textContent = f.alpha.toFixed(f.alpha % 1 ? 1 : 0) + "°"; s.style.left = `calc(8px + (100% - 16px) * ${i / Math.max(1, D.frames.length - 1)})`; $("#ticks").append(s); });
range.oninput = () => { frame = +range.value; refresh(); };
for (const b of document.querySelectorAll("[data-show]")) b.onclick = () => { const k = b.dataset.show; if (k === "lines") lines = !lines; else if (k === "move") moving = !moving; else if (k === "inside") { inside = !inside; seeThrough(); } else press = !press; refresh(); };
const orbit = new OrbitControls(camera, $("#c")); orbit.enableDamping = true; orbit.minDistance = D.joint ? .08 : .3 * span; orbit.maxDistance = 6 * span;
orbit.addEventListener("change", () => dirty = true);
const VIEWS = {joint: [-.8, .5, .85, 1], quarter: [-1, -.8, .55, 2.05], rear: [1.1, -.75, .5, 2.3], side: [.02, -1, .06, 2.1], top: [-.001, 0, 1, 2.3]};
function view(v) {
 if (v === "joint") { inside = true; lines = false; seeThrough(); refresh(); }
 const [a, b, c, d] = VIEWS[v], n = Math.hypot(a, b, c), wide = Math.max(1, 1.35 / camera.aspect);
 orbit.target.set((x0 + x1) / 2 + .1 * span, 0, (z0 + z1) / 2 - .05 * span);
 if (v === "joint") orbit.target.copy(rig.localToWorld(new THREE.Vector3(...D.joint_at)));
 camera.position.copy(orbit.target).add(new THREE.Vector3(a, b, c).multiplyScalar((v === "joint" ? .55 : d * span) * wide / n)); orbit.update();
 for (const e of document.querySelectorAll("[data-view]")) e.setAttribute("aria-pressed", e.dataset.view === v); dirty = true;
}
for (const b of document.querySelectorAll("[data-view]")) b.onclick = () => view(b.dataset.view);
function size() { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); dirty = true; }
addEventListener("resize", size); size(); view("quarter"); refresh();
let last = 0;
function draw(now = 0) {
 const dt = Math.min(.05, (now - last) / 1000); last = now; orbit.update();
 if (moving) { air.uniforms.t.value = (air.uniforms.t.value + .55 * dt) % 1; for (const p of scene.userData.props ?? []) p.rotation.x += 9 * dt; dirty = true; }
 if (dirty) { renderer.render(scene, camera); dirty = false; }
 if (!still) requestAnimationFrame(draw);
}
window.tunnel = {view, set: o => { if ("frame" in o) frame = o.frame; if ("lines" in o) lines = o.lines; if ("press" in o) press = o.press; refresh(); }, draw};
draw();
</script>
</body>
</html>
"""
