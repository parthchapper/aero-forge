"""The light 3D shapes of one finished drone for the team page (plan 4 T7): the outer parts of its
assembly.glb, coarser, and cut where its modules come apart."""

import base64
from pathlib import Path

import numpy as np
import trimesh

from aeroforge.constants import number
from aeroforge.docked import main_wing
from aeroforge.mesh import export_mesh, read_glb
from aeroforge.models import Body, Design, Surface
from aeroforge.split import (
    BATTERY,
    BODY,
    CAMERA,
    TAIL,
    Module,
    Piece,
    Split,
    centre_body,
    split,
    station_line,
)

RULES = "team_page_rules"
OUTER = ("surface", "body", "pod", "prop")
JOINT, SPAR = "joint_", "spar_"  # t9: what is inside the wingtips of a drone that docks
LIFTED = {BATTERY: "battery", CAMERA: "payload"}  # what lifts out through its hatch
Triangles = tuple[np.ndarray, np.ndarray]


def rule(key: str) -> float:
    """One number of data/team_page_rules.yaml."""
    return number(key, RULES)


def coarser(vertices: np.ndarray, faces: np.ndarray, cell_m: float) -> Triangles:
    """The mesh with all points of one small cube as one point, their average."""
    _, own = np.unique(np.floor(vertices / cell_m).astype(np.int64), axis=0, return_inverse=True)
    own = own.reshape(-1)
    count = np.bincount(own)
    points = np.stack([np.bincount(own, vertices[:, k]) / count for k in range(3)], axis=1)
    tri = own[faces]
    a, b, c = tri.T
    tri = tri[(a != b) & (b != c) & (a != c)]
    _, first = np.unique(np.sort(tri, axis=1), axis=0, return_index=True)
    return _compact(points, tri[np.sort(first)])


def _compact(points: np.ndarray, faces: np.ndarray) -> Triangles:
    used, new = np.unique(faces, return_inverse=True)
    return points[used], new.reshape(-1, 3)


def light(parts: dict[str, Triangles], most_faces: int) -> dict[str, Triangles]:
    """All parts at one coarseness, the finest that keeps within the number of triangles."""
    cell = rule("team_mesh_cell_m")
    while True:
        out = {n: coarser(v, f, cell) for n, (v, f) in parts.items()}
        if sum(len(f) for _, f in out.values()) <= most_faces:
            return out
        cell *= rule("team_mesh_cell_grow")


def twin(part: str) -> str:
    """The part whose shape is stored: the right one of a pair."""
    return f"{part[:-2]}_R" if part.endswith("_L") else part


def _cut(mesh: Triangles, at: np.ndarray, normal: np.ndarray) -> Triangles:
    """The side of the mesh the normal points to."""
    v, f = trimesh.intersections.slice_faces_plane(*mesh, normal, at)[:2]
    return np.asarray(v), np.asarray(f)


def _plane(d: Design, part: str, share: float) -> tuple[np.ndarray, np.ndarray]:
    """The cut through a part at a share of its length: a point on it and the way outward."""
    name = part.removesuffix("_R").removeprefix(SPAR)
    owner: Surface | Body = next(x for x in (*d.surfaces, *d.bodies) if x.name == name)
    if isinstance(owner, Body):
        nose = np.asarray(owner.nose_m, dtype=float)
        along = np.array([share * owner.length_m, 0.0, 0.0])
        return nose + along, np.array([1.0, 0.0, 0.0])
    f, pts = station_line(owner)
    at = np.array([np.interp(share, f, pts[:, k]) for k in range(3)])
    k = int(np.clip(np.searchsorted(f, share), 1, len(f) - 1))
    way = (pts[k] - pts[k - 1]) * [0.0, 1.0, 1.0]  # sections stand along x
    return at, way / np.linalg.norm(way)


def piece_mesh(d: Design, mesh: Triangles, p: Piece) -> Triangles:
    """The share of a part that belongs to one module."""
    part = twin(p.part)
    if p.start > 0.0:
        at, way = _plane(d, part, p.start)
        mesh = _cut(mesh, at, way)
    if p.end < 1.0:
        at, way = _plane(d, part, p.end)
        mesh = _cut(mesh, at, -way)
    return mesh


def _away(d: Design, sp: Split, size_m: float) -> dict[str, np.ndarray]:
    """Where each module goes when the drone is taken apart: away from the one it sits on, and
    along with it."""
    step, out = rule("team_apart_frac") * size_m, {BODY: np.zeros(3)}
    body, root = centre_body(d), d.surfaces[0].sections[0]
    middle = body.nose_m[2] if body is not None else root.le_m[2]
    by_name = {s.name: s for s in d.surfaces}
    boxes = {b.name: b for b in d.boxes}

    def way(m: Module) -> np.ndarray:
        j = m.joints[0]
        side = -1.0 if m.name.replace(",", "").split()[-1] == "left" or " left" in m.name else 1.0
        if m.kind in LIFTED:
            above = boxes[LIFTED[m.kind]].centre_m[2] >= middle
            fore = -0.6 if m.kind == CAMERA else 0.6
            return np.array([fore, 0.0, 1.0 if above and m.kind == BATTERY else -1.0])
        if j.surface is not None:
            return _plane(d, j.surface, j.station)[1] * [1.0, side, 1.0]
        if body is not None and any(p.part == body.name for p in m.pieces):
            return np.array([1.0, 0.0, 0.0])
        first = m.pieces[0].part
        if twin(first).removesuffix("_R") in by_name:  # a fin or a canard, off at its root
            s = by_name[twin(first).removesuffix("_R")]
            up = _plane(d, s.name, 0.0)[1]
            fore = -1.0 if m.name.startswith("canard") else 1.0
            return np.array([fore, 0.0, abs(up[2]) if not s.mirrored else 0.3])
        return np.array([1.0 if m.kind == TAIL else -1.0, 0.0, -0.5])  # a pod under a wing

    todo = [m for m in sp.modules if m.name != BODY]
    while todo:
        for m in [m for m in todo if m.joints[0].onto in out]:
            w = way(m)
            out[m.name] = out[m.joints[0].onto] + step * w / np.linalg.norm(w)
            todo.remove(m)
    return out


def _b64(a: np.ndarray, kind: str) -> str:
    return base64.b64encode(a.astype(kind).tobytes()).decode("ascii")


def _packed(meshes: list[Triangles], centre: np.ndarray, step: float) -> list[dict[str, object]]:
    """Points as 16 bit numbers, triangles as 16 or 32 bit ones."""
    out = []
    for v, f in meshes:
        big = len(v) > np.iinfo(np.uint16).max
        points = _b64(np.round((v - centre) / step), "<i2")
        out.append({"p": points, "f": _b64(f, "<u4" if big else "<u2"), "big": big})
    return out


def shapes(glb: Path, d: Design, apart: bool, kg: dict[str, float]) -> dict[str, object]:
    """What the page draws of one drone: its shapes, and its modules (one when it does not come
    apart) with what they weigh, their parts and the way each goes."""
    solid, inner = {}, {}
    for m in read_glb(glb):
        if m.name.startswith((JOINT, SPAR)) and m.name.endswith("_R"):
            tm = export_mesh(m, merge=True)
            inner[m.name] = (np.asarray(tm.vertices), np.asarray(tm.faces))
            continue
        lifted = m.name.removeprefix("bay_").removeprefix("hatch_") in LIFTED.values()
        if m.name == twin(m.name) and (m.kind in OUTER or (apart and lifted)):
            tm = export_mesh(m, merge=True)
            solid[m.name] = (np.asarray(tm.vertices), np.asarray(tm.faces))
    ends = np.vstack([v for v, _ in solid.values()])
    ends = np.vstack([ends, ends * [1.0, -1.0, 1.0]]) if _paired(d) else ends
    low, high = ends.min(axis=0), ends.max(axis=0)
    wing = main_wing(d).name
    docks = any(n.startswith(JOINT) for n in inner)
    parts = light(solid, int(rule("team_type_faces"))) | (inner if docks else {})
    sp = split(d) if apart else Split([Module(BODY, BODY, [Piece(p) for p in _outer(d)])], [])
    size = float(np.linalg.norm(high - low))
    away = _away(d, sp, size) if apart else {BODY: np.zeros(3)}
    meshes: list[Triangles] = []
    known: dict[Piece, int] = {}
    modules = []
    for m in sp.modules:
        held = []
        pieces = list(m.pieces)
        if m.kind in LIFTED:
            pieces += [Piece(f"{k}_{LIFTED[m.kind]}") for k in ("bay", "hatch")]
        if docks:
            pieces += _inside(wing, m.pieces, sorted(n[:-2] for n in inner if n.startswith(JOINT)))
        for p in pieces:
            key = Piece(twin(p.part), p.start, p.end)
            if key.part not in parts:
                continue
            if key not in known:
                known[key] = len(meshes)
                meshes.append(piece_mesh(d, parts[key.part], p))
            if len(meshes[known[key]][1]):
                label = [p.part[:-2].removeprefix(JOINT)] if p.part.startswith(JOINT) else []
                label = ["spar"] if p.part.startswith(SPAR) else label
                held.append([known[key], int(p.part != key.part), *label])
        g = round(1000 * kg[m.name]) if m.name in kg else None
        go = [round(float(x), 4) for x in away[m.name]]
        modules.append({"name": m.name, "kind": m.kind, "g": g, "away": go, "parts": held})
    middle = (low + high) / 2
    step = size / 60000
    return {
        "low": [round(float(x), 5) for x in low],
        "high": [round(float(x), 5) for x in high],
        "centre": middle.tolist(),
        "step": step,
        "meshes": _packed(meshes, middle, step),
        "modules": modules,
    }


def _inside(wing: str, pieces: list[Piece], joints: list[str]) -> list[Piece]:
    """The spar tubes of a module, and the wingtip joint when it holds the end of the wing."""
    out = []
    for p in pieces:
        if p.part[:-2] == wing:
            out.append(Piece(f"{SPAR}{p.part}", p.start, p.end))
            out += [Piece(f"{n}{p.part[-2:]}") for n in joints if p.end == 1.0]
    return out


def _paired(d: Design) -> bool:
    return any(x.mirrored for x in (*d.surfaces, *d.bodies, *d.propulsors))


def _outer(d: Design) -> list[str]:
    from aeroforge.models import instance_names

    every = (*d.surfaces, *d.bodies, *d.propulsors)
    return [n for x in every for n in instance_names(x.name, x.mirrored)]
