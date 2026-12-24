"""CG rule of verify and refine (P7; measured and proposed in Fix/p6c/stability.md).

Tier 2 balances every finalist on the VLM's neutral point; tier 1 can put that point elsewhere. A
design whose tier-1 static margin at the same CG is under the bottom of the static band is
re-balanced further forward, only as far as the lower of the two margins needs. The move is kept
when every required check that passed still passes (trim, stall and the 20 % top of the band among
them); otherwise the CG stays and the report says the methods disagree. The search, `derive` and a
plain `evaluate` never use the rule."""

import numpy as np

import aeroforge.checks as checks
from aeroforge.aero import AeroError
from aeroforge.constants import number, numbers
from aeroforge.finish import LayoutError
from aeroforge.genome import DecodeError
from aeroforge.mass import cg_range, own_weight_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, Requirements
from aeroforge.refine_search import required_checks
from aeroforge.spar_tubes import spar_tubes_of
from aeroforge.trim import AeroResult, tier1

DISPUTED = "static margin disputed"
MOVED = "CG rule"
MOVE_ERRORS = (AeroError, checks.CheckError, DecodeError, LayoutError, ValueError)
Judged = tuple[Design, checks.CheckReport]


def aft_margins(aero: AeroResult, req: Requirements) -> dict[str, float]:
    """Static margin at the aft CG of every flown point (gust points are structure-only)."""
    flown = {p.id for p in req.points if p.gust_ms == 0.0}
    return {t.point: t.static_margin for t in aero.trims if t.cg == "aft" and t.point in flown}


def _tier1_low(d: Design, brief: Brief, req: Requirements, mass_basis: str) -> float:
    """Lowest tier-1 static margin of d at the aft CG its checks use."""
    items = flown_items(d, req, brief.payload_mass_kg, mass_basis)
    aero = tier1(d, req, cg_range(items), own_weight_kg(items, mass_basis))
    return min(aft_margins(aero, req).values())


def _tier2_low(report: checks.CheckReport) -> float | None:
    """Lowest tier-2 static margin the static check read; None without a static check."""
    detail = next((c.detail for c in report.checks if c.id == "static"), {})
    low = detail.get("static_margin_min")
    return None if low is None else float(low)


def _lost(before: checks.CheckReport, after: checks.CheckReport) -> list[str]:
    """Required checks that passed before and fail after."""
    need, now = required_checks(before.bar), {c.id: c.passed for c in after.checks}
    return [c.id for c in before.checks if c.id in need and c.passed and not now.get(c.id, False)]


def _next_target(tried: list[tuple[float, float]], aim: float) -> float:
    """Next balance target from (target, lower margin) pairs: slope 1 first, then a secant."""
    (t0, m0), *rest = sorted(tried, key=lambda p: abs(p[1] - aim))
    if not rest or abs(rest[0][1] - m0) < 1e-6:
        return t0 + aim - m0
    (t1, m1) = rest[0]
    return t0 + (aim - m0) * (t1 - t0) / (m1 - m0)


def _move(
    genome: np.ndarray, brief: Brief, req: Requirements, mass_basis: str, base: Judged, low1: float
) -> tuple[Judged, float] | None:
    """(design and report, its tier-1 margin) re-balanced so the lower margin reaches the floor,
    with base's spars; None when the balance cannot get there."""
    floor, tol = numbers("static_margin_band", "checks")[0], number("cg_rule_tol", "checks")
    tubes = spar_tubes_of(base[0])
    tried, best = [(number("static_margin_target", "checks"), low1)], None
    for _ in range(int(number("cg_rule_rounds", "checks"))):
        target = _next_target(tried, floor + tol / 2)
        try:
            d, r = checks.evaluate(genome, brief, req, 2, mass_basis, placed=(target, tubes))
            one = _tier1_low(d, brief, req, mass_basis)
        except MOVE_ERRORS:
            break
        low = min(one, _tier2_low(r) or -np.inf)
        if low >= floor and (best is None or low < min(best[1], _tier2_low(best[0][1]) or np.inf)):
            best = ((d, r), one)
        if floor <= low <= floor + tol or abs(low - tried[-1][1]) < tol / 10:
            break
        tried.append((target, low))
    return best


def _noted(judged: Judged, note: str) -> Judged:
    """judged with one more report note."""
    d, r = judged
    return d, r.model_copy(update={"notes": (*r.notes, note)})


def evaluate_placed(
    genome: np.ndarray, brief: Brief, req: Requirements, mass_basis: str
) -> tuple[Design, checks.CheckReport]:
    """What verify and refine judge: tier 2, spars sized, the CG placed by the rule; for a carrier
    also with its minis on (plan 4 T5)."""
    d, report = _placed(genome, brief, req, mass_basis)
    if req.carries is None:
        return d, report
    from aeroforge.dock_checks import with_docking

    return d, with_docking(d, report, brief, req)


def _placed(
    genome: np.ndarray, brief: Brief, req: Requirements, mass_basis: str
) -> tuple[Design, checks.CheckReport]:
    """The drone alone, judged with its CG placed by the rule."""
    base = checks.evaluate(genome, brief, req, 2, mass_basis, size_spars=True)
    floor, low2 = numbers("static_margin_band", "checks")[0], _tier2_low(base[1])
    if low2 is None or low2 < floor:  # tier 2 already fails static: nothing to arbitrate
        return base
    try:
        low1 = _tier1_low(base[0], brief, req, mass_basis)
    except AeroError as exc:
        return _noted(base, f"{DISPUTED}: tier 1 gives none ({exc}), tier 2 {low2:.1%}")
    if low1 >= floor:
        return base
    says = f"tier 1 gives {low1:.1%} and tier 2 {low2:.1%} at the aft CG"
    moved = _move(genome, brief, req, mass_basis, base, low1)
    if moved is None:
        return _noted(base, f"{DISPUTED}: {says}; the balance cannot reach {floor:.0%} in both")
    lost = _lost(base[1], moved[0][1])
    if lost:
        why = f"{floor:.0%} in both would fail {', '.join(lost)}, so the CG was not moved"
        return _noted(base, f"{DISPUTED}: {says}; {why}")
    now = f"now {moved[1]:.1%} and {_tier2_low(moved[0][1]):.1%}"
    d, r = moved[0]
    spars = tuple(n for n in base[0].notes if " spar: " in n or n.startswith("spar sizing"))
    d = d.model_copy(update={"notes": (*d.notes, *spars)})  # the tubes are base's
    return _noted((d, r), f"{MOVED}: CG moved forward because {says}; {now}")
