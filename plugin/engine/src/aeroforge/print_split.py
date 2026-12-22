"""Print splitting and joints (P9): the printed parts of a design cut into bed-sized pieces.

A part longer than the bed is cut by planes square to its long axis (a surface's root-to-tip line,
a body's x axis) into the fewest pieces that each fit the bed in some placement. Cuts are spread
evenly, then moved onto a nearby section station (a rib) and off any mount. Each cut gets
alignment dowel holes that straddle it, bored before the cut so the holes of neighbours line up.
A printed surface also gets its spar channel (the spar stays a rod, P8 `insert`)."""

from dataclasses import dataclass, field

import cadquery as cq
import numpy as np

from aeroforge.constants import number, numbers
from aeroforge.models import Body, Surface

BIG_M = 10.0  # half size of the cutting boxes [m]: far larger than any airframe


@dataclass(frozen=True)
class Axis:
    """A part's long axis: origin, unit direction and the part's extent along it [m]."""

    origin: np.ndarray
    direction: np.ndarray
    lo: float
    hi: float


@dataclass
class Piece:
    """One printed piece: its solid [m], part, index and the cut planes it shares."""

    part: str
    index: int
    solid: cq.Solid
    joints: list[str] = field(default_factory=list)  # names of the neighbour pieces


def _extent(solid: cq.Solid, origin: np.ndarray, direction: np.ndarray) -> tuple[float, float]:
    pts = np.array([v.toTuple() for v in solid.Vertices()])
    if len(pts) == 0:
        bb = solid.BoundingBox()
        pts = np.array([[bb.xmin, bb.ymin, bb.zmin], [bb.xmax, bb.ymax, bb.zmax]])
    s = (pts - origin) @ direction
    return float(s.min()), float(s.max())


def surface_axis(s: Surface, solid: cq.Solid, left: bool) -> Axis:
    """Root-to-tip line of a surface instance (y mirrored for the left one)."""
    a, b = np.array(s.sections[0].le_m, float), np.array(s.sections[-1].le_m, float)
    if left:
        a[1], b[1] = -a[1], -b[1]
    d = b - a
    d[0] = 0.0  # cut square to the span, not the sweep: ribs are streamwise
    if np.linalg.norm(d) < 1e-9:
        d = np.array([0.0, 0.0, 1.0])
    d = d / np.linalg.norm(d)
    lo, hi = _extent(solid, a, d)
    return Axis(a, d, lo, hi)


def sweep_line(s: Surface, left: bool) -> np.ndarray | None:
    """Unit direction of the root-to-tip quarter-chord line (None when it is the span line)."""
    q = [
        np.array(c.le_m, float) + (0.25 * c.chord_m, 0.0, 0.0)
        for c in (s.sections[0], s.sections[-1])
    ]
    d = q[1] - q[0]
    if left:
        d[1] = -d[1]
    n = float(np.linalg.norm(d))
    return d / n if n > 1e-9 and abs(d[0]) > 1e-6 * n else None


def body_axis(b: Body, solid: cq.Solid) -> Axis:
    """The body's x axis from its nose."""
    o, d = np.array(b.nose_m, float), np.array([1.0, 0.0, 0.0])
    lo, hi = _extent(solid, o, d)
    return Axis(o, d, lo, hi)


def stations(s: Surface, axis: Axis, left: bool) -> list[float]:
    """Positions of a surface's section stations (ribs) along its axis [m]."""
    out = []
    for c in s.sections:
        p = np.array(c.le_m, float)
        if left:
            p[1] = -p[1]
        out.append(float((p - axis.origin) @ axis.direction))
    return out


def cut_positions(
    axis: Axis, n: int, ribs: list[float], keep_out: list[tuple[float, float]]
) -> list[float]:
    """n - 1 cuts spread evenly, each moved to a rib within print_rib_snap_frac of the spacing,
    then off every keep-out interval (mounts), whichever end of it is nearer."""
    step = (axis.hi - axis.lo) / n
    snap = number("print_rib_snap_frac") * step
    cuts = []
    for k in range(1, n):
        c = axis.lo + k * step
        near = [r for r in ribs if abs(r - c) <= snap and axis.lo + snap < r < axis.hi - snap]
        if near:
            c = min(near, key=lambda r: abs(r - c))
        for lo, hi in keep_out:
            if lo < c < hi:
                c = lo if c - lo < hi - c else hi
        cuts.append(c)
    gap = number("print_min_piece_frac") * step  # no sliver pieces after snapping
    kept: list[float] = []
    for c in sorted(cuts):
        if c - (kept[-1] if kept else axis.lo) >= gap and axis.hi - c >= gap:
            kept.append(c)
    return kept


def spar_channel(s: Surface, left: bool) -> cq.Shape | None:
    """The bore for a surface's spar rod (P8 insert): cylinders of the tube's outside diameter
    plus print_spar_clearance_m along the spar line, mirrored for the left instance."""
    from aeroforge.mass import spar_points

    pts = spar_points(s)
    if left:
        pts = pts * np.array([1.0, -1.0, 1.0])
    r = s.spar.od_m / 2 + number("print_spar_clearance_m")
    shape = None
    for a, b in zip(pts[:-1], pts[1:], strict=True):
        length = float(np.linalg.norm(b - a))
        if length < 1e-9:
            continue
        cyl = cq.Solid.makeCylinder(r, length, cq.Vector(*a), cq.Vector(*((b - a) / length)))
        shape = cyl if shape is None else shape.fuse(cyl)
    return shape


def _halfspace(point: np.ndarray, normal: np.ndarray) -> cq.Solid:
    """A big box filling the side of the plane (point, normal) that normal points into."""
    plane = cq.Plane(origin=tuple(point), normal=tuple(normal))
    box = cq.Solid.makeBox(2 * BIG_M, 2 * BIG_M, BIG_M, pnt=cq.Vector(-BIG_M, -BIG_M, 0))
    return box.transformShape(plane.rG)


def _one(shape: cq.Shape) -> cq.Solid | None:
    solids = shape.Solids()
    if not solids:
        return None
    return max(solids, key=lambda s: s.Volume())


def split(solid: cq.Solid, axis: Axis, cuts: list[float]) -> list[cq.Solid]:
    """The solid cut at the positions along the axis, in order from the low end."""
    out, rest = [], solid
    for c in cuts:
        p = axis.origin + c * axis.direction
        low = _one(rest.intersect(_halfspace(p, -axis.direction)))
        high = _one(rest.intersect(_halfspace(p, axis.direction)))
        if low is None or high is None:
            continue
        out.append(low)
        rest = high
    return [*out, rest]


def dowel_points(solid: cq.Solid, axis: Axis, c: float, chord_dir: np.ndarray) -> list[np.ndarray]:
    """Dowel centres on the cut plane at c: print_dowel_fracs of the section's extent along
    chord_dir through its centre, kept only where a ring of the hole plus print_dowel_wall_m lies
    inside the solid (so a hole never breaks out of a skin or into a spar channel)."""
    p = axis.origin + c * axis.direction
    d, wall = numbers("print_dowel_d_m")[0], number("print_dowel_wall_m")
    u = chord_dir - (chord_dir @ axis.direction) * axis.direction
    u = u / np.linalg.norm(u)
    w = np.cross(axis.direction, u)
    lo, hi = _section_span(solid, p, u)
    out = []
    for f in numbers("print_dowel_fracs"):
        centre = p + (lo + f * (hi - lo)) * u
        ring = [
            centre + (d / 2 + wall) * (np.cos(t) * u + np.sin(t) * w)
            for t in np.arange(8) * np.pi / 4
        ]
        if all(solid.isInside(cq.Vector(*q)) for q in [centre, *ring]):
            out.append(centre)
    return out


def _section_span(solid: cq.Solid, p: np.ndarray, u: np.ndarray) -> tuple[float, float]:
    """Extent of the solid along u on the line through p (sampled with isInside) [m]."""
    reach = number("print_section_probe_m")
    ts = np.linspace(-reach, reach, int(number("print_section_probe_count")))
    inside = [t for t in ts if solid.isInside(cq.Vector(*(p + t * u)))]
    return (min(inside), max(inside)) if inside else (0.0, 0.0)


def bore(solid: cq.Solid, axis: Axis, centres: list[np.ndarray]) -> cq.Solid:
    """Dowel holes (diameter print_dowel_d_m[1], the pin plus clearance) straddling the cut,
    print_dowel_depth_m into each side."""
    depth, hole_d = number("print_dowel_depth_m"), numbers("print_dowel_d_m")[1]
    for c in centres:
        start = c - depth * axis.direction
        cyl = cq.Solid.makeCylinder(
            hole_d / 2, 2 * depth, cq.Vector(*start), cq.Vector(*axis.direction)
        )
        solid = _one(solid.cut(cyl)) or solid
    return solid
