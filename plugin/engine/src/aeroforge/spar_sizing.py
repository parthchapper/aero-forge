"""Spar tube sizing and the cantilever spar model the structure check uses (P2).

One home for the beam formulas: `spar_margins` is what check_structure judges with, and what
sizing judges each catalogue tube with, so the two can never disagree about a tube. Sizing uses
the trimmed P5/P6 lift (P2 user decision 3A: an area-share estimate undersized 40 of 54 test
designs), so it runs on finalists only (verify, check) and never in the search. The trim depends
on the mass and the mass on the spar, so sizing repeats until no tube changes. One design serves
both mass bases: each pass flies at the larger of the baseline MTOW and the own mass. Decode's
tube (the largest stock tube the section thickness holds) is the ceiling.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from aeroforge.constants import constant, number
from aeroforge.mass import cg_range, mass_items, spar_length_m, total_mass_kg
from aeroforge.models import Design, Requirements, Spar, Surface
from aeroforge.prepare import Prepared, aero_at
from aeroforge.style import wing_surfaces
from aeroforge.trim import AeroResult

STRUCTURE_POINTS = ("P5", "P6")


def spar_margins(
    side_lift_n: float, span_m: float, od_m: float, id_m: float
) -> tuple[float, float]:
    """(stress, deflection) margins of one cantilever half-spar carrying side_lift_n on an
    elliptic load: stress x safety factor <= allowable, tip deflection <= the allowed share of
    the spar length. >= 0 passes."""
    allow, e_mod = number("spar_allowable_pa"), number("spar_modulus_pa")
    sf = number("structure_safety_factor", "checks")
    defl_frac = number("tip_deflection_max_frac", "checks")
    inertia = np.pi * (od_m**4 - id_m**4) / 64
    stress = side_lift_n * 4 * span_m / (3 * np.pi) * (od_m / 2) / inertia
    tip = side_lift_n * span_m**3 / (8 * e_mod * inertia)
    return (allow - sf * stress) / allow, (defl_frac * span_m - tip) / (defl_frac * span_m)


def catalogue_tubes() -> list[tuple[float, float]]:
    """(OD, ID) [m] of the sizing catalogue, ascending: the ODs of spar_catalogue_od_m with the
    wall of the matching stock tube in spar_tubes_m (one source for tube walls)."""
    stock = constant("constants", "spar_tubes_m")
    wanted = constant("constants", "spar_catalogue_od_m")
    if not isinstance(stock, list) or not isinstance(wanted, list):
        raise TypeError("spar_tubes_m and spar_catalogue_od_m must be lists")
    walls = {float(od): float(i_d) for od, i_d in stock}
    missing = [od for od in wanted if float(od) not in walls]
    if missing:
        raise ValueError(f"spar_catalogue_od_m {missing} are not stock tubes (spar_tubes_m)")
    return sorted((float(od), walls[float(od)]) for od in wanted)


def side_loads_n(d: Design, aero: AeroResult) -> dict[str, float]:
    """Largest trimmed half-spar load [N] of every wing surface over the P5/P6 trims (both CG
    ends), as check_structure loads it."""
    index = {s.name: i for i, s in enumerate(d.surfaces)}
    trims = [t for t in aero.trims if t.point in STRUCTURE_POINTS]
    return {
        s.name: max(abs(t.surface_lift_n[index[s.name]]) for t in trims) / (2 if s.mirrored else 1)
        for s in wing_surfaces(d)
    }


def smallest_passing(
    side_n: float | None, span_m: float, ceiling_od_m: float
) -> tuple[float, float] | None:
    """(OD, ID) [m] of the smallest catalogue tube no wider than the ceiling that passes both
    margins (the smallest that fits when side_n is None: a fin carries no checked load); None
    when no catalogue tube fits and passes."""
    for od, i_d in catalogue_tubes():
        if od > ceiling_od_m + 1e-12:
            return None
        if side_n is None or min(spar_margins(side_n, span_m, od, i_d)) >= 0.0:
            return od, i_d
    return None


def _sized(s: Surface, side_n: float | None, ceiling: Spar) -> tuple[Surface, str]:
    """The surface with its sized spar, or with decode's tube (ceiling: the largest stock tube
    the section holds) and a note saying why it was kept."""
    tube = smallest_passing(side_n, spar_length_m(s), ceiling.od_m)
    if tube is not None:
        spar = Spar(od_m=tube[0], id_m=tube[1], chord_frac=ceiling.chord_frac)
        return s.model_copy(update={"spar": spar}), ""
    kept = s.model_copy(update={"spar": ceiling})
    od_mm = ceiling.od_m * 1000
    if ceiling.od_m < catalogue_tubes()[0][0]:
        return kept, f"{s.name} spar: no catalogue tube fits, kept the {od_mm:.0f} mm stock tube"
    return kept, (
        f"{s.name} spar: no catalogue tube that fits passes the trimmed load, kept the "
        f"{od_mm:.0f} mm stock tube that fits"
    )


def resized(
    d: Design, loads: dict[str, float], ceilings: dict[str, Spar]
) -> tuple[Design, tuple[str, ...]]:
    """d with every spar resized from decode's tube (ceilings, by surface name): the smallest
    catalogue tube passing its load (wing surfaces) or the smallest that fits (fins); a surface
    that keeps decode's tube says why."""
    surfaces, notes = [], []
    for s in d.surfaces:
        sized, note = _sized(s, loads.get(s.name), ceilings[s.name])
        surfaces.append(sized)
        notes += [note] if note else []
    return d.model_copy(update={"surfaces": tuple(surfaces)}), tuple(notes)


def _sizing_aero(p: Prepared, req: Requirements, payload_mass_kg: float, tier: int) -> AeroResult:
    """Aero of p at the larger of the baseline MTOW and its own mass, so one sized design passes
    structure under both mass bases."""
    items = mass_items(p.design, req, payload_mass_kg)
    weight = max(req.mtow_kg, total_mass_kg(items))
    return aero_at(p, req, cg_range(items), tier, weight)


def _tubes(d: Design) -> tuple[tuple[float, float], ...]:
    return tuple((s.spar.od_m, s.spar.id_m) for s in d.surfaces)


def sized_prepared(p: Prepared, req: Requirements, payload_mass_kg: float, tier: int) -> Prepared:
    """p with spars sized to its trimmed P5/P6 lift, repeated until no tube changes (at most
    spar_sizing_passes); the notes say which surfaces kept decode's tube and if it never settled."""
    passes = int(number("spar_sizing_passes"))
    ceilings = {s.name: s.spar for s in p.design.surfaces}
    for _ in range(passes):
        loads = side_loads_n(p.design, _sizing_aero(p, req, payload_mass_kg, tier))
        new, notes = resized(p.design, loads, ceilings)
        if _tubes(new) == _tubes(p.design):
            return replace(
                p, design=p.design.model_copy(update={"notes": (*p.design.notes, *notes)})
            )
        p = replace(p, design=new)
    unsettled = f"spar sizing did not settle in {passes} passes; the last tubes are kept"
    return replace(
        p, design=p.design.model_copy(update={"notes": (*p.design.notes, *notes, unsettled)})
    )
