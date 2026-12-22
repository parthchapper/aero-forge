"""Print orientation of a piece (P9): which way is up, how it turns on the bed, and whether it
fits, from its triangle mesh (millimetres).

Heuristic: among the candidate up directions, the one with the least overhang area (faces
facing down more than print_overhang_deg from vertical, the bed face excepted) that fits the bed;
on the bed the piece turns to its smallest footprint rectangle. Wing and tail pieces are given
one candidate, span vertical (the usual way LW-PLA wings are printed)."""

from dataclasses import dataclass

import numpy as np

from aeroforge.constants import number


@dataclass(frozen=True)
class Placement:
    """A piece on the bed: rotation (3x3, piece frame to bed frame), size [mm], fit, overhang."""

    rotation: np.ndarray
    size_mm: tuple[float, float, float]
    fits: bool
    overhang_mm2: float
    up: tuple[float, float, float]


def rotation_to_z(up: np.ndarray) -> np.ndarray:
    """Rotation matrix taking the unit vector `up` to +Z (Rodrigues)."""
    u = up / np.linalg.norm(up)
    z = np.array([0.0, 0.0, 1.0])
    v, c = np.cross(u, z), float(np.dot(u, z))
    if np.linalg.norm(v) < 1e-12:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * (1.0 / (1.0 + c))


def _turn(angle: float) -> np.ndarray:
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def smallest_footprint(xy: np.ndarray) -> tuple[float, float, float]:
    """(angle [rad], long side, short side) of the smallest-area bounding rectangle of points,
    searched in print_footprint_step_deg steps over a quarter turn."""
    step = np.radians(number("print_footprint_step_deg"))
    best = (0.0, np.inf, np.inf)
    for a in np.arange(0.0, np.pi / 2, step):
        c, s = np.cos(a), np.sin(a)
        p = xy @ np.array([[c, -s], [s, c]])
        w, h = np.ptp(p[:, 0]), np.ptp(p[:, 1])
        if w * h < best[1] * best[2]:
            best = (float(a), float(max(w, h)), float(min(w, h)))
    return best


def overhang_mm2(vertices: np.ndarray, faces: np.ndarray) -> float:
    """Area of faces needing support with +Z up: facing down more steeply than
    print_overhang_deg from vertical, faces on the bed excepted."""
    tri = vertices[faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(2 * area, 1e-12)
    limit = np.cos(np.radians(90.0 - number("print_overhang_deg")))
    on_bed = tri[:, :, 2].max(axis=1) < vertices[:, 2].min() + number("print_bed_contact_mm")
    return float(area[(nz < -limit) & ~on_bed].sum())


def fit_angle(long_mm: float, short_mm: float, bed_x: float, bed_y: float) -> float | None:
    """A turn [rad] at which a long x short rectangle fits a bed_x x bed_y bed (0 when square
    on fits, a diagonal turn when only that does), None when no turn fits."""
    step = np.radians(number("print_footprint_step_deg"))
    for a in np.arange(0.0, np.pi / 2 + step / 2, step):
        c, s = np.cos(a), np.sin(a)
        if long_mm * c + short_mm * s <= bed_x and long_mm * s + short_mm * c <= bed_y:
            return float(a)
    return None


def _candidate(
    vertices: np.ndarray, faces: np.ndarray, up: np.ndarray, bed_mm: np.ndarray
) -> Placement:
    """The placement with `up` vertical: smallest footprint, long side along X, then turned
    diagonally when only that fits the bed."""
    margin = 2 * number("print_bed_margin_mm")
    r = rotation_to_z(np.asarray(up, dtype=float))
    r = _turn(-smallest_footprint((vertices @ r.T)[:, :2])[0]) @ r
    size = np.ptp(vertices @ r.T, axis=0)
    if size[0] < size[1]:  # long side along X
        r, size = _turn(np.pi / 2) @ r, size[[1, 0, 2]]
    turn = fit_angle(size[0], size[1], bed_mm[0] - margin, bed_mm[1] - margin)
    if turn:
        r = _turn(turn) @ r
    fits = turn is not None and bool(size[2] <= bed_mm[2] - margin)
    size = np.ptp(vertices @ r.T, axis=0)
    over = overhang_mm2(vertices @ r.T, faces)
    return Placement(r, tuple(float(x) for x in size), fits, over, tuple(float(u) for u in up))


def place(
    vertices: np.ndarray, faces: np.ndarray, ups: list[np.ndarray], bed_mm: np.ndarray
) -> Placement:
    """The best placement of a piece among the up candidates: fitting ones first, then the least
    overhang, then the lowest."""
    found = [_candidate(vertices, faces, up, bed_mm) for up in ups]
    return min(found, key=lambda p: (not p.fits, p.overhang_mm2, p.size_mm[2]))


def placed_vertices(vertices: np.ndarray, p: Placement, bed_margin_mm: float) -> np.ndarray:
    """Vertices on the bed: rotated, then moved so the piece sits at the bed corner plus margin."""
    v = vertices @ p.rotation.T
    return v - v.min(axis=0) + np.array([bed_margin_mm, bed_margin_mm, 0.0])
