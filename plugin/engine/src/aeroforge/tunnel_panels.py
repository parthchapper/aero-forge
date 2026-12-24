"""Air round a whole aircraft for the wind tunnel page (plan 4, T1 part B).

Method (Hess 1972): source panels on the visible skin, with no flow through any of them, plus one
circulation per wing strip, spread evenly round the strip's skin and carried on in a flat wake.
Parts may overlap: a panel inside another part is left out, and a strip whose trailing edge is
inside another part copies the circulation of its nearest visible strip. The answer is linear in
cos and sin of the angle of attack, so one solve covers every angle.

Limits: smooth air only. It never shows separation or stall, and the wake does not roll up. The
numbers on the page come from the engine's own tunnel file, not from this method."""

from itertools import pairwise

import numpy as np
from scipy.spatial import cKDTree

import aeroforge.shapes as sh
from aeroforge.airfoil import wing_outline
from aeroforge.constants import number
from aeroforge.facet_query import inside_faceted
from aeroforge.models import Body, Design, Section, Surface
from aeroforge.tunnel_kernels import at_points, normal_sources, strips, trace

MIRROR = np.array([1.0, -1.0, 1.0])
SIDE_POINTS = 20  # outline points per side of a wing section
BIG_BODY, SMALL_BODY = (37, 36), (21, 16)  # stations and ring points of a smooth body
SAME_M = 1e-6  # two panel centres closer than this are each other's mirror image
EVEN_M = 1e-3  # a flat-panel body this close to its mirror image counts as even
MIN_AREA_M2 = 1e-9  # smaller panels (a sharp trailing edge's cap) are left out
WILD = 3.0  # skin speed / wind at 4 deg that only a badly cut joint gives
MIN_CUT_M = 1e-3  # corners of a flat panel closer than this along it share one cut
WAKE_M = 30.0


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


# --- the solution ----------------------------------------------------------------------------


def _on_skin(quads: np.ndarray) -> np.ndarray:
    """A point on each panel's own two triangles (their shared edge; a triangle's centre)."""
    p = (quads[:, 0] + quads[:, 2]) / 2
    edge = np.linalg.norm(quads - np.roll(quads, -1, axis=1), axis=2)
    for i in np.flatnonzero(edge.min(1) < 1e-9):
        real = edge[i] >= 1e-9
        p[i] = quads[i, real].mean(0) if real.sum() >= 3 else quads[i].mean(0)
    return p


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=1)[:, None]


class Flow:
    """The solved flow for wind along x and along z; every angle is a mix of the two."""

    def __init__(self, shape: Shape) -> None:
        self.shape = shape
        self.index: list[np.ndarray] = []
        n = 0
        for p in shape.patches:
            ii = np.full(p.keep.shape, -1)
            ii[p.keep] = np.arange(n, n + p.keep.sum())
            n += int(p.keep.sum())
            self.index.append(ii)
        self.quads = np.concatenate([p.quads[p.keep] for p in shape.patches])
        self.cen, self.nor, self.area, self.size = panel_data(self.quads)
        gap, self._twin = cKDTree(self.cen).query(self.cen * MIRROR)
        self.symmetric = bool(gap.max() <= SAME_M)  # left and right are mirror images
        pts = _on_skin(self.quads) + 1e-4 * self.size[:, None] * self.nor
        edges, edge_n, along, n_strips = self._add_strips()
        self.r_cen, self.r_nor, self.r_area, self.r_size = panel_data(self.rings)
        all_p, all_n = np.vstack([pts, edges]), np.vstack([self.nor, edge_n])
        m = np.empty((n + n_strips, n + n_strips))
        m[:, :n] = normal_sources(all_p, all_n, self.quads, self.cen, self.area, self.size)
        by_strip = strips(all_p, self.rings, self.mu, self.strip, n_strips)
        m[:, n:] = np.einsum("ikx,ix->ik", by_strip, all_n)
        x = np.linalg.solve(m, -all_n[:, [0, 2]])
        if not np.isfinite(x).all():
            raise ArithmeticError("the panel equations have no finite answer")
        self.sig, self.gam = x[:n], x[n:]
        if self.symmetric and len(edges):
            self._even_out(edges)
        self.skin = [self._skin(pts, d, along) for d in (0, 1)]
        self._mend_joints()

    def _add_strips(self) -> tuple[np.ndarray, np.ndarray, dict, int]:
        """The vortex rings of every wing strip, on the skin and in the wake. Returns the points
        just behind the visible trailing edges, the normals there, what _skin needs of each wing
        patch, and the number of strips."""
        rings: list = []
        mu: list = []
        strip: list = []
        edge_p: list = []
        edge_n: list = []
        along: dict = {}
        k0 = 0
        for a, p in enumerate(self.shape.patches):
            if p.kind != "wing":
                continue
            g, (rows, cols) = p.grid, p.keep.shape
            mid = (g[:-1] + g[1:]) / 2
            hop = mid[:, :-1] - mid[:, 1:]
            ell = np.linalg.norm(hop, axis=2)
            total = ell.sum(1)
            frac = 1 - (np.cumsum(ell, 1) - ell / 2) / total[:, None]  # 1 upper .. 0 lower edge
            chord = np.linalg.norm(mid[:, cols // 2] - mid[:, 0], axis=1)
            back = _unit(_unit(mid[:, 0] - mid[:, 1]) + _unit(mid[:, -1] - mid[:, -2]))
            just_behind = mid[:, 0] + 0.01 * chord[:, None] * back
            hidden = self.shape.inside(just_behind, p.owner)
            seen = ~hidden & p.keep[:, 0] & p.keep[:, -1]
            if not seen.any():
                continue
            shown = np.flatnonzero(seen)
            slot = np.array([k0 + np.argmin(abs(shown - r)) for r in range(rows)])
            k0 += len(shown)
            n_up, n_lo = panel_data(p.quads[:, 0])[1], panel_data(p.quads[:, -1])[1]
            for r in range(rows):
                wakes = self._wake(p, r, n_up[r] - n_lo[r])
                rings += [*p.quads[r], *wakes]
                mu += [*frac[r], *([1.0] * len(wakes))]
                strip += [slot[r]] * (cols + len(wakes))
                if seen[r]:  # the air leaves this trailing edge smoothly
                    wn = np.cross(g[r + 1, 0] - g[r, 0], back[r])
                    edge_p.append(just_behind[r])
                    edge_n.append(wn / np.linalg.norm(wn))
            along[a] = (hop / ell[..., None] / total[:, None, None], slot)
        self.rings = np.array(rings, float).reshape(-1, 4, 3)  # empty when there is no wing
        self.mu, self.strip = np.array(mu, float), np.array(strip, int)
        return np.reshape(edge_p, (-1, 3)), np.reshape(edge_n, (-1, 3)), along, k0

    def _wake(self, p: Patch, r: int, up: np.ndarray) -> list[np.ndarray]:
        """The wake of strip r: a flat ring straight back. With one side different, a fin has
        circulation too, and the vortex at its hidden root would come out through the body's
        skin: a second ring leads it out through the end of the body."""
        t0, t1, far = p.grid[r, 0], p.grid[r + 1, 0], np.array([WAKE_M, 0, 0])
        turn = [0, 1, 2, 3]
        w = np.array([t0, t0 + far, t1 + far, t1])
        if np.cross(w[2] - w[0], w[3] - w[1]) @ up < 0:
            turn = [0, 3, 2, 1]
        out = [w[turn]]
        if r == 0 and not self.symmetric:
            end = self.shape.way_out(t0, p.owner)
            if end is not None and end[0] > t0[0]:
                out.append(np.array([t0, end, end + far, t0 + far])[turn])
        return out

    def args(self, sig: np.ndarray, gam: np.ndarray, skin: np.ndarray) -> tuple[tuple, tuple]:
        """The two tuples the compiled functions take."""
        s = (self.quads, self.cen, self.nor, self.area, self.size, sig, skin)
        mu = self.mu * gam[self.strip]
        return s, (self.rings, mu, self.r_cen, self.r_nor, self.r_area, self.r_size)

    def _skin(self, pts: np.ndarray, d: int, along: dict) -> np.ndarray:
        """Velocity along the skin at every panel for one of the two wind directions."""
        u = np.array([[1.0, 0, 0], [0, 0, 1.0]][d])
        v = at_points(pts, u, *self.args(self.sig[:, d], self.gam[:, d], np.zeros((1, 3))))
        for a, (g, slot) in along.items():  # the strip's own vortex sheet: half its jump
            seen = self.index[a] >= 0
            v[self.index[a][seen]] += (0.5 * g * self.gam[slot, d][:, None, None])[seen]
        return v - (v * self.nor).sum(1)[:, None] * self.nor

    def _even_out(self, edges: np.ndarray) -> None:
        """On a mirror-image aircraft, make left and right exactly equal. A strip on the centre
        plane (a fin) then has no circulation, as it must with the wind straight ahead."""
        self.sig = (self.sig + self.sig[self._twin]) / 2
        near, pair = cKDTree(edges).query(edges * MIRROR)
        alone = pair == np.arange(len(edges))
        even = (self.gam + self.gam[pair]) / 2
        self.gam = np.where((near < SAME_M)[:, None], even, self.gam)
        self.gam[alone] = 0.0

    def _mend_joints(self) -> None:
        """Panels at a joint (cut by another part, or closer to it than their own size) take the
        mean of clean neighbours: right at a joint the panel method gives spikes."""
        names = {
            name: k for k, name in enumerate(dict.fromkeys(p.owner for p in self.shape.patches))
        }
        owner = np.concatenate(
            [np.full(int(p.keep.sum()), names[p.owner]) for p in self.shape.patches]
        )
        close = np.zeros(len(owner), bool)
        for k, group in enumerate(cKDTree(self.cen).query_ball_point(self.cen, 1.2 * self.size)):
            close[k] = (owner[group] != owner[k]).any()
        speed = np.linalg.norm(self.at(4.0)[3], axis=1)
        wild = speed > WILD
        joints: list[np.ndarray] = []
        for p, ii in zip(self.shape.patches, self.index, strict=True):
            joint = np.zeros_like(p.keep)
            for r, c in np.argwhere(~p.keep):
                joint[max(r - 1, 0) : r + 2, max(c - 1, 0) : c + 2] = True
            joint[p.keep] |= close[ii[p.keep]] | wild[ii[p.keep]]
            joints.append(joint)
        clean = np.ones(len(owner), bool)
        for ii, joint in zip(self.index, joints, strict=True):
            clean[ii[joint & (ii >= 0)]] = False
        for p, ii, joint in zip(self.shape.patches, self.index, joints, strict=True):
            if p.kind == "cap":
                continue
            for r, c in np.argwhere(joint & p.keep):
                good = self._clean_near(ii, clean, int(r), int(c))
                if not len(good) and p.kind == "face":  # a small flat panel: look past its edges
                    good = self._clean_around(int(ii[r, c]), clean & (owner == names[p.owner]))
                if len(good):
                    for v in self.skin:
                        v[ii[r, c]] = v[good].mean(0)
        over = np.maximum(1.0, np.linalg.norm(self.at(4.0)[3], axis=1) / WILD)[:, None]
        self.skin = [v / over for v in self.skin]  # what no clean neighbour could mend

    def _clean_near(self, ii: np.ndarray, clean: np.ndarray, r: int, c: int) -> np.ndarray:
        """Clean panels of the same grid near (r, c) that face the same way."""
        for reach in (2, 4, 8):
            win = ii[max(r - reach, 0) : r + reach + 1, max(c - 2, 0) : c + 3]
            good = win[win >= 0]
            good = good[clean[good]]
            good = good[(self.nor[good] @ self.nor[ii[r, c]]) > 0.7]
            if len(good):
                return good
        return np.empty(0, int)

    def _clean_around(self, k: int, usable: np.ndarray) -> np.ndarray:
        """The three nearest usable panels that face the same way as panel k."""
        ids = np.flatnonzero(usable & (self.nor @ self.nor[k] > 0.7))
        order = np.argsort(((self.cen[ids] - self.cen[k]) ** 2).sum(1))
        return ids[order[:3]]

    def at(self, alpha_deg: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(wind, sources, strengths, skin velocity) at one angle of attack."""
        c, s = np.cos(np.radians(alpha_deg)), np.sin(np.radians(alpha_deg))

        def mix(pair: np.ndarray | list[np.ndarray]) -> np.ndarray:
            return c * pair[0] + s * pair[1]

        return np.array([c, 0.0, s]), mix(self.sig.T), mix(self.gam.T), mix(self.skin)

    def lift_area(self, alpha_deg: float) -> float:
        """Lift divided by dynamic pressure [m2], from the skin pressure."""
        u, _, _, v = self.at(alpha_deg)
        f = -((1 - (v**2).sum(1)) * self.area)[:, None] * self.nor
        total = f.sum(0)
        return float(total[2] * u[0] - total[0] * u[2])

    def lines(
        self, alpha_deg: float, seeds: np.ndarray, x_lo: float, x_hi: float
    ) -> list[np.ndarray]:
        """Air lines through the seeds, followed both ways: arrays of x, y, z, speed / wind."""
        step, n_max, gap, leg = 0.006, 900, 0.0025, 0.012
        step = max(step, (x_hi - x_lo) / (0.8 * n_max))  # a large aircraft: longer steps
        u, sig, gam, skin = self.at(alpha_deg)
        s, r = self.args(sig, gam, skin)

        def follow(sign: float) -> tuple[np.ndarray, np.ndarray]:
            return trace(seeds, sign, u, x_lo, x_hi, step, n_max, gap, s, r, leg)

        (fwd, nf), (bwd, nb) = follow(1.0), follow(-1.0)
        return [np.vstack([bwd[i, 1 : nb[i]][::-1], fwd[i, : nf[i]]]) for i in range(len(seeds))]
