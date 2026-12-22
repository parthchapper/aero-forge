"""Per-panel and velocity-field output of a solved tunnel VLM (P4), for the visuals (P6)."""

from __future__ import annotations

import numpy as np

from aeroforge.constants import number, numbers
from aeroforge.lazy import LazyModule
from aeroforge.tier2 import new_vlm, panel_counts
from aeroforge.tunnel_model import AlphaFrame, Field, Panels, PanelSurface, Vortices
from aeroforge.tunnel_solver import Tunnel

asb = LazyModule("aerosandbox")  # imported on first use (about 3 s)

DECIMALS = 5  # rounding of the written numbers (0.01 mm, 1e-5 of q)


def _rounded(a: np.ndarray) -> list:
    """Nested list of a rounded to DECIMALS."""
    return np.round(a, DECIMALS).tolist()


def panel_surfaces(ap: asb.Airplane) -> tuple[PanelSurface, ...]:
    """Name, first panel and count of every wing, in the VLM's mesh order."""
    counts = panel_counts(ap)
    first = np.concatenate([[0], np.cumsum(counts)[:-1]])
    return tuple(
        PanelSurface(name=w.name, first=int(f), count=int(n))
        for w, f, n in zip(ap.wings, first, counts, strict=True)
    )


def panels(vlm: asb.VortexLatticeMethod, q_pa: float, alpha_deg: float) -> Panels:
    """Panel corners (front left, front right, back right, back left), areas and delta Cp."""
    corners = np.stack(
        [
            vlm.front_left_vertices,
            vlm.front_right_vertices,
            vlm.back_right_vertices,
            vlm.back_left_vertices,
        ],
        axis=1,
    )
    normal_n = np.einsum("ij,ij->i", np.asarray(vlm.forces_geometry), vlm.normal_directions)
    return Panels(
        alpha_deg=alpha_deg,
        surfaces=panel_surfaces(vlm.airplane),
        corners_m=_rounded(corners),
        area_m2=_rounded(vlm.areas),
        delta_cp=_rounded(normal_n / (q_pa * vlm.areas)),
        gamma=_rounded(np.asarray(vlm.vortex_strengths, dtype=float)),
        trailing=tuple(_rounded(trailing_direction(vlm))),
    )


def trailing_direction(vlm: asb.VortexLatticeMethod) -> np.ndarray:
    """The direction asb runs the trailing legs in (the wind, or the x axis)."""
    if vlm.align_trailing_vortices_with_wind:
        return np.asarray(vlm.steady_freestream_direction, dtype=float)
    return np.array([1.0, 0.0, 0.0])


def vortices(vlm: asb.VortexLatticeMethod, c_ref_m: float) -> Vortices:
    """The horseshoe geometry of a solved VLM (the same at every alpha) and the field's core."""
    return Vortices(
        left_m=_rounded(np.asarray(vlm.left_vortex_vertices, dtype=float)),
        right_m=_rounded(np.asarray(vlm.right_vortex_vertices, dtype=float)),
        core_m=number("tunnel_core_chord_frac") * c_ref_m,
    )


def alpha_frames(
    t: Tunnel, alphas_deg: np.ndarray, corners_m: np.ndarray, c_ref_m: float
) -> tuple[AlphaFrame, ...]:
    """The panel loads and velocity field at every alpha of the sweep (one VLM solve each, on the
    grid of the design point's field)."""
    frames = []
    for a in alphas_deg:
        vlm = new_vlm(t.ap, t.op(float(a)), t.ref_m)
        vlm.run()
        pn = panels(vlm, t.q_pa, float(a))
        f = velocity_field(vlm, corners_m, c_ref_m, float(a))
        frames.append(
            AlphaFrame(
                alpha_deg=float(a),
                freestream_ms=f.freestream_ms,
                delta_cp=pn.delta_cp,
                velocity_ms=f.velocity_ms,
                gamma=pn.gamma,
                trailing=pn.trailing,
            )
        )
    return tuple(frames)


def _grid(corners: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Grid axes [m] around the airplane: its bounding box plus tunnel_grid_pad of its length
    (x) or span (y, z)."""
    nx, ny, nz = (int(n) for n in numbers("tunnel_grid_cells"))
    pad = number("tunnel_grid_pad")
    lo, hi = corners.reshape(-1, 3).min(axis=0), corners.reshape(-1, 3).max(axis=0)
    length, span = hi[0] - lo[0], hi[1] - lo[1]
    z_mid, z_half = (hi[2] + lo[2]) / 2, pad * span + (hi[2] - lo[2]) / 2
    return (
        np.linspace(lo[0] - pad * length, hi[0] + pad * length, nx),
        np.linspace(lo[1] - pad * span, hi[1] + pad * span, ny),
        np.linspace(z_mid - z_half, z_mid + z_half, nz),
    )


def velocity_field(
    vlm: asb.VortexLatticeMethod, corners_m: np.ndarray, c_ref_m: float, alpha_deg: float
) -> Field:
    """Velocity on a coarse grid. The vortex core radius (tunnel_core_chord_frac of c_ref) is set
    after the solve: the loads and strengths were computed without one."""
    x, y, z = _grid(corners_m)
    pts = np.stack(np.meshgrid(x, y, z, indexing="ij"), axis=-1).reshape(-1, 3)
    core = number("tunnel_core_chord_frac") * c_ref_m
    vlm.vortex_core_radius = core
    v = vlm.get_velocity_at_points(pts).reshape(len(x), len(y), len(z), 3)
    return Field(
        alpha_deg=alpha_deg,
        core_radius_m=core,
        freestream_ms=tuple(float(c) for c in vlm.steady_freestream_velocity),
        x_m=tuple(_rounded(x)),
        y_m=tuple(_rounded(y)),
        z_m=tuple(_rounded(z)),
        velocity_ms=_rounded(v),
    )
