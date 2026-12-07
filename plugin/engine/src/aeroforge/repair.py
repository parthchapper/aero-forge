"""Decode repair loop pieces (SPEC §5): the repair state and the monotone repairs."""

from dataclasses import dataclass, replace

from aeroforge.align import strict_notes
from aeroforge.assemble import Context, Layout, host_name, surface_area
from aeroforge.body_align import BodySnap, initial_shape
from aeroforge.constants import number
from aeroforge.genetable import Genes, surface_count
from aeroforge.models import Adjust, Family, Spar
from aeroforge.planform import SurfaceGenes, fit_tc
from aeroforge.rise import late_roots, rise_start_frac, root_over_rise
from aeroforge.shift import Growth, growth


class DecodeError(RuntimeError):
    """The decode repair loop could not reach a valid design."""


@dataclass(frozen=True)
class State:
    """Decode repair state; every change is monotone so the loop terminates."""

    body_on: bool
    pods_on: bool
    active: frozenset[int]
    tc: tuple[float, ...]
    s0_taper: float
    joins_off: frozenset[int]
    rehosted: frozenset[int]
    wing_boxes: bool
    flat_tail: bool
    rise_x_frac: float | None
    body_shape: BodySnap | None  # strict alignment: the body's end shape so far
    body_min_length_m: float
    root_back: tuple[tuple[int, float], ...]  # #52: roots moved forward [share of body length]
    locked_roots: frozenset[int]  # surfaces whose root_x_frac a control typed: never moved
    shift: Growth
    notes: tuple[str, ...]


def initial_state(v: Genes, fam: Family, adjust: Adjust) -> State:
    """Repair state straight from the genes."""
    n = surface_count()
    active = frozenset([0] + [i for i in range(1, n) if v.pick[f"s{i}_active"] == "on"])
    active |= {n} if adjust.add_fin else set()
    return State(
        body_on=v.pick["body_on"] == "on",
        pods_on=v.pick["pods_on"] == "on",
        active=active,
        tc=(fam.tc,) * (n + 1),
        s0_taper=fam.taper,
        joins_off=frozenset(range(n)) if fam.edge_alignment == "strict" else frozenset(),
        rehosted=frozenset(),
        wing_boxes=fam.box_layout == "wing_root",
        flat_tail=False,
        rise_x_frac=None,
        body_shape=initial_shape(fam),
        body_min_length_m=0.0,
        root_back=(),
        locked_roots=frozenset(
            i for i in range(n) if adjust.bounds and adjust.bounds.typed(f"s{i}_root_x_frac")
        ),
        shift=Growth(0.0, 0.0, adjust.body_shift_m),
        notes=(*v.notes, *strict_notes(v, fam), *fam.facet_notes),
    )


def _root_fixes(specs: dict[int, SurfaceGenes], lay: Layout, ctx: Context, state: State) -> State:
    """Roots without room: a bare surface0 gets a body, pod roots move to the centre, body0
    grows (up to body_grow_max_ref_frac) or else the crowded root is dropped."""
    hosts = {i: host_name(specs[i], ctx, lay.pod) for i in (*lay.long_roots, *lay.crowded_roots)}
    if "surface0" in hosts.values():
        return replace(
            state, body_on=True, notes=(*state.notes, "body forced on: no room for a root")
        )
    on_pod = {i for i, h in hosts.items() if h == "pod"}
    lengths = [lay.planforms[i].root_chord_m for i in lay.long_roots if hosts[i] == "body0"]
    cap = number("body_grow_max_ref_frac") * ctx.req.ref_length_m
    drop = set()
    for i in (i for i in lay.crowded_roots if ctx.body is not None and hosts[i] == "body0"):
        chord = lay.planforms[i].root_chord_m
        grown = ctx.body.length_m + chord * (1 + 2 * number("surface_gap_chord_frac"))
        if grown <= cap:
            lengths.append(grown)
        else:
            drop.add(i)
    return replace(
        state,
        rehosted=state.rehosted | on_pod,
        active=state.active - drop,
        body_min_length_m=max([state.body_min_length_m, *lengths]),
        notes=(*state.notes, f"roots moved, body grown or dropped (no room): {sorted(hosts)}"),
    )


def _move_roots_forward(
    specs: dict[int, SurfaceGenes], lay: Layout, ctx: Context, state: State
) -> State | None:
    """State with the roots that end too far aft moved forward (a flat-panel body, #52), or None
    when none can move: all typed by a control, or already moved once."""
    cap, back = number("root_forward_max_frac"), dict(state.root_back)
    moved = {}
    for i, late in late_roots(specs, lay, ctx).items():
        if i not in state.locked_roots and i not in back:  # once: a second move may not converge
            moved[i] = min(late, cap)
    if not moved:
        return None
    new = {i: back.get(i, 0.0) + m for i, m in moved.items()} | {
        i: v for i, v in back.items() if i not in moved
    }
    note = f"roots of {sorted(moved)} moved forward so the tail upsweep keeps its angle"
    return replace(
        state, root_back=tuple(sorted(new.items())), rise_x_frac=None, notes=(*state.notes, note)
    )


def _rise_start(specs: dict[int, SurfaceGenes], lay: Layout, ctx: Context, state: State) -> State:
    """State with the tail upsweep starting at the earliest station that lifts no body-hosted root
    chord out of the body. When none does on a flat-panel body, the roots that end furthest aft
    move forward (once each, up to root_forward_max_frac); only then is the upsweep dropped
    (flat tail). A smooth body keeps the 0.3 rule (drop): its decode is a frozen baseline."""
    old = state.rise_x_frac
    rear = 1.0 if ctx.body.facets is None else rise_start_frac(specs, lay, ctx)
    if rear >= number("rise_start_max_frac") or (old is not None and rear <= old):
        if ctx.body.facets is not None and (moved := _move_roots_forward(specs, lay, ctx, state)):
            return moved
        notes = (*state.notes, "tail upsweep dropped: a root chord sits on the rising tail cone")
        return replace(state, flat_tail=True, notes=notes)
    notes = (
        *state.notes,
        f"tail upsweep starts at {rear:.0%} of the body: no root chord sits on the rise",
    )
    return replace(state, rise_x_frac=rear, notes=notes)


def repair(
    specs: dict[int, SurfaceGenes], lay: Layout, ctx: Context, state: State
) -> State | dict[int, tuple[float, Spar]]:
    """Next repair state, or the spar fits when the layout is final."""
    if ctx.body is not None and ctx.body.tail_upsweep_deg > 0.0 and root_over_rise(specs, lay, ctx):
        return _rise_start(specs, lay, ctx, state)
    if lay.failed_joins:
        return replace(
            state,
            joins_off=state.joins_off | set(lay.failed_joins),
            notes=(*state.notes, f"joins dropped (too swept): {sorted(lay.failed_joins)}"),
        )
    if lay.pod_failed:
        return replace(
            state, pods_on=False, notes=(*state.notes, "pods dropped: no room on surface0")
        )
    if lay.long_roots or lay.crowded_roots:
        return _root_fixes(specs, lay, ctx, state)
    total = sum(surface_area(lay.planforms[i], g)[1] for i, g in specs.items())
    if abs(total - ctx.lifting_area_m2) > number("area_check_rel_tol") * ctx.lifting_area_m2:
        joined = {i for i, g in specs.items() if g.join_target is not None}
        return replace(
            state,
            joins_off=state.joins_off | joined,
            notes=(*state.notes, "joins dropped: area solve"),
        )
    small = [
        i
        for i, g in specs.items()
        if i
        and surface_area(lay.planforms[i], g)[0] < number("min_area_share") * ctx.lifting_area_m2
    ]
    if small:
        return replace(
            state,
            active=state.active - set(small),
            notes=(*state.notes, f"dropped small surfaces {small}"),
        )
    fits: dict[int, tuple[float, Spar]] = {}
    for i, g in specs.items():
        fit = fit_tc(g, lay.planforms[g.index])
        if fit is None:
            return _no_spar(state, i)
        fits[i] = fit
    return fits


def _no_spar(state: State, i: int) -> State:
    """Drop a surface no tube fits; surface0 instead gets a larger tip chord."""
    if i:
        return replace(
            state,
            active=state.active - {i},
            notes=(*state.notes, f"surface{i} dropped: no spar fits"),
        )
    if state.s0_taper >= 1.0:
        raise DecodeError("surface0 cannot carry the smallest spar even untapered at tc_max")
    taper = min(1.0, state.s0_taper + number("taper_step"))
    return replace(state, s0_taper=taper, notes=(*state.notes, "surface0 taper raised for spar"))


def shift_repair(
    specs: dict[int, SurfaceGenes], lay: Layout, ctx: Context, state: State
) -> State | None:
    """Next state when the shifted body0 must grow (or the shift shrink) to hold its roots."""
    if ctx.anchor is None or ctx.body is None:
        return None
    roots = [
        (specs[i].root_x_frac, pf.sections[0].chord_m)
        for i, pf in lay.planforms.items()
        if host_name(specs[i], ctx, lay.pod) == ctx.body.name
    ]
    g = growth(roots, ctx.anchor.length_m, state.shift.shift_m, ctx.req)
    old = state.shift
    if max(g.front_m - old.front_m, g.rear_m - old.rear_m, abs(g.shift_m - old.shift_m)) <= 1e-9:
        return None
    capped = g.shift_m != old.shift_m
    notes = (*state.notes, f"body shift capped at {g.shift_m:.4f} m") if capped else state.notes
    keep = Growth(max(g.front_m, old.front_m), max(g.rear_m, old.rear_m), g.shift_m)
    return replace(state, shift=keep, notes=notes)
