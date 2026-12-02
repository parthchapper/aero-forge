"""Cantilever spar margins (the structure check's beam model) and load-based spar sizing (plan2
P2): each surface gets the smallest catalogue tube that passes at its trimmed P5/P6 loads."""

from collections.abc import Sequence

import numpy as np

from aeroforge.aero import Trim
from aeroforge.constants import constant, number
from aeroforge.mass import spar_length_m
from aeroforge.models import Design, Spar, Surface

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


def smallest_tube(side_n: Sequence[float], span_m: float, fit: Spar) -> Spar:
    """Smallest stock tube from spar_min_od_m up to the largest that fits (fit) passing both
    margins at every load; fit itself when none passes or fit is under the floor."""
    tubes = constant("constants", "spar_tubes_m")
    if not isinstance(tubes, list):
        raise TypeError("spar_tubes_m must be a list")
    floor = number("spar_min_od_m")
    for od, i_d in sorted((float(o), float(i)) for o, i in tubes):
        if od < floor or od > fit.od_m:
            continue
        if all(min(spar_margins(f, span_m, od, i_d)) >= 0 for f in side_n):
            return Spar(od_m=od, id_m=i_d, chord_frac=fit.chord_frac)
    return fit


def sized_spars(d: Design, trims: Sequence[Trim], wings: Sequence[Surface]) -> Design:
    """d with every surface's spar sized: wings at their trimmed loads, other surfaces (fins, no
    load model) at the catalogue floor."""
    names = {s.name for s in wings}
    out = []
    for s in d.surfaces:
        loads = side_loads_n(d, trims, s) if s.name in names else [0.0]
        out.append(s.model_copy(update={"spar": smallest_tube(loads, spar_length_m(s), s.spar)}))
    return d.model_copy(update={"surfaces": tuple(out)})
