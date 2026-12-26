"""The page text of team.html (plan 4 T7). three.js comes from cdn.jsdelivr.net, as in viewer.html;
everything else is in the page. All drones stand in one scene, in metres, so they have one scale.
The docking view's script is team_page_dock.py."""

from aeroforge.team_page_dock import DOCK

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box}
body{margin:0;font:14px/1.45 system-ui,sans-serif;background:#f4f5f7;color:#16181d;
  display:flex;height:100vh}
#view{flex:1;min-width:0;position:relative;overflow:hidden}
#view canvas{display:block}
#side{width:370px;overflow:auto;border-left:1px solid #d5d8de;background:#fff;padding:14px 16px}
h1{font-size:17px;line-height:1.3;margin:0 0 6px}
h2{font-size:15px;margin:0}
p{margin:0 0 12px;color:#444a56}
#bar{position:absolute;left:14px;top:12px;right:14px;display:flex;flex-wrap:wrap;gap:8px 14px;
  align-items:center}
#views{display:flex;flex-wrap:wrap;gap:6px}
button{font:inherit;padding:6px 12px;border:1px solid #c6cad3;border-radius:7px;background:#fff;
  color:inherit;cursor:pointer}
button:hover{border-color:#3355aa}
button[aria-pressed=true]{background:#24418f;border-color:#24418f;color:#fff}
button:focus-visible,input:focus-visible,a:focus-visible{outline:2px solid #3355aa;
  outline-offset:2px}
label{display:flex;gap:8px;align-items:center;background:#ffffffd9;border-radius:7px;
  padding:5px 10px}
label[hidden]{display:none}
#says{position:absolute;left:14px;bottom:12px;right:14px;color:#444a56;pointer-events:none}
.tag{position:absolute;transform:translate(-50%,0);font-weight:600;white-space:nowrap;
  pointer-events:none;background:#ffffffc9;border-radius:5px;padding:1px 7px}
.name{position:absolute;transform:translate(-50%,-50%);font-size:13px;font-weight:600;
  white-space:nowrap;pointer-events:none;background:#fffffff0;border:1px solid #c6cad3;
  border-radius:6px;padding:1px 8px}
#leads{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
#leads line{stroke:#444c5c;stroke-width:1.3}
#dock{position:absolute;left:14px;right:14px;bottom:12px;background:#fffffff2;
  border:1px solid #d5d8de;border-radius:10px;padding:10px 14px}
#dock[hidden],button[hidden]{display:none}
#row{display:flex;gap:12px;align-items:center}
#play{min-width:84px;background:#24418f;border-color:#24418f;color:#fff}
#time{flex:1;min-width:0;accent-color:#24418f}
#steps{display:grid;grid-template-columns:repeat(6,1fr);gap:6px;margin:8px 0}
#steps button{padding:4px;font-size:13px}
#dock h2{margin:0 0 2px}#dock p{margin:0;min-height:40px}
.type{border-top:1px solid #e2e5ea;padding:12px 0}
.head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:6px}
.banner{background:#b3261e;color:#fff;font-weight:600;padding:6px 9px;border-radius:6px;
  margin:0 0 8px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td{padding:2px 0;vertical-align:top}td:first-child{color:#5b6170;width:108px;padding-right:8px}
.links{display:flex;flex-wrap:wrap;gap:4px 14px;margin:8px 0 0}
a{color:#24418f}
details{margin-top:8px}summary{cursor:pointer}
.dot{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:7px}
details td:first-child{color:inherit;width:auto}details td:last-child{text-align:right}
@media (max-width:760px){body{flex-direction:column;height:auto}
  #view{flex:none;height:78vh}#steps{grid-template-columns:repeat(3,1fr)}
  #side{width:auto;border-left:0;border-top:1px solid #d5d8de}}
</style></head><body>
<div id="view"><svg id="leads"></svg><div id="bar"><div id="views"></div>
<label id="apartbox">take apart <input id="apart" type="range" min="0" max="1" step="0.01"
 value="0"></label>
<button id="whole" hidden>whole aircraft</button>
<button id="close" hidden>joint close up</button>
<label id="insidebox"><input id="inside" type="checkbox"> see inside the wings</label>
<label id="copiesbox"><input id="copies" type="checkbox"> show every copy</label></div>
<div id="says"></div>
<div id="dock" hidden><div id="row"><button id="play">Play</button><input id="time" type="range"
 min="0" max="6" step="0.002" value="0" aria-label="How far the docking is"></div>
<div id="steps"></div><h2 id="steptitle"></h2><p id="steptext"></p></div></div>
<div id="side"><h1>__TITLE__</h1><p id="note"></p><div id="types"></div></div>
<script id="data" type="application/json">__DATA__</script>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@__V__/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@__V__/examples/jsm/"}}</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
const data = JSON.parse(document.getElementById("data").textContent);
const $ = id => document.getElementById(id);
const COLOURS = {body: 0x8b95a7, wing: 0x4f7fd0, tail: 0x3f9c8f, "motor pod": 0xc98a2e,
  battery: 0xc4504a, camera: 0x8659b5};
const css = kind => "#" + (COLOURS[kind] || COLOURS.body).toString(16).padStart(6, "0");
const view = $("view");
const renderer = new THREE.WebGLRenderer(
  {antialias: true, logarithmicDepthBuffer: true});
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
view.prepend(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xf4f5f7);
scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f9a, 2.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.7); sun.position.set(-1, -1, 2); scene.add(sun);
const camera = new THREE.PerspectiveCamera(32, 1, 0.01, 1000);
camera.up.set(0, 0, 1);
const controls = new OrbitControls(camera, renderer.domElement);

function bytes(text) {
  const raw = atob(text), out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out.buffer;
}
// smooth shading that keeps the edges of a wingtip and of the joint sharp
function creased(g) {
  const p = g.attributes.position.array, n = p.length / 9, sum = [], unit = [], at = new Map();
  const key = i => Math.round(p[i] * 2e4) + "_" + Math.round(p[i + 1] * 2e4) + "_"
    + Math.round(p[i + 2] * 2e4);
  const V3 = o => new THREE.Vector3(p[o], p[o + 1], p[o + 2]);
  for (let f = 0; f < n; f++) {
    const a = V3(9 * f), v = V3(9 * f + 3).sub(a).cross(V3(9 * f + 6).sub(a));
    sum.push(v); unit.push(v.clone().normalize());
    for (let k = 0; k < 3; k++) {
      const q = key(9 * f + 3 * k), l = at.get(q);
      if (l) l.push(f); else at.set(q, [f]);
    }
  }
  const out = new Float32Array(p.length), s = new THREE.Vector3();
  for (let f = 0; f < n; f++) for (let k = 0; k < 3; k++) {
    const i = 9 * f + 3 * k; s.set(0, 0, 0);
    for (const h of at.get(key(i))) if (unit[h].dot(unit[f]) > 0.62) s.add(sum[h]);
    s.normalize().toArray(out, i);
  }
  g.setAttribute("normal", new THREE.BufferAttribute(out, 3));
  return g;
}
const types = {};
for (const t of data.types) {
  types[t.name] = t;
  t.shapes = t.meshes.map(m => {
    const q = new Int16Array(bytes(m.p)), at = new Float32Array(q.length);
    for (let i = 0; i < q.length; i++) at[i] = q[i] * t.step + t.centre[i % 3];
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(at, 3));
    const f = m.big ? new Uint32Array(bytes(m.f)) : new Uint16Array(bytes(m.f));
    g.setIndex(new THREE.BufferAttribute(f, 1));
    return creased(g.toNonIndexed());
  });
  t.size = t.high.map((h, k) => h - t.low[k]);
}
const paint = {};
const painted = kind => paint[kind] ||= new THREE.MeshStandardMaterial(
  {color: COLOURS[kind] || COLOURS.body, roughness: 0.62, side: THREE.DoubleSide});

const INKS = {spar: 0x2d323b, fork: 0x2d323b, pin: 0xd7dbe2, second: 0xd7dbe2, funnel: 0xe0a32e,
  hole: 0xe0a32e, latch: 0x2f9e57, bolt: 0x2f9e57, winch: 0xe2542c, cone: 0xe2542c,
  line: 0xb01e5a, pocket: 0x8659b5};
const inks = {};
const inkOf = name => inks[name] ||= new THREE.MeshStandardMaterial(
  {color: INKS[name], roughness: 0.42, metalness: 0.2, side: THREE.DoubleSide});

// one drone: a group with one group per module; module.userData.away is its way when taken apart
function drone(t) {
  const whole = new THREE.Group();
  for (const m of t.modules) {
    const g = new THREE.Group();
    g.userData.away = m.away;
    for (const [k, mirrored, name] of m.parts) {
      const mesh = new THREE.Mesh(t.shapes[k], name ? inkOf(name) : painted(m.kind));
      if (mirrored) mesh.scale.y = -1;
      mesh.userData = {name, side: mirrored ? -1 : 1};
      g.add(mesh);
    }
    whole.add(g);
  }
  return whole;
}
function takeApart(group, share) {
  for (const g of group.children) {
    g.position.set(...g.userData.away.map(x => x * share));
    for (const m of g.children) if (m.userData.name && m.userData.name !== "spar")
      m.position.y = m.userData.side * 0.12 * share;  // the joint slides out of its wingtip
  }
}

const stage = new THREE.Group(); scene.add(stage);
let now = {kind: "all"}, tags = [];
function clear() { stage.clear(); dock = null; tags.forEach(t => t.box.remove()); tags = []; }
function tag(text, x, y, z) {
  const box = document.createElement("div");
  box.className = "tag"; box.textContent = text; view.appendChild(box);
  tags.push({box, at: new THREE.Vector3(x, y, z)});
}
function look(from) {
  const box = new THREE.Box3().setFromObject(stage), mid = box.getCenter(new THREE.Vector3());
  const way = new THREE.Vector3(...from).normalize();
  const right = new THREE.Vector3().crossVectors(way, camera.up).normalize();
  const up = new THREE.Vector3().crossVectors(right, way).normalize();
  const tan = Math.tan(camera.fov * Math.PI / 360);
  let far = 0;
  for (let k = 0; k < 8; k++) {
    const p = new THREE.Vector3(k & 1 ? box.max.x : box.min.x, k & 2 ? box.max.y : box.min.y,
      k & 4 ? box.max.z : box.min.z).sub(mid);
    const d = p.dot(way);
    far = Math.max(far, d + Math.abs(p.dot(up)) / tan / 0.8,
      d + Math.abs(p.dot(right)) / tan / camera.aspect / 0.92);
  }
  controls.target.copy(mid);
  camera.position.copy(mid).addScaledVector(way, far);
  controls.update();
}

function showAll(only) {
  clear();
  const share = +$("apart").value, every = $("copies").checked;
  const list = only ? [types[only]] : data.types;
  let y = 0;
  for (const t of list) {
    const most = k => Math.max(...t.modules.map(m => Math.abs(m.away[k]))) * share;
    const wide = t.size[1] + 2 * most(1), gap = 0.12 * Math.max(...list.map(u => u.size[1]));
    const long = (t.size[0] + 2 * most(0)) * 1.15;
    const middle = y + wide / 2, drawn = every ? Math.min(t.copies, data.drawn) : 1;
    for (let k = 0; k < drawn; k++) {
      const d = drone(t);
      takeApart(d, share);
      d.position.set(k * long - t.low[0], middle - (t.low[1] + t.high[1]) / 2, -t.low[2]);
      stage.add(d);
    }
    tag(t.copies + " x " + t.name, -most(0) - 0.12 * t.size[0], middle, 0);
    y += wide + gap;
  }
  const line = new THREE.Mesh(new THREE.BoxGeometry(0.008, 1, 0.008),
    new THREE.MeshBasicMaterial({color: 0x16181d}));
  const ahead = -0.6 * Math.max(...list.map(t => t.size[0]));
  line.position.set(ahead, 0.5, 0); stage.add(line);
  tag("1 m", ahead, 0.5, 0);
}

// a mini on its carrier: place gives (behind, outward) from its docked place
function mini(t, side, place) {
  const d = t.docks, hold = new THREE.Group(), turn = new THREE.Group();
  const [jx, , jz] = d.joint, x = d.by[0] - jx, z = d.by[2] - jz;
  const c = Math.cos(d.angle), s = Math.sin(d.angle);
  turn.rotation.y = d.angle;
  turn.position.set(jx + x * c + z * s + place[0], d.by[1] + place[1], jz - x * s + z * c);
  turn.add(drone(types[d.mini]));
  hold.scale.y = side; hold.add(turn);
  return hold;
}
// a docked mini has the carrier's cone in its pocket, not in the funnel
function hooked(t, whole, side) {
  const S = t.docks.sizes;
  if (!S.pocket) return;
  whole.traverse(m => { if (["line", "cone"].includes(m.userData.name) && m.userData.side === side)
    m.visible = false; });
  const g = new THREE.Group(), own = new THREE.Group();
  const cone = new THREE.Mesh(new THREE.ConeGeometry(S.cone, 3 * S.cone, 24), inkOf("cone"));
  cone.rotation.x = Math.PI; cone.position.set(S.pocket[0], 1.5 * S.cone, S.pocket[1]);
  own.position.set(...t.docks.joint); own.rotation.y = t.docks.angle;
  own.add(cone); g.scale.y = side; g.add(own); stage.add(g);
}
function showDocked(t, state) {
  clear();
  t.group = drone(t);
  stage.add(t.group);
  const d = t.docks, m = types[d.mini];
  d.sides.forEach((side, k) => {
    const away = k === 0 && state === "away";
    const held = mini(t, side, away ? [0.8 * m.size[0], 0.9 * m.size[1]] : [0, 0]);
    stage.add(held);
    if (k === 0 && state === "docking") startDock(t, held);
    else if (!away) hooked(t, t.group, side);
  });
}
const SAYS = {
  all: "All drones at one scale, in metres. Drag to turn, scroll to come closer.",
  docked: "Docked: each mini carries its own weight on its own wing.",
  away: "One mini away: the carrier flies lopsided and holds itself level.",
  docking: "",
};
function show(next, keep) {
  now = next;
  const t = types[now.type];
  if (now.kind === "all") showAll(now.type); else showDocked(t, now.kind);
  $("apartbox").hidden = now.kind !== "all" || !data.types.some(u => u.modules.length > 1);
  $("copiesbox").hidden = now.kind !== "all" || !data.types.some(u => u.copies > 1);
  const joined = now.kind !== "all";
  $("whole").hidden = $("close").hidden = !joined;
  $("insidebox").hidden = !data.types.some(u => u.modules.some(m => m.parts.some(p => p[2])));
  $("dock").hidden = now.kind !== "docking";
  $("says").textContent = SAYS[now.kind];
  document.querySelectorAll("#views button").forEach(
    b => b.setAttribute("aria-pressed", String(b.dataset.key === now.kind + (now.type || ""))));
  if (joined) { near = "auto"; follow = true; if (dock) pose(); aim(true); see(true); return; }
  see(true);
  if (!keep) look(now.kind === "all" ? [-1.0, -0.35, 0.9] : [-1.0, -0.5, 0.75]);
}
function button(text, next) {
  const b = document.createElement("button");
  b.textContent = text; b.dataset.key = next.kind + (next.type || "");
  b.addEventListener("click", () => show(next));
  $("views").appendChild(b);
}
button("side by side", {kind: "all"});
const carriers = data.types.filter(t => t.docks);
for (const t of carriers) {
  const who = carriers.length > 1 ? t.name + ": " : "";
  button(who + "docked", {kind: "docked", type: t.name});
  button(who + "one away", {kind: "away", type: t.name});
  if (t.docks.way.length) button(who + "docking", {kind: "docking", type: t.name});
}

function el(kind, text, where, name) {
  const e = document.createElement(kind);
  if (text !== null) e.textContent = text;
  if (name) e.className = name;
  where.appendChild(e);
  return e;
}
$("note").textContent = data.note;
for (const t of data.types) {
  const card = el("div", null, $("types"), "type");
  const head = el("div", null, card, "head");
  el("h2", t.copies + " x " + t.name, head);
  el("button", "look at it", head).addEventListener("click",
    () => show({kind: "all", type: t.name}));
  if (t.banner) el("div", t.banner, card, "banner");
  const table = el("table", null, card);
  for (const [k, v] of t.facts) {
    const row = el("tr", null, table);
    el("td", k, row); el("td", v, row);
  }
  const links = el("div", null, card, "links");
  for (const [to, text] of t.links) el("a", text, links).href = to;
  if (t.modules.length < 2) continue;
  const more = el("details", null, card);
  el("summary", t.modules.length + " modules", more);
  const rows = el("table", null, more);
  for (const m of t.modules) {
    const row = el("tr", null, rows), first = el("td", null, row);
    el("span", null, first, "dot").style.background = css(m.kind);
    first.append(m.name);
    el("td", m.g === null ? "" : m.g + " g", row);
  }
}
$("apart").addEventListener("input", () => show(now, true));
$("copies").addEventListener("change", () => show(now));
$("apart").addEventListener("change", () => show(now));
function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix();
}
__DOCK__
for (const t of carriers) if (t.docks.sizes.fork) words(t.docks.sizes);
window.team = {show, frame: dockFrame, set: (x, m, i) => {
  stopPlay(); tween = null; time = x; near = m || "auto";
  follow = true; if (i !== undefined) $("inside").checked = i;
  if (dock) pose(); aim(true); see(true); }};
window.addEventListener("resize", resize);
resize(); show({kind: "all"});
const p = new THREE.Vector3();
renderer.setAnimationLoop(at => {
  dockFrame(at); controls.update(); renderer.render(scene, camera);
  for (const t of tags) {
    p.copy(t.at).project(camera);
    t.box.style.left = (p.x + 1) / 2 * view.clientWidth + "px";
    t.box.style.top = (1 - p.y) / 2 * view.clientHeight + 4 + "px";
    t.box.style.display = p.z < 1 ? "" : "none";
  }
});
</script></body></html>
"""

PAGE = _PAGE.replace("__DOCK__", DOCK)
