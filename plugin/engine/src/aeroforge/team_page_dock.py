# ruff: noqa: E501
"""The docking view of team.html (t9): the story of Fix/docking_demo.html, played with the real
shapes and joint sizes of the two drones. team_page_html.py puts it into the page as __DOCK__.

The joint's own parts are the CAD's. Only what moves on its own is drawn here: the fork's arms, the
line, the cone and the bolt."""

DOCK = r"""
const STEPS = [
  ["Fly together", "The mini has done its job and comes back. It flies as fast as the carrier, a little behind its place."],
  ["Line out", "The winch in the carrier's wingtip lets out a thin line, LINE long. The air pulls it straight. The mini opens its fork."],
  ["Catch the line", "The mini slides in sideways. Its fork is FORK tall, so it can be HALF too high or too low and still catch the line."],
  ["Hook on", "The line slides to the notch at the end of the pin. The winch reels in until the cone sits in the mini's wingtip. The fork folds away."],
  ["Reel in", "The winch pulls gently. The mini moves forward until its pin is in front of the funnel, CLEAR away."],
  ["Lock", "The pin slides into the funnel, onto the carrier's spar. The second pin stops it twisting and the latch closes. Now they fly as one."]];
const LONG = [3, 3.4, 3.2, 4, 3.2, 6.5];  // seconds of each step
const NAMES = [["fork", "pin", "funnel"], ["line", "fork", "winch", "funnel"], ["line", "fork", "funnel"],
  ["line", "pin", "cone", "winch"], ["line", "pin", "second pin", "funnel"],
  ["pin", "second pin", "latch", "winch", "funnel"]];
const SIDE = {pin: [70, -78], "second pin": [96, 52], fork: [84, -46], funnel: [-104, -44], line: [104, 30],
  cone: [-40, 70], winch: [-112, 58], latch: [-96, -92]};
const LATE = {4: {pin: [-34, 92], "second pin": [-96, -58], funnel: [92, 64], line: [30, -92]},
  5: {pin: [-50, 96], "second pin": [-128, -62], funnel: [-150, 34], latch: [86, 74], winch: [104, -70]}};
const V = (x, y, z) => new THREE.Vector3(x, y, z), mix = (a, b, t) => a + (b - a) * t;
const ease = t => { t = Math.max(0, Math.min(1, t)); return t * t * (3 - 2 * t); };
const cm = x => (Math.round(x * 1000) / 10) + " cm";
let dock = null, time = 0, playing = false, tween = null, near = "auto", follow = false, clearness = 0;

// what moves by itself at the joint; the mini's side is in the mini's frame, pointing at the carrier
function startDock(t, moved) {
  const d = t.docks, S = d.sizes, J = V(...d.joint), side = d.sides[0];
  const all = new THREE.Group(), own = new THREE.Group();
  all.scale.y = side; stage.add(all); all.add(own);
  const add = (where, g, name) => { const m = new THREE.Mesh(g, inkOf(name)); where.add(m); return m; };
  const rods = [], bar = r => add(own, new THREE.CylinderGeometry(r, r, 1, 14), "fork");
  for (const a of S.fork.arms) rods.push({a, legs: [bar(S.fork.r), bar(S.fork.r * 0.75)],
    knob: add(own, new THREE.SphereGeometry(S.fork.r * 1.3, 14, 10), "cone")});
  const line = add(all, new THREE.BufferGeometry(), "line");
  const plug = add(all, new THREE.ConeGeometry(S.cone, 3 * S.cone, 24, 1, true), "cone");
  const bolts = [], still = [];
  t.group.traverse(m => { const n = m.userData.name;
    if (n === "bolt") bolts.push(m); if (n === "line" || n === "cone") still.push([m, m.userData.side]); });
  for (const [m, s] of still) if (s === side) m.visible = false;
  moved.traverse(m => { if (m.userData.name === "fork" && m.userData.side < 0) m.visible = false; });
  dock = {t, d, S, J, side, all, own, moved, rods, line, plug, bolts, at: {}, out: 0, back: 0};
}
function rod(m, a, b) {
  const v = b.clone().sub(a), l = v.length();
  m.position.copy(a).addScaledVector(v, 0.5); m.scale.set(1, l, 1);
  m.quaternion.setFromUnitVectors(V(0, 1, 0), v.divideScalar(l));
}
function pose() {
  const {S, J, own, moved, d, t} = dock, k = Math.min(5, Math.floor(time)), seg = n => ease(time - n);
  let back = mix(d.way[0][0] + 0.3, d.way[0][0], seg(0)), out = mix(2 * d.way[0][1], d.way[0][1], seg(0));
  out = mix(out, S.gap, seg(2)); back = mix(back, 0, seg(4)); out = mix(out, 0, ease((time - 5.05) / 0.45));
  moved.position.set(back, out * dock.side, 0);
  own.position.copy(J).add(V(back, out, 0)); own.rotation.y = d.angle; own.updateWorldMatrix(true, false);
  const open = ease((time - 1) / 0.6) * (1 - ease((time - 3.55) / 0.45));
  const hooked = time >= 2.95, locked = ease((time - 5.55) / 0.15);
  // the CAD of the fork looks outward along +y; seen from the mini the carrier is at -y
  const q = p => V(p[0], -p[1], p[2]);
  for (const {a, legs, knob} of dock.rods) {
    const f = a.folded.map(q), o = a.open.map(q), at = [f[0], f[1].clone().lerp(o[1], open), f[2].clone().lerp(o[2], open)];
    at[2].x = mix(f[2].x + 0.004, o[2].x, open);
    rod(legs[0], at[0], at[1]); rod(legs[1], at[1], at[2]); knob.position.copy(at[2]);
  }
  for (const b of dock.bolts) if (b.userData.side === dock.side) b.position.x = S.bolt_way * S.bolt * (1 - locked);
  // the line: from the drum through the funnel, by way of the pin's notch once hooked, to the cone
  const L = v => J.clone().add(v), W = v => dock.all.worldToLocal(own.localToWorld(v));
  const drum = L(V(...S.drum)), deep = L(V(0, -S.deep, 0)), mouth = L(V(0, 0.003, 0));
  const notch = W(V(0, -S.notch, 0)), home = W(V(S.pocket[0], S.cone * 1.5, S.pocket[1]));
  const len = mix(0.012, S.line, seg(1)), reel = ease((time - 3) / 0.55), pts = [drum, deep];
  const drag = x => L(V(x, 0.0095 * Math.min(1, x * 60) + 0.004 * Math.min(1, x * 8), -0.03 * x * x));
  let tail, way;
  if (time < 1.001) { tail = L(V(0, -1.5 * S.cone, 0)); way = V(0, 1, 0); pts.push(tail); }
  else if (!hooked) {
    pts.push(mouth);
    for (let i = 1; i <= 9; i++) pts.push(drag(mix(0.004, len, i / 9)));
    tail = pts[pts.length - 1]; way = tail.clone().sub(pts[pts.length - 2]);
  } else {
    if (notch.y > J.y + 0.004) { pts.push(mouth);
      for (let i = 1; i < 4; i++) pts.push(V(mix(mouth.x, notch.x, i / 4), mix(mouth.y, notch.y, Math.min(1, i / 2.2)), mix(mouth.z, notch.z, i / 4))); }
    pts.push(notch);
    tail = drag(S.line).lerp(home, reel); way = reel < 0.98 ? tail.clone().sub(notch) : V(0, 1, 0);
    if (reel < 0.999) for (let i = 1; i <= 5; i++) pts.push(notch.clone().lerp(tail, i / 5));
    else pts.push(W(V(-S.root * 0.85, -S.pin * 0.6, 0)), W(V(-S.root - 0.0003, 0.0004, 0)), tail);  // along the pin
  }
  dock.line.geometry.dispose();
  dock.line.geometry = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.15), 90, 0.0005, 8);
  dock.plug.position.copy(tail); dock.plug.quaternion.setFromUnitVectors(V(0, -1, 0), way.normalize());
  const G = v => dock.all.localToWorld(v.clone()), O = v => own.localToWorld(v);
  dock.at = {pin: O(V(0, -S.pin * 0.55, S.root)), "second pin": O(V(S.second[0], -0.008, S.second[1])),
    fork: O(q(S.fork.arms[0].open[1]).lerp(q(S.fork.arms[0].open[2]), 0.5)), funnel: G(L(V(-S.mouth * 0.8, 0, S.mouth * 0.5))),
    line: G(hooked && time < 4 ? notch.clone().lerp(tail, 0.35) : time >= 4 ? mouth.clone().lerp(notch, 0.45) : drag(Math.min(0.12, len / 2))),
    cone: G(tail), winch: G(drum), latch: G(L(V(S.bolt_way * 0.012, -S.pin + 0.008, 0.003)))};
  Object.assign(dock, {out, back, k});
  $("steptitle").textContent = `${k + 1}. ${STEPS[k][0]}`; $("steptext").textContent = STEPS[k][1];
  [...$("steps").children].forEach((b, i) => b.setAttribute("aria-pressed", String(i === k)));
}
// the camera follows the story until the person turns the view
function aim(first) {
  const t = types[now.type], J = V(...t.docks.joint), side = t.docks.sides[0], story = now.kind === "docking";
  const close = near === "auto" ? story && time > 0.75 && time < 5.9 : near === "near";
  const o = story && dock ? dock.out : 0, b = story && dock ? dock.back : 0, narrow = Math.max(1, 1.3 / camera.aspect);
  const look = V(0, 0, 0), pos = V(0, 0, 0);
  if (close) {
    const wide = Math.max(0.17, Math.min(1.25, 0.155 + 0.86 * o + 0.8 * b)) * 2.1 * narrow;
    look.copy(J).add(V(b * 0.42 + 0.02, o * 0.42, 0)); pos.copy(look).add(V(-0.62, 0.36, 0.62).multiplyScalar(wide));
    look.y *= side; pos.y *= side;
  } else {
    look.set(J.x, 0.15 * side * J.y, 0); pos.copy(look).add(V(-1, -0.6 * side, 0.86).multiplyScalar(2.3 * farSize(t) * narrow));
  }
  const share = first ? 1 : 0.055;
  camera.position.lerp(pos, share); controls.target.lerp(look, share);
  $("whole").setAttribute("aria-pressed", String(!close)); $("close").setAttribute("aria-pressed", String(close));
  return close;
}
function farSize(t) { return Math.max(t.size[1] + t.docks.sides.length * types[t.docks.mini].size[1], t.size[0]) / 2; }
const names = {}, leads = $("leads");
for (const n in SIDE) {
  const b = document.createElement("div"); b.className = "name"; b.textContent = n; view.appendChild(b);
  const l = document.createElementNS("http://www.w3.org/2000/svg", "line"); leads.appendChild(l); names[n] = {b, l};
}
function label(close) {
  const w = view.clientWidth, h = view.clientHeight, s = Math.min(1, w / 760), p = V(0, 0, 0);
  for (const n in names) {
    const {b, l} = names[n];
    let on = close && dock && now.kind === "docking" && time > 0.75 && NAMES[dock.k].includes(n);
    if ((n === "winch" || n === "latch") && clearness < 0.6) on = false;
    if (n === "fork" && time > 3.4) on = false;
    if (on) { p.copy(dock.at[n]).project(camera); on = p.z < 1 && Math.abs(p.x) < 1 && Math.abs(p.y) < 1; }
    b.style.display = l.style.display = on ? "" : "none";
    if (!on) continue;
    const x = (p.x + 1) / 2 * w, y = (1 - p.y) / 2 * h, o = (LATE[dock.k] || {})[n] || SIDE[n];
    const X = Math.max(46, Math.min(w - 46, x + o[0] * Math.max(0.7, s))), Y = Math.max(96, Math.min(h - 170, y + o[1] * Math.max(0.8, s)));
    b.style.left = X + "px"; b.style.top = Y + "px";
    for (const [key, v] of [["x1", x], ["y1", y], ["x2", X], ["y2", Y]]) l.setAttribute(key, v);
  }
}
function see(first) {
  const story = now.kind === "docking" && near === "auto" && time >= 4.9 && time < 5.9;
  const want = $("inside").checked || story ? 1 : 0;
  if (want === clearness && !first) return;
  inkOf("spar").visible = want > 0 || clearness > 0.01;
  clearness = first ? want : clearness + Math.sign(want - clearness) * Math.min(Math.abs(want - clearness), 0.07);
  for (const k of ["wing", "body"]) {
    const m = painted(k), thin = clearness > 0.01; m.opacity = mix(1, 0.2, clearness);
    if (m.transparent !== thin) { m.transparent = thin; m.depthWrite = !thin; m.needsUpdate = true; }
  }
}
function stopPlay() { playing = false; $("play").textContent = time >= 5.99 ? "Again" : "Play"; }
STEPS.forEach((s, i) => {
  const b = document.createElement("button"); b.textContent = s[0];
  b.onclick = () => { stopPlay(); near = "auto"; tween = i + (i === 5 ? 0.999 : i === 0 ? 0.02 : 0.8); follow = true; };
  $("steps").appendChild(b);
});
$("play").onclick = () => {
  if (playing) { stopPlay(); return; }
  if (time >= 5.99) time = 0;
  tween = null; playing = true; near = "auto"; follow = true; $("play").textContent = "Pause";
};
$("time").oninput = () => { stopPlay(); tween = null; time = +$("time").value; follow = true; $("play").textContent = "Play"; };
$("whole").onclick = () => { near = "far"; follow = true; };
$("close").onclick = () => { near = "near"; follow = true; };
controls.addEventListener("start", () => { follow = false; });
function words(S) {
  const o = S.fork.arms.map(a => a.open[2][2]), forkTall = Math.abs(o[0] - o[1]);
  const said = {LINE: cm(S.line), FORK: cm(forkTall), HALF: cm(forkTall / 2), CLEAR: cm(S.gap - S.pin)};
  STEPS.forEach(s => { s[1] = s[1].replace(/LINE|FORK|HALF|CLEAR/g, k => said[k]); });
}
let last = performance.now();
function dockFrame(at) {
  const dt = Math.max(0, Math.min(0.05, (at - last) / 1000)); last = at;
  const joined = now.kind !== "all";
  see(false);
  if (now.kind === "docking" && dock) {
    if (playing) { time += dt / LONG[Math.min(5, Math.floor(time))]; if (time >= 6) { time = 5.9999; stopPlay(); } }
    else if (tween !== null) {
      const d = tween - time; time += Math.sign(d) * Math.min(Math.abs(d), dt * Math.max(0.9, Math.abs(d) * 2.2));
      if (Math.abs(tween - time) < 0.002) { time = tween; tween = null; }
    }
    time = Math.min(time, 5.9999); $("time").value = time; pose();
  }
  if (joined && follow) aim(false);
  label(joined && $("close").getAttribute("aria-pressed") === "true");
}
"""
