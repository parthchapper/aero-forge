# ruff: noqa: ANN001, ANN202, ANN201, N803
"""Compiled loops of the wind tunnel page's air (plan 4, T1 part B): the velocity of source panels
and vortex rings, and the air lines traced through it. Hess 1972: flat source panels on the skin,
one circulation per wing strip. Only tunnel_panels.py calls these; numba types the arguments, so
they carry no annotations (arrays of float64; S and R are the tuples Flow.args makes)."""

import numpy as np
from numba import njit, prange

FP = 1.0 / (4.0 * np.pi)
FAR = 5.0  # panels further than this many of their own sizes act as points


@njit(fastmath=True, cache=True, inline="always")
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


@njit(fastmath=True, cache=True, inline="always")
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
    k = (lx * (r1x / r1 - r2x / r2) + ly * (r1y / r1 - r2y / r2) + lz * (r1z / r1 - r2z / r2)) / c2
    return k * cx, k * cy, k * cz


@njit(fastmath=True, cache=True, parallel=True)
def normal_sources(pts, nrm, quads, cen, area, size):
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


@njit(fastmath=True, cache=True, parallel=True)
def strips(pts, rings, mu, strip, n_strips):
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


@njit(fastmath=True, cache=True)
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


@njit(fastmath=True, cache=True, parallel=True)
def trace(seeds, sign, u, x_lo, x_hi, step, n_max, gap, S, R, leg):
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
                u,
                S,
                R,
                leg,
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


@njit(fastmath=True, cache=True, parallel=True)
def at_points(pts, u, S, R):
    """Velocity at skin points, without the near-skin blending."""
    quads, cen, _, area, size, sig, _ = S
    rings, rmu = R[:2]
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
