"""P3b: once a finalist passes every required check, shrink its wing and move its cruise speed so it
cruises near its best-L/D lift.

The target is cruise CL >= refine_cruise_cl_share of the CL at best L/D (wind tunnel). Every move
must keep every required check passing; speed stays within the brief's cruise_speed_tolerance and
area above the stall / hand-launch minimum. Evaluations are counted, never timed."""

from collections.abc import Callable
from dataclasses import asdict, dataclass

import numpy as np

from aeroforge.aero import flight_state
from aeroforge.checks import launch_speed_ms
from aeroforge.constants import number
from aeroforge.mass import cg_range
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, Requirements
from aeroforge.refine_search import Assessment, Point, repaired
from aeroforge.refine_space import CRUISE, CRUISE_POINTS, Axis
from aeroforge.tunnel import solve
from aeroforge.tunnel_body import blended_wings
from aeroforge.tunnel_solver import TunnelError

AREA_AXIS = "wing_area_scale"
# (share of the way to the target move, whether the wing shrinks too), most ambitious first
LADDER = ((1.0, True), (0.75, True), (1.0, False), (0.5, True), (0.5, False), (0.25, True))
GAIN_EPS = 1e-3


@dataclass(frozen=True)
class Cruise:
    """Cruise numbers of one evaluated point."""

    area_m2: float
    speed_ms: float
    mass_kg: float
    l_over_d: float
    cl: float
    cl_best: float | None  # None: the tunnel refused the design
    stall_ms: float

    @property
    def share(self) -> float:
        """Cruise CL over best-L/D CL (0 when the tunnel refused)."""
        return self.cl / self.cl_best if self.cl_best else 0.0


Measure = Callable[[Point], tuple[Assessment, Cruise | None]]


def best_cl(
    d: Design, req: Requirements, payload_mass_kg: float, speed_ms: float, cl: float
) -> float | None:
    """CL at best L/D from the wind tunnel (blended body, else wings only); None when refused."""
    ref_m = cg_range(flown_items(d, req, payload_mass_kg))[1]  # aft CG
    wings, _ = blended_wings(d)
    for surfaces in (wings, None):
        try:
            dv = solve(d, req, ref_m, speed_ms, surfaces, cl).derived
        except TunnelError:
            continue
        alpha = dv.best_l_over_d_alpha_deg - dv.alpha_zero_lift_deg
        return float(dv.cl_alpha_per_rad * np.radians(alpha))
    return None


def cruise_numbers(d: Design, a: Assessment, brief: Brief, req: Requirements) -> Cruise | None:
    """Cruise numbers of an evaluated design (None when it did not evaluate)."""
    if a.report is None:
        return None
    detail = {c.id: c.detail for c in a.report.checks}  # type: ignore[attr-defined]
    speed = next(p.speed_ms for p in req.points if p.id == CRUISE_POINTS[0])
    mass = float(detail["mass"]["component_sum_kg"])
    f = flight_state(d, req, mass)
    cl = f.weight_n / (0.5 * f.rho_kg_m3 * speed**2 * d.lifting_area_m2)
    return Cruise(
        area_m2=d.lifting_area_m2,
        speed_ms=speed,
        mass_kg=mass,
        l_over_d=float(detail["efficiency"]["cruise_ld"]),
        cl=float(cl),
        cl_best=best_cl(d, req, brief.payload_mass_kg, speed, float(cl)),
        stall_ms=float(detail["stall"]["stall_speed_ms"]),
    )


def _move(
    axes: tuple[Axis, ...],
    x: Point,
    now: Cruise,
    brief: Brief,
    req: Requirements,
    scale_now: float,
    share: float,
    shrink: bool,
) -> Point:
    """x moved `share` of the way to the area and speed that would reach the target CL."""
    need = number("refine_cruise_cl_share") / max(now.share, 1e-6)  # factor on 1 / (S V^2)
    allow = min(
        float(brief.stall_max_ms or np.inf),
        launch_speed_ms(brief) / number("launch_speed_stall_ratio", "checks"),
    )
    floor = now.area_m2 * (now.stall_ms / allow) ** 2 * number("refine_stall_area_margin")
    area = min(max(now.area_m2 / need, floor), now.area_m2) if shrink else now.area_m2
    left = need * area / now.area_m2
    # m2 per unit of the area gene: a drone sized for its own weight has its own (own_weight.py)
    unit_m2 = req.lifting_area_min_m2 if req.finished_kg is None else now.area_m2 / scale_now
    out = list(x)
    smallest = number("refine_cruise_min_move")
    if (now.area_m2 - area) / now.area_m2 < smallest and left < 1.0 + smallest:
        return x  # converged: nothing worth moving
    for k, axis in enumerate(axes):
        if axis.name == AREA_AXIS and area < now.area_m2:
            new = now.area_m2 - share * (now.area_m2 - area)
            delta = new / unit_m2 - scale_now
            out[k] = float(np.clip(x[k] + delta, axis.lo, axis.hi))
        elif axis.kind == CRUISE and left > 1.0:
            out[k] = float(np.clip(x[k] / left ** (share / 2), axis.lo, axis.hi))
    return tuple(out)


def shrink_seeds(
    axes: tuple[Axis, ...],
    x0: Point,
    c0: Cruise,
    brief: Brief,
    req: Requirements,
    scale_of: Callable[[Point], float],
) -> tuple[Point, ...]:
    """Points a repair search tries first for a finalist failing power, mass or energy: x0 moved
    all the way, then half the way, to the smaller wing and slower cruise that aim at the target
    CL (the area never under the stall floor). Empty without a best-L/D CL."""
    if not c0.cl_best:
        return ()
    moves = (_move(axes, x0, c0, brief, req, scale_of(x0), s, True) for s in (1.0, 0.5))
    return tuple(dict.fromkeys(m for m in moves if m != x0))


def cruise_search(
    axes: tuple[Axis, ...],
    x0: Point,
    a0: Assessment,
    c0: Cruise,
    measure: Measure,
    brief: Brief,
    req: Requirements,
    scale_of: Callable[[Point], float],
    budget: int | None = None,
) -> tuple[Point, Assessment, Cruise, int]:
    """Climb the ladder from x0 (passing, with cruise numbers c0) until the target share is met,
    nothing on the ladder gains (it runs to convergence, so refining a refined finalist moves
    nothing), or `budget` evaluations (default refine_cruise_decodes, a safety cap) are spent.
    Returns the best point, its assessment and numbers, and the evaluations used."""
    target = number("refine_cruise_cl_share")
    budget = int(number("refine_cruise_decodes")) if budget is None else budget
    x, a, c, used, tried = x0, a0, c0, 0, {x0}
    gained = True
    while gained and c.share < target and used < budget and c.cl_best:
        gained = False
        for share, shrink in LADDER:
            cand = _move(axes, x, c, brief, req, scale_of(x), share, shrink)
            if cand in tried or used >= budget:
                continue
            tried.add(cand)
            used += 1
            a1, c1 = measure(cand)
            if c1 is not None and repaired(a1) and c1.share > c.share + GAIN_EPS:
                x, a, c, gained = cand, a1, c1, True
                break
    return x, a, c, used


def cruise_record(before: Cruise | None, after: Cruise | None, used: int) -> dict[str, object]:
    """The `cruise` entry of a refined.json row."""

    def numbers_of(c: Cruise | None) -> dict[str, float | None] | None:
        return None if c is None else {**asdict(c), "share": c.share}

    return {
        "target_share": number("refine_cruise_cl_share"),
        "met": after is not None and after.share >= number("refine_cruise_cl_share"),
        "decodes": used,
        "before": numbers_of(before),
        "after": numbers_of(after),
    }
