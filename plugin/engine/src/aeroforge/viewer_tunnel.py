"""The "Wind tunnel" tab of viewer.html (P6): the data of a P4 `tunnel/<finalist>.json` inlined
into the page, and the page's script for it.

The tab draws the panels of the VLM coloured by delta Cp (diverging scale, fixed across alphas),
streamlines integrated through the velocity grid of the chosen alpha (RK4, a fixed step, seeded
upstream), and CL, CD and Cm against alpha with the current alpha marked. three.js is the viewer's
own (same importmap); the data is inline, so the tab needs nothing else."""

import json

from aeroforge.constants import number
from aeroforge.errors import SpecError
from aeroforge.viewer_lbm import CSS as LBM_CSS
from aeroforge.viewer_lbm import lbm_config, lbm_js, lbm_side


def _decimals() -> int:
    """Decimals of velocity [m/s] and delta Cp as written in the page (the file keeps 5)."""
    return int(number("viewer_tunnel_decimals"))


def max_page_bytes() -> float:
    """Size limit of viewer.html (`viewer_page_max_mb`, assumed)."""
    return number("viewer_page_max_mb") * 1e6


def _flat(rows: list) -> list[float]:
    """Nested lists of numbers flattened, rounded to viewer_tunnel_decimals."""
    out: list[float] = []
    stack = [rows]
    while stack:
        item = stack.pop()
        if isinstance(item, (list, tuple)):
            stack.extend(reversed(item))
        else:
            out.append(round(float(item), _decimals()))
    return out


def _direction(v: list[float]) -> list[float]:
    """Unit vector of a freestream velocity (the LBM inlet's direction at that alpha)."""
    n = sum(c * c for c in v) ** 0.5
    return [round(c / n, 6) for c in v]


def tunnel_payload(res: dict) -> dict[str, object]:
    """What the page needs of a tunnel file (its dict): panels, grid, one frame per alpha (the
    sweep's, plus the cruise point's own), the sweep rows, limitations and numbers to show."""
    pn, field = res["panels"], res["field"]
    frames = [
        {
            "alpha": f["alpha_deg"],
            "cruise": False,
            "cp": [round(c, _decimals()) for c in f["delta_cp"]],
            "v": _flat(f["velocity_ms"]),
            "fs": _direction(f["freestream_ms"]),
        }
        for f in res.get("frames", [])
    ]
    frames.append(
        {
            "alpha": pn["alpha_deg"],
            "cruise": True,
            "cp": [round(c, _decimals()) for c in pn["delta_cp"]],
            "v": _flat(field["velocity_ms"]),
            "fs": _direction(field["freestream_ms"]),
        }
    )
    frames.sort(key=lambda f: float(f["alpha"]))  # type: ignore[arg-type]
    dp, flow = res["design_point"], res["flow"]
    return {
        "finalist": res["finalist"],
        "limitations": res["limitations"],
        "swept": bool(res.get("frames")),
        "corners": [_flat(c) for c in pn["corners_m"]],
        "grid": {"x": field["x_m"], "y": field["y_m"], "z": field["z_m"]},
        "core_m": field["core_radius_m"],
        "freestream_ms": field["freestream_ms"],
        "c_ref_m": flow["c_ref_m"],
        "s_ref_m2": flow.get("s_ref_m2", 0.0),
        "speed_ms": flow["speed_ms"],
        "sweep": [
            {k: r[k] for k in ("alpha_deg", "cl", "cd", "cd_induced", "cm", "l_over_d")}
            for r in res["sweep"]
        ],
        "cruise": {k: dp[k] for k in ("alpha_deg", "cl", "cd", "cm", "l_over_d")},
        "derived": res["derived"],
        "frames": frames,
        "seed_back_chords": number("viewer_tunnel_seed_chords"),
        "seed_grid": [int(number(k)) for k in ("viewer_tunnel_seeds_y", "viewer_tunnel_seeds_z")],
        "step_cells": number("viewer_tunnel_step_cells"),
        "max_steps": int(number("viewer_tunnel_max_steps")),
        **{k: number(f"viewer_tunnel_{k}") for k in ("speed_clamp", "cp_quantile")},
        "lbm": lbm_config(),
    }


def check_payload(p: dict) -> None:
    """Every frame holds its arrays, of the lengths the panel list and the grid fix (SpecError
    otherwise): the page would draw nonsense from a ragged file."""
    n, g = len(p["corners"]), p["grid"]  # type: ignore[arg-type]
    cells = len(g["x"]) * len(g["y"]) * len(g["z"])
    if not p["frames"]:
        raise SpecError("tunnel file has no frames")
    for f in p["frames"]:  # type: ignore[attr-defined]
        if len(f["cp"]) != n:
            raise SpecError(f"tunnel frame {f['alpha']}: {len(f['cp'])} delta_cp for {n} panels")
        if len(f["v"]) != 3 * cells:
            raise SpecError(f"tunnel frame {f['alpha']}: velocity grid is not {cells} cells")


def tunnel_pieces(res: dict) -> dict[str, str]:
    """The page parts of the tab: tab bar, side panel, data script and module code."""
    p = tunnel_payload(res)
    check_payload(p)
    data = json.dumps(p, separators=(",", ":")).replace("</", "<\\/")
    return {
        "tabs": TABS,
        "side": SIDE.replace("__LBM__", lbm_side(p["lbm"])),  # type: ignore[arg-type]
        "data": f'<script id="tunnel" type="application/json">{data}</script>',
        "js": TUNNEL_JS + lbm_js().replace("</", "<\\/"),
    }


def guard_size(page: str) -> None:
    """SpecError when the page is over viewer_page_max_mb."""
    size, limit = len(page.encode("utf-8")), max_page_bytes()
    if size > limit:
        raise SpecError(f"viewer.html is {size / 1e6:.1f} MB, over {limit / 1e6:.0f} MB")


CSS = (
    LBM_CSS
    + """
#tabs{position:absolute;left:12px;top:10px;z-index:2;display:flex;gap:4px}
#tabs button{font:inherit;padding:4px 12px;border:1px solid #b9bec9;background:#fff;cursor:pointer;
  border-radius:4px}
#tabs button.on{background:#16181d;color:#fff;border-color:#16181d}
#tside{display:none}#side.tun>:not(#tside){display:none}#side.tun #tside{display:block}
#tside .note{margin:8px 12px;padding:8px;border:1px solid #d9a441;background:#fff7e6;
  font-size:12px}
#tside .note li{margin:2px 0}#tside canvas{display:block;margin:4px 12px}
#tside input[type=range]{width:calc(100% - 24px);margin:4px 12px}
#legend{margin:4px 12px;height:12px;border:1px solid #b9bec9}
#legend+div{display:flex;justify-content:space-between;margin:0 12px;font-size:11px}
"""
)

TABS = (
    '<div id="tabs"><button id="tab-model" class="on">Model</button>'
    '<button id="tab-tunnel">Wind tunnel</button></div>'
)

SIDE = (
    '<div id="tside"><h2>Wind tunnel</h2><div id="tinfo" style="margin:0 12px"></div>'
    '<input id="alpha" type="range" min="0" max="0" step="1" value="0">__LBM__'
    '<h2>Delta Cp (lower minus upper, over q)</h2><div id="legend"></div>'
    '<div><span id="lo"></span><span>0</span><span id="hi"></span></div>'
    '<canvas id="plot-cl" width="330" height="130"></canvas>'
    '<canvas id="plot-cd" width="330" height="130"></canvas>'
    '<canvas id="plot-cm" width="330" height="130"></canvas>'
    '<h2>Limitations</h2><div class="note"><ul id="limits"></ul></div></div>'
)

TUNNEL_JS = r"""
const T = JSON.parse(document.getElementById("tunnel").textContent);
const tunnelGroup = new THREE.Group(); tunnelGroup.visible = false; scene.add(tunnelGroup);
const sideEl = document.getElementById("side");
const NP = T.corners.length,
  cpAll = T.frames.flatMap(f => f.cp.map(Math.abs)).sort((a, b) => a - b),
  cpMax = Math.max(0.05, cpAll[Math.floor(T.cp_quantile * (cpAll.length - 1))]);  // clamp scale
function diverge(c) {  // blue (negative) - white - red (positive), clamped at +-cpMax
  const t = Math.max(-1, Math.min(1, c / cpMax));
  return t < 0 ? [1 + t * 0.78, 1 + t * 0.55, 1] : [1, 1 - t * 0.55, 1 - t * 0.78];
}
document.getElementById("legend").style.background =
  "linear-gradient(90deg,rgb(" + diverge(-cpMax).map(v => Math.round(v * 255)) + "),#fff,rgb("
  + diverge(cpMax).map(v => Math.round(v * 255)) + "))";
document.getElementById("lo").textContent = (-cpMax).toFixed(2);
document.getElementById("hi").textContent = cpMax.toFixed(2) + " (clamped)";
document.getElementById("limits").innerHTML =
  T.limitations.map(s => "<li></li>").join("");
document.querySelectorAll("#limits li").forEach((li, i) => { li.textContent = T.limitations[i]; });
if (!T.swept) {
  const li = document.createElement("li");
  li.textContent = "this tunnel file has only the cruise point: run tunnel again for the sweep";
  document.getElementById("limits").appendChild(li);
}
// panels: two triangles each, flat colour per panel
const pos = new Float32Array(NP * 6 * 3), col = new Float32Array(NP * 6 * 3);
const order = [0, 1, 2, 0, 2, 3];
T.corners.forEach((c, i) => order.forEach((k, j) => {
  for (let a = 0; a < 3; a++) pos[(i * 6 + j) * 3 + a] = c[k * 3 + a];
}));
const pgeo = new THREE.BufferGeometry();
pgeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
pgeo.setAttribute("color", new THREE.BufferAttribute(col, 3));
const pmesh = new THREE.Mesh(pgeo, new THREE.MeshBasicMaterial(
  {vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1,
   polygonOffsetUnits: 1}));
tunnelGroup.add(pmesh);
tunnelGroup.add(new THREE.LineSegments(new THREE.EdgesGeometry(pgeo, 1),
  new THREE.LineBasicMaterial({color: 0x333a48, transparent: true, opacity: 0.35})));
// panel geometry for the stop test: centroid, radius, the two triangles
const panelTris = T.corners.map(c => {
  const P = k => [c[k * 3], c[k * 3 + 1], c[k * 3 + 2]];
  const q = [P(0), P(1), P(2), P(3)];
  const ctr = [0, 1, 2].map(a => (q[0][a] + q[1][a] + q[2][a] + q[3][a]) / 4);
  const r = Math.max(...q.map(p => Math.hypot(p[0] - ctr[0], p[1] - ctr[1], p[2] - ctr[2])));
  return {ctr, r, tris: [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]};
});
function distTri(p, [a, b, c]) {  // distance from p to triangle abc (Ericson)
  const sub = (u, v) => [u[0] - v[0], u[1] - v[1], u[2] - v[2]];
  const dot = (u, v) => u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  const ab = sub(b, a), ac = sub(c, a), ap = sub(p, a);
  const d1 = dot(ab, ap), d2 = dot(ac, ap);
  let q;
  const at = (s, t) => [a[0] + s * ab[0] + t * ac[0], a[1] + s * ab[1] + t * ac[1],
    a[2] + s * ab[2] + t * ac[2]];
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
  return Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
}
function nearPanel(p) {  // true within the vortex core radius of any panel
  for (const pt of panelTris) {
    const d = Math.hypot(p[0] - pt.ctr[0], p[1] - pt.ctr[1], p[2] - pt.ctr[2]);
    if (d > pt.r + T.core_m) continue;
    if (pt.tris.some(t => distTri(p, t) < T.core_m)) return true;
  }
  return false;
}
// velocity grid: trilinear interpolation, speed clamped at speed_clamp x freestream
const gx = T.grid.x, gy = T.grid.y, gz = T.grid.z, NX = gx.length, NY = gy.length, NZ = gz.length;
const vinf = Math.hypot(...T.freestream_ms), vmax = T.speed_clamp * vinf;
function cell(g, v) {
  if (v < g[0] || v > g[g.length - 1]) return null;
  let lo = 0, hi = g.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (g[m] <= v) lo = m; else hi = m; }
  return [lo, (v - g[lo]) / (g[lo + 1] - g[lo])];
}
function velocity(V, p) {  // null outside the grid
  const cx = cell(gx, p[0]), cy = cell(gy, p[1]), cz = cell(gz, p[2]);
  if (!cx || !cy || !cz) return null;
  const out = [0, 0, 0];
  for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) for (let k = 0; k < 2; k++) {
    const w = (i ? cx[1] : 1 - cx[1]) * (j ? cy[1] : 1 - cy[1]) * (k ? cz[1] : 1 - cz[1]);
    const o = (((cx[0] + i) * NY + cy[0] + j) * NZ + cz[0] + k) * 3;
    for (let a = 0; a < 3; a++) out[a] += w * V[o + a];
  }
  const s = Math.hypot(...out);
  if (s > vmax) for (let a = 0; a < 3; a++) out[a] *= vmax / s;
  return out;
}
const stepLen = T.step_cells * Math.min((gx[1] - gx[0]), (gy[1] - gy[0]), (gz[1] - gz[0]));
function rk4(V, p) {  // one step of dp/ds = v/|v|, fixed length; null when the flow leaves the grid
  const dir = q => { const v = velocity(V, q); if (!v) return null;
    const s = Math.hypot(...v); return s < 1e-9 ? null : v.map(c => c / s); };
  const add = (q, d, h) => [q[0] + h * d[0], q[1] + h * d[1], q[2] + h * d[2]];
  const k1 = dir(p); if (!k1) return null;
  const k2 = dir(add(p, k1, stepLen / 2)); if (!k2) return null;
  const k3 = dir(add(p, k2, stepLen / 2)); if (!k3) return null;
  const k4 = dir(add(p, k3, stepLen)); if (!k4) return null;
  return [0, 1, 2].map(a => p[a] + stepLen / 6 * (k1[a] + 2 * k2[a] + 2 * k3[a] + k4[a]));
}
// seeds: a plane upstream of the aircraft (at least seed_back_chords chords ahead of its nose, or
// the grid's edge when that is nearer), across the span and a little beyond the tips
const lo3 = [0, 1, 2].map(a => Math.min(...T.corners.map(c => Math.min(c[a], c[3 + a], c[6 + a],
  c[9 + a]))));
const hi3 = [0, 1, 2].map(a => Math.max(...T.corners.map(c => Math.max(c[a], c[3 + a], c[6 + a],
  c[9 + a]))));
const seedX = Math.max(gx[0] + stepLen, lo3[0] - T.seed_back_chords * T.c_ref_m);
const halfSpan = (hi3[1] - lo3[1]) / 2, midY = (hi3[1] + lo3[1]) / 2, midZ = (hi3[2] + lo3[2]) / 2;
const seeds = [];
const [nY, nZ] = T.seed_grid, zHalf = Math.max(0.06 * halfSpan, (hi3[2] - lo3[2]) / 2 + 0.02);
for (let i = 0; i < nY; i++) for (let j = 0; j < nZ; j++)
  seeds.push([seedX, midY + (i / (nY - 1) * 2 - 1) * 1.15 * halfSpan,
    midZ + (j / (nZ - 1) * 2 - 1) * zHalf]);
const lines = new THREE.Group(); tunnelGroup.add(lines);
function streamlines(f) {
  lines.children.forEach(o => { o.geometry.dispose(); o.material.dispose(); });
  lines.clear();
  const pts = [], cols = [];
  for (const s of seeds) {
    let p = s, prev = null;
    for (let n = 0; n < T.max_steps; n++) {
      const q = rk4(f.v, p);
      if (!q || nearPanel(q)) break;
      const sp = Math.hypot(...velocity(f.v, q)) / vinf;
      const c = Math.min(1, Math.max(0, (sp - 0.8) / 0.6));
      const rgb = [0.25 + 0.7 * c, 0.45, 0.8 - 0.6 * c];
      pts.push(...p, ...q); cols.push(...(prev || rgb), ...rgb); prev = rgb; p = q;
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(cols, 3));
  lines.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({vertexColors: true})));
}
// plots of the sweep
function plot(id, title, ys, ys2, a0) {
  const cv = document.getElementById(id), g = cv.getContext("2d"), W = cv.width, H = cv.height;
  const xs = T.sweep.map(r => r.alpha_deg), all = [...ys, ...(ys2 || [])];
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  let y0 = Math.min(...all), y1 = Math.max(...all); if (y1 - y0 < 1e-9) { y0 -= 1; y1 += 1; }
  const m = {l: 44, r: 8, t: 18, b: 22};
  const X = x => m.l + (x - x0) / (x1 - x0) * (W - m.l - m.r);
  const Y = y => H - m.b - (y - y0) / (y1 - y0) * (H - m.t - m.b);
  g.clearRect(0, 0, W, H); g.font = "11px system-ui"; g.fillStyle = "#16181d";
  g.strokeStyle = "#b9bec9"; g.strokeRect(m.l, m.t, W - m.l - m.r, H - m.t - m.b);
  g.fillText(title, m.l, 12);
  g.fillText(y1.toPrecision(3), 2, m.t + 8); g.fillText(y0.toPrecision(3), 2, H - m.b);
  g.fillText(x0 + "", m.l - 6, H - 8); g.fillText(x1 + " deg", W - m.r - 30, H - 8);
  if (y0 < 0 && y1 > 0) { g.strokeStyle = "#dde0e6"; g.beginPath();
    g.moveTo(m.l, Y(0)); g.lineTo(W - m.r, Y(0)); g.stroke(); }
  const line = (v, colour, dash) => { g.strokeStyle = colour; g.setLineDash(dash); g.beginPath();
    v.forEach((y, i) => i ? g.lineTo(X(xs[i]), Y(y)) : g.moveTo(X(xs[i]), Y(y))); g.stroke();
    g.setLineDash([]); };
  line(ys, "#2b5cd6", []); if (ys2) line(ys2, "#8a93a6", [4, 3]);
  g.strokeStyle = "#d4361f"; g.beginPath(); g.moveTo(X(a0), m.t); g.lineTo(X(a0), H - m.b);
  g.stroke();
  const here = ys[xs.reduce((b, x, i) => Math.abs(x - a0) < Math.abs(xs[b] - a0) ? i : b, 0)];
  g.fillStyle = "#d4361f"; g.beginPath(); g.arc(X(a0), Y(here), 3.5, 0, 7); g.fill();
}
const slider = document.getElementById("alpha");
slider.max = T.frames.length - 1;
slider.value = T.frames.findIndex(f => f.cruise);
function show(i) {
  const f = T.frames[i];
  for (let p = 0; p < NP; p++) {
    const c = diverge(f.cp[p]);
    for (let j = 0; j < 6; j++) for (let a = 0; a < 3; a++) col[(p * 6 + j) * 3 + a] = c[a];
  }
  pgeo.attributes.color.needsUpdate = true;
  if (!window.lbmActive) streamlines(f);  // the LBM view replaces them when WebGPU runs
  window.dispatchEvent(new CustomEvent("tunnelframe", {detail: {alpha: f.alpha, fs: f.fs}}));
  const row = f.cruise ? T.cruise : T.sweep.find(r => r.alpha_deg === f.alpha);
  document.getElementById("tinfo").textContent = "alpha " + f.alpha.toFixed(1) + " deg"
    + (f.cruise ? " (cruise point)" : "") + " · CL " + row.cl.toFixed(3) + " · CD "
    + row.cd.toFixed(4) + " · Cm " + row.cm.toFixed(3) + " · L/D " + row.l_over_d.toFixed(1);
  const S = T.sweep;
  plot("plot-cl", "CL vs alpha", S.map(r => r.cl), null, f.alpha);
  plot("plot-cd", "CD vs alpha (solid total, dashed induced)", S.map(r => r.cd),
    S.map(r => r.cd_induced), f.alpha);
  plot("plot-cm", "Cm vs alpha (about the aft CG)", S.map(r => r.cm), null, f.alpha);
}
slider.addEventListener("input", () => show(+slider.value));
function tab(tunnel) {
  document.getElementById("tab-model").classList.toggle("on", !tunnel);
  document.getElementById("tab-tunnel").classList.toggle("on", tunnel);
  sideEl.classList.toggle("tun", tunnel);
  tunnelGroup.visible = tunnel;
  scene.children.forEach(o => { if (!o.isLight && o !== tunnelGroup) o.visible = !tunnel; });
  document.getElementById("hint").style.display = tunnel ? "none" : "";
  if (tunnel) show(+slider.value);
  window.dispatchEvent(new CustomEvent("tunneltab", {detail: {on: tunnel}}));
}
document.getElementById("tab-model").addEventListener("click", () => tab(false));
document.getElementById("tab-tunnel").addEventListener("click", () => tab(true));
"""
