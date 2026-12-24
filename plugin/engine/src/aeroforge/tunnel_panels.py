"""Air round a whole aircraft for the wind tunnel page (plan 4, T1 part B).

Method (Hess 1972): source panels on the visible skin, with no flow through any of them, plus one
circulation per wing strip, spread evenly round the strip's skin and carried on in a flat wake.
Parts may overlap: a panel inside another part is left out, and a strip whose trailing edge is
inside another part, or close to one, copies the circulation of its nearest clear strip. The
answer is linear in cos and sin of the angle of attack, so one solve covers every angle.

Limits: smooth air only. It never shows separation or stall, and the wake does not roll up. The
numbers on the page come from the engine's own tunnel file, not from this method."""

import numpy as np
from scipy.spatial import cKDTree

from aeroforge.tunnel_kernels import at_points, normal_sources, strips, trace
from aeroforge.tunnel_shape import MIRROR, SAME_M, Patch, Shape, panel_data

WILD = 3.0  # skin speed / wind at 4 deg that only a badly cut joint gives
WAKE_M = 30.0
CROWDED = 0.3  # a trailing edge this near another part (in chords) gives a false circulation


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
            clear = seen & ~self._crowded(just_behind, CROWDED * chord, p.owner)
            seen = clear if clear.any() else seen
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

    def _crowded(self, pts: np.ndarray, reach: np.ndarray, owner: str) -> np.ndarray:
        """Mask of points with a panel of another part (not its left twin) within reach."""
        mine = np.concatenate(
            [
                np.full(
                    int(p.keep.sum()), p.owner.removesuffix(" left") == owner.removesuffix(" left")
                )
                for p in self.shape.patches
            ]
        )
        if mine.all():
            return np.zeros(len(pts), bool)
        return cKDTree(self.cen[~mine]).query(pts)[0] < reach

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
