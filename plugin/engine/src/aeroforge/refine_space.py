"""P3 refine: the genes and requirement values a refine search may move (plan2.md P3).

A refine search moves a point x, one number per `Axis`, away from the finalist's own values: a
genome gene (or a few together), battery Wh, the cruise speed, or the box layout. `build_point`
turns a point into the (genome, requirements) pair that is decoded and checked. The look-keeping
rule lives here: no axis touches layout, body style, coarseness or airfoil facets."""

from dataclasses import dataclass

import numpy as np

from aeroforge.bounds import Bounds
from aeroforge.constants import number, numbers
from aeroforge.genetable import gene_table
from aeroforge.models import Brief, Requirements

GENES, WEIGHTS, BATTERY, CRUISE, CHOICE = "genes", "weights", "battery", "cruise", "choice"
CRUISE_POINTS = ("P3", "P6")  # flight points flown at the brief's cruise speed
LOW_SPEED_POINTS = ("P1", "P2")  # launch and loiter: cruise never drops under them
TIER1_GENES = ("wing_area_scale", "s0_aspect_ratio")  # area and span (area x aspect ratio)
TAIL_WEIGHTS = tuple(f"s{i}_area_weight" for i in (1, 2, 3))
TWIST_GENES = tuple(f"s{i}_twist_deg" for i in range(4))
SWEEP_GENE, BOX_GENE = "fam_sweep_deg", "box_layout"


@dataclass(frozen=True)
class GeneRef:
    """One genome entry an axis moves: its index, its physical range (inside the control bounds)
    and the genome value it starts at."""

    name: str
    index: int
    lo: float
    hi: float
    u0: float

    @property
    def width(self) -> float:
        """Physical width of the gene's range."""
        return self.hi - self.lo

    @property
    def start(self) -> float:
        """Physical value the genome gives the gene."""
        return self.lo + self.u0 * self.width


@dataclass(frozen=True)
class Axis:
    """One thing a refine search may move. x is a physical delta (GENES, in the gene's unit), a
    scale (WEIGHTS, BATTERY, CRUISE: x times the start) or a label index (CHOICE); [lo, hi] is
    its window and `start` the value that changes nothing. shape = True: it changes the look."""

    name: str
    kind: str
    lo: float
    hi: float
    start: float
    genes: tuple[GeneRef, ...] = ()
    labels: tuple[str, ...] = ()
    shape: bool = False
    prefer: int = 1  # the direction a search tries first (-1: toward lower x): what usually helps

    @property
    def width(self) -> float:
        """Width of the window (normalises steps and the distance penalty)."""
        return self.hi - self.lo


def _index(name: str) -> int:
    """Genome index of gene `name`."""
    return [g.name for g in gene_table()].index(name)


def _ref(name: str, genome: np.ndarray, bounds: Bounds | None) -> GeneRef:
    """The genome entry of gene `name` with its physical range inside the control bounds."""
    i = _index(name)
    row = gene_table()[i]
    lo, hi = bounds.num.get(name, (row.lo, row.hi)) if bounds is not None else (row.lo, row.hi)
    return GeneRef(name, i, lo, hi, float(genome[i]))


def _gene_axis(name: str, genome: np.ndarray, bounds: Bounds | None, prefer: int) -> Axis | None:
    """Axis moving one float gene over its whole range (None when a control pins it)."""
    ref = _ref(name, genome, bounds)
    if ref.width <= 0.0:
        return None
    low, high = -ref.u0 * ref.width, (1 - ref.u0) * ref.width
    return Axis(name, GENES, low, high, 0.0, (ref,), prefer=prefer)


def _delta_axis(
    name: str, genes: tuple[str, ...], delta: float, genome: np.ndarray, bounds: Bounds | None
) -> Axis | None:
    """Shape axis: the named genes move together by at most +-delta (None when all are pinned)."""
    refs = tuple(r for r in (_ref(g, genome, bounds) for g in genes) if r.width > 0.0)
    return Axis(name, GENES, -delta, delta, 0.0, refs, shape=True) if refs else None


def box_axis(genome: np.ndarray, bounds: Bounds | None) -> Axis | None:
    """Choice axis over the box layouts the controls allow (None when only one is allowed)."""
    row = gene_table()[_index(BOX_GENE)]
    labels = (bounds.pick.get(BOX_GENE) if bounds is not None else None) or row.choices
    if len(labels) < 2:
        return None
    here = _ref(BOX_GENE, genome, bounds).u0
    start = float(min(int(here * len(labels)), len(labels) - 1))
    return Axis(BOX_GENE, CHOICE, 0.0, float(len(labels) - 1), start, labels=tuple(labels))


def _scale_axis(name: str, kind: str, lo: float, hi: float, prefer: int = 1) -> Axis:
    """Axis of a scale factor that starts at 1."""
    return Axis(name, kind, lo, hi, 1.0, prefer=prefer)


def _cruise_axis(req: Requirements, tol: float, base_ms: float | None = None) -> Axis | None:
    """Cruise speed as a factor of the current speed, in the window the brief's cruise speed
    (`base_ms`, default the current speed) allows within its cruise_speed_tolerance, never under
    the launch or loiter speed. Anchored on the brief, so refining a refined finalist sees the
    same window (a second run finds nothing more to move)."""
    speed = next(p.speed_ms for p in req.points if p.id == CRUISE_POINTS[0])
    floor = max(p.speed_ms for p in req.points if p.id in LOW_SPEED_POINTS)
    base = base_ms or speed
    lo, hi = max(1.0 - tol, floor / base) * base / speed, (1.0 + tol) * base / speed
    lo = min(lo, 1.0)  # a start outside the window still starts in it
    return _scale_axis("cruise_speed_ms", CRUISE, lo, hi, -1) if lo < hi else None


def tier1_axes(
    genome: np.ndarray,
    req: Requirements,
    bounds: Bounds | None,
    speed_tol: float = Brief.model_fields["cruise_speed_tolerance"].default,
    base_speed_ms: float | None = None,
) -> tuple[Axis, ...]:
    """Axes that keep the look, in the order a search tries them: battery and cruise speed (they
    leave the airframe alone), area, span (continuous), then the box layout (a choice, a last
    resort). Each starts in the direction that usually helps: more battery, slower cruise, less
    area, more aspect ratio. Axes a control pins are left out. (Trying speed and area before
    battery was tried in P3b and repaired fewer finalists; the shrink moves go in as seeds.)"""
    lo, hi = numbers("refine_battery_frac")
    area, span = (
        _gene_axis(g, genome, bounds, p) for g, p in zip(TIER1_GENES, (-1, 1), strict=True)
    )
    speed = _cruise_axis(req, speed_tol, base_speed_ms)
    fixed = req.stock is not None and req.stock.battery is not None  # a real battery (plan 4 T6)
    cells = None if fixed else _scale_axis("battery_wh", BATTERY, lo, hi)
    found = [cells, speed, area, span]
    found.append(box_axis(genome, bounds))
    return tuple(a for a in found if a is not None)


def shape_axes(genome: np.ndarray, bounds: Bounds | None, has_tail: bool) -> tuple[Axis, ...]:
    """Tier-2 axes: small shape changes (sweep, twist, tail volume), each marked `shape`. Tail
    volume needs a second lifting surface. Tail incidence is not an axis: prepare re-solves it
    at every evaluation (a dead control)."""
    lo, hi = numbers("refine_tail_volume_scale")
    found = [
        _delta_axis("sweep_deg", (SWEEP_GENE,), number("refine_sweep_delta_deg"), genome, bounds),
        _delta_axis("twist_deg", TWIST_GENES, number("refine_twist_delta_deg"), genome, bounds),
    ]
    tail = tuple(r for r in (_ref(g, genome, bounds) for g in TAIL_WEIGHTS) if r.width > 0.0)
    if has_tail and tail:
        found.append(Axis("tail_volume", WEIGHTS, lo, hi, 1.0, tail, shape=True))
    return tuple(a for a in found if a is not None)


def moved_u(ref: GeneRef, axis: Axis, x: float) -> float:
    """Genome value of one gene after the axis moved to x (clipped to the gene's [0, 1])."""
    value = ref.start + x if axis.kind == GENES else ref.start * x
    return float(np.clip((value - ref.lo) / ref.width, 0.0, 1.0))


def _cruise_points(req: Requirements, factor: float) -> Requirements:
    """req with the cruise-speed flight points at factor x their speed."""
    pts = tuple(
        p.model_copy(update={"speed_ms": p.speed_ms * factor}) if p.id in CRUISE_POINTS else p
        for p in req.points
    )
    return req.model_copy(update={"points": pts})


def build_point(
    genome: np.ndarray, req: Requirements, axes: tuple[Axis, ...], x: tuple[float, ...]
) -> tuple[np.ndarray, Requirements]:
    """Genome and requirements of the point x (the inputs themselves when x is every axis'
    start). Cruise speed and battery live in the requirements, the rest in the genome."""
    out, new_req = np.array(genome, dtype=float, copy=True), req
    for axis, v in zip(axes, x, strict=True):
        if v == axis.start:
            continue  # nothing moved: the genome entry keeps its exact bits
        if axis.kind == BATTERY:
            new_req = new_req.model_copy(update={"battery_wh": req.battery_wh * v})
        elif axis.kind == CRUISE:
            new_req = _cruise_points(new_req, v)
        elif axis.kind == CHOICE:
            out[_index(BOX_GENE)] = (int(v) + 0.5) / len(axis.labels)
        else:
            for ref in axis.genes:
                out[ref.index] = moved_u(ref, axis, v)
    return out, new_req


def start_point(axes: tuple[Axis, ...]) -> tuple[float, ...]:
    """The point that changes nothing."""
    return tuple(a.start for a in axes)


def distance(axes: tuple[Axis, ...], x: tuple[float, ...]) -> float:
    """Normalised distance of x from the start: root of the summed squares of each continuous
    axis' move over its window; a changed choice counts as a move of 1."""
    sq = 0.0
    for a, v in zip(axes, x, strict=True):
        move = float(v != a.start) if a.kind == CHOICE else (v - a.start) / a.width
        sq += move * move
    return float(np.sqrt(sq))
