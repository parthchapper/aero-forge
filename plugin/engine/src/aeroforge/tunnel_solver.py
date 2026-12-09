"""P4 wind tunnel solver: the AeroSandbox VLM of the full configuration (decision A1).

Wings, tails and fins come from the engine's own VLM airplane; a flat-panel or wide body adds flat
plates (tunnel_body). The VLM is inviscid and linear, so drag is its induced drag plus the engine's
parasite estimate (AeroBuildup profile drag and the facet drag of flat-panel bodies), labelled as
two columns. Controls stay undeflected: the moments are about the aft CG, not trimmed."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aeroforge.aero import AeroError, profile_drag_n
from aeroforge.airplane import airplane
from aeroforge.constants import number, numbers
from aeroforge.lazy import LazyModule
from aeroforge.models import Design, Requirements
from aeroforge.tier2 import new_vlm
from aeroforge.tunnel_body import with_wings
from aeroforge.tunnel_model import Derived, DesignPoint, SweepRow

asb = LazyModule("aerosandbox")  # imported on first use (about 3 s)


@dataclass(frozen=True)
class Tunnel:
    """The airplane in the tunnel and its flow."""

    ap: asb.Airplane
    atmo: asb.Atmosphere
    speed_ms: float
    ref_m: np.ndarray  # moment reference: the aft CG

    @property
    def q_pa(self) -> float:
        """Dynamic pressure [Pa]."""
        return 0.5 * float(self.atmo.density()) * self.speed_ms**2

    def op(self, alpha_deg: float | np.ndarray) -> asb.OperatingPoint:
        """Operating point at alpha, sideslip zero."""
        return asb.OperatingPoint(
            atmosphere=self.atmo,
            velocity=np.full(np.shape(alpha_deg), self.speed_ms)
            if np.ndim(alpha_deg)
            else self.speed_ms,
            alpha=alpha_deg,
        )


def sweep_alphas() -> np.ndarray:
    """The sweep's angles of attack [deg]: start to stop inclusive in steps."""
    lo, hi, step = numbers("tunnel_alpha_deg")
    return np.arange(lo, hi + step / 2, step)


def build_tunnel(
    d: Design, req: Requirements, ref_m: np.ndarray, speed_ms: float, wings: list[asb.Wing] | None
) -> Tunnel:
    """The tunnel airplane: the engine's VLM airplane with its wings replaced by `wings` (the
    blended ones of tunnel_body; None keeps the engine's own: no body)."""
    ap = airplane(d, req, ref_m, None, 0.0, vlm=True)
    ap = ap if wings is None else with_wings(ap, wings)
    return Tunnel(ap, asb.Atmosphere(altitude=req.altitude_m), speed_ms, ref_m)


@dataclass(frozen=True)
class Polar:
    """VLM lift, induced drag and pitching moment coefficients per alpha [deg]."""

    alpha_deg: np.ndarray
    cl: np.ndarray
    cd_induced: np.ndarray
    cm: np.ndarray


def run_polar(t: Tunnel, alphas_deg: np.ndarray) -> Polar:
    """One VLM per alpha (a VLM solve of the whole airplane takes about 0.03 s)."""
    rows = [new_vlm(t.ap, t.op(float(a)), t.ref_m).run() for a in alphas_deg]
    return Polar(
        alphas_deg,
        np.array([float(r["CL"]) for r in rows]),
        np.array([float(r["CD"]) for r in rows]),
        np.array([float(r["Cm"]) for r in rows]),
    )


def parasite_cd(d: Design, req: Requirements, t: Tunnel, alphas_deg: np.ndarray) -> np.ndarray:
    """The engine's parasite drag coefficient at each alpha: AeroBuildup profile drag of the
    engine's tier-1 airplane (no VLM plates) plus the flat-panel body's facet drag."""
    plain = airplane(d, req, t.ref_m, None, 0.0, vlm=False)
    op = t.op(alphas_deg)
    out = asb.AeroBuildup(plain, op, xyz_ref=list(map(float, t.ref_m))).run()
    return profile_drag_n(d, out, op) / (t.q_pa * plain.s_ref)


@dataclass(frozen=True)
class Line:
    """Least-squares lines of the sweep: CL and Cm against alpha [deg], Cm against CL."""

    cl_slope_per_deg: float
    cl_intercept: float
    cm_slope_per_deg: float
    cm_vs_cl_slope: float


def fit_line(p: Polar) -> Line:
    """Fit the (linear) VLM sweep."""
    cl_a, cl_0 = np.polyfit(p.alpha_deg, p.cl, 1)
    cm_a, _ = np.polyfit(p.alpha_deg, p.cm, 1)
    cm_cl, _ = np.polyfit(p.cl, p.cm, 1)
    return Line(float(cl_a), float(cl_0), float(cm_a), float(cm_cl))


class TunnelError(AeroError):
    """The VLM answer is not a physical one (so the tunnel refuses to report it)."""


def check_physical(p: Polar, line: Line, t: Tunnel) -> None:
    """Refuse a VLM sweep that cannot be right: a lift slope that is not positive or is above the
    flat-plate limit 2 pi per unit of planform area, or a sweep that is not a straight line (the
    VLM is linear; near-singular panel pairs, such as joined tips or a wing edge on another
    wing's, break it). Raises TunnelError naming the number."""
    area = float(sum(w.area() for w in t.ap.wings))
    limit = 2 * np.pi * area / t.ap.s_ref
    slope = float(np.degrees(line.cl_slope_per_deg))
    miss = float(np.max(np.abs(p.cl - (line.cl_slope_per_deg * p.alpha_deg + line.cl_intercept))))
    bent = miss / max(float(np.ptp(p.cl)), 1e-12)
    if not 0.0 < slope <= limit:
        raise TunnelError(f"VLM lift slope {slope:.3g}/rad is outside (0, {limit:.3g}]")
    if bent > number("tunnel_linearity_tol"):
        raise TunnelError(f"VLM lift is {100 * bent:.0f} % off a straight line over the sweep")


def sweep_rows(p: Polar, cd0: np.ndarray) -> tuple[SweepRow, ...]:
    """The sweep table: induced + parasite = total drag per alpha."""
    cd = p.cd_induced + cd0
    return tuple(
        SweepRow(
            alpha_deg=float(a),
            cl=float(cl),
            cd_induced=float(ci),
            cd_parasite=float(c0),
            cd=float(c),
            cm=float(cm),
            l_over_d=float(cl / c),
        )
        for a, cl, ci, c0, c, cm in zip(p.alpha_deg, p.cl, p.cd_induced, cd0, cd, p.cm, strict=True)
    )


def derived(p: Polar, line: Line, cd0: np.ndarray, ref_x_m: float, c_ref_m: float) -> Derived:
    """Lift slope, static margin and neutral point of the sweep, and its best L/D."""
    margin = -line.cm_vs_cl_slope
    ld = p.cl / (p.cd_induced + cd0)
    best = int(np.argmax(ld))
    return Derived(
        cl_alpha_per_rad=float(np.degrees(line.cl_slope_per_deg)),
        cm_alpha_per_rad=float(np.degrees(line.cm_slope_per_deg)),
        alpha_zero_lift_deg=float(-line.cl_intercept / line.cl_slope_per_deg),
        static_margin=float(margin),
        neutral_point_x_m=float(ref_x_m + margin * c_ref_m),
        best_l_over_d=float(ld[best]),
        best_l_over_d_alpha_deg=float(p.alpha_deg[best]),
    )


def design_point(
    t: Tunnel, line: Line, alphas_deg: np.ndarray, cd0: np.ndarray, cl_required: float
) -> tuple[DesignPoint, asb.VortexLatticeMethod]:
    """Solve at the alpha that gives cl_required: the sweep's lift line first, then corrections by
    the line's slope until the VLM's own CL is within tunnel_design_cl_tol of it (or the iteration
    cap). Returns the point and its solved VLM, whose panels and velocity field the output uses."""
    alpha = (cl_required - line.cl_intercept) / line.cl_slope_per_deg
    for _ in range(int(number("tunnel_design_iterations"))):
        vlm = new_vlm(t.ap, t.op(float(alpha)), t.ref_m)
        out = vlm.run()
        miss = cl_required - float(out["CL"])
        if abs(miss) <= number("tunnel_design_cl_tol") * abs(cl_required):
            break
        alpha += miss / line.cl_slope_per_deg
    cl, induced = float(out["CL"]), float(out["CD"])
    parasite = float(np.interp(alpha, alphas_deg, cd0))
    point = DesignPoint(
        cl_required=cl_required,
        alpha_deg=float(alpha),
        cl=cl,
        cd_induced=induced,
        cd_parasite=parasite,
        cd=induced + parasite,
        l_over_d=cl / (induced + parasite),
        cm=float(out["Cm"]),
        alpha_in_sweep=bool(alphas_deg[0] <= alpha <= alphas_deg[-1]),
    )
    return point, vlm
