"""The wind tunnel of one design (P4): VLM sweep, design point, panels, field, comparison.

The design is judged as `check --mass-basis own` judges it (prepared, spars sized, own mass); the
tunnel flies it at the cruise speed with the moment reference at the aft CG, controls undeflected,
and compares itself with the engine's tier 1 and tier 2 at the same weight and CG."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aeroforge.constants import number, numbers
from aeroforge.lazy import LazyModule
from aeroforge.mass import BASIS_OWN, MassItem, cg_range, own_weight_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Design, Requirements
from aeroforge.tier2 import tier2
from aeroforge.trim import AeroResult, tier1
from aeroforge.tunnel_body import BLENDED, OMITTED, BodyTreatment, blended_wings
from aeroforge.tunnel_compare import (
    Context,
    Numbers,
    compare,
    cruise_aft,
    engine_numbers,
    tunnel_numbers,
)
from aeroforge.tunnel_field import alpha_frames, panels, velocity_field
from aeroforge.tunnel_model import (
    BodyEntry,
    Derived,
    DesignPoint,
    Flow,
    SweepRow,
    TunnelResult,
)
from aeroforge.tunnel_solver import (
    Tunnel,
    TunnelError,
    build_tunnel,
    check_physical,
    derived,
    design_point,
    fit_line,
    parasite_cd,
    run_polar,
    sweep_alphas,
    sweep_rows,
)

asb = LazyModule("aerosandbox")  # imported on first use (about 3 s)


@dataclass(frozen=True)
class Solved:
    """One configuration solved: sweep, derived numbers, design point and its VLM."""

    tunnel: Tunnel
    sweep: tuple[SweepRow, ...]
    derived: Derived
    point: DesignPoint
    vlm: asb.VortexLatticeMethod


def solve(
    d: Design,
    req: Requirements,
    ref_m: np.ndarray,
    speed_ms: float,
    wings: list[asb.Wing] | None,
    cl_required: float,
) -> Solved:
    """Sweep alpha and solve the design point of d with the given VLM wings (None: the engine's
    own, no body)."""
    t = build_tunnel(d, req, ref_m, speed_ms, wings)
    alphas = sweep_alphas()
    polar = run_polar(t, alphas)
    line = fit_line(polar)
    check_physical(polar, line, t)
    cd0 = parasite_cd(d, req, t, alphas)
    dv = derived(polar, line, cd0, float(ref_m[0]), t.ap.c_ref)
    point, vlm = design_point(t, line, alphas, cd0, cl_required)
    return Solved(t, sweep_rows(polar, cd0), dv, point, vlm)


def limitations(bodies: tuple[BodyTreatment, ...], core_m: float) -> tuple[str, ...]:
    """What the tunnel does not model, in plain words (the viewer and report.md show these)."""
    lo, hi, _ = numbers("tunnel_alpha_deg")
    return (
        "inviscid vortex lattice of thin lifting surfaces: no body thickness, no separation, no "
        f"stall (valid only well below stall; sweep {lo:.0f} to {hi:.0f} deg)",
        "drag = VLM induced drag + the engine's parasite estimate (AeroBuildup profile drag and "
        "the facet drag of flat-panel bodies), two columns in the sweep",
        *(f"{b.name}: {b.why}" for b in bodies),
        "controls undeflected and the aircraft untrimmed: moments are about the aft CG",
        "delta_cp is the pressure difference across the lifting sheet (lower minus upper), not a "
        "Cp per side",
        f"velocity field: finite vortex core of {core_m * 1000:.1f} mm (a single radius, "
        f"{number('tunnel_core_chord_frac') * 100:.0f} % of the reference chord); the loads use "
        "none",
        "reference area is the engine's lifting area; the blended body's extra lift counts "
        "against it",
    )


def _without_fuselage(
    d: Design, req: Requirements, cgs: tuple[np.ndarray, np.ndarray], weight_kg: float, tier: int
) -> Numbers | None:
    """The engine's numbers at `tier` with every body removed (same masses, CGs and weight): what
    its AeroBuildup fuselage adds. None when the design has no body."""
    if not d.bodies:
        return None
    bare = d.model_copy(update={"bodies": ()})
    aero = tier1(bare, req, cgs, weight_kg) if tier == 1 else tier2(bare, req, cgs, weight_kg)
    return engine_numbers(aero)


def _dropped(b: BodyTreatment, why: Exception) -> BodyTreatment:
    """b as omitted after its blended sheet gave a non-physical answer."""
    if b.treatment != BLENDED:
        return b
    note = f"{b.why}; dropped, the blended sheet gave a non-physical VLM answer ({why})"
    return BodyTreatment(b.name, OMITTED, note, 0.0)


def _flow(a: AeroResult, speed_ms: float, ref_m: np.ndarray) -> Flow:
    """Flow block from the engine's flight state."""
    f = a.flight
    return Flow(
        speed_ms=speed_ms,
        rho_kg_m3=f.rho_kg_m3,
        dynamic_pressure_pa=0.5 * f.rho_kg_m3 * speed_ms**2,
        weight_n=f.weight_n,
        s_ref_m2=f.s_ref_m2,
        c_ref_m=f.c_ref_m,
        b_ref_m=f.b_ref_m,
        moment_ref_m=(float(ref_m[0]), float(ref_m[1]), float(ref_m[2])),
    )


def analyse(
    d: Design,
    req: Requirements,
    payload_mass_kg: float,
    design: str,
    finalist: str,
    items: tuple[MassItem, ...] | None = None,
) -> TunnelResult:
    """The tunnel file of design d (own mass, aft CG, cruise speed). items: the masses of an
    aircraft that is not one drone (a carrier with its minis on)."""
    items = items or flown_items(d, req, payload_mass_kg)
    cgs = cg_range(items)
    weight_kg = own_weight_kg(items, BASIS_OWN)
    aero1, aero2 = tier1(d, req, cgs, weight_kg), tier2(d, req, cgs, weight_kg)
    cruise = cruise_aft(aero2)
    ref_m = cgs[1]
    wings, bodies = blended_wings(d)
    try:
        full = solve(d, req, ref_m, cruise.speed_ms, wings, cruise.cl)
    except TunnelError as exc:
        if not any(b.treatment == BLENDED for b in bodies):
            raise
        bodies = tuple(_dropped(b, exc) for b in bodies)  # said in the file, never hidden
        full = solve(d, req, ref_m, cruise.speed_ms, None, cruise.cl)
    blended = any(b.treatment == BLENDED for b in bodies)
    bare = solve(d, req, ref_m, cruise.speed_ms, None, cruise.cl) if blended else None
    table = compare(
        tunnel_numbers(full.derived, full.point),
        None if bare is None else tunnel_numbers(bare.derived, bare.point),
        (engine_numbers(aero1), _without_fuselage(d, req, cgs, weight_kg, 1)),
        (engine_numbers(aero2), _without_fuselage(d, req, cgs, weight_kg, 2)),
        Context(cruise.deflection_deg),
    )
    pn = panels(full.vlm, full.tunnel.q_pa, full.point.alpha_deg)
    field = velocity_field(
        full.vlm, np.array(pn.corners_m), aero2.flight.c_ref_m, full.point.alpha_deg
    )
    frames = alpha_frames(full.tunnel, sweep_alphas(), np.array(pn.corners_m), aero2.flight.c_ref_m)
    return TunnelResult(
        design=design,
        finalist=finalist,
        mass_basis=BASIS_OWN,
        flow=_flow(aero2, cruise.speed_ms, ref_m),
        limitations=limitations(bodies, field.core_radius_m),
        bodies=tuple(
            BodyEntry(name=b.name, treatment=b.treatment, why=b.why, added_area_m2=b.added_area_m2)
            for b in bodies
        ),
        sweep=full.sweep,
        derived=full.derived,
        design_point=full.point,
        panels=pn,
        field=field,
        comparison=table,
        frames=frames,
    )
