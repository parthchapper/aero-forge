"""The checks of a carrier with its minis (plan 4 T5), in refine and verify only: docked, with one
mini on, sliding off, a stuck joint, and docking in the air. The carrier alone passes or fails its
normal checks, which stay as they are. Every weight and speed is that of the finished drones."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

import aeroforge.checks as checks
from aeroforge.airplane import span_m
from aeroforge.brief import resolve
from aeroforge.constants import number
from aeroforge.dock_joint import carrier_joint
from aeroforge.dock_path import (
    FAR,
    bump,
    path_ailerons,
    propeller_room_m,
    sampled,
    way_out_m,
)
from aeroforge.dock_state import Case, Held, State, alone, power_w
from aeroforge.docked import (
    BOTH,
    RIGHT,
    dock_offset_m,
    docked_design,
    main_wing,
    tip,
    tip_angle_deg,
)
from aeroforge.mass import BASIS_OWN, cg_range, installed_power_w, total_mass_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, Requirements
from aeroforge.team_brief import flight_min
from aeroforge.tier2 import tier2

# the normal checks the docked aircraft repeats. Weight limits, spars and the stall order belong to
# each drone (the spars are sized with the minis on), and the energy is worked out per phase
DOCKED = (
    checks.check_stall,
    checks.check_trim,
    checks.check_static,
    checks.check_lateral,
    checks.check_power,
    checks.check_efficiency,
    checks.check_fit,
)


@dataclass
class Docking:
    """What the checks found out on the way: for the report and the autopilot's table."""

    angle_deg: float = 0.0  # the mini is held at
    span_m: float = 0.0
    speed_ms: float | None = None
    flap_deg: float = 0.0
    states: list[State] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# --- the checks ------------------------------------------------------------------------------


def shape(x: Case) -> checks.CheckResult:
    """The shape rules the joint needs."""
    a, b = main_wing(x.design), main_wing(x.mini.design)
    most, chord = number("dock_tip_angle_max_deg"), number("dock_tip_chord_min_frac")
    slopes = {"carrier": tip_angle_deg(a), "mini": tip_angle_deg(b)}
    ratio = tip(a).chord_m / tip(b).chord_m
    reach = tip(a).le_m[1]
    props = max(p.hub_m[1] + p.diameter_m / 2 for p in x.design.propulsors)
    joined = [s for d in (x.design, x.mini.design) for s in d.surfaces if s.joined_to]
    margins = {f"{k}_tip_level": (most - abs(v)) / most for k, v in slopes.items()} | {
        "tip_chord": (ratio - chord) / chord,
        "propellers_inboard": (reach - props) / reach,
        "free_tips": -1.0 if joined else FAR,
    }
    return checks._result("dock_shape", margins, {"tip_chord_ratio": ratio})


def _docked_inputs(x: Case, side: str, angle_deg: float) -> checks.Inputs:
    d = docked_design(x.design, x.mini.design, side, angle_deg)
    items = x.docked_items(side, angle_deg)
    kg, n = total_mass_kg(items), x.held(side)
    req = x.req.model_copy(
        update={
            "mtow_kg": kg,
            "mass_target_kg": kg,
            # the motors of all of them: watts per kg of the weight they were sized for
            "finished_kg": (installed_power_w(x.req) + n * x.mini.installed_w)
            / number("installed_power_w_per_kg"),
            "carries": None,
            "dock_kg": None,
            "stock": None,
        }
    )
    aero = tier2(d, req, cg_range(items), kg)
    return checks.Inputs(d, resolve(x.brief), req, items, aero, False, BASIS_OWN)


def docked(x: Case, i: checks.Inputs, alone_w: float) -> tuple[checks.CheckResult, float]:
    """(the normal checks on the whole aircraft, its electric power at cruise [W]). Energy: the
    flight as planned, with the minis away for their job and refilled afterwards."""
    results = [c(i) for c in DOCKED]
    power_w = float(checks.check_energy(i).detail["electric_power_w"])
    c, whole = x.mini, flight_min(x.brief)
    away = min(c.away_min, whole) if c.air_docking else 0.0
    refill = c.count * c.cruise_w * away / number("dock_charge_efficiency")
    need = (power_w * (whole - away) + alone_w * away + refill) / 60.0
    have = x.req.battery_wh * number("battery_usable_frac")
    margins = {r.id: r.margin for r in results} | {"energy": (have - need) / need}
    detail: dict[str, float | str] = {
        "electric_power_w": power_w,
        "need_wh": need,
        "mass_kg": total_mass_kg(i.items),
        "stall_speed_ms": i.aero.stall_speed_ms,
        "static_margin": next(r.detail["static_margin_min"] for r in results if r.id == "static"),
    }
    return checks._result("dock_docked", margins, detail), power_w


def lopsided(x: Case, one: Held, info: Docking) -> checks.CheckResult:
    """Level flight with one mini on, at cruise and at the slowest flight point (one row of the
    autopilot's table when that is the cruise speed too)."""
    level = [p for p in x.req.points if p.load_factor == 1.0 and p.gust_ms == 0.0]
    speeds = {"cruise": x.cruise_ms, "slow": min(p.speed_ms for p in level)}
    most = number("dock_aileron_max_deg")
    margins: dict[str, float] = {}
    detail: dict[str, float | str] = {}
    for name, v in speeds.items():
        angle, state, share = one.at(v)
        if all(abs(s.speed_ms - v) > 0.05 for s in info.states):
            info.states.append(state)
        if one.side == x.mini.side and name == "cruise":
            info.angle_deg = angle
        margins[f"aileron_{name}"] = (most - abs(state.aileron_deg)) / most
        margins[f"motors_{name}"] = 1.0 - share if np.isfinite(share) else -1.0
        detail |= {f"aileron_{name}_deg": state.aileron_deg, f"speed_{name}_ms": v}
    return checks._result("dock_lopsided", margins, detail)


def stuck(x: Case, i: checks.Inputs, power_w: float) -> checks.CheckResult:
    """The whole flight and the landing with the minis still on, on the carrier's battery."""
    need = power_w * flight_min(x.brief) / 60.0
    have = x.req.battery_wh * number("battery_usable_frac")
    limit = float(resolve(x.brief).stall_max_ms or 0.0)
    margins = {
        "energy": (have - need) / need,
        "landing_stall": (limit - i.aero.stall_speed_ms) / limit,
    }
    return checks._result("dock_stuck", margins, {"need_wh": need})


def joint(x: Case, angle_deg: float) -> checks.CheckResult:
    """The carrier's side of the joint, with the mini held at its angle, stays inside the skin and
    can catch the pin (user, t9)."""
    j = carrier_joint(x.design, x.mini.design, angle_deg, x.mini.air_docking)
    return checks._result("dock_joint", j.margins, {"angle_deg": angle_deg, "one_tip_kg": j.kg})


def way_out(x: Case) -> checks.CheckResult:
    """The mini slides off sideways without touching anything."""
    room, need = way_out_m(sampled(x.design, x.mini)), number("dock_way_out_clear_m")
    margin = min(FAR, (room - need) / need)
    return checks._result("dock_way_out", {"room": margin}, {})


def docking(x: Case, info: Docking) -> list[checks.CheckResult]:
    """Speed, path, bump and a failed docking; only for minis that come back in the air."""
    c, rho = x.mini, x.aero.flight.rho_kg_m3
    vs = {"carrier": x.aero.stall_speed_ms, "mini": c.stall_ms}
    # the wake turns the mini less the faster both fly, so they dock at cruise speed
    v = max(number("dock_speed_stall_ratio") * max(vs.values()), x.cruise_ms)
    g = number("gravity_m_s2")
    used = {
        "carrier": x.drag_n(v) * v / installed_power_w(x.req),
        "mini": power_w(c.cd0, c.k, c.design.lifting_area_m2, c.mass_kg * g, v, rho)
        / c.installed_w,
    }
    share = number("power_available_frac", "checks") * number("prop_efficiency")
    most = 1.0 - number("dock_power_spare")
    info.speed_ms = v
    speed = checks._result(
        "dock_speed",
        {f"{n}_power": (most - u / share) / most for n, u in used.items()},
        {"docking_speed_ms": v},
    )
    limit = number("dock_aileron_has_deg") * number("dock_aileron_share")
    big, small = x.drone(), x.mini_drone()
    by = dock_offset_m(x.design, c.design)
    needs = path_ailerons(big, small, by, v, rho, 0.0)
    if max(needs) > limit:
        raised = path_ailerons(big, small, by, v, rho, number("dock_flap_deg"))
        if max(raised) < max(needs):
            info.flap_deg, needs = number("dock_flap_deg"), raised
    room, clear = propeller_room_m(x.design, sampled(x.design, c)), number("dock_prop_clear_m")
    path = checks._result(
        "dock_path",
        {"aileron": (limit - max(needs)) / limit}
        | {n: min(FAR, (r - clear) / clear) for n, r in room.items()},
        {"aileron_deg": max(needs), "carrier_flap_deg": info.flap_deg},
    )
    force, own, mini = bump(x.design, x.kg, c)
    knock = checks._result(
        "dock_bump", {"carrier_spar": 1.0 - own, "mini_spar": 1.0 - mini}, {"contact_n": force}
    )
    lasts = c.battery_wh * number("battery_usable_frac") / c.cruise_w * 60.0
    home = checks._result(
        "dock_failed", {"energy": (lasts - c.need_min) / c.need_min}, {"mini_flies_min": lasts}
    )
    return [speed, path, knock, home]


# --- together --------------------------------------------------------------------------------


def _case(d: Design, brief: Brief, req: Requirements) -> Case:
    if req.carries is None:
        raise checks.CheckError("this drone carries nothing (no mini.json)")
    items = flown_items(d, req, brief.payload_mass_kg, BASIS_OWN)
    aero = tier2(d, req, cg_range(items), total_mass_kg(items))
    return Case(d, brief, req, req.carries, items, aero)


def docked_inputs(d: Design, brief: Brief, req: Requirements, angle_deg: float) -> checks.Inputs:
    """The whole docked aircraft, its masses and its air, for its page."""
    x = _case(d, brief, req)
    return _docked_inputs(x, x.mini.side, angle_deg)


def judged(
    d: Design, report: checks.CheckReport, brief: Brief, req: Requirements
) -> tuple[list[checks.CheckResult], Docking]:
    """Every docking check of a carrier's finished design, and what they found out."""
    x, info = _case(d, brief, req), Docking()
    c = x.mini
    one = Held(x, RIGHT if c.side == BOTH else c.side, x.cruise_ms)
    lop = lopsided(x, one, info)
    if c.side == BOTH:
        info.angle_deg, state, _ = Held(x, BOTH, x.cruise_ms).at(x.cruise_ms)
        info.states.insert(0, state)
    own = checks.Inputs(d, resolve(brief), req, x.items, x.aero, False, BASIS_OWN)
    alone_w = float(checks.check_energy(own).detail["electric_power_w"])
    whole = _docked_inputs(x, c.side, info.angle_deg)
    info.span_m = span_m(whole.design)
    first, power_w = docked(x, whole, alone_w)
    results = [shape(x), joint(x, info.angle_deg), first, lop, way_out(x), stuck(x, whole, power_w)]
    if c.air_docking:
        results += docking(x, info)
    info.states.append(alone(x))
    if info.span_m > number("dock_catapult_span_m") and brief.launch == "hand":
        info.notes.append(f"docked it is {info.span_m:.2f} m wide: launch it from a catapult")
    if info.flap_deg:
        info.notes.append(f"docking needs the carrier's outer flaps raised {info.flap_deg:g} deg")
    return results, info


def with_docking(
    d: Design, report: checks.CheckReport, brief: Brief, req: Requirements
) -> checks.CheckReport:
    """The report of a carrier with the docking checks added; they join the bar, so refine repairs
    them and a carrier passes only with them."""
    results, info = judged(d, report, brief, req)
    results = checks.tag_basis(results)
    every = (*report.checks, *results)
    return report.model_copy(
        update={
            "checks": every,
            "feasible": all(r.passed for r in every),
            "violation": float(sum(max(0.0, -r.margin) for r in every)),
            "passable": report.passable and all(r.passed for r in results),
            "bar": (*report.bar, *(r.id for r in results)),
            "notes": (*report.notes, *info.notes),
        }
    )
