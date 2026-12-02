"""Refine (P3): repair one finalist at its own mass by a coordinate search over size variables
(tier 1) and, when that leaves it unrepaired, small shape changes (tier 2). Layout, body style,
coarseness and airfoil facets are never touched, so the look is kept."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from aeroforge.balance import ON_TARGET
from aeroforge.bounds import Bounds
from aeroforge.checks import CheckReport
from aeroforge.constants import constant, number, numbers
from aeroforge.genetable import gene_table
from aeroforge.models import Brief, Requirements
from aeroforge.refine_eval import OwnResult, own_result, with_battery

REPAIRED, LOOK_ADJUSTED = "REPAIRED", "REPAIRED (LOOK ADJUSTED)"
PARTIAL, CANNOT = "PARTIAL", "CANNOT REPAIR"
BATTERY = "battery_scale"
TAIL = "tail_scale"
TAIL_GENES = ("s1_area_weight", "s2_area_weight", "s3_area_weight")
SIZE_GENES = ("wing_area_scale", "s0_aspect_ratio")  # lifting area and span
KEPT_GENES = ("layout", "body_style", "facet_coarseness", "airfoil_facets")


@dataclass(frozen=True)
class Coord:
    """One search coordinate: a gene in genome units [0, 1], the battery or the tail multiplier."""

    name: str
    lo: float
    hi: float


@dataclass(frozen=True)
class Trial:
    """One evaluated point: coordinate values, the genome and battery scale it maps to."""

    x: tuple[float, ...]
    genome: tuple[float, ...]
    battery_scale: float
    result: OwnResult
    score: float


def not_repaired() -> frozenset[str]:
    """Checks REPAIRED does not require (user, P2: efficiency)."""
    return frozenset(str(c) for c in constant("constants", "refine_not_repaired"))  # type: ignore[attr-defined]


def failing(report: CheckReport | None) -> list[str]:
    """Failed checks REPAIRED requires, worst first (every check when evaluation failed)."""
    if report is None:
        return ["evaluation"]
    skip = not_repaired()
    bad = [c for c in report.checks if not c.passed and c.id not in skip]
    return [c.id for c in sorted(bad, key=lambda c: c.margin)]


def min_margin(report: CheckReport | None) -> float:
    """Smallest margin over the checks REPAIRED requires (-inf when evaluation failed)."""
    if report is None:
        return -np.inf
    skip = not_repaired()
    return min(c.margin for c in report.checks if c.id not in skip)


def _gene_index() -> dict[str, int]:
    return {g.name: i for i, g in enumerate(gene_table())}


def _range(name: str, bounds: Bounds | None) -> tuple[float, float]:
    """(lo, hi) a float gene's genome unit spans: the brief's control bounds, else the gene's."""
    g = gene_table()[_gene_index()[name]]
    lo, hi = bounds.num.get(name, (g.lo, g.hi)) if bounds else (g.lo, g.hi)
    return float(lo), float(hi)  # type: ignore[arg-type]


def _span(name: str, bounds: Bounds | None) -> float:
    lo, hi = _range(name, bounds)
    return hi - lo


def size_coords(genome: np.ndarray) -> list[Coord]:
    """Tier-1 coordinates: battery first (energy is the usual failure), then area and span over
    their full gene ranges (never widened)."""
    lo, hi = numbers("refine_battery_scale")
    return [Coord(BATTERY, lo, hi), *(Coord(n, 0.0, 1.0) for n in SIZE_GENES)]


def shape_coords(genome: np.ndarray, bounds: Bounds | None = None) -> list[Coord]:
    """Tier-2 coordinates: sweep and washout within their deltas, tail multiplier; all clamped to
    the gene ranges."""
    idx, out = _gene_index(), []
    for name, key in (
        ("fam_sweep_deg", "refine_sweep_delta_deg"),
        ("s0_twist_deg", "refine_twist_delta_deg"),
    ):
        u, du = float(genome[idx[name]]), number(key) / _span(name, bounds)
        out.append(Coord(name, max(0.0, u - du), min(1.0, u + du)))
    lo, hi = numbers("refine_tail_scale")
    return [*out, Coord(TAIL, lo, hi)]


def start_of(coords: list[Coord], genome: np.ndarray, battery_scale: float) -> tuple[float, ...]:
    """Coordinate values of the unchanged finalist."""
    idx = _gene_index()
    pick = {BATTERY: battery_scale, TAIL: 1.0}
    return tuple(pick.get(c.name, float(genome[idx.get(c.name, 0)])) for c in coords)


def apply(
    coords: list[Coord],
    x: tuple[float, ...],
    genome: np.ndarray,
    battery_scale: float,
    bounds: Bounds | None = None,
) -> tuple[np.ndarray, float]:
    """Genome and battery scale at coordinate values x (tail multiplier clamped per gene)."""
    idx, g, battery = _gene_index(), genome.copy(), battery_scale
    for c, v in zip(coords, x, strict=True):
        if c.name == BATTERY:
            battery = v
        elif c.name == TAIL:
            for name in TAIL_GENES:
                lo, span = _range(name, bounds)[0], _span(name, bounds)
                g[idx[name]] = float(
                    np.clip(((lo + genome[idx[name]] * span) * v - lo) / span, 0, 1)
                )
        else:
            g[idx[c.name]] = v
    return g, battery


Evaluate = Callable[[np.ndarray, float], OwnResult]


def evaluator(brief: Brief, req: Requirements) -> Evaluate:
    """Own-mass tier-2 evaluation of (genome, battery scale)."""
    return lambda g, s: own_result(g, brief, with_battery(req, s))


def _trial(
    coords: list[Coord],
    x: tuple[float, ...],
    base: tuple[np.ndarray, float],
    x0: tuple[float, ...],
    ev: Evaluate,
    bounds: Bounds | None,
) -> Trial:
    g, s = apply(coords, x, *base, bounds)
    res = ev(g, s)
    dist = sum(
        abs(a - b) / (c.hi - c.lo) for a, b, c in zip(x, x0, coords, strict=True) if c.hi > c.lo
    )
    score = min_margin(res.report) - number("refine_distance_weight") * dist
    return Trial(x, tuple(float(v) for v in g), s, res, score)


def search(
    coords: list[Coord],
    base: tuple[np.ndarray, float],
    start: Trial | None,
    budget: int,
    ev: Evaluate,
    bounds: Bounds | None = None,
) -> list[Trial]:
    """Coordinate search from the base point: try +/- one step per coordinate, keep the first
    gain, halve every step after a sweep with none; stop when repaired, out of budget or steps
    are tiny. Returns every trial in order (the start first)."""
    x0 = start_of(coords, *base)
    trials = [start or _trial(coords, x0, base, x0, ev, bounds)]
    best, steps = trials[0], [number("refine_step_frac") * (c.hi - c.lo) for c in coords]
    while len(trials) < budget and failing(best.result.report):
        gained = False
        for i, c in enumerate(coords):
            for sign in (1.0, -1.0):
                v = float(np.clip(best.x[i] + sign * steps[i], c.lo, c.hi))
                if v == best.x[i] or len(trials) >= budget:
                    continue
                t = _trial(coords, (*best.x[:i], v, *best.x[i + 1 :]), base, x0, ev, bounds)
                trials.append(t)
                if t.score > best.score:
                    best, gained = t, True
                    break
            if not failing(best.result.report):
                return trials
        if not gained:
            steps = [s / 2 for s in steps]
            if all(
                s < number("refine_step_min_frac") * (c.hi - c.lo)
                for s, c in zip(steps, coords, strict=True)
            ):
                break
    return trials


def deltas(
    g0: np.ndarray, g1: tuple[float, ...], names: tuple[str, ...], bounds: Bounds | None = None
) -> dict[str, float]:
    """Changed genes among names, in gene units (value after minus before, inside bounds)."""
    idx = _gene_index()
    out = {n: (g1[idx[n]] - float(g0[idx[n]])) * _span(n, bounds) for n in names}
    return {n: d for n, d in out.items() if abs(d) > 0.0}


SHAPE_GENES = ("fam_sweep_deg", "s0_twist_deg", *TAIL_GENES)


@dataclass(frozen=True)
class Outcome:
    """Refine result of one finalist: status, the kept trial, the start trial, trial count."""

    status: str
    kept: Trial
    before: Trial
    evaluations: int
    fit_limited: int  # trials whose box slide stopped short of the static target


def _best(trials: list[Trial]) -> Trial:
    return max(trials, key=lambda t: t.score)


def _tier2(best1: Trial, ev: Evaluate, bounds: Bounds | None) -> list[Trial]:
    """Shape search from the size search's best point (that point is not re-evaluated)."""
    base = (np.array(best1.genome), best1.battery_scale)
    coords = shape_coords(base[0], bounds)
    start = Trial(
        start_of(coords, *base),
        best1.genome,
        best1.battery_scale,
        best1.result,
        min_margin(best1.result.report),
    )
    return search(coords, base, start, int(number("refine_tier2_evals")) + 1, ev, bounds)


def refine_one(genome: np.ndarray, ev: Evaluate, bounds: Bounds | None = None) -> Outcome:
    """Size search, then the shape search when the size search did not repair (statuses: P3);
    a CANNOT REPAIR finalist keeps its start point."""
    n1 = int(number("refine_tier1_evals"))
    t1 = search(size_coords(genome), (genome, 1.0), None, n1, ev, bounds)
    before, best1, t2 = t1[0], _best(t1), []
    status, kept = REPAIRED, best1
    if failing(best1.result.report):
        t2 = _tier2(best1, ev, bounds)
        best2 = _best(t2)
        if not failing(best2.result.report):
            kept = best2
            status = (
                LOOK_ADJUSTED if deltas(genome, best2.genome, SHAPE_GENES, bounds) else REPAIRED
            )
        else:
            fewer = len(failing(best1.result.report)) < len(failing(before.result.report))
            status = PARTIAL if fewer else CANNOT
            kept = best1 if fewer else before  # no fewer failures: report the finalist as it was
    every = t1 + t2[1:]
    clamped = sum(1 for t in every if t.result.report is not None and t.result.balance != ON_TARGET)
    return Outcome(status, kept, before, len(every), clamped)
