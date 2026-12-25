"""A finalist sized for its own finished weight (plan 4 T3): motor, propeller and wing follow what
the drone really weighs, and the battery what its cruise really needs. Refine uses it on files that
carry `finished_kg`; files up to 1.1 pass through unchanged, and the search never calls it."""

import numpy as np

from aeroforge.aero import AeroError
from aeroforge.bounds import Bounds
from aeroforge.brief import launch_speed_ms
from aeroforge.constants import number
from aeroforge.finish import LayoutError
from aeroforge.genome import DecodeError, decode
from aeroforge.mass import BASIS_OWN, total_mass_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.prepare import prepare
from aeroforge.refine_search import Assessment, Point
from aeroforge.refine_space import BATTERY, Axis
from aeroforge.spar_sizing import sized_spars

FIT_ERRORS = (AeroError, DecodeError, LayoutError, ValueError)


def at_weight(req: Requirements, kg: float, wing_scale: float = 1.0) -> Requirements:
    """req for a drone of kg: its motor and propeller, and a wing no smaller than its weight needs.
    wing_scale: how many times the least area the design has already. A wing that is large enough
    stays: growing it anyway makes the drone heavier, which grew it again, up to the span limit.
    The body keeps its size (ref_length_m), so a refit does not change the look."""
    need = kg / (req.finished_kg or req.mtow_kg)
    area = req.lifting_area_min_m2 * max(1.0, need / wing_scale)
    return req.model_copy(update={"finished_kg": kg, "lifting_area_min_m2": area})


def _wing_scale(d: Design, req: Requirements) -> float:
    """The design's wing over the least area of req."""
    return d.lifting_area_m2 / req.lifting_area_min_m2


def _settled(kg: float, req: Requirements) -> bool:
    return abs(kg / (req.finished_kg or req.mtow_kg) - 1.0) <= number("own_weight_tol")


def _start_adjust(
    genome: np.ndarray, req: Requirements, payload_mass_kg: float, bounds: Bounds | None
) -> Adjust:
    """The balance, fins and spar tubes of the genome's design at its own weight (tier 1)."""
    out, adjust = req, Adjust(bounds=bounds)
    for _ in range(int(number("own_weight_start_passes"))):
        tubes, _ = sized_spars(genome, out, payload_mass_kg, bounds, 1, BASIS_OWN)
        p = prepare(genome, out, payload_mass_kg, bounds, tubes)
        adjust = p.adjust
        kg = total_mass_kg(flown_items(p.design, out, payload_mass_kg))
        if _settled(kg, out):
            break
        out = at_weight(req, kg, _wing_scale(p.design, out))
    return adjust


# the last finalist's adjustments: refine asks for them at every point it tries (one per worker)
_LAST: dict[tuple, Adjust] = {}


def fitted(
    genome: np.ndarray,
    req: Requirements,
    payload_mass_kg: float,
    bounds: Bounds | None,
    start: tuple[np.ndarray, Requirements] | None = None,
) -> Requirements:
    """req at the weight the genome's design has when it is sized for that weight (a fixed point:
    a heavier drone needs more motor and wing, which weigh something too). `start` = the finalist
    this genome was moved from: its fins and spar tubes are weighed, so a point costs a few
    decodes and the check that follows sizes the real tubes."""
    if req.finished_kg is None:
        return req
    g0, r0 = start or (genome, req)
    key = (g0.tobytes(), r0, payload_mass_kg, repr(bounds))
    out = req
    try:
        if key not in _LAST:
            found = _start_adjust(g0, r0, payload_mass_kg, bounds)
            _LAST.clear()
            _LAST[key] = found
        for _ in range(int(number("own_weight_passes"))):
            d = decode(genome, out, _LAST[key])
            kg = total_mass_kg(flown_items(d, out, payload_mass_kg))
            done = _settled(kg, out)
            out = at_weight(req, kg, _wing_scale(d, out))
            if done:
                break
    except FIT_ERRORS:
        pass  # the check that follows says why
    return out


def battery_seeds(axes: tuple[Axis, ...], x0: Point, first: Assessment) -> tuple[Point, ...]:
    """Points refine tries first for a finalist short of energy: x0 with the battery its mission
    needs, its own extra weight counted, then the same with twice the reserve."""
    report = first.report
    if report is None or "energy" not in first.failed:
        return ()
    detail = {c.id: c.detail for c in report.checks}  # type: ignore[attr-defined]
    need = float(detail["energy"]["energy_need_j"]) / (number("battery_usable_frac") * 3600.0)
    has, kg = float(detail["energy"]["battery_wh"]), float(detail["mass"]["component_sum_kg"])
    wh_per_drone = kg * number("battery_specific_energy_wh_per_kg") / number("own_weight_growth")
    if need >= wh_per_drone:
        return ()  # a battery cannot carry itself this long
    wanted = need * (1.0 - has / wh_per_drone) / (1.0 - need / wh_per_drone)
    spare = number("own_weight_battery_reserve")
    out = []
    for factor in (1.0 + spare, 1.0 + 2 * spare):
        x = tuple(
            float(np.clip(v * factor * wanted / has, a.lo, a.hi)) if a.kind == BATTERY else v
            for a, v in zip(axes, x0, strict=True)
        )
        out += [x] if x != x0 else []
    return tuple(dict.fromkeys(out))


def launch_note(brief: Brief, a: Assessment) -> tuple[str, ...]:
    """What to say when the wing could not grow enough for a throw by hand."""
    if a.report is None or "stall" not in a.failed or brief.launch != "hand":
        return ()
    stall = next(c for c in a.report.checks if c.id == "stall")  # type: ignore[attr-defined]
    limit = launch_speed_ms(brief) / number("launch_speed_stall_ratio", "checks")
    return (
        f"the wing cannot grow enough for a throw by hand: it stalls at"
        f" {float(stall.detail['stall_speed_ms']):.1f} m/s and a throw allows {limit:.1f} m/s;"
        " launch: catapult would do",
    )
