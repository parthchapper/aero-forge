"""The skin of a whole aircraft cut into panels, for the wind tunnel page (plan 4, T1 part B):
smooth and flat-panel wings and bodies, and tips joined to another wing. Parts may overlap: a
panel inside another part is switched off (`Patch.keep`). tunnel_panels.py solves the air."""

from itertools import pairwise

import numpy as np

import aeroforge.shapes as sh
from aeroforge.airfoil import wing_outline
from aeroforge.constants import number
from aeroforge.facet_query import inside_faceted
from aeroforge.models import Body, Design, Section, Surface

MIRROR = np.array([1.0, -1.0, 1.0])
SIDE_POINTS = 20  # outline points per side of a wing section
BIG_BODY, SMALL_BODY = (37, 36), (21, 16)  # stations and ring points of a smooth body
SAME_M = 1e-6  # two panel centres closer than this are each other's mirror image
EVEN_M = 1e-3  # a flat-panel body this close to its mirror image counts as even
MIN_AREA_M2 = 1e-9  # smaller panels (a sharp trailing edge's cap) are left out
MIN_CUT_M = 1e-3  # corners of a flat panel closer than this along it share one cut


def panel_data(quads: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Centre, unit normal, area and size of quads (n, 4, 3)."""
    d1, d2 = quads[:, 2] - quads[:, 0], quads[:, 3] - quads[:, 1]
    n = np.cross(d1, d2)
    length = np.linalg.norm(n, axis=1)
    size = np.maximum(np.linalg.norm(d1, axis=1), np.linalg.norm(d2, axis=1))
    return quads.mean(1), n / np.maximum(length, 1e-30)[:, None], length / 2, size


class Patch:
    """A grid of skin points (rows, columns, 3). Wings: columns run upper trailing edge -> nose ->
    lower trailing edge, rows root -> tip. Bodies: columns go round, rows nose -> tail. Faces: one
    flat panel of a body. `folds` are the rows and columns where a flat-panel wing has a crease."""

    def __init__(
        self,
        owner: str,
        kind: str,
        grid: np.ndarray,
        flip: bool = False,
        folds: tuple[tuple[int, ...], tuple[int, ...]] = ((), ()),
    ) -> None:
        self.owner, self.kind, self.grid, self.folds = owner, kind, np.asarray(grid, float), folds
        g = self.grid
        q = np.stack([g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]], axis=2)
        # the reversed order keeps the same diagonal, so a left wing is an exact mirror image
        self.flip, self.quads = flip, (q[:, :, [0, 3, 2, 1]] if flip else q)
        self.keep = np.ones(self.quads.shape[:2], bool)


def _outward(
    owner: str,
    kind: str,
    grid: np.ndarray,
    inner: np.ndarray,
    folds: tuple[tuple[int, ...], tuple[int, ...]] = ((), ()),
) -> Patch:
    """Patch whose normals point away from `inner` (one point per panel)."""
    p = Patch(owner, kind, grid, False, folds)
    cen, nor, area, _ = panel_data(p.quads.reshape(-1, 4, 3))
    wrong = (((cen - inner.reshape(-1, 3)) * nor).sum(1) * area).sum() < 0
    return Patch(owner, kind, grid, True, folds) if wrong else p


# --- wings -----------------------------------------------------------------------------------


def _cuts(surface: Surface) -> list[int]:
    """Panels each flat side of the section polygon is cut into: about as many round the section
    as a smooth wing has, the same above and below."""
    xy = np.array(
        wing_outline(
            surface.camber_frac,
            surface.camber_loc_frac,
            surface.tc,
            SIDE_POINTS,
            surface.airfoil_facets,
        )
    )
    edge = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    want = np.maximum(2, np.round(edge / edge.sum() * 2 * (SIDE_POINTS - 1))).astype(int)
    return np.maximum(want, want[::-1]).tolist()


def _cut_outline(outline: np.ndarray, cuts: list[int]) -> np.ndarray:
    """The outline with every side cut into its number of equal parts, corners kept."""
    rows = [
        a + (b - a) * np.linspace(0, 1, n, endpoint=False)[:, None]
        for (a, b), n in zip(pairwise(outline), cuts, strict=True)
    ]
    return np.vstack([*rows, outline[-1:]])


def wing_patches(owner: str, surface: Surface, sign: int, step: float) -> list[Patch]:
    """Skin and tip cap of one side of a lifting surface, in rows about `step` apart."""
    outs = [sh.section_outline(s, surface, SIDE_POINTS) for s in surface.sections]
    creases: tuple[int, ...] = ()
    if surface.airfoil_facets:
        cuts = _cuts(surface)
        outs = [_cut_outline(o, cuts) for o in outs]
        creases = tuple(np.cumsum(cuts)[:-1].tolist())
    rows: list[np.ndarray] = []
    joints = []
    for k, (a, b) in enumerate(pairwise(outs)):
        span = np.linalg.norm(np.subtract(surface.sections[k + 1].le_m, surface.sections[k].le_m))
        w = np.linspace(0, 1, max(3, int(np.ceil(span / step))) + 1)
        # finer towards the tip
        w = 0.6 * np.sin(w * np.pi / 2) + 0.4 * w if k == len(outs) - 2 else w[:-1]
        joints.append(len(rows))
        rows += [(1 - t) * a + t * b for t in w]
    grid = np.array(rows) * (MIRROR if sign < 0 else 1.0)
    grid[:, 0] = grid[:, -1] = (grid[:, 0] + grid[:, -1]) / 2
    mid = grid.mean(1)
    inner = np.repeat(((mid[:-1] + mid[1:]) / 2)[:, None], grid.shape[1] - 1, axis=1)
    m = grid.shape[1] // 2
    cap = np.stack([grid[-1, : m + 1], grid[-1, ::-1][: m + 1]])
    behind = np.repeat(mid[-2][None, None], m, axis=1)
    folds = (tuple(joints[1:]), creases) if creases else ((), ())
    return [_outward(owner, "wing", grid, inner, folds), _outward(owner, "cap", cap, behind)]


def _inside_wing(s: Surface, pts: np.ndarray) -> np.ndarray:
    """Points inside one side of a lifting surface, in the section's own (turned) axes."""
    out = np.zeros(len(pts), bool)
    xy = wing_outline(s.camber_frac, s.camber_loc_frac, s.tc, 60, s.airfoil_facets)
    for a, b in pairwise(s.sections):
        out |= _inside_piece(s, a, b, xy, pts)
    return out


def _inside_piece(
    s: Surface, a: Section, b: Section, xy: np.ndarray, pts: np.ndarray
) -> np.ndarray:
    la, lb = np.array(a.le_m), np.array(b.le_m)
    d = (lb - la)[1:]
    f = ((pts[:, 1:] - la[1:]) @ d) / (d @ d)
    ok = (f >= 0) & (f <= 1)
    f = np.clip(f, 0, 1)
    chord = a.chord_m + f * (b.chord_m - a.chord_m)
    cant = np.radians(a.cant_deg + f * (b.cant_deg - a.cant_deg))
    turn = np.radians(s.incidence_deg + a.twist_deg + f * (b.twist_deg - a.twist_deg))
    n = np.stack([0 * cant, -np.sin(cant), np.cos(cant)], 1)
    x = np.array([[1.0, 0, 0]])
    along = np.cos(turn)[:, None] * x - np.sin(turn)[:, None] * n
    thick = np.sin(turn)[:, None] * x + np.cos(turn)[:, None] * n
    r = pts - (la + f[:, None] * (lb - la))
    return ok & sh.in_outline(xy, (r * along).sum(1) / chord, (r * thick).sum(1) / chord)


# --- bodies ----------------------------------------------------------------------------------


def _face_grid(loop: np.ndarray, step: float) -> np.ndarray | None:
    """One flat panel (its corners in order) as a grid of about `step`: cut across at every
    corner and in between, so each strip is an exact trapezoid, then along. The cuts run across
    the body axis, or level on a panel that faces fore or aft: a left panel is then cut as the
    mirror image of its right twin. None for a panel without an area."""
    n = np.cross(loop, np.roll(loop, -1, axis=0)).sum(0)
    length = np.linalg.norm(n)
    if length < 1e-10:
        return None
    n /= length
    axis = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 0, 1.0])
    u_dir = axis - (axis @ n) * n
    u_dir /= np.linalg.norm(u_dir)
    v_dir = np.cross(n, u_dir)
    u, v = loop @ u_dir, loop @ v_dir
    corners = [u.min()]
    for c in np.sort(u):
        if c - corners[-1] > MIN_CUT_M:
            corners.append(c)
    corners[-1] = u.max()
    if len(corners) < 2:
        return None
    cuts = np.concatenate(
        [
            np.linspace(a, b, max(1, int(np.ceil((b - a) / step))), endpoint=False)
            for a, b in pairwise(corners)
        ]
        + [np.array([corners[-1]])]
    )
    ends = np.array([_chord(loop, u, v, c) for c in cuts])
    wide = np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1).max()
    t = np.linspace(0, 1, max(1, int(np.ceil(wide / step))) + 1)[None, :, None]
    return (1 - t) * ends[:, :1] + t * ends[:, 1:]


def _chord(loop: np.ndarray, u: np.ndarray, v: np.ndarray, at: float) -> np.ndarray:
    """Both ends (lowest and highest v) of the line u = at across a convex panel."""
    u2, v2, loop2 = np.roll(u, -1), np.roll(v, -1), np.roll(loop, -1, axis=0)
    lo, hi = np.minimum(u, u2), np.maximum(u, u2)
    cut = (lo - 1e-12 <= at) & (at <= hi + 1e-12) & (hi - lo > 1e-12)
    t = np.clip((at - u[cut]) / (u2 - u)[cut], 0, 1)[:, None]
    pts = np.vstack([loop[cut] + t * (loop2 - loop)[cut], loop[np.abs(u - at) < 1e-9]])
    vs = np.concatenate([v[cut] + t[:, 0] * (v2 - v)[cut], v[np.abs(u - at) < 1e-9]])
    return pts[[int(vs.argmin()), int(vs.argmax())]]


def _right_half(loop: np.ndarray) -> np.ndarray:
    """The part of a convex panel with y >= 0 (Sutherland-Hodgman); empty when there is none."""
    out = []
    for a, b in zip(loop, np.roll(loop, -1, axis=0), strict=True):
        if a[1] >= 0:
            out.append(a)
        if (a[1] > 0 > b[1]) or (a[1] < 0 < b[1]):
            out.append(a + (b - a) * a[1] / (a[1] - b[1]))
    return np.array(out) if len(out) >= 3 else np.empty((0, 3))


def is_even(body: Body) -> bool:
    """A single body that is its own mirror image. A flat-panel body may split its panels
    differently on the left, so its corners are tested against the solid."""
    if body.mirrored or abs(body.nose_m[1]) > SAME_M:
        return False
    if body.facets is None:
        return True
    return bool(
        inside_faceted(body.facets, np.array(body.facets.vertices_m) * MIRROR, EVEN_M).all()
    )


def _facet_patches(owner: str, body: Body, sign: int, step: float) -> list[Patch]:
    """One patch per flat panel of a flat-panel body; an even body is cut on the right and
    mirrored, so that both sides get the same air."""
    assert body.facets is not None
    verts = np.array(body.facets.vertices_m) + np.asarray(body.nose_m)
    verts = verts * (MIRROR if sign < 0 else 1.0)
    centre, even = verts.mean(0), is_even(body)
    out = []
    for face in body.facets.faces:
        loop = verts[list(face)]
        loop = _right_half(loop) if even else loop
        grid = _face_grid(loop, step) if len(loop) else None
        if grid is None or (even and abs(grid[..., 1]).max() < SAME_M):
            continue
        inner = np.broadcast_to(centre, (grid.shape[0] - 1, grid.shape[1] - 1, 3))
        out.append(_outward(owner, "face", grid, inner))
        if even:
            out.append(Patch(owner, "face", grid * MIRROR, not out[-1].flip))
    return out


def body_patches(
    owner: str, body: Body, sign: int, points: tuple[int, int], step: float
) -> list[Patch]:
    """Skin and flat tail cap of one body, or its flat panels."""
    if body.facets is not None:
        return _facet_patches(owner, body, sign, step)
    ring = sh.body_rings(body, sh.body_stations(points[0]), points[1])
    ring = np.concatenate([ring, ring[:, :1]], 1) * (MIRROR if sign < 0 else 1.0)
    axis = ring[:, :-1].mean(1)
    inner = np.repeat(((axis[:-1] + axis[1:]) / 2)[:, None], ring.shape[1] - 1, axis=1)
    cap = np.stack([ring[-1], np.repeat(axis[-1][None], ring.shape[1], 0)])
    ahead = np.repeat(axis[-2][None, None], ring.shape[1] - 1, axis=1)
    return [_outward(owner, "body", ring, inner), _outward(owner, "cap", cap, ahead)]


def tail_end(body: Body, sign: int) -> np.ndarray:
    """The middle of a body's rear end."""
    if body.facets is not None:
        v = np.array(body.facets.vertices_m) + np.asarray(body.nose_m)
        end = v[v[:, 0] > v[:, 0].max() - 1e-6]
        point = (end.min(0) + end.max(0)) / 2
    else:
        point = sh.body_rings(body, np.array([1.0]), 16)[0].mean(0)
    return point * (MIRROR if sign < 0 else 1.0)


# --- the whole aircraft ----------------------------------------------------------------------


class Shape:
    """All parts of a design as panels; panels inside another part are switched off. The panels
    grow until they fit `max_panels` (a large aircraft gets coarser ones, not a slower page)."""

    def __init__(self, design: Design, max_panels: int | None = None) -> None:
        step = number("tunnel_page_panel_m")
        limit = int(number("tunnel_page_max_panels")) if max_panels is None else max_panels
        for _ in range(4):
            self._build(design, step)
            count = sum(int(p.keep.sum()) for p in self.patches)
            if count <= limit:
                break
            step *= 1.05 * (count / limit) ** 0.8

    def _build(self, design: Design, step: float) -> None:
        # (owner name, source object, side, patches)
        self.parts: list[tuple[str, Surface | Body, int, list[Patch]]] = []
        for s in design.surfaces:
            for sign in (1, -1) if s.mirrored else (1,):
                name = f"{s.name}{'' if sign > 0 else ' left'}"
                self.parts.append((name, s, sign, wing_patches(name, s, sign, step)))
        big = max((b.length_m for b in design.bodies), default=0.0)
        for b in design.bodies:
            points = BIG_BODY if b.length_m > 0.6 * big else SMALL_BODY
            for sign in (1, -1) if b.mirrored else (1,):
                name = f"{b.name}{'' if sign > 0 else ' left'}"
                self.parts.append((name, b, sign, body_patches(name, b, sign, points, step)))
        self.patches = [p for part in self.parts for p in part[3]]
        for p in self.patches:
            cen = p.quads.mean(2).reshape(-1, 3)
            big_enough = panel_data(p.quads.reshape(-1, 4, 3))[2] > MIN_AREA_M2
            p.keep = (big_enough & ~self.inside(cen, p.owner)).reshape(p.keep.shape)
        self._close_joined_tips(design)
        fins = [s for s in design.surfaces if not s.mirrored]
        self.even = all(is_even(b) for b in design.bodies if not b.mirrored) and all(
            abs(c.le_m[1]) < SAME_M for s in fins for c in s.sections
        )
        if self.even:  # rounding may put a panel in on one side and out on the other
            sides = {(name, sign): patches for name, _, sign, patches in self.parts}
            for (name, sign), patches in sides.items():
                if sign < 0:
                    for left, right in zip(patches, sides[name[:-5], 1], strict=True):
                        left.keep = right.keep.copy()

    def _close_joined_tips(self, design: Design) -> None:
        """Wings joined at their tips have no tip caps: the two would lie on each other."""
        pairs = [(s.name, s.joined_to) for s in design.surfaces if s.joined_to]
        joined = {n for pair in pairs for n in pair}
        for p in self.patches:
            if p.kind == "cap" and p.owner.removesuffix(" left") in joined:
                p.keep[:] = False

    def inside(self, pts: np.ndarray, owner: str | None) -> np.ndarray:
        """Mask of points inside any part except `owner`."""
        out = np.zeros(len(pts), bool)
        for name, obj, sign, _ in self.parts:
            if name != owner:
                out |= self._in_part(obj, sign, pts)
        return out

    @staticmethod
    def _in_part(obj: Surface | Body, sign: int, pts: np.ndarray) -> np.ndarray:
        local = pts * (MIRROR if sign < 0 else 1.0)
        if isinstance(obj, Surface):
            return _inside_wing(obj, local)
        return sh.inside_body(obj, local.copy())

    def way_out(self, point: np.ndarray, owner: str) -> np.ndarray | None:
        """The rear end of the body that holds `point`, None when no body does."""
        for name, obj, sign, _ in self.parts:
            hides = isinstance(obj, Body) and name != owner
            if hides and self._in_part(obj, sign, point[None])[0]:
                return tail_end(obj, sign)  # type: ignore[arg-type]
        return None
