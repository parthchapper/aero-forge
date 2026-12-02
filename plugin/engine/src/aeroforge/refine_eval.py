"""Tier-2 evaluation at the design's own mass (P3): the balance, incidence and spar solvers fly at
the own mass, the checks fly at it too, and mass closure is still judged against derive's MTOW."""

from dataclasses import dataclass

import numpy as np

from aeroforge.candidate import CANDIDATE_ERRORS, REASON_CHARS, run_limited
from aeroforge.checks import CheckReport, _report
from aeroforge.constants import number
from aeroforge.genome import decode
from aeroforge.mass import mass_items, total_mass_kg
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.prepare import Prepared, prepare_tier2, prepared_aero
from aeroforge.resolve import bounds_of


@dataclass(frozen=True)
class OwnResult:
    """Checked design at own mass; design and report are None when evaluation failed."""

    design: Design | None
    report: CheckReport | None
    balance: str
    reason: str | None


def with_battery(req: Requirements, scale: float) -> Requirements:
    """req with derive's battery Wh times scale (the decoder, mass and energy all read it)."""
    return req if scale == 1.0 else req.model_copy(update={"battery_wh": req.battery_wh * scale})


def _own_kg(d: Design, req: Requirements, payload_kg: float) -> float:
    """Component sum with the drive sized at the own mass [kg]."""
    return total_mass_kg(mass_items(d, req, payload_kg, "own"))


def own_prepared(genome: np.ndarray, brief: Brief, req: Requirements) -> Prepared:
    """Tier-2 preparation flown at the own mass, iterated to a fixed point: each round prepares
    with mtow_kg = the previous round's own mass. shortcut: the decoder sizes props from mtow_kg,
    so the props are sized for the own mass too (as P2 sizes motor and ESC)."""
    payload, bounds = brief.payload_mass_kg, bounds_of(brief)
    mass = _own_kg(decode(genome, req, Adjust(bounds=bounds)), req, payload)
    for _ in range(int(number("refine_mass_rounds"))):
        p = prepare_tier2(genome, req.model_copy(update={"mtow_kg": mass}), payload, bounds)
        new = _own_kg(p.design, req, payload)
        if abs(new - mass) <= number("refine_mass_tol") * mass:
            break
        mass = new
    return p


def own_check(genome: np.ndarray, brief: Brief, req: Requirements) -> tuple[Design, CheckReport]:
    """Design and tier-2 report flown at the own mass (req's MTOW stays the mass-closure target)."""
    p = own_prepared(genome, brief, req)
    items, aero = prepared_aero(p, req, brief.payload_mass_kg, 2, "own")
    report = _report(p.design, brief, req, items, aero, p.fin_capped, "own")
    return p.design, report.model_copy(
        update={
            "body_shift_m": p.adjust.body_shift_m,
            "fin_scale": p.adjust.fin_scale,
            "fin_scale_capped": p.fin_capped,
            "added_fin": p.adjust.add_fin,
            "incidence_deg": p.adjust.incidence_deg,
            "incidence_rule": p.incidence_rule,
            "battery_shift_m": p.battery_shift_m,
            "stack_shift_m": p.stack_shift_m,
            "shift_outcome": p.shift_outcome,
            "balance": p.balance_outcome,
        }
    )


def _safe(genome: np.ndarray, brief: Brief, req: Requirements) -> OwnResult:
    """own_check with a failure turned into a reason (never raises a candidate error)."""
    try:
        d, r = own_check(genome, brief, req)
    except CANDIDATE_ERRORS as exc:
        return OwnResult(None, None, "", f"{type(exc).__name__}: {str(exc)[:REASON_CHARS]}")
    return OwnResult(d, r, r.balance, None)


def own_result(genome: np.ndarray, brief: Brief, req: Requirements) -> OwnResult:
    """own_check under the candidate time limit."""
    limit = number("candidate_timeout_s")
    return run_limited(
        lambda: _safe(genome, brief, req),
        limit,
        lambda: OwnResult(None, None, "", f"timed out after {limit:g} s"),
    )
