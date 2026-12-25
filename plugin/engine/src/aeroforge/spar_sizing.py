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

import numpy as np

from aeroforge.bounds import Bounds
from aeroforge.constants import constant, number
from aeroforge.docked import TipLoad, tip_loads
from aeroforge.mass import BASIS_BASELINE, BASIS_OWN, cg_range, spar_length_m, total_mass_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Design, Requirements, Spar, SparTube, Surface
from aeroforge.prepare import Prepared, prepare, prepare_tier2
from aeroforge.prepared_aero import aero_at
from aeroforge.spar_tubes import spar_tubes_of
from aeroforge.style import wing_surfaces
from aeroforge.trim import AeroResult

STRUCTURE_POINTS = ("P5", "P6")


def spar_margins(
    side_lift_n: float, span_m: float, od_m: float, id_m: float, tips: tuple[TipLoad, ...] = ()
) -> tuple[float, float]:
    """(stress, deflection) margins of one cantilever half-spar carrying side_lift_n on an
    elliptic load: stress x safety factor <= allowable, tip deflection <= the allowed share of
    the spar length. >= 0 passes. tips: the cases of a mini docked on the wingtip (docked.py); its
    pull is added to the wing's own bending, whichever way it points."""
    allow, e_mod = number("spar_allowable_pa"), number("spar_modulus_pa")
    sf = number("structure_safety_factor", "checks")
    defl_frac = number("tip_deflection_max_frac", "checks")
    inertia = np.pi * (od_m**4 - id_m**4) / 64
    if tips:
        cases = [_with_tip(side_lift_n, span_m, e_mod * inertia, t) for t in tips]
        bend, tip = max(c[0] for c in cases), max(c[1] for c in cases)
        stress = bend * (od_m / 2) / inertia
    else:
        stress = side_lift_n * 4 * span_m / (3 * np.pi) * (od_m / 2) / inertia
        tip = side_lift_n * span_m**3 / (8 * e_mod * inertia)
    return (allow - sf * stress) / allow, (defl_frac * span_m - tip) / (defl_frac * span_m)


def _with_tip(side_n: float, span_m: float, ei_nm2: float, t: TipLoad) -> tuple[float, float]:
    """(root bending [N m], tip deflection [m]) of a half-spar with a mini on its end."""
    own = side_n * t.wing_share
    bend = own * 4 * span_m / (3 * np.pi) + t.force_n * (span_m + t.beyond_m)
    sag = span_m**3 / 3 + t.beyond_m * span_m**2 / 2
    return bend, own * span_m**3 / (8 * ei_nm2) + t.force_n * sag / ei_nm2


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
    side_n: float | None, span_m: float, ceiling_od_m: float, tips: tuple[TipLoad, ...] = ()
) -> tuple[float, float] | None:
    """(OD, ID) [m] of the smallest catalogue tube no wider than the ceiling that passes both
    margins (the smallest that fits when side_n is None: a fin carries no checked load); None
    when no catalogue tube fits and passes."""
    for od, i_d in catalogue_tubes():
        if od > ceiling_od_m + 1e-12:
            return None
        if side_n is None or min(spar_margins(side_n, span_m, od, i_d, tips)) >= 0.0:
            return od, i_d
    return None


def _sized(
    s: Surface, side_n: float | None, ceiling: Spar, tips: tuple[TipLoad, ...] = ()
) -> tuple[Surface, str]:
    """The surface with its sized spar, or with decode's tube (ceiling: the largest stock tube
    the section holds) and a note saying why it was kept. A fin has no checked load (side_n None):
    it gets the smallest tube that fits and a note that nothing checked it."""
    tube = smallest_passing(side_n, spar_length_m(s), ceiling.od_m, tips)
    if tube is not None:
        spar = Spar(od_m=tube[0], id_m=tube[1], chord_frac=ceiling.chord_frac)
        note = (
            ""
            if side_n is not None
            else (
                f"{s.name} spar: fin, no load model, so the smallest catalogue tube that fits "
                f"({tube[0] * 1000:.0f} mm) and no strength check"
            )
        )
        return s.model_copy(update={"spar": spar}), note
    kept = s.model_copy(update={"spar": ceiling})
    od_mm = ceiling.od_m * 1000
    if ceiling.od_m < catalogue_tubes()[0][0]:
        return kept, f"{s.name} spar: no catalogue tube fits, kept the {od_mm:.0f} mm stock tube"
    return kept, (
        f"{s.name} spar: no catalogue tube that fits passes the trimmed load, kept the "
        f"{od_mm:.0f} mm stock tube that fits"
    )


def resized(
    d: Design,
    loads: dict[str, float],
    ceilings: dict[str, Spar],
    tips: dict[str, tuple[TipLoad, ...]] | None = None,
) -> tuple[Design, tuple[str, ...]]:
    """d with every spar resized from decode's tube (ceilings, by surface name): the smallest
    catalogue tube passing its load (wing surfaces) or the smallest that fits (fins); a surface
    that keeps decode's tube says why."""
    surfaces, notes = [], []
    for s in d.surfaces:
        sized, note = _sized(s, loads.get(s.name), ceilings[s.name], (tips or {}).get(s.name, ()))
        surfaces.append(sized)
        notes += [note] if note else []
    return d.model_copy(update={"surfaces": tuple(surfaces)}), tuple(notes)


def _sizing_aero(
    p: Prepared,
    req: Requirements,
    payload_mass_kg: float,
    tier: int,
    mass_basis: str = BASIS_BASELINE,
) -> AeroResult:
    """Aero of p at the larger of the baseline MTOW and its own mass, so one sized design passes
    structure under both mass bases; on the own basis its mass includes the missing lines. A
    design fitted to its finished weight is sized for that weight alone."""
    items = flown_items(p.design, req, payload_mass_kg, mass_basis)
    own = total_mass_kg(items)
    fitted = req.finished_kg is not None and mass_basis == BASIS_OWN
    weight = own if fitted else max(req.mtow_kg, own)
    return aero_at(p, req, cg_range(items), tier, weight)


def sized_spars(
    genome: np.ndarray,
    req: Requirements,
    payload_mass_kg: float,
    bounds: Bounds | None,
    tier: int,
    mass_basis: str = BASIS_BASELINE,
) -> tuple[tuple[SparTube, ...], tuple[str, ...]]:
    """(tubes, notes): the spar tubes sized to the trimmed P5/P6 lift of the genome's design, and
    which surfaces kept decode's tube and why. Every pass balances the design with the tubes it is
    sized with (`prepare` takes them), because the spar mass moves the CG: a design sized after
    its balance leaves the static band. Repeats until no tube changes (at most spar_sizing_passes;
    a design that has not settled says so)."""
    passes = int(number("spar_sizing_passes"))
    if passes < 1:
        raise ValueError(f"spar_sizing_passes must be at least 1, got {passes}")
    prep = prepare_tier2 if tier == 2 else prepare
    p = prep(genome, req, payload_mass_kg, bounds)
    ceilings = {s.name: s.spar for s in p.design.surfaces}
    for _ in range(passes):
        # balancing with new tubes can add a fin the first pass did not have: it is still on
        # decode's tube, so that is its ceiling
        ceilings = {s.name: s.spar for s in p.design.surfaces} | ceilings
        loads = side_loads_n(p.design, _sizing_aero(p, req, payload_mass_kg, tier, mass_basis))
        new, notes = resized(p.design, loads, ceilings, tip_loads(p.design, req))
        tubes = spar_tubes_of(new)
        if tubes == spar_tubes_of(p.design):
            return tubes, notes
        p = prep(genome, req, payload_mass_kg, bounds, tubes)
    unsettled = f"spar sizing did not settle in {passes} passes; the last tubes are kept"
    return tubes, (*notes, unsettled)
