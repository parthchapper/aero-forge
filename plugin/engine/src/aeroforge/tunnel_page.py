"""`wind_tunnel.html` (plan 4, T1 part B): the solid aircraft, air lines coloured by speed and the
pressure on its skin, at several angles. `report` writes it beside viewer.html on every run.

Lift, drag and lift / drag on the page are the engine's own (`tunnel/<finalist>.json`). The air is
for looking at (tunnel_panels.py). The page never stops a run: when the air cannot be solved it
shows the model alone and says so."""

import base64
import itertools
import json
import logging
from pathlib import Path

import numpy as np

import aeroforge.shapes as sh
from aeroforge.constants import constant, number
from aeroforge.facet_query import slice_section
from aeroforge.mesh import read_glb
from aeroforge.models import Body, Design, Surface
from aeroforge.tunnel_page_html import PAGE, PAGE_FILE
from aeroforge.tunnel_panels import Flow
from aeroforge.tunnel_shape import MIRROR, Patch, Shape, panel_data

log = logging.getLogger(__name__)
NO_AIR = "The air around this shape could not be worked out, so this page shows the model only."
PER_METRE = 26  # air lines per metre of leading edge
UNITS = 8000  # line points are stored in 1/8000 m (the script divides by the same number)
OFF_M = 0.006  # start points this far above and below the leading edge
CHECK_M = 0.0015  # a line is checked against the aircraft at least this often
NOSE_RING_AT = 0.12  # share of a body's length where the ring of start points sits

# --- start points ----------------------------------------------------------------------------


def _wing_seeds(s: Surface, main: bool) -> list[np.ndarray]:
    """Start points above and below one leading edge, and a ring round its tip."""
    out = []
    le = np.array([c.le_m for c in s.sections])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(le, axis=0), axis=1))]
    cant = np.radians([c.cant_deg for c in s.sections])
    n = max(5, int(d[-1] * PER_METRE * (1.0 if main else 0.7)))
    for t in np.r_[np.linspace(0.1, 0.975, n), 0.995, 1.012, 1.03] * d[-1]:
        p = np.array([np.interp(t, d, le[:, k]) for k in range(3)])
        if t > d[-1]:
            p = le[-1] + (t - d[-1]) * (le[-1] - le[-2]) / np.linalg.norm(le[-1] - le[-2])
        c = np.interp(t, d, cant)
        normal = np.array([0, -np.sin(c), np.cos(c)])
        out += [p + [-0.012, 0, 0] + side * OFF_M * normal for side in (1, -1)]
    tip, chord, c = le[-1], s.sections[-1].chord_m, cant[-1]
    for turn in np.radians(np.arange(0, 360, 60)):  # a ring round the tip shows its vortex
        across = np.array([0, np.cos(turn + c), np.sin(turn + c)])
        out.append(tip + [0.9 * chord, 0, 0] + 0.16 * chord * across)
    return out


def _nose_ring(b: Body, points: int) -> np.ndarray:
    """A ring just off the skin behind a body's nose."""
    if b.facets is None:
        ring = sh.body_rings(b, np.array([NOSE_RING_AT]), points)[0]
        axis = ring.mean(0)
        return axis + (ring - axis) * (1.3 if b.mirrored else 1.12)
    x = NOSE_RING_AT * b.length_m
    width, height, _, mid = slice_section(b.facets, x)
    cos, sin = sh.unit_ring(points)
    y, z = 0.5 * width * cos, 0.5 * height * sin
    ring = np.stack([np.zeros(points), y, z], 1) * (1.5 if b.mirrored else 1.3)
    return ring + np.asarray(b.nose_m) + [x, 0, mid]


def seeds_for(design: Design, both_sides: bool = False) -> np.ndarray:
    """Start points of the air lines: along every leading edge, round each tip and each nose. The
    right side only, which the page mirrors, unless the two sides differ."""
    out: list[np.ndarray] = []
    left: list[np.ndarray] = []
    for s in design.surfaces:
        fin = max(abs(c.le_m[1]) for c in s.sections) < 1e-6
        if s.mirrored or (both_sides and not fin):
            seeds = _wing_seeds(s, s is design.surfaces[0])
            out += seeds
            left += seeds if s.mirrored else []
    for b in design.bodies:
        ring = _nose_ring(b, 8 if b.mirrored else 16)
        out += [q for q in ring if b.mirrored or both_sides or q[1] > 1e-6]
        left += list(ring) if b.mirrored else []
    return np.array([*out, *(q * MIRROR for q in left)] if both_sides else out).reshape(-1, 3)


# --- lines -----------------------------------------------------------------------------------


def tidy(line: np.ndarray, tol: float = 0.0004, speed_tol: float = 0.012) -> np.ndarray | None:
    """Smooth a line a little, then drop points a straight piece can stand in for."""
    if len(line) < 12:
        return None
    pad = np.pad(line, ((2, 2), (0, 0)), mode="edge")
    smooth = np.zeros_like(line)
    for i, w in enumerate((0.1, 0.2, 0.4, 0.2, 0.1)):
        smooth += w * pad[i : i + len(line)]
    smooth[[0, -1]] = line[[0, -1]]
    q = smooth * [1, 1, 1, tol / speed_tol]
    keep, stack = np.zeros(len(q), bool), [(0, len(q) - 1)]
    keep[[0, -1]] = True
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        d = q[j] - q[i]
        t = np.clip(((q[i + 1 : j] - q[i]) @ d) / max(d @ d, 1e-18), 0, 1)
        gap = np.linalg.norm(q[i + 1 : j] - q[i] - t[:, None] * d, axis=1)
        k = int(gap.argmax())
        if gap[k] > tol or j - i > 14:
            k = k + i + 1 if gap[k] > tol else (i + j) // 2
            keep[k] = True
            stack += [(i, k), (k, j)]
    return smooth[keep]


def sharpest(line: np.ndarray) -> float:
    """Largest turn between two pieces of a line [deg]."""
    d = np.diff(line[:, :3], axis=0)
    n = np.linalg.norm(d, axis=1)
    d = d[n > 1e-7] / n[n > 1e-7][:, None]
    return float(np.degrees(np.arccos(np.clip((d[:-1] * d[1:]).sum(1), -1, 1))).max())


def between(line: np.ndarray, gap: float = CHECK_M) -> np.ndarray:
    """Points of the drawn line (straight between its points), at most `gap` apart."""
    p = line[:, :3]
    out = [p[-1:]]
    for a, b in itertools.pairwise(p):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / gap)))
        out.append(a + (b - a) * np.linspace(0, 1, n, endpoint=False)[:, None])
    return np.vstack(out)


def good_lines(flow: Flow, alpha: float, seeds: np.ndarray, box: list[float]) -> list[np.ndarray]:
    """The lines worth drawing: from end to end, without a kink, and outside the aircraft."""
    x0, x1, span = box[:3]
    out = []
    for raw in flow.lines(alpha, seeds, x0 - 0.22 * span, x1 + 0.72 * span):
        whole = raw[-1, 0] > x1 + 0.7 * span and raw[0, 0] < x0 - 0.2 * span
        line = tidy(raw) if whole and np.isfinite(raw).all() else None
        if line is not None and sharpest(line) < 60:
            line[:, :3] = np.round(line[:, :3] * UNITS) / UNITS  # as the page draws it
            out.append(line)
    if not out:
        return []
    return [g for g in out if not hits(flow.shape, g, box)]


def hits(shape: Shape, line: np.ndarray, box: list[float]) -> bool:
    """Whether a drawn line passes through the aircraft (`box`: its x range first)."""
    pts = between(line)
    pts = pts[(pts[:, 0] >= box[0] - 0.01) & (pts[:, 0] <= box[1] + 0.01)]
    return bool(shape.inside(pts, None).any())


# --- the model -------------------------------------------------------------------------------

Mesh = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]


def _corner_sums(p: Patch, values: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """A number per grid point: the mean of the visible panels round it; a point inside another
    part takes the nearest visible value."""
    rows, cols, _ = p.grid.shape
    total, weight = np.zeros((rows, cols, values.shape[-1])), np.zeros((rows, cols, 1))
    for dr in (0, 1):
        for dc in (0, 1):
            at = (slice(dr, rows - 1 + dr), slice(dc, cols - 1 + dc))
            total[at] += values
            weight[at] += seen[..., None]
    if p.kind == "body":  # the ring closes on itself
        for arr in (total, weight):
            arr[:, 0] = arr[:, -1] = arr[:, 0] + arr[:, -1]
    c = total / np.maximum(weight, 1)
    hidden = weight[..., 0] == 0
    if hidden.any() and not hidden.all():
        have, miss = np.argwhere(~hidden), np.argwhere(hidden)
        pick = have[((miss[:, None] - have[None]) ** 2).sum(2).argmin(1)]
        c[miss[:, 0], miss[:, 1]] = c[pick[:, 0], pick[:, 1]]
    return c


def _pieces(p: Patch) -> list[tuple[slice, slice]]:
    """The parts of a grid that are shaded smoothly: all of it, or cut at a flat wing's folds."""
    rows, cols, _ = p.grid.shape
    r, c = [0, *p.folds[0], rows - 1], [0, *p.folds[1], cols - 1]
    return [
        (slice(a, b + 1), slice(d, e + 1))
        for a, b in itertools.pairwise(r)
        for d, e in itertools.pairwise(c)
    ]


def _normals(p: Patch, rows: slice, cols: slice) -> np.ndarray:
    """Smooth normals of the grid points of one piece."""
    quads = p.quads[rows.start : rows.stop - 1, cols.start : cols.stop - 1]
    _, nor, area, _ = panel_data(quads.reshape(-1, 4, 3))
    face = (nor * area[:, None]).reshape(*quads.shape[:2], 3)
    n = np.zeros((quads.shape[0] + 1, quads.shape[1] + 1, 3))
    for dr in (0, 1):
        for dc in (0, 1):
            n[dr : n.shape[0] - 1 + dr, dc : n.shape[1] - 1 + dc] += face
    if p.kind == "body":
        n[:, 0] = n[:, -1] = n[:, 0] + n[:, -1]
    return n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-30)


def skin_mesh(flow: Flow) -> Mesh:
    """Vertices, triangles, smooth normals and three pressure numbers per vertex:
    Cp(angle) = 1 - (a cos^2 + 2 b cos sin + c sin^2)."""
    pos, tri, nrm, coef, base = [], [], [], [], 0
    vx, vz = flow.skin
    for p, ii in zip(flow.shape.patches, flow.index, strict=True):
        seen = ii >= 0
        k = ii[seen]
        val = np.zeros((*ii.shape, 3))
        val[seen] = np.stack([(vx[k] ** 2).sum(1), (vx[k] * vz[k]).sum(1), (vz[k] ** 2).sum(1)], 1)
        c = _corner_sums(p, val, seen)
        for rows, cols in _pieces(p):
            grid = p.grid[rows, cols]
            ids = base + np.arange(grid.shape[0] * grid.shape[1]).reshape(grid.shape[:2])
            a, b, d, e = ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:]
            faces = np.stack([a, b, d, a, d, e], -1).reshape(-1, 3)
            tri.append(faces[:, ::-1] if p.flip else faces)
            pos.append(grid.reshape(-1, 3))
            nrm.append(_normals(p, rows, cols).reshape(-1, 3))
            coef.append(c[rows, cols].reshape(-1, 3))
            base += ids.size
    return np.concatenate(pos), np.concatenate(tri), np.concatenate(nrm), np.concatenate(coef)


def glb_mesh(glb: Path) -> Mesh:
    """The same arrays from the finished model (assembly.glb), without pressure: what the page
    shows when the air cannot be solved. The propellers are left out, the page draws its own."""
    pos, nrm = [], []
    for m in read_glb(glb):
        if m.kind not in ("prop", "internal"):
            corners = m.vertices[m.faces]
            n = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            n /= np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]
            pos.append(corners.reshape(-1, 3))
            nrm.append(np.repeat(n, 3, axis=0))
    p = np.concatenate(pos)
    return p, np.arange(len(p)).reshape(-1, 3), np.concatenate(nrm), np.zeros_like(p)


def props(design: Design) -> list[dict]:
    """Each propeller: hub, side, blade loft (+z blade) and spinner size."""
    out = []
    for p in design.propulsors:
        rings = np.array(sh.blade_rings(p, 16)) - np.asarray(p.hub_m)
        spinner = [number(f"spinner_{k}_frac") * p.diameter_m for k in ("radius", "length")]
        for side in (np.ones(3), MIRROR) if p.mirrored else (np.ones(3),):
            out.append(
                {
                    "hub": list(np.asarray(p.hub_m) * side),
                    "blade": (rings * side).round(5).tolist(),
                    "spinner": spinner,
                    "aft": bool(p.pusher),
                }
            )
    return out


# --- the page --------------------------------------------------------------------------------


def b64(a: np.ndarray, kind: str) -> str:
    """A typed array as text."""
    return base64.b64encode(np.ascontiguousarray(a, dtype=kind).tobytes()).decode()


def _numbers(tun: dict, alpha: float) -> dict[str, float]:
    """Lift, drag and lift / drag at one angle, from the engine's sweep."""
    al = [r["alpha_deg"] for r in tun["sweep"]]
    return {
        k: round(float(np.interp(alpha, al, [r[k] for r in tun["sweep"]])), 4)
        for k in ("cl", "cd", "l_over_d")
    }


def _angles(tun: dict) -> list[float]:
    """Every 2 deg with cruise in the middle, inside the engine's sweep."""
    cruise, n = tun["design_point"]["alpha_deg"], int(number("tunnel_page_angles"))
    al = [r["alpha_deg"] for r in tun["sweep"]]
    steps = cruise + 2.0 * (np.arange(n) - n // 2)
    return [round(float(a), 2) for a in steps if a == cruise or al[0] <= a <= al[-1]]


def _model(mesh: Mesh) -> dict[str, object]:
    """The page's arrays of the solid model, and the box round it."""
    pos, tri, nrm, coef = mesh
    span = 2 * abs(pos[:, 1]).max()
    ends = (pos[:, 0].min(), pos[:, 0].max(), span, pos[:, 2].min(), pos[:, 2].max())
    return {
        "box": [float(v) for v in ends],
        "pos": b64(pos, "<f4"),
        "nrm": b64(np.round(nrm * 32767), "<i2"),
        "tri": b64(tri, "<u4"),
        "coef": b64(coef, "<f4"),
    }


def _frame(alpha: float, lines: list[np.ndarray], known: dict) -> dict[str, object]:
    pts = np.concatenate(lines) if lines else np.zeros((0, 4))
    return {
        "alpha": alpha,
        "n": [len(g) for g in lines],
        "p": b64(np.round(pts[:, :3] * UNITS), "<i2"),
        "v": b64(np.clip(np.round(pts[:, 3] * 100), 0, 255), "u1"),
        **known,
    }


def air_data(design: Design, tun: dict) -> dict[str, object]:
    """The solved part of the page: model with pressure, and the air lines of every angle."""
    flow = Flow(Shape(design))
    model = _model(skin_mesh(flow))
    box: list[float] = model["box"]  # type: ignore[assignment]
    seeds = seeds_for(design, not flow.symmetric)
    seeds = seeds[~flow.shape.inside(seeds, None)]  # a start point may fall inside a pod
    if max(abs(box[1]) + 0.8 * box[2], box[2]) * UNITS > 32767:
        raise ArithmeticError("the aircraft is too large for the page's line format")
    frames = [_frame(a, good_lines(flow, a, seeds, box), _numbers(tun, a)) for a in _angles(tun)]
    if not all(f["n"] for f in frames):
        raise ArithmeticError("no air line passes the aircraft")
    own = flow.lift_area(tun["design_point"]["alpha_deg"]) / tun["flow"]["s_ref_m2"]
    return {
        **model,
        "air": True,
        "mirror": flow.symmetric,
        "own_cl": round(own, 3),
        "frames": frames,
    }


def model_only(design: Design, tun: dict | None, glb: Path) -> dict[str, object]:
    """The page without air: the finished model at cruise, with the engine's numbers if any."""
    if tun is None:
        alpha, known = 0.0, {"cl": None, "cd": None, "l_over_d": None}
    else:
        alpha = round(tun["design_point"]["alpha_deg"], 2)
        known = _numbers(tun, alpha)  # type: ignore[assignment]
    frames = [_frame(alpha, [], known)]
    return {
        **_model(glb_mesh(glb)),
        "air": False,
        "mirror": False,
        "own_cl": 0.0,
        "note": NO_AIR,
        "frames": frames,
    }


def page_data(
    design: Design, tun: dict | None, glb: Path, name: str, finalist: str, banner: str = ""
) -> dict[str, object]:
    """Everything the page shows; `tun` is the design's tunnel file, None when there is none."""
    data: dict[str, object] | None = None
    if tun is not None:
        try:
            data = air_data(design, tun)
        except Exception as exc:  # the page is for looks: whatever goes wrong, the run goes on
            log.warning("no air lines for %s: %s: %s", finalist, type(exc).__name__, exc)
    data = model_only(design, tun, glb) if data is None else data
    flow = tun["flow"] if tun else {}
    point = tun["design_point"] if tun else {}
    return data | {
        "name": name,
        "finalist": finalist,
        "banner": banner,
        "speed": flow.get("speed_ms", 0.0),
        "q": flow.get("dynamic_pressure_pa", 0.0),
        "s_ref": flow.get("s_ref_m2", 0.0),
        "cruise": round(point.get("alpha_deg", 0.0), 2),
        "engine_cl": round(point.get("cl", 0.0), 3),
        "props": props(design),
    }


def page_html(data: dict[str, object]) -> str:
    """The self-contained page (three.js comes from cdn.jsdelivr.net)."""
    text = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    version = str(constant("constants", "viewer_three_version"))
    return PAGE.replace("__V__", version).replace("__DATA__", text)


def write_page(
    folder: Path, design: Design, tun: dict | None, glb: Path, finalist: str, banner: str = ""
) -> tuple[Path, str]:
    """Write wind_tunnel.html of a design dir; returns its path and the note it shows ("" when
    the air was solved)."""
    out = folder / PAGE_FILE
    data = page_data(design, tun, glb, folder.name, finalist, banner)
    out.write_text(page_html(data), encoding="utf-8", newline="\n")
    return out, str(data.get("note", ""))
