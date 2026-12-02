"""Cantilever spar margins (the structure check's beam model) and load-based spar sizing (plan2
P2): each surface gets the smallest catalogue tube that passes at its trimmed P5/P6 loads."""

from collections.abc import Sequence

import numpy as np

from aeroforge.aero import Trim
from aeroforge.balance import Balance, balance
from aeroforge.constants import constant, number
from aeroforge.mass import cg_range, mass_items, spar_length_m
from aeroforge.models import Design, Requirements, Spar, Surface
from aeroforge.style import wing_surfaces
from aeroforge.trim import SampleFn, evaluate

STRUCTURE_POINTS = ("P5", "P6")


def spar_margins(side_n: float, span_m: float, od_m: float, id_m: float) -> tuple[float, float]:
    """(stress, deflection) margins of one half-span tube [-]: root stress x safety factor vs the
    allowable (elliptic load, centroid 4 b / 3 pi) and tip deflection vs a share of the span."""
    allow, e_mod = number("spar_allowable_pa"), number("spar_modulus_pa")
    sf = number("structure_safety_factor", "checks")
    defl_frac = number("tip_deflection_max_frac", "checks")
    inertia = np.pi * (od_m**4 - id_m**4) / 64
    stress = side_n * 4 * span_m / (3 * np.pi) * (od_m / 2) / inertia
    tip = side_n * span_m**3 / (8 * e_mod * inertia)
    return float((allow - sf * stress) / allow), float(
        (defl_frac * span_m - tip) / (defl_frac * span_m)
    )


def side_loads_n(d: Design, trims: Sequence[Trim], s: Surface) -> list[float]:
    """Lift of one half of s [N] at every structure point and CG."""
    i = next(k for k, t in enumerate(d.surfaces) if t.name == s.name)
    half = 2 if s.mirrored else 1
    return [abs(t.surface_lift_n[i]) / half for t in trims if t.point in STRUCTURE_POINTS]


def smallest_tube(side_n: Sequence[float], span_m: float, fit: Spar, min_od_m: float = 0.0) -> Spar:
    """Smallest stock tube from spar_min_od_m (and min_od_m) up to the largest that fits (fit)
    passing both margins at every load; fit itself when none passes or fit is under the floor."""
    tubes = constant("constants", "spar_tubes_m")
    if not isinstance(tubes, list):
        raise TypeError("spar_tubes_m must be a list")
    floor = max(number("spar_min_od_m"), min_od_m)
    for od, i_d in sorted((float(o), float(i)) for o, i in tubes):
        if od < floor or od > fit.od_m:
            continue
        if all(min(spar_margins(f, span_m, od, i_d)) >= 0 for f in side_n):
            return Spar(od_m=od, id_m=i_d, chord_frac=fit.chord_frac)
    return fit


def sized_spars(
    d: Design, trims: Sequence[Trim], fits: Design, keep: Design | None = None
) -> Design:
    """d with every surface's spar sized up to its fit in fits: wings at their trimmed loads,
    other surfaces (fins, no load model) at the floor; never below keep's tube when given."""
    names = {s.name for s in wing_surfaces(d)}
    out = []
    for k, (s, fit) in enumerate(zip(d.surfaces, fits.surfaces, strict=True)):
        loads = side_loads_n(d, trims, s) if s.name in names else [0.0]
        least = 0.0 if keep is None else keep.surfaces[k].spar.od_m
        tube = smallest_tube(loads, spar_length_m(s), fit.spar, least)
        out.append(s.model_copy(update={"spar": tube}))
    return d.model_copy(update={"surfaces": tuple(out)})


def size_and_rebalance(
    bal: Balance, req: Requirements, payload_mass_kg: float, sampler: SampleFn
) -> tuple[Balance, np.ndarray]:
    """Spars sized at the balanced design's trimmed P5/P6 loads, the boxes slid again for the
    changed structure on the same samples (outer mould unchanged); repeated, tubes only growing
    after the first round, until no tube changes (spar_size_rounds at most). Returns the
    balance and the summed (battery, stack) slides [m]."""
    fits, keep, slides = bal.design, None, np.zeros(2)
    for _ in range(int(number("spar_size_rounds"))):
        d, sm = bal.design, bal.samples
        cgs = cg_range(mass_items(d, req, payload_mass_kg))
        new = sized_spars(d, evaluate(d, req, cgs, lambda *_, sm=sm: sm, 1).trims, fits, keep)
        if keep is not None and new == d:
            break
        bal = balance(new, req, payload_mass_kg, sampler, sm)
        slides += (bal.battery_shift_m, bal.stack_shift_m)
        keep = bal.design
    return bal, slides
