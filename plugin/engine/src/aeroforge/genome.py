"""Genome table and decode(genome, req) -> Design (SPEC §4, §5)."""

from dataclasses import replace

import numpy as np

from aeroforge.align import strict_family
from aeroforge.assemble import Context, solve_layout
from aeroforge.body_align import next_shape, uncoarsened
from aeroforge.coarse_fallback import coarse_body_fails
from aeroforge.constants import number
from aeroforge.control_notes import design_panel_count, with_control_notes
from aeroforge.facet_ends import FacetError
from aeroforge.finish import FIN_CAP_NOTE, finish_design
from aeroforge.genetable import Genes, family_of, surface_count, unpack
from aeroforge.genetable import random_genomes as random_genomes  # re-export
from aeroforge.layout import boxes_in_wing
from aeroforge.models import Adjust, Body, Design, Family, Requirements
from aeroforge.panel_control import panel_family
from aeroforge.payload_view import place_payload
from aeroforge.planform import SurfaceGenes, added_fin_spec
from aeroforge.pod_fit import pod_y_bounds, prop_diameter
from aeroforge.prop_end import PROP_COUNT, centre_body_for_prop
from aeroforge.remember import Recent
from aeroforge.repair import DecodeError, State, initial_state, repair, shift_repair
from aeroforge.shift import Anchor
from aeroforge.spar_tubes import with_spar_tubes

NO_ADJUST = Adjust()


def _host(v: Genes, state: State, i: int) -> str:
    """Effective host kind of surface i."""
    if i == 0 or v.pick[f"s{i}_host"] == "centre" or not state.pods_on or i in state.rehosted:
        return "centre"
    return "pod"


def _cant(v: Genes, fam: Family, i: int) -> float:
    """Inner-panel cant of surface i with the family dihedral [deg]."""
    return float(np.clip(v.num[f"s{i}_cant_deg"] + fam.dihedral_deg, -90.0, 90.0))


def _mirrored(v: Genes, fam: Family, state: State, i: int) -> bool:
    """False for a centre-hosted surface steep enough to be one centreline fin."""
    fin = _host(v, state, i) == "centre" and abs(_cant(v, fam, i)) >= number("fin_snap_cant_deg")
    return not fin


def _join_target(v: Genes, fam: Family, state: State, i: int) -> int | None:
    """Valid lower-index tip-join target of surface i, if any."""
    if i == 0 or i in state.joins_off or v.pick[f"s{i}_tip_join"] == "none":
        return None
    j = int(v.pick[f"s{i}_tip_join"].removeprefix("surface"))
    ok = j < i and j in state.active and _mirrored(v, fam, state, i) and _mirrored(v, fam, state, j)
    return j if ok else None


def _spec(v: Genes, fam: Family, state: State, i: int, targets: set[int]) -> SurfaceGenes:
    """Per-surface genes with the family applied and decoder snaps."""
    p = f"s{i}_"
    sign = 1.0 if v.pick[p + "sweep_sign"] == "aft" else -1.0
    cap = number("sweep_max_deg")
    sweep = float(np.clip(sign * fam.sweep_deg + v.num[p + "sweep_delta_deg"], -cap, cap))
    cant = _cant(v, fam, i)
    mirrored = _mirrored(v, fam, state, i)
    brk = v.num[p + "break_frac"]
    outer_cant = float(np.clip(cant + v.num[p + "outer_cant_delta_deg"], -90.0, 90.0))
    outer_sweep = float(np.clip(sweep + v.num[p + "outer_sweep_delta_deg"], -cap, cap))
    if not mirrored:
        cant = float(np.copysign(90.0, cant))
    if brk >= number("break_none_frac") or not mirrored:
        brk, outer_cant, outer_sweep = 1.0, cant, sweep
    fin = abs(cant) >= number("fin_snap_cant_deg")
    return SurfaceGenes(
        index=i,
        host=_host(v, state, i),
        mirrored=mirrored,
        root_x_frac=v.num[p + "root_x_frac"] - dict(state.root_back).get(i, 0.0),
        root_z_frac=v.num[p + "root_z_frac"],
        weight=v.num[p + "area_weight"],
        aspect_ratio=v.num[p + "aspect_ratio"],
        sweep_deg=sweep,
        cant_deg=cant,
        break_frac=brk,
        outer_sweep_deg=outer_sweep,
        outer_cant_deg=outer_cant,
        taper=state.s0_taper if i == 0 else fam.taper,
        tip_style="square" if i in targets or fam.edge_angles_deg else fam.tip_style,
        camber_frac=0.0 if fin else fam.camber_frac,
        camber_loc_frac=fam.camber_loc_frac,
        tc=state.tc[i],
        control_frac=v.num[p + "control_frac"],
        join_target=_join_target(v, fam, state, i),
        root_chord_scale=v.num[p + "root_chord_scale"],
        twist_deg=v.num[p + "twist_deg"] if mirrored else 0.0,  # a twisted centreline fin would toe
        airfoil_facets=fam.airfoil_facets,
        align_angles_deg=fam.edge_angles_deg,
        coarseness=fam.facet_coarseness,
    )


def surface_specs(v: Genes, fam: Family, state: State) -> dict[int, SurfaceGenes]:
    """Specs of all active surfaces by index."""
    n = surface_count()
    genes = [i for i in state.active if i < n]
    targets = {t for i in genes if (t := _join_target(v, fam, state, i)) is not None}
    return {
        i: _spec(v, fam, state, i, targets) if i < n else added_fin_spec(fam, state.tc[i], i)
        for i in sorted(state.active)
    }


def prop_pattern(v: Genes, state: State) -> str:
    """Propeller pattern, falling back to the centre when there are no pods."""
    pattern = v.pick["prop_pattern"]
    return pattern if (state.pods_on or pattern == "centre") else "centre"


def design_area_m2(v: Genes, req: Requirements) -> float:
    """Lifting area S = wing_area_scale x S_min [m^2], held to the span limit: S stops growing where
    the span would force the aspect ratio under derive_min_aspect_ratio (never below S_min)."""
    cap_m2 = max(req.span_max_m**2 / number("derive_min_aspect_ratio"), req.lifting_area_min_m2)
    return min(v.num["wing_area_scale"] * req.lifting_area_min_m2, cap_m2)


def _centre(
    v: Genes, fam: Family, req: Requirements, state: State
) -> tuple[Body | None, Anchor | None, Family]:
    """The centre body of this pass (None when off) and its root anchor; a body whose boxes ride
    in the wing is a plain body of the fineness."""
    if not state.body_on:
        return None, None, fam
    length_frac = v.num["body_length_frac"]
    if state.flat_tail:  # a root sat on the rising tail cone: the upsweep was dropped
        fam = fam.model_copy(update={"body_tail_upsweep_deg": 0.0})
    elif state.rise_x_frac is not None:  # the upsweep starts behind the rearmost root
        fam = fam.model_copy(update={"body_rise_x_frac": state.rise_x_frac})
    return centre_body_for_prop(
        req,
        fam,
        length_frac,
        state.body_min_length_m,
        state.shift,
        not state.wing_boxes,
        (prop_pattern(v, state), v.pick["prop_direction"] == "pusher"),
    )


def _body_forced(state: State) -> State:
    """Boxes do not fit surface0: the centre body goes on and holds them."""
    notes = (*state.notes, "body forced on: boxes do not fit surface0")
    return replace(state, body_on=True, wing_boxes=False, notes=notes)


def _attempt(
    v: Genes, fam: Family, req: Requirements, state: State, adjust: Adjust
) -> Design | State:
    """One decode pass: a finished design or the next repair state."""
    if state.body_shape is not None:
        fam = fam.model_copy(update={"shape": state.body_shape.shape})
    body, anchor, centre_fam = _centre(v, fam, req, state)
    # the end shape and the rise start are kept (a dropped upsweep stays a gene value, as before)
    fam = fam.model_copy(
        update={"shape": centre_fam.shape, "body_rise_x_frac": centre_fam.body_rise_x_frac}
    )
    if body and state.body_shape and (better := next_shape(fam, body, state.body_shape)):
        notes = (*state.notes, *better.notes)
        return replace(state, body_shape=better, rise_x_frac=None, flat_tail=False, notes=notes)
    pattern = prop_pattern(v, state)
    half_w = body.half_width_m if body else 0.0
    pusher = v.pick["prop_direction"] == "pusher"
    mount = (prop_diameter(req, PROP_COUNT[pattern]), pusher) if pattern != "centre" else None
    bounds = pod_y_bounds(v.num, fam, req, half_w, pattern, mount)
    ctx = Context(
        req,
        fam,
        v.num,
        body,
        state.pods_on,
        bounds,
        design_area_m2(v, req),
        adjust.fin_scale,
        anchor,
        state.wing_boxes,
        mount,
    )
    specs = surface_specs(v, fam, state)
    lay = solve_layout(specs, ctx)
    grown = shift_repair(specs, lay, ctx, state)
    if grown is not None:
        return grown
    result = repair(specs, lay, ctx, state)
    if isinstance(result, State):
        return result
    if body is None or state.wing_boxes:
        s0 = lay.planforms[0]
        if boxes_in_wing(s0.sections[: s0.n_structural], fam, result[0][0], req) is None:
            return _body_forced(state)
    notes = (
        (*state.notes, f"{FIN_CAP_NOTE}: {list(lay.capped_fins)}")
        if lay.capped_fins
        else state.notes
    )
    return finish_design(ctx, specs, lay, result, pusher, pattern, notes)


def _give_up_coarse(fam: Family, state: State, why: str) -> State:
    """The state with the genes' body (coarsening given up, noted) for the next pass."""
    snap = uncoarsened(fam, state.body_shape, why)
    return replace(state, body_shape=snap, notes=(*state.notes, *snap.notes))


def _settle(
    v: Genes, fam: Family, req: Requirements, adjust: Adjust, notes: tuple[str, ...]
) -> Design:
    """Run the repair loop of one family to a finished design."""
    state = initial_state(v, fam, adjust)
    state = replace(state, notes=(*state.notes, *notes))
    for _ in range(int(number("decode_max_passes"))):
        coarse = state.body_shape is not None and state.body_shape.shape.coarseness > 0.0
        try:
            outcome = _attempt(v, fam, req, state, adjust)
        except FacetError as e:  # the coarse body cannot hold the design: the genes' body instead
            if not coarse:
                raise
            outcome = _give_up_coarse(fam, state, str(e))
        if isinstance(outcome, Design) and coarse and (why := coarse_body_fails(outcome, req)):
            outcome = _give_up_coarse(fam, state, f"fit margins {why}")
        if isinstance(outcome, Design):
            return outcome
        state = outcome
    raise DecodeError("decode repair loop did not settle")


_DESIGNS: Recent[Design] = Recent(16)


def decode(genome: np.ndarray, req: Requirements, adjust: Adjust = NO_ADJUST) -> Design:
    """The complete, invariant-satisfying Design of a genome (with balance adjustments). The last
    few are remembered: a check asks for the same design several times (remember.py)."""
    key = (np.asarray(genome, float).tobytes(), req.model_dump_json(), adjust.model_dump_json())
    return _DESIGNS.get(key, lambda: _decode(genome, req, adjust))


def _decode(genome: np.ndarray, req: Requirements, adjust: Adjust) -> Design:
    """Decode a genome (with balance adjustments) into a complete, invariant-satisfying Design,
    inside the control bounds the adjustments carry (None: the full ranges, as references use).
    A motor can change the end styles of the body after the panel plan was chosen; the plan is
    then chosen again for the ends the motor left, once, and the closer count is kept."""
    v = unpack(genome, adjust.bounds)
    base = strict_family(v, family_of(v))
    fam, notes = panel_family(base, adjust.bounds)
    design = _settle(v, fam, req, adjust, notes)
    want = adjust.bounds.panel_count if adjust.bounds is not None else None
    got = design_panel_count(design)
    if want is not None and got is not None and got != want:
        ends = (design.family.shape.nose, design.family.shape.tail)
        fam, notes = panel_family(base, adjust.bounds, ends)
        again = _settle(v, fam, req, adjust, notes)
        if abs((design_panel_count(again) or 0) - want) < abs(got - want):
            design = again
    view = adjust.bounds.payload_view if adjust.bounds is not None else None
    if view is not None:
        design = place_payload(design, view)
    return with_spar_tubes(with_control_notes(design, v, adjust.bounds, req), adjust.spar_tubes)
