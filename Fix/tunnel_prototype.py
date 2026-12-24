"""Wind tunnel prototype for aero-forge (plan 4, step T1, part B).

    python tunnel_prototype.py designs/<id> [--angles 7] [--out page.html]

Reads design.yaml and tunnel/<finalist>.json of a finished design and writes one web page: the
solid aircraft, air lines coloured by speed, and the pressure on its skin, at several angles.

Method (Hess 1972): source panels on the visible skin, with no flow through any of them, plus one
circulation per wing strip, spread evenly round the strip's skin and carried on in a flat wake.
Parts may overlap: a panel inside another part is left out, and a strip whose trailing edge is
inside another part copies the circulation of its nearest visible strip.
The answer is linear in cos and sin of the angle of attack, so one solve covers every angle.

Limits: smooth air only. It never shows separation or stall, and the wake does not roll up.
Lift, drag and moment on the page come from the engine's own tunnel file, not from this method.
Not handled yet: flat-panel bodies and wings, and wings joined at their tips.
"""

import argparse
import base64
import json
import time
from pathlib import Path

import numpy as np
import yaml
from numba import njit, prange
from scipy.spatial import cKDTree

import aeroforge.shapes as sh
from aeroforge.airfoil import wing_outline
from aeroforge.constants import number
from aeroforge.models import Design

FP = 1.0 / (4.0 * np.pi)
MIRROR = np.array([1.0, -1.0, 1.0])
FAR = 5.0  # panels further than this many of their own sizes act as points


# ---------------------------------------------------------------- one panel


@njit(fastmath=True, inline="always")
def _tri(px, py, pz, a, b, c):
    """Gradient at P of integral(1/r) over one flat triangle (normal by the right-hand rule)."""
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    nn = np.sqrt(nx * nx + ny * ny + nz * nz)
    if nn < 1e-14:
        return 0.0, 0.0, 0.0
    nx /= nn
    ny /= nn
    nz /= nn
    ax, ay, az = a[0] - px, a[1] - py, a[2] - pz
    bx, by, bz = b[0] - px, b[1] - py, b[2] - pz
    cx, cy, cz = c[0] - px, c[1] - py, c[2] - pz
    ra = np.sqrt(ax * ax + ay * ay + az * az)
    rb = np.sqrt(bx * bx + by * by + bz * bz)
    rc = np.sqrt(cx * cx + cy * cy + cz * cz)
    det = ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)
    den = (
        ra * rb * rc
        + (ax * bx + ay * by + az * bz) * rc
        + (bx * cx + by * cy + bz * cz) * ra
        + (cx * ax + cy * ay + cz * az) * rb
    )
    solid = -2.0 * np.arctan2(det, den)  # > 0 on the side the normal points to
    gx, gy, gz = -nx * solid, -ny * solid, -nz * solid
    for k in range(3):
        if k == 0:
            x1, y1, z1, r1, x2, y2, z2, r2 = ax, ay, az, ra, bx, by, bz, rb
        elif k == 1:
            x1, y1, z1, r1, x2, y2, z2, r2 = bx, by, bz, rb, cx, cy, cz, rc
        else:
            x1, y1, z1, r1, x2, y2, z2, r2 = cx, cy, cz, rc, ax, ay, az, ra
        tx, ty, tz = x2 - x1, y2 - y1, z2 - z1
        length = np.sqrt(tx * tx + ty * ty + tz * tz)
        if length < 1e-12:
            continue
        q = np.log((r1 + r2 + length) / max(r1 + r2 - length, 1e-9 * length)) / length
        gx -= (ty * nz - tz * ny) * q
        gy -= (tz * nx - tx * nz) * q
        gz -= (tx * ny - ty * nx) * q
    return gx, gy, gz


@njit(fastmath=True, inline="always")
def _seg(px, py, pz, a, b, core2):
    """Velocity shape of a straight vortex from a to b, with a softened core."""
    r1x, r1y, r1z = px - a[0], py - a[1], pz - a[2]
    r2x, r2y, r2z = px - b[0], py - b[1], pz - b[2]
    cx, cy, cz = r1y * r2z - r1z * r2y, r1z * r2x - r1x * r2z, r1x * r2y - r1y * r2x
    r1 = np.sqrt(r1x * r1x + r1y * r1y + r1z * r1z)
    r2 = np.sqrt(r2x * r2x + r2y * r2y + r2z * r2z)
    lx, ly, lz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    l2 = lx * lx + ly * ly + lz * lz
    if l2 < 1e-20 or r1 < 1e-12 or r2 < 1e-12:
        return 0.0, 0.0, 0.0
    c2 = cx * cx + cy * cy + cz * cz + core2 * l2
    k = (
        lx * (r1x / r1 - r2x / r2) + ly * (r1y / r1 - r2y / r2) + lz * (r1z / r1 - r2z / r2)
    ) / c2
    return k * cx, k * cy, k * cz


@njit(fastmath=True, parallel=True)
def _normal_sources(pts, nrm, quads, cen, area, size):
    """Normal velocity at every point from every unit source panel."""
    out = np.empty((len(pts), len(quads)))
    for i in prange(len(pts)):
        px, py, pz = pts[i, 0], pts[i, 1], pts[i, 2]
        for j in range(len(quads)):
            dx, dy, dz = px - cen[j, 0], py - cen[j, 1], pz - cen[j, 2]
            r2 = dx * dx + dy * dy + dz * dz
            if r2 > FAR * FAR * size[j] * size[j]:
                k = -FP * area[j] / (r2 * np.sqrt(r2))
                out[i, j] = k * (dx * nrm[i, 0] + dy * nrm[i, 1] + dz * nrm[i, 2])
            else:
                q, v = quads[j], 0.0
                for t in range(2):
                    g = _tri(px, py, pz, q[0], q[1 + t], q[2 + t])
                    v += g[0] * nrm[i, 0] + g[1] * nrm[i, 1] + g[2] * nrm[i, 2]
                out[i, j] = FP * v
    return out


@njit(fastmath=True, parallel=True)
def _strips(pts, rings, mu, strip, n_strips):
    """Velocity at every point from every wing strip with circulation 1: (points, strips, 3)."""
    out = np.zeros((len(pts), n_strips, 3))
    for i in prange(len(pts)):
        for j in range(len(rings)):
            q, s = rings[j], strip[j]
            for e in range(4):
                v = _seg(pts[i, 0], pts[i, 1], pts[i, 2], q[e], q[(e + 1) % 4], 0.0)
                out[i, s, 0] -= FP * mu[j] * v[0]
                out[i, s, 1] -= FP * mu[j] * v[1]
                out[i, s, 2] -= FP * mu[j] * v[2]
    return out


@njit(fastmath=True)
def _velocity(px, py, pz, u, S, R, leg):
    """(vx, vy, vz, nearest panel, height above it, distance^2). S: skin panels, R: strip rings.
    Close to the skin it passes over to the smooth skin velocity; the wake's long legs are soft."""
    quads, cen, nor, area, size, sig, skin = S
    rings, rmu, rcen, rnor, rarea, rsize = R
    vx, vy, vz = u[0], u[1], u[2]
    best, jb = 1e30, 0
    for j in range(len(quads)):
        dx, dy, dz = px - cen[j, 0], py - cen[j, 1], pz - cen[j, 2]
        r2 = dx * dx + dy * dy + dz * dz
        if r2 < best:
            best, jb = r2, j
        if r2 > FAR * FAR * size[j] * size[j]:
            k = -FP * area[j] * sig[j] / (r2 * np.sqrt(r2))
            vx += k * dx
            vy += k * dy
            vz += k * dz
        else:
            q = quads[j]
            for t in range(2):
                g = _tri(px, py, pz, q[0], q[1 + t], q[2 + t])
                vx += FP * sig[j] * g[0]
                vy += FP * sig[j] * g[1]
                vz += FP * sig[j] * g[2]
    for j in range(len(rings)):
        dx, dy, dz = px - rcen[j, 0], py - rcen[j, 1], pz - rcen[j, 2]
        r2 = dx * dx + dy * dy + dz * dz
        if r2 > FAR * FAR * rsize[j] * rsize[j]:
            a = FP * rarea[j] * rmu[j] / (r2 * np.sqrt(r2))
            k = -3.0 * a * (dx * rnor[j, 0] + dy * rnor[j, 1] + dz * rnor[j, 2]) / r2
            vx += k * dx + a * rnor[j, 0]
            vy += k * dy + a * rnor[j, 1]
            vz += k * dz + a * rnor[j, 2]
        else:
            q = rings[j]
            for e in range(4):
                a0, b0 = q[e], q[(e + 1) % 4]
                long = abs(b0[0] - a0[0]) + abs(b0[1] - a0[1]) + abs(b0[2] - a0[2]) > 1.0
                w = _seg(px, py, pz, a0, b0, leg * leg if long else 1e-8)
                vx -= FP * rmu[j] * w[0]
                vy -= FP * rmu[j] * w[1]
                vz -= FP * rmu[j] * w[2]
    sb = size[jb]
    h = (
        (px - cen[jb, 0]) * nor[jb, 0]
        + (py - cen[jb, 1]) * nor[jb, 1]
        + (pz - cen[jb, 2]) * nor[jb, 2]
    )
    if h < 0.8 * sb and best < 2.0 * sb * sb:
        sx = sy = sz = sw = 0.0
        for j in range(len(quads)):
            r2 = (px - cen[j, 0]) ** 2 + (py - cen[j, 1]) ** 2 + (pz - cen[j, 2]) ** 2
            same = nor[j, 0] * nor[jb, 0] + nor[j, 1] * nor[jb, 1] + nor[j, 2] * nor[jb, 2]
            if r2 < 4.0 * sb * sb and same > 0.5:
                w1 = 1.0 / (r2 + 0.04 * sb * sb) ** 2
                sx += w1 * skin[j, 0]
                sy += w1 * skin[j, 1]
                sz += w1 * skin[j, 2]
                sw += w1
        if sw > 0:
            f = min(1.0, max(0.0, 1.0 - h / (0.8 * sb)))
            vx = (1 - f) * vx + f * sx / sw
            vy = (1 - f) * vy + f * sy / sw
            vz = (1 - f) * vz + f * sz / sw
    return vx, vy, vz, jb, h, best


@njit(fastmath=True, parallel=True)
def _trace(seeds, sign, u, x_lo, x_hi, step, n_max, gap, S, R, leg):
    """Air lines from the seeds (midpoint rule), pushed out if they come within `gap` of a skin."""
    cen, nor, size = S[1], S[2], S[4]
    out = np.zeros((len(seeds), n_max, 4))
    count = np.zeros(len(seeds), np.int64)
    for i in prange(len(seeds)):
        x, y, z = seeds[i, 0], seeds[i, 1], seeds[i, 2]
        for k in range(n_max):
            a = _velocity(x, y, z, u, S, R, leg)
            sp = np.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
            out[i, k, 0], out[i, k, 1], out[i, k, 2], out[i, k, 3] = x, y, z, sp
            count[i] = k + 1
            if x < x_lo or x > x_hi or sp < 1e-3:
                break
            h = sign * min(step, max(0.25 * step, 0.35 * np.sqrt(a[5])))
            b = _velocity(
                x + 0.5 * h * a[0] / sp,
                y + 0.5 * h * a[1] / sp,
                z + 0.5 * h * a[2] / sp,
                u, S, R, leg,
            )
            sb = np.sqrt(b[0] * b[0] + b[1] * b[1] + b[2] * b[2]) + 1e-12
            x += h * b[0] / sb
            y += h * b[1] / sb
            z += h * b[2] / sb
            j = b[3]
            dx, dy, dz = x - cen[j, 0], y - cen[j, 1], z - cen[j, 2]
            above = dx * nor[j, 0] + dy * nor[j, 1] + dz * nor[j, 2]
            if above < gap and dx * dx + dy * dy + dz * dz < size[j] * size[j]:
                x += (gap - above) * nor[j, 0]
                y += (gap - above) * nor[j, 1]
                z += (gap - above) * nor[j, 2]
    return out, count


# ---------------------------------------------------------------- shapes to panels


def panel_data(quads):
    """Centre, unit normal, area and size of quads (n, 4, 3)."""
    d1, d2 = quads[:, 2] - quads[:, 0], quads[:, 3] - quads[:, 1]
    n = np.cross(d1, d2)
    length = np.linalg.norm(n, axis=1)
    size = np.maximum(np.linalg.norm(d1, axis=1), np.linalg.norm(d2, axis=1))
    return quads.mean(1), n / np.maximum(length, 1e-30)[:, None], length / 2, size


class Patch:
    """A grid of skin points (rows, columns, 3). Wings: columns run upper trailing edge -> nose ->
    lower trailing edge, rows root -> tip. Bodies: columns go round, rows nose -> tail."""

    def __init__(self, owner, kind, grid, flip=False):
        self.owner, self.kind, self.grid = owner, kind, np.asarray(grid, float)
        g = self.grid
        q = np.stack([g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]], axis=2)
        # the reversed order keeps the same diagonal, so a left wing is an exact mirror image
        self.flip, self.quads = flip, (q[:, :, [0, 3, 2, 1]] if flip else q)
        self.keep = np.ones(self.quads.shape[:2], bool)


def _outward(owner, kind, grid, inner):
    """Patch whose normals point away from `inner` (one point per panel)."""
    p = Patch(owner, kind, grid)
    cen, nor, area, _ = panel_data(p.quads.reshape(-1, 4, 3))
    wrong = (((cen - inner.reshape(-1, 3)) * nor).sum(1) * area).sum() < 0
    return Patch(owner, kind, grid, True) if wrong else p


def wing_patches(owner, surface, sign, n_side, step):
    """Skin and tip cap of one side of a lifting surface, in rows about `step` apart."""
    outs = [sh.section_outline(s, surface, n_side) for s in surface.sections]
    rows = []
    for k, (a, b) in enumerate(zip(outs[:-1], outs[1:])):
        span = np.linalg.norm(np.subtract(surface.sections[k + 1].le_m, surface.sections[k].le_m))
        n = max(3, int(np.ceil(span / step)))
        w = np.linspace(0, 1, n + 1)
        if k == len(outs) - 2:  # finer towards the tip
            w = 0.6 * np.sin(w * np.pi / 2) + 0.4 * w
        else:
            w = w[:-1]
        rows += [(1 - t) * a + t * b for t in w]
    grid = np.array(rows) * (MIRROR if sign < 0 else 1.0)
    grid[:, 0] = grid[:, -1] = (grid[:, 0] + grid[:, -1]) / 2
    mid = grid.mean(1)
    inner = np.repeat(((mid[:-1] + mid[1:]) / 2)[:, None], grid.shape[1] - 1, axis=1)
    m = grid.shape[1] // 2
    cap = np.stack([grid[-1, : m + 1], grid[-1, ::-1][: m + 1]])
    behind = np.repeat(mid[-2][None, None], m, axis=1)
    return [_outward(owner, "wing", grid, inner), _outward(owner, "cap", cap, behind)]


def body_patches(owner, body, sign, n_stations, n_ring):
    """Skin and flat tail cap of one body."""
    if body.facets is not None:
        raise SystemExit(f"{body.name}: flat-panel bodies are not in this prototype")
    ring = sh.body_rings(body, sh.body_stations(n_stations), n_ring)
    ring = np.concatenate([ring, ring[:, :1]], 1) * (MIRROR if sign < 0 else 1.0)
    axis = ring[:, :-1].mean(1)
    inner = np.repeat(((axis[:-1] + axis[1:]) / 2)[:, None], ring.shape[1] - 1, axis=1)
    cap = np.stack([ring[-1], np.repeat(axis[-1][None], ring.shape[1], 0)])
    ahead = np.repeat(axis[-2][None, None], ring.shape[1] - 1, axis=1)
    return [_outward(owner, "body", ring, inner), _outward(owner, "cap", cap, ahead)]


def inside_wing(s, pts):
    """Points inside one side of a lifting surface, in the section's own (turned) axes."""
    out = np.zeros(len(pts), bool)
    xy = wing_outline(s.camber_frac, s.camber_loc_frac, s.tc, 60, s.airfoil_facets)
    for a, b in zip(s.sections[:-1], s.sections[1:]):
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
        out |= ok & sh.in_outline(xy, (r * along).sum(1) / chord, (r * thick).sum(1) / chord)
    return out


class Shape:
    """All parts of a design as panels; panels inside another part are switched off."""

    def __init__(self, design, n_side=20, step=0.016, body=(37, 36), pod=(21, 16)):
        self.parts = []  # (owner name, source object, side, patches)
        for s in design.surfaces:
            for sign in (1, -1) if s.mirrored else (1,):
                name = f"{s.name}{'' if sign > 0 else ' left'}"
                self.parts.append((name, s, sign, wing_patches(name, s, sign, n_side, step)))
        big = max(b.length_m for b in design.bodies) if design.bodies else 0.0
        for b in design.bodies:
            n_st, n_ring = body if b.length_m > 0.6 * big else pod
            for sign in (1, -1) if b.mirrored else (1,):
                name = f"{b.name}{'' if sign > 0 else ' left'}"
                self.parts.append((name, b, sign, body_patches(name, b, sign, n_st, n_ring)))
        self.patches = [p for part in self.parts for p in part[3]]
        for p in self.patches:
            cen = p.quads.mean(2).reshape(-1, 3)
            p.keep = ~self.inside(cen, p.owner).reshape(p.keep.shape)

    def inside(self, pts, owner):
        """Mask of points inside any part except `owner`."""
        out = np.zeros(len(pts), bool)
        for name, obj, sign, _ in self.parts:
            if name == owner:
                continue
            local = pts * (MIRROR if sign < 0 else 1.0)
            wing = hasattr(obj, "sections")
            out |= inside_wing(obj, local) if wing else sh.inside_body(obj, local.copy())
        return out


# ---------------------------------------------------------------- solve


def _on_skin(quads):
    """A point on each panel's own two triangles (their shared edge; a triangle's centre)."""
    p = (quads[:, 0] + quads[:, 2]) / 2
    edge = np.linalg.norm(quads - np.roll(quads, -1, axis=1), axis=2)
    for i in np.flatnonzero(edge.min(1) < 1e-9):
        real = edge[i] >= 1e-9
        p[i] = quads[i, real].mean(0) if real.sum() >= 3 else quads[i].mean(0)
    return p


class Flow:
    """The solved flow for wind along x and along z; every angle is a mix of the two."""

    def __init__(self, shape, wake_m=30.0):
        self.shape, patches = shape, shape.patches
        self.index, n = [], 0
        for p in patches:
            ii = np.full(p.keep.shape, -1)
            ii[p.keep] = np.arange(n, n + p.keep.sum())
            n += int(p.keep.sum())
            self.index.append(ii)
        self.quads = np.concatenate([p.quads[p.keep] for p in patches])
        self.cen, self.nor, self.area, self.size = panel_data(self.quads)
        pts = _on_skin(self.quads) + 1e-4 * self.size[:, None] * self.nor
        rings, mu, strip, edge_p, edge_n, along, k0 = [], [], [], [], [], {}, 0
        for a, p in enumerate(patches):
            if p.kind != "wing":
                continue
            g, (rows, cols) = p.grid, p.keep.shape
            mid = (g[:-1] + g[1:]) / 2
            hop = mid[:, :-1] - mid[:, 1:]
            ell = np.linalg.norm(hop, axis=2)
            total = ell.sum(1)
            frac = 1 - (np.cumsum(ell, 1) - ell / 2) / total[:, None]  # 1 upper .. 0 lower edge
            te, chord = mid[:, 0], np.linalg.norm(mid[:, cols // 2] - mid[:, 0], axis=1)
            up, lo = mid[:, 0] - mid[:, 1], mid[:, -1] - mid[:, -2]
            back = up / np.linalg.norm(up, axis=1)[:, None]
            back = back + lo / np.linalg.norm(lo, axis=1)[:, None]
            back /= np.linalg.norm(back, axis=1)[:, None]
            just_behind = te + 0.01 * chord[:, None] * back
            seen = ~shape.inside(just_behind, p.owner) & p.keep[:, 0] & p.keep[:, -1]
            if not seen.any():
                continue
            shown = np.flatnonzero(seen)
            slot = np.array([k0 + np.argmin(abs(shown - r)) for r in range(rows)])
            k0 += len(shown)
            n_up, n_lo = panel_data(p.quads[:, 0])[1], panel_data(p.quads[:, -1])[1]
            for r in range(rows):
                rings += list(p.quads[r])
                mu += list(frac[r])
                t0, t1 = g[r, 0], g[r + 1, 0]
                w = np.array([t0, t0 + [wake_m, 0, 0], t1 + [wake_m, 0, 0], t1])
                if np.cross(w[2] - w[0], w[3] - w[1]) @ (n_up[r] - n_lo[r]) < 0:
                    w = w[[0, 3, 2, 1]]
                rings.append(w)
                mu.append(1.0)
                strip += [slot[r]] * (cols + 1)
                if seen[r]:  # the air leaves this trailing edge smoothly
                    wn = np.cross(t1 - t0, back[r])
                    edge_p.append(just_behind[r])
                    edge_n.append(wn / np.linalg.norm(wn))
            along[a] = (hop / ell[..., None] / total[:, None, None], slot)
        self.rings = np.array(rings, float).reshape(-1, 4, 3)  # empty when there is no wing
        self.mu, self.strip = np.array(mu, float), np.array(strip, int)
        self.r_cen, self.r_nor, self.r_area, self.r_size = panel_data(self.rings)
        all_p = np.vstack([pts, np.reshape(edge_p, (-1, 3))])
        all_n = np.vstack([self.nor, np.reshape(edge_n, (-1, 3))])
        m = np.empty((n + k0, n + k0))
        m[:, :n] = _normal_sources(all_p, all_n, self.quads, self.cen, self.area, self.size)
        by_strip = _strips(all_p, self.rings, self.mu, self.strip, k0)
        m[:, n:] = np.einsum("ikx,ix->ik", by_strip, all_n)
        x = np.linalg.solve(m, -all_n[:, [0, 2]])
        self.sig, self.gam = x[:n], x[n:]
        self._even_out(np.reshape(edge_p, (-1, 3)))
        self.skin = [self._skin(pts, d, along) for d in (0, 1)]
        self._mend_joints()

    def _args(self, sig, gam, skin):
        """The two tuples the compiled functions take."""
        s = (self.quads, self.cen, self.nor, self.area, self.size, sig, skin)
        r = (self.rings, self.mu * gam[self.strip], self.r_cen, self.r_nor, self.r_area, self.r_size)
        return s, r

    def _skin(self, pts, d, along):
        """Velocity along the skin at every panel for one of the two wind directions."""
        u = np.array([[1.0, 0, 0], [0, 0, 1.0]][d])
        v = _at_points(pts, u, *self._args(self.sig[:, d], self.gam[:, d], np.zeros((1, 3))))
        for a, (g, slot) in along.items():  # the strip's own vortex sheet: half its jump
            seen = self.index[a] >= 0
            v[self.index[a][seen]] += (0.5 * g * self.gam[slot, d][:, None, None])[seen]
        return v - (v * self.nor).sum(1)[:, None] * self.nor

    def _even_out(self, edges):
        """On a mirror-image aircraft, make left and right exactly equal. A strip on the centre
        plane (a fin) then has no circulation, as it must with the wind straight ahead."""
        gap, twin = cKDTree(self.cen).query(self.cen * MIRROR)
        if gap.max() > 1e-6 or not len(edges):
            return
        self.sig = (self.sig + self.sig[twin]) / 2
        near, pair = cKDTree(edges).query(edges * MIRROR)
        alone = pair == np.arange(len(edges))
        self.gam = np.where((near < 1e-6)[:, None], (self.gam + self.gam[pair]) / 2, self.gam)
        self.gam[alone] = 0.0

    def _mend_joints(self):
        """Panels at a joint (cut by another part, or closer to it than their own size) take the
        mean of clean neighbours: right at a joint the panel method gives spikes."""
        owner = np.concatenate(
            [np.full(int(p.keep.sum()), hash(p.owner)) for p in self.shape.patches]
        )
        close = np.zeros(len(owner), bool)
        for k, group in enumerate(cKDTree(self.cen).query_ball_point(self.cen, 1.2 * self.size)):
            close[k] = (owner[group] != owner[k]).any()
        for p, ii in zip(self.shape.patches, self.index):
            if p.kind == "cap":
                continue
            joint = np.zeros_like(p.keep)
            for r, c in np.argwhere(~p.keep):
                joint[max(r - 1, 0) : r + 2, max(c - 1, 0) : c + 2] = True
            joint[p.keep] |= close[ii[p.keep]]
            clean = p.keep & ~joint
            for r, c in np.argwhere(joint & p.keep):
                for reach in (2, 4, 8):
                    win = (slice(max(r - reach, 0), r + reach + 1), slice(max(c - 2, 0), c + 3))
                    good = ii[win][clean[win]]
                    good = good[(self.nor[good] @ self.nor[ii[r, c]]) > 0.7]
                    if len(good):
                        for v in self.skin:
                            v[ii[r, c]] = v[good].mean(0)
                        break

    def at(self, alpha_deg):
        """(wind, sources, strengths, skin velocity) at one angle of attack."""
        c, s = np.cos(np.radians(alpha_deg)), np.sin(np.radians(alpha_deg))
        mix = lambda pair: c * pair[0] + s * pair[1]  # noqa: E731
        return np.array([c, 0.0, s]), mix(self.sig.T), mix(self.gam.T), mix(self.skin)

    def lift_area(self, alpha_deg):
        """Lift divided by dynamic pressure [m2], from the skin pressure."""
        u, _, _, v = self.at(alpha_deg)
        f = -((1 - (v**2).sum(1)) * self.area)[:, None] * self.nor
        f = f.sum(0)
        return f[2] * u[0] - f[0] * u[2]

    def lines(self, alpha_deg, seeds, x_lo, x_hi, step=0.006, n_max=900, gap=0.0025, leg=0.012):
        """Air lines through the seeds, followed both ways: arrays of x, y, z, speed / wind."""
        u, sig, gam, skin = self.at(alpha_deg)
        s, r = self._args(sig, gam, skin)
        fwd, nf = _trace(seeds, 1.0, u, x_lo, x_hi, step, n_max, gap, s, r, leg)
        bwd, nb = _trace(seeds, -1.0, u, x_lo, x_hi, step, n_max, gap, s, r, leg)
        return [np.vstack([bwd[i, 1 : nb[i]][::-1], fwd[i, : nf[i]]]) for i in range(len(seeds))]


@njit(fastmath=True, parallel=True)
def _at_points(pts, u, S, R):
    """Velocity at skin points, without the near-skin blending."""
    quads, cen, nor, area, size, sig, _ = S
    rings, rmu, rcen, rnor, rarea, rsize = R
    out = np.empty((len(pts), 3))
    for i in prange(len(pts)):
        px, py, pz = pts[i, 0], pts[i, 1], pts[i, 2]
        vx, vy, vz = u[0], u[1], u[2]
        for j in range(len(quads)):
            dx, dy, dz = px - cen[j, 0], py - cen[j, 1], pz - cen[j, 2]
            r2 = dx * dx + dy * dy + dz * dz
            if r2 > FAR * FAR * size[j] * size[j]:
                k = -FP * area[j] * sig[j] / (r2 * np.sqrt(r2))
                vx += k * dx
                vy += k * dy
                vz += k * dz
            else:
                q = quads[j]
                for t in range(2):
                    g = _tri(px, py, pz, q[0], q[1 + t], q[2 + t])
                    vx += FP * sig[j] * g[0]
                    vy += FP * sig[j] * g[1]
                    vz += FP * sig[j] * g[2]
        for j in range(len(rings)):
            q = rings[j]
            for e in range(4):
                w = _seg(px, py, pz, q[e], q[(e + 1) % 4], 0.0)
                vx -= FP * rmu[j] * w[0]
                vy -= FP * rmu[j] * w[1]
                vz -= FP * rmu[j] * w[2]
        out[i, 0], out[i, 1], out[i, 2] = vx, vy, vz
    return out


# ---------------------------------------------------------------- page data


def seeds_for(design, per_metre=26, off=0.006):
    """Start points just above and below every leading edge, round each tip and round each nose.
    Right side only: the page mirrors them."""
    out = []
    for s in design.surfaces:
        if not s.mirrored:
            continue
        le = np.array([c.le_m for c in s.sections])
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(le, axis=0), axis=1))]
        cant = np.radians([c.cant_deg for c in s.sections])
        n = max(5, int(d[-1] * per_metre * (1.0 if s is design.surfaces[0] else 0.7)))
        for t in np.r_[np.linspace(0.1, 0.975, n), 0.995, 1.012, 1.03] * d[-1]:
            p = np.array([np.interp(t, d, le[:, k]) for k in range(3)])
            if t > d[-1]:
                p = le[-1] + (t - d[-1]) * (le[-1] - le[-2]) / np.linalg.norm(le[-1] - le[-2])
            c = np.interp(t, d, cant)
            for side in (1, -1):
                normal = np.array([0, -np.sin(c), np.cos(c)])
                out.append(p + [-0.012, 0, 0] + side * off * normal)
        tip, chord, c = le[-1], s.sections[-1].chord_m, cant[-1]
        for turn in np.radians(np.arange(0, 360, 60)):  # a ring round the tip shows its vortex
            across = np.array([0, np.cos(turn + c), np.sin(turn + c)])
            out.append(tip + [0.9 * chord, 0, 0] + 0.16 * chord * across)
    for b in design.bodies:  # a ring round every nose; the middle body's right half only
        if b.facets is None:
            ring = sh.body_rings(b, np.array([0.12]), 8 if b.mirrored else 16)[0]
            axis, wide = ring.mean(0), 1.3 if b.mirrored else 1.12
            out += [axis + (q - axis) * wide for q in ring if b.mirrored or q[1] > 1e-6]
    return np.array(out)


def tidy(line, tol=0.0004, speed_tol=0.012):
    """Smooth a line a little, then drop points a straight piece can stand in for."""
    if len(line) < 12:
        return None
    pad = np.pad(line, ((2, 2), (0, 0)), mode="edge")
    smooth = sum(w * pad[i : i + len(line)] for i, w in enumerate((0.1, 0.2, 0.4, 0.2, 0.1)))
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


def sharpest(line):
    """Largest turn between two pieces of a line [deg]."""
    d = np.diff(line[:, :3], axis=0)
    n = np.linalg.norm(d, axis=1)
    d = d[n > 1e-7] / n[n > 1e-7][:, None]
    return np.degrees(np.arccos(np.clip((d[:-1] * d[1:]).sum(1), -1, 1))).max()


def skin_mesh(flow):
    """Vertices, triangles, smooth normals and three pressure numbers per vertex:
    Cp(angle) = 1 - (a cos^2 + 2 b cos sin + c sin^2)."""
    pos, tri, nrm, coef, base = [], [], [], [], 0
    vx, vz = flow.skin
    for p, ii in zip(flow.shape.patches, flow.index):
        rows, cols, _ = p.grid.shape
        qn = panel_data(p.quads.reshape(-1, 4, 3))
        weight = np.zeros((rows, cols, 1))
        n_sum, c_sum = np.zeros((rows, cols, 3)), np.zeros((rows, cols, 3))
        face = (qn[1] * qn[2][:, None]).reshape(rows - 1, cols - 1, 3)
        seen = ii >= 0
        val = np.zeros((rows - 1, cols - 1, 3))
        k = ii[seen]
        val[seen] = np.stack([(vx[k] ** 2).sum(1), (vx[k] * vz[k]).sum(1), (vz[k] ** 2).sum(1)], 1)
        for dr in (0, 1):
            for dc in (0, 1):
                at = (slice(dr, rows - 1 + dr), slice(dc, cols - 1 + dc))
                n_sum[at] += face
                c_sum[at] += val
                weight[at] += seen[..., None]
        if p.kind == "body":  # the ring closes on itself
            for arr in (n_sum, c_sum, weight):
                arr[:, 0] = arr[:, -1] = arr[:, 0] + arr[:, -1]
        c = c_sum / np.maximum(weight, 1)
        hidden = weight[..., 0] == 0
        if hidden.any() and not hidden.all():  # points inside another part: nearest visible value
            have, miss = np.argwhere(~hidden), np.argwhere(hidden)
            pick = have[((miss[:, None] - have[None]) ** 2).sum(2).argmin(1)]
            c[miss[:, 0], miss[:, 1]] = c[pick[:, 0], pick[:, 1]]
        nn = n_sum / np.maximum(np.linalg.norm(n_sum, axis=2, keepdims=True), 1e-30)
        ids = base + np.arange(rows * cols).reshape(rows, cols)
        a, b, d, e = ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:]
        faces = np.stack([a, b, d, a, d, e], -1).reshape(-1, 3)
        tri.append(faces[:, ::-1] if p.flip else faces)
        pos.append(p.grid.reshape(-1, 3))
        nrm.append(nn.reshape(-1, 3))
        coef.append(c.reshape(-1, 3))
        base += rows * cols
    return np.concatenate(pos), np.concatenate(tri), np.concatenate(nrm), np.concatenate(coef)


def props(design):
    """Each propeller: hub, side, blade loft (+z blade) and spinner size."""
    out = []
    for p in design.propulsors:
        rings = np.array(sh.blade_rings(p, 16)) - np.asarray(p.hub_m)
        for sign in (1, -1) if p.mirrored else (1,):
            out.append(
                {
                    "hub": list(np.asarray(p.hub_m) * (MIRROR if sign < 0 else 1.0)),
                    "blade": (rings * (MIRROR if sign < 0 else 1.0)).round(5).tolist(),
                    "spinner": [
                        number("spinner_radius_frac") * p.diameter_m,
                        number("spinner_length_frac") * p.diameter_m,
                    ],
                    "aft": bool(p.pusher),
                }
            )
    return out


def b64(a, kind):
    """A typed array as text."""
    return base64.b64encode(np.ascontiguousarray(a, dtype=kind).tobytes()).decode()


def page_data(folder, n_angles, say=print):
    """Everything the page needs, from a finished design folder."""
    t0 = time.time()
    design = Design.model_validate(yaml.safe_load((folder / "design.yaml").read_text("utf-8")))
    file = sorted((folder / "tunnel").glob("*.json"))[0]
    tun = json.loads(file.read_text("utf-8"))
    flow = Flow(Shape(design))
    say(f"solved {len(flow.quads)} panels and {len(flow.gam)} wing strips in {time.time() - t0:.1f} s")
    cruise = tun["design_point"]["alpha_deg"]
    sweep = tun["sweep"]
    al = np.array([r["alpha_deg"] for r in sweep])
    s_ref = tun["flow"]["s_ref_m2"]
    own, engine = flow.lift_area(cruise) / s_ref, tun["design_point"]["cl"]
    say(f"lift coefficient at {cruise:.1f} deg: this method {own:.3f}, the engine's tunnel {engine:.3f}")
    pos, tri, nrm, coef = skin_mesh(flow)
    span, x0, x1 = 2 * abs(pos[:, 1]).max(), pos[:, 0].min(), pos[:, 0].max()
    steps = cruise + 2.0 * (np.arange(n_angles) - n_angles // 2)  # every 2 deg, cruise in the middle
    angles = [round(float(a), 2) for a in steps if al[0] <= a <= al[-1]]
    seeds, frames, inside = seeds_for(design), [], flow.shape.inside
    seeds = seeds[~inside(seeds, None)]  # a start point may fall inside a pod or the body
    for a in angles:
        t = time.time()
        raw = flow.lines(a, seeds, x0 - 0.22 * span, x1 + 0.72 * span)
        whole = [r for r in raw if r[-1, 0] > x1 + 0.7 * span and r[0, 0] < x0 - 0.2 * span]
        good = [g for g in (tidy(r) for r in whole) if g is not None]
        good = [g for g in good if sharpest(g) < 60 and not inside(g[:, :3], None).any()]
        pts = np.concatenate(good)
        frames.append(
            {
                "alpha": a,
                "n": [len(g) for g in good],
                "p": b64(np.round(pts[:, :3] * 8000), "<i2"),
                "v": b64(np.clip(np.round(pts[:, 3] * 100), 0, 255), "u1"),
            }
            | {k: round(float(np.interp(a, al, [r[k] for r in sweep])), 4) for k in ("cl", "cd", "l_over_d")}
        )
        say(f"  {a:5.1f} deg: {len(good)} of {len(seeds)} lines, {len(pts)} points, {time.time() - t:.1f} s")
    fl = tun["flow"]
    return {
        "name": tun["design"],
        "finalist": tun["finalist"],
        "speed": fl["speed_ms"],
        "q": fl["dynamic_pressure_pa"],
        "s_ref": s_ref,
        "weight": fl["weight_n"],
        "cruise": round(cruise, 2),
        "own_cl": round(float(own), 3),
        "engine_cl": round(float(engine), 3),
        "box": [float(v) for v in (x0, x1, span, pos[:, 2].min(), pos[:, 2].max())],
        "pos": b64(pos, "<f4"),
        "nrm": b64(np.round(nrm * 32767), "<i2"),
        "tri": b64(tri, "<u4"),
        "coef": b64(coef, "<f4"),
        "props": props(design),
        "frames": frames,
    }


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wind tunnel</title>
<style>
:root{color-scheme:dark;--ink:#eef2f6;--dim:#a9b5c2;--line:#ffffff24;--panel:#141c26d9;--hot:#8fc1ff}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{overflow:hidden;color:var(--ink);font:15px/1.45 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif;
 background:radial-gradient(120% 90% at 50% 38%,#34424f 0%,#212c37 46%,#121920 100%)}
canvas{position:fixed;inset:0;width:100%;height:100%;display:block;touch-action:none}
.box{position:fixed;background:var(--panel);border:1px solid var(--line);border-radius:10px;backdrop-filter:blur(6px)}
#head{left:20px;top:18px;background:none;border:0;backdrop-filter:none;pointer-events:none}
h1{margin:0;font-size:21px;font-weight:600;letter-spacing:-.01em}
#state{color:var(--dim);margin-top:2px;font-variant-numeric:tabular-nums}
#views{right:18px;top:18px;padding:4px;display:flex;gap:2px}
button{font:inherit;color:var(--dim);background:none;border:0;border-radius:7px;padding:6px 12px;cursor:pointer}
button:hover{color:var(--ink)}
button[aria-pressed=true]{background:#ffffff1c;color:var(--ink)}
:focus-visible{outline:2px solid var(--hot);outline-offset:2px}
#foot{left:18px;right:18px;bottom:18px;padding:12px 18px;display:grid;grid-template-columns:minmax(210px,270px) 1fr auto;gap:28px;align-items:center}
.cap{color:var(--dim);font-size:13.5px}
#scales{display:grid;gap:8px}
.bar{height:10px;border-radius:5px;margin:6px 0 3px}
.ends{position:relative;height:20px;font-size:13.5px;font-variant-numeric:tabular-nums}
.ends span{position:absolute;white-space:nowrap;transform:translateX(-50%)}
.ends span:first-child{transform:none}
.ends span:last-child{transform:translateX(-100%)}
#angle{width:100%;margin:6px 0 2px;accent-color:#dfe7ef;cursor:pointer}
#ticks{position:relative;height:20px;font-size:13px;color:var(--dim);font-variant-numeric:tabular-nums}
#ticks span{position:absolute;transform:translateX(-50%);white-space:nowrap}
#ticks .now{color:var(--ink);font-weight:600}
#nums{display:flex;gap:24px;text-align:right}
#nums b{display:block;font-size:20px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
#show{position:fixed;left:20px;top:84px;display:flex;flex-direction:column;gap:2px;align-items:flex-start}
#show button{padding:4px 10px;margin-left:-10px;display:flex;align-items:center;gap:8px}
#show button::before{content:"";width:9px;height:9px;border-radius:50%;border:1.5px solid currentColor}
#show button[aria-pressed=true]{background:none}
#show button[aria-pressed=true]::before{background:var(--hot);border-color:var(--hot)}
details{position:fixed;right:18px;top:66px;max-width:330px;text-align:right}
summary{cursor:pointer;color:var(--dim);list-style:none;padding:4px 12px}
summary::-webkit-details-marker{display:none}
details p{margin:4px 0 0;padding:12px 14px;text-align:left;font-size:14px;background:var(--panel);border:1px solid var(--line);border-radius:10px}
@media(max-width:820px){#foot{grid-template-columns:1fr;gap:12px;padding:12px 14px}#nums{justify-content:space-between;text-align:left}h1{font-size:18px}#views{left:14px;right:auto;top:74px}#views button{padding:5px 10px}#show{top:124px}details{top:14px;right:8px;max-width:80vw}}
</style>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"}}</script>
</head>
<body>
<canvas id="c" aria-label="Aircraft in the wind tunnel. Drag to turn, scroll to zoom."></canvas>
<div id="head" class="box"><h1 id="name"></h1><div id="state"></div></div>
<div id="show" role="group" aria-label="What to show">
 <button data-show="lines" aria-pressed="true">Air lines</button>
 <button data-show="move" aria-pressed="true">Moving air</button>
 <button data-show="press" aria-pressed="false">Pressure on the skin</button>
</div>
<div id="views" class="box" role="group" aria-label="View">
 <button data-view="quarter" aria-pressed="true">Front</button><button data-view="rear" aria-pressed="false">Rear</button><button data-view="side" aria-pressed="false">Side</button><button data-view="top" aria-pressed="false">Top</button>
</div>
<details><summary>What this leaves out</summary><p id="limits"></p></details>
<div id="foot" class="box">
 <div id="scales"></div>
 <div><label class="cap" for="angle">Nose angle to the wind</label><input id="angle" type="range" min="0" step="1"><div id="ticks"></div></div>
 <div id="nums"><div><b id="nL"></b><span class="cap">lift</span></div><div><b id="nD"></b><span class="cap">drag</span></div><div><b id="nR"></b><span class="cap">lift ÷ drag</span></div></div>
</div>
<script type="application/json" id="data">__DATA__</script>
<script type="module">
import * as THREE from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {RoomEnvironment} from "three/addons/environments/RoomEnvironment.js";
const D = JSON.parse(document.getElementById("data").textContent), $ = s => document.querySelector(s);
const bytes = t => { const s = atob(t), a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a.buffer; };
const still = new URLSearchParams(location.search).has("still");
const [x0, x1, span, z0, z1] = D.box;

// ---- colour scales: two different pairs, so fast air is never mistaken for high pressure
const SPEED = {name: "Air speed, against the flight speed", stops: [[.75, "#2f7bf0"], [.88, "#8fc0ff"], [1, "#e9edf1"], [1.12, "#ffb072"], [1.25, "#f2452a"]], ends: ["0.75 ×", "same", "1.25 ×"]};
const PRESS = {name: "Pressure on the skin", stops: [[-1.5, "#6d2fd0"], [-.75, "#a883ee"], [0, "#f1f2f4"], [.5, "#74cda1"], [1, "#0c8f58"]], ends: ["pulls", "none", "pushes"]};
const css = s => { const a = s.stops[0][0], b = s.stops.at(-1)[0]; return "linear-gradient(90deg," + s.stops.map(([v, c]) => c + " " + (100 * (v - a) / (b - a)).toFixed(1) + "%").join(",") + ")"; };
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
const vec = h => "vec3(" + rgb(h).map(v => v.toFixed(4)).join(",") + ")";

// ---- scene
const renderer = new THREE.WebGLRenderer({canvas: $("#c"), antialias: true, alpha: true, preserveDrawingBuffer: still});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(26, 1, .02, 60);
camera.up.set(0, 0, 1);
const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(new RoomEnvironment(), .04).texture;
const key = new THREE.DirectionalLight(0xffffff, 2.1); key.position.set(x0 - .5 * span, -.55 * span, z1 + 1.5 * span); key.castShadow = true;
key.shadow.mapSize.set(2048, 2048); key.shadow.radius = 7; key.shadow.bias = -.0004; key.shadow.normalBias = .004;
Object.assign(key.shadow.camera, {left: -span, right: span, top: span, bottom: -span, near: .1, far: 5 * span});
key.target.position.set((x0 + x1) / 2, 0, 0); scene.add(key, key.target);
const soft = new THREE.HemisphereLight(0xe8f0fa, 0x6a7683, .9); soft.position.set(0, 0, 1); scene.add(soft);
// everything that flies sits in one group that tilts, so the wind always runs level
const tilt = new THREE.Group(), rig = new THREE.Group(), mid = [(x0 + x1) / 2, 0, (z0 + z1) / 2];
tilt.position.set(...mid); rig.position.set(...mid.map(v => -v)); tilt.add(rig); scene.add(tilt);
const floorZ = z0 - .2 * span;
const floor = new THREE.Mesh(new THREE.PlaneGeometry(8 * span, 8 * span), new THREE.ShadowMaterial({opacity: .42}));
floor.position.set((x0 + x1) / 2, 0, floorZ); floor.receiveShadow = true; scene.add(floor);
const grid = new THREE.Mesh(new THREE.PlaneGeometry(6 * span, 6 * span), new THREE.ShaderMaterial({transparent: true, depthWrite: false, uniforms: {r: {value: 2.1 * span}},
 vertexShader: "varying vec2 p;void main(){p=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
 fragmentShader: "varying vec2 p;uniform float r;void main(){vec2 g=abs(fract(p/.1-.5)-.5)/fwidth(p/.1);float a=1.-min(min(g.x,g.y),1.);gl_FragColor=vec4(1.,1.,1.,a*.075*smoothstep(r,.25*r,length(p)));}"}));
grid.position.set((x0 + x1) / 2, 0, floorZ + .001); scene.add(grid);

// ---- aircraft
const skin = new THREE.BufferGeometry(), nVert = bytes(D.pos).byteLength / 12;
skin.setAttribute("position", new THREE.BufferAttribute(new Float32Array(bytes(D.pos)), 3));
skin.setAttribute("normal", new THREE.BufferAttribute(new Int16Array(bytes(D.nrm)), 3, true));
skin.setAttribute("color", new THREE.BufferAttribute(new Float32Array(nVert * 3).fill(1), 3));
skin.setIndex(new THREE.BufferAttribute(new Uint32Array(bytes(D.tri)), 1));
const coef = new Float32Array(bytes(D.coef));
const paint = new THREE.MeshPhysicalMaterial({color: 0xf6f7f9, roughness: .5, clearcoat: .35, clearcoatRoughness: .4, envMapIntensity: .55, vertexColors: true, side: THREE.DoubleSide});
const body = new THREE.Mesh(skin, paint); body.castShadow = body.receiveShadow = true; rig.add(body);
const dark = new THREE.MeshStandardMaterial({color: 0x2b333c, roughness: .45, envMapIntensity: .7, side: THREE.DoubleSide});
for (const p of D.props) {
 const g = new THREE.Group(); g.position.set(...p.hub);
 for (const s of [1, -1]) {
  const v = p.blade.flat().flatMap(([x, y, z]) => [x, s * y, s * z]), n = p.blade[0].length, idx = [];
  for (let k = 0; k + 1 < p.blade.length; k++) for (let i = 0; i < n; i++) { const a = k * n + i, b = k * n + (i + 1) % n; idx.push(a, b, a + n, b, b + n, a + n); }
  const b = new THREE.BufferGeometry(); b.setAttribute("position", new THREE.Float32BufferAttribute(v, 3)); b.setIndex(idx); b.computeVertexNormals();
  const m = new THREE.Mesh(b, dark); m.castShadow = true; g.add(m);
 }
 const nose = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 16), dark); nose.scale.set(p.spinner[1], p.spinner[0], p.spinner[0]); g.add(nose);
 const r = Math.max(...p.blade.flat().map(q => Math.hypot(q[1], q[2])));
 const disc = new THREE.Mesh(new THREE.CircleGeometry(r, 48), new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: .07, side: THREE.DoubleSide, depthWrite: false}));
 disc.rotation.y = Math.PI / 2; g.add(disc); rig.add(g); (scene.userData.props ??= []).push(g);
}

// ---- air lines: tubes coloured by speed, with pulses that travel at the local speed
const st = SPEED.stops, ramp = "vec3 ramp(float v){vec3 c=" + vec(st[0][1]) + ";" + st.slice(1).map(([v, c], i) => `c=mix(c,${vec(c)},clamp((v-${st[i][0].toFixed(3)})/${(v - st[i][0]).toFixed(3)},0.,1.));`).join("") + "return c;}";
// air at flight speed is drawn faint, so what the aircraft does to it stands out; line ends fade away
const air = new THREE.ShaderMaterial({side: THREE.DoubleSide, transparent: true, depthWrite: false, uniforms: {t: {value: 0}, pulse: {value: still ? 0 : 1}},
 vertexShader: "attribute vec3 a;varying vec3 w;varying vec3 n;void main(){w=a;n=normalize(normalMatrix*normal);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
 fragmentShader: ramp + "varying vec3 w;varying vec3 n;uniform float t,pulse;void main(){float l=.74+.26*abs(normalize(n).z);float p=fract(w.y-t);float g=smoothstep(.78,.96,p)*(1.-smoothstep(.96,1.,p))*pulse;float k=.3+.7*smoothstep(.03,.13,abs(w.x-1.));gl_FragColor=vec4(mix(ramp(w.x)*l,vec3(1.),g*.6),w.z*min(1.,k+.55*g));}"});
const cache = [], SIDES = 6;
function tubes(f) {
 const P = new Int16Array(bytes(f.p)), V = new Uint8Array(bytes(f.v)), R = .00125 * span, total = V.length;
 const pos = new Float32Array(total * SIDES * 3), nor = new Float32Array(total * SIDES * 3), at = new Float32Array(total * SIDES * 3), idx = [], fade = 8000 * .22 * span;
 let o = 0; const T = new THREE.Vector3(), N = new THREE.Vector3(), B = new THREE.Vector3(), A = new THREE.Vector3(), C = new THREE.Vector3();
 f.n.forEach((n, line) => {
  let time = (line * .61803) % 1; N.set(0, 0, 1);
  for (let i = 0; i < n; i++) {
   const k = o + i, a = Math.max(k - 1, o), b = Math.min(k + 1, o + n - 1);
   A.set(P[3 * a], P[3 * a + 1], P[3 * a + 2]); C.set(P[3 * b], P[3 * b + 1], P[3 * b + 2]); T.subVectors(C, A).normalize();
   N.addScaledVector(T, -N.dot(T)); if (N.lengthSq() < 1e-6) N.set(0, 1, 0).addScaledVector(T, -T.y); N.normalize(); B.crossVectors(T, N);
   if (i) time += Math.hypot(P[3 * k] - P[3 * k - 3], P[3 * k + 1] - P[3 * k - 2], P[3 * k + 2] - P[3 * k - 1]) / 8000 / Math.max(V[k] / 100, .2) / (.34 * span);
   for (let s = 0; s < SIDES; s++) {
    const c = Math.cos(2 * Math.PI * s / SIDES), d = Math.sin(2 * Math.PI * s / SIDES), q = 3 * (k * SIDES + s);
    for (let e = 0; e < 3; e++) { const v = c * N.getComponent(e) + d * B.getComponent(e); nor[q + e] = v; pos[q + e] = P[3 * k + e] / 8000 + R * v; }
    at[q] = V[k] / 100; at[q + 1] = time; at[q + 2] = Math.min(1, (P[3 * k] - P[3 * o]) / fade, (P[3 * (o + n - 1)] - P[3 * k]) / fade);
    if (i + 1 < n) { const u = k * SIDES + s, w = k * SIDES + (s + 1) % SIDES; idx.push(u, w, u + SIDES, w, w + SIDES, u + SIDES); }
   }
  }
  o += n;
 });
 const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.BufferAttribute(nor, 3)); g.setAttribute("a", new THREE.BufferAttribute(at, 3)); g.setIndex(idx);
 const pair = new THREE.Group(), right = new THREE.Mesh(g, air), left = new THREE.Mesh(g, air); left.scale.y = -1; pair.add(right, left); return pair;
}

// ---- state
let frame = 0, lines = true, moving = !matchMedia("(prefers-reduced-motion: reduce)").matches && !still, press = false, dirty = true;
const linear = PRESS.stops.map(([v, c]) => { const k = new THREE.Color(c); return [v, k.r, k.g, k.b]; });
function paintSkin() {
 const c = skin.attributes.color, a = c.array;
 if (!press) a.fill(1); else {
  const t = D.frames[frame].alpha * Math.PI / 180, cc = Math.cos(t) ** 2, cs = 2 * Math.cos(t) * Math.sin(t), ss = Math.sin(t) ** 2;
  for (let i = 0; i < nVert; i++) {
   const p = Math.min(1, Math.max(-1.5, 1 - coef[3 * i] * cc - coef[3 * i + 1] * cs - coef[3 * i + 2] * ss));
   let k = 1; while (k < linear.length - 1 && p > linear[k][0]) k++;
   const [v0, r0, g0, b0] = linear[k - 1], [v1, r1, g1, b1] = linear[k], f = (p - v0) / (v1 - v0);
   a[3 * i] = r0 + f * (r1 - r0); a[3 * i + 1] = g0 + f * (g1 - g0); a[3 * i + 2] = b0 + f * (b1 - b0);
  }
 }
 c.needsUpdate = true;
}
function refresh() {
 cache.forEach((g, i) => { if (g) g.visible = lines && i === frame; });
 if (lines && !cache[frame]) { cache[frame] = tubes(D.frames[frame]); rig.add(cache[frame]); }
 air.uniforms.pulse.value = moving ? 1 : 0; paintSkin();
 tilt.rotation.y = D.frames[frame].alpha * Math.PI / 180; soft.intensity = press ? 1.7 : .9; key.intensity = press ? 1.3 : 2.1;
 const f = D.frames[frame], k = D.q * D.s_ref, cruise = Math.abs(f.alpha - D.cruise) < .01;
 $("#state").textContent = `${D.speed.toFixed(1)} m/s, nose ${Math.abs(f.alpha).toFixed(1)}° ${f.alpha < 0 ? "down" : "up"}${cruise ? " (cruise)" : ""}`;
 $("#nL").textContent = (f.cl * k).toFixed(1) + " N"; $("#nD").textContent = (f.cd * k).toFixed(2) + " N"; $("#nR").textContent = f.l_over_d.toFixed(1);
 $("#scales").innerHTML = [lines && SPEED, press && PRESS].filter(Boolean).map(s => `<div><div class="cap">${s.name}</div><div class="bar" style="background:${css(s)}"></div><div class="ends">${s.ends.map((e, i) => `<span style="left:${[0, 100 * (s.stops[2][0] - s.stops[0][0]) / (s.stops[4][0] - s.stops[0][0]), 100][i]}%">${e}</span>`).join("")}</div></div>`).join("") || '<div class="cap">Plain model</div>';
 document.querySelectorAll("#ticks span").forEach((e, i) => e.classList.toggle("now", i === frame)); $("#angle").value = frame;
 for (const b of document.querySelectorAll("[data-show]")) b.setAttribute("aria-pressed", {lines, move: moving, press}[b.dataset.show]);
 dirty = true;
}
$("#name").textContent = `${D.name}, ${D.finalist}`; document.title = `Wind tunnel: ${D.name}`;
$("#limits").textContent = `Smooth air only: this picture never shows the air letting go of the wing (stall), the propellers' wash is not in it, and the wake stays flat. Lift, drag and lift ÷ drag come from the engine's own checks. As a cross-check, this method's lift at cruise is ${Math.round(100 * D.own_cl / D.engine_cl)} % of the engine's.`;
const range = $("#angle"); range.max = D.frames.length - 1; frame = D.frames.findIndex(f => Math.abs(f.alpha - D.cruise) < .01);
D.frames.forEach((f, i) => { const s = document.createElement("span"); s.textContent = f.alpha.toFixed(f.alpha % 1 ? 1 : 0) + "°"; s.style.left = `calc(8px + (100% - 16px) * ${i / (D.frames.length - 1)})`; $("#ticks").append(s); });
range.oninput = () => { frame = +range.value; refresh(); };
for (const b of document.querySelectorAll("[data-show]")) b.onclick = () => { const k = b.dataset.show; if (k === "lines") lines = !lines; else if (k === "move") moving = !moving; else press = !press; refresh(); };
const orbit = new OrbitControls(camera, $("#c")); orbit.enableDamping = true; orbit.minDistance = .3 * span; orbit.maxDistance = 6 * span;
orbit.addEventListener("change", () => dirty = true);
const VIEWS = {quarter: [-1, -.8, .55, 2.05], rear: [1.1, -.75, .5, 2.3], side: [.02, -1, .06, 2.1], top: [-.001, 0, 1, 2.3]};
function view(v) {
 const [a, b, c, d] = VIEWS[v], n = Math.hypot(a, b, c), wide = Math.max(1, 1.35 / camera.aspect);
 orbit.target.set((x0 + x1) / 2 + .1 * span, 0, (z0 + z1) / 2 - .05 * span);
 camera.position.copy(orbit.target).add(new THREE.Vector3(a, b, c).multiplyScalar(d * wide * span / n)); orbit.update();
 for (const e of document.querySelectorAll("[data-view]")) e.setAttribute("aria-pressed", e.dataset.view === v); dirty = true;
}
for (const b of document.querySelectorAll("[data-view]")) b.onclick = () => view(b.dataset.view);
function size() { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); dirty = true; }
addEventListener("resize", size); size(); view("quarter"); refresh();
let last = 0;
function draw(now = 0) {
 const dt = Math.min(.05, (now - last) / 1000); last = now; orbit.update();
 if (moving) { air.uniforms.t.value = (air.uniforms.t.value + .55 * dt) % 1; for (const p of scene.userData.props ?? []) p.rotation.x += 9 * dt; dirty = true; }
 if (dirty) { renderer.render(scene, camera); dirty = false; }
 if (!still) requestAnimationFrame(draw);
}
window.tunnel = {view, set: o => { if ("frame" in o) frame = o.frame; if ("lines" in o) lines = o.lines; if ("press" in o) press = o.press; refresh(); }, draw};
draw();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--angles", type=int, default=7)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    out = a.out or a.design / "wind_tunnel.html"
    data = json.dumps(page_data(a.design, a.angles), separators=(",", ":"))
    out.write_text(PAGE.replace("__DATA__", data.replace("</", "<\\/")), "utf-8")
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
