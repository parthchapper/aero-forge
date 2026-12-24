"""`refine D` (P3): repair each finalist at its own mass, keeping its look.

Per finalist, in a worker: judge it at its own component mass (tier 2, spars sized: what verify
will do); when a required check fails, run a coordinate search over area, span, battery Wh, cruise
speed and box layout (tier 1 of refine); a finalist still failing gets small shape changes (tier 2
of refine) and, if those repair it, the status REPAIRED (LOOK ADJUSTED). Writes refined.json and
refined.md; finalists.json stays untouched."""

import functools
import json
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

import numpy as np

from aeroforge.bounds import Bounds
from aeroforge.candidate import Candidate, verify_candidate, wall_cuts
from aeroforge.constants import number
from aeroforge.mass import BASIS_OWN
from aeroforge.models import Brief, Design, Requirements
from aeroforge.own_mass import own_requirements
from aeroforge.own_weight import battery_seeds, fitted, launch_note
from aeroforge.refine_cruise import (
    AREA_AXIS,
    Cruise,
    Measure,
    cruise_numbers,
    cruise_record,
    cruise_search,
    shrink_seeds,
)
from aeroforge.refine_lighter import lighter_search
from aeroforge.refine_limits import YAML_LIMITS, RefineLimits
from aeroforge.refine_report import check_table, describe_point, refined_md
from aeroforge.refine_search import (
    CANNOT_REPAIR,
    REPAIRED_STATUSES,
    Assessment,
    Evaluate,
    Point,
    SearchOutcome,
    coordinate_search,
    repaired,
    required_checks,
    status_of,
)
from aeroforge.refine_space import (
    TIER1_GENES,
    Axis,
    build_point,
    shape_axes,
    start_point,
    tier1_axes,
)
from aeroforge.refined import REFINED_BASIS, REFINED_FILE
from aeroforge.resolve import bounds_of
from aeroforge.search_cli import (
    FINALISTS_FILE,
    Summary,
    load_folder,
    write_json,
)
from aeroforge.style import wing_surfaces
from aeroforge.workers import last_load, worker_pool

REFINED_MD = "refined.md"
SHRINK_FIRST = (
    "power",
    "mass",
    "energy",
)  # failures the shrink and speed moves are tried for first


def assess(cand: Candidate) -> Assessment:
    """Required-check margins of an evaluated candidate (not ok when it did not evaluate)."""
    if cand.report is None:
        return Assessment({}, False, cand.reason)
    need = required_checks(cand.report.bar)
    margins = {c.id: c.margin for c in cand.report.checks if c.id in need}
    return Assessment(margins, True, None, cand.report)


def _point(
    brief: Brief, req: Requirements, genome: np.ndarray, axes: tuple[Axis, ...], x: Point
) -> tuple[np.ndarray, Requirements]:
    """Genome and requirements of a point, sized for the weight its design has."""
    g, r = build_point(genome, req, axes, x)
    return g, fitted(g, r, brief.payload_mass_kg, bounds_of(brief), (genome, req))


def _designer(
    brief: Brief, req: Requirements, genome: np.ndarray, axes: tuple[Axis, ...]
) -> Callable[[Point], tuple[Assessment, Design | None]]:
    """Evaluate a point of `axes` at the own-mass basis, tier 2, spars sized (what verify runs):
    its checks and its design."""

    def run(x: Point) -> tuple[Assessment, Design | None]:
        g, r = _point(brief, req, genome, axes, x)
        cand, design = verify_candidate(g, brief, r, BASIS_OWN, number("refine_eval_timeout_s"))
        return assess(cand), design

    return run


def _evaluator(
    brief: Brief, req: Requirements, genome: np.ndarray, axes: tuple[Axis, ...]
) -> Evaluate:
    """The checks of a point of `axes`."""
    run = _designer(brief, req, genome, axes)
    return lambda x: run(x)[0]


# CPU time of the safety-net budget, so a busy machine searches the same points (tests replace it)
_clock = time.process_time


def _after(deadline: float) -> bool:
    """True once the budget's clock has passed `deadline`."""
    return _clock() >= deadline


def _extend(x: tuple[float, ...], axes: tuple[Axis, ...]) -> tuple[float, ...]:
    """x of the leading axes, with the start of each further axis appended."""
    return (*x, *start_point(axes[len(x) :]))


def _search(
    brief: Brief,
    req: Requirements,
    genome: np.ndarray,
    axes: tuple[Axis, ...],
    x0: tuple[float, ...],
    a0: Assessment,
    budget: int,
    stop: Callable[[], bool],
    seeds: tuple[tuple[float, ...], ...] = (),
) -> SearchOutcome:
    """One coordinate search over `axes` from x0, trying `seeds` first."""
    evaluate = _evaluator(brief, req, genome, axes)
    return coordinate_search(axes, x0, a0, evaluate, budget, stop, seeds)


def _row(
    brief: Brief,
    genome: np.ndarray,
    req: Requirements,
    axes: tuple[Axis, ...],
    first: Assessment,
    out: SearchOutcome,
    decodes: int,
    pinned: tuple[str, ...],
) -> dict[str, object]:
    """refined.json row of one finalist (without its id). A finalist that is repaired, or has
    fewer failing checks (PARTIAL), takes the best point found; one that is CANNOT REPAIR keeps
    its original genome and requirements (the best point tried would be no better, so it is
    only listed under `best_tried`)."""
    shape = any(a.shape and v != a.start for a, v in zip(axes, out.x, strict=True))
    status = status_of(first, out.assessment, shape)
    kept = status != CANNOT_REPAIR
    x = out.x if kept else start_point(axes)
    g, r = _point(brief, req, genome, axes, x)
    return {
        "status": status,
        "blocking_check": None if status in REPAIRED_STATUSES else out.assessment.blocking,
        "shape_changed": shape and kept,
        "decodes": decodes,
        "failed_evals": out.failed_evals,
        "original_genome": [float(v) for v in genome],
        "genome": [float(v) for v in g],
        "requirements": r.model_dump(mode="json"),
        "changes": describe_point(genome, req, axes, x),
        "before": check_table(first),
        "after": check_table(out.assessment if kept else first),
        "best_tried": None if kept else check_table(out.assessment),
        "time_limited": out.out_of_time,
        "notes": [f"{n}: pinned by a control, left out" for n in pinned]
        + list(launch_note(brief, out.assessment) if req.finished_kg is not None else ())
        + (
            [f"search stopped at the {number('refine_time_budget_s'):.0f} s time budget"]
            if out.out_of_time
            else []
        ),
    }


def _pinned(axes: tuple[Axis, ...], expected: tuple[str, ...]) -> tuple[str, ...]:
    """Names of expected axes the controls left out."""
    have = {a.name for a in axes}
    return tuple(n for n in expected if n not in have)


def refine_finalist(
    genome: np.ndarray,
    brief: Brief,
    req: Requirements,
    bounds: Bounds | None = None,
    limits: RefineLimits = YAML_LIMITS,
) -> dict[str, object]:
    """Refine one finalist (a worker task): the refined.json row, without its id."""
    max_decodes, max_shape, max_cruise = limits.resolved()
    spend = (max_cruise, max_decodes + max_shape)
    bounds = bounds if bounds is not None else bounds_of(brief)
    axes = tier1_axes(
        genome,
        req,
        bounds,
        speed_tol=brief.cruise_speed_tolerance,
        base_speed_ms=brief.cruise_speed_ms,
    )
    pinned = _pinned(axes, (*TIER1_GENES, "battery_wh", "cruise_speed_ms", "box_layout"))
    x0 = start_point(axes)
    own = fitted(genome, req, brief.payload_mass_kg, bounds_of(brief))
    cand, design = verify_candidate(genome, brief, own, BASIS_OWN, number("refine_eval_timeout_s"))
    first = assess(cand)
    before = None if design is None else cruise_numbers(design, first, brief, own)
    if not first.ok or not first.failed:
        out = SearchOutcome(x0, first, 0, 0)
        return _finish(genome, brief, req, axes, first, out, 0, pinned, before, spend)
    deadline = _clock() + number("refine_time_budget_s")
    stop = functools.partial(_after, deadline)
    seeds = _seeds(genome, brief, req, axes, x0, first, before)
    if req.finished_kg is not None:
        seeds = (*battery_seeds(axes, x0, first), *seeds)
    out = _search(brief, req, genome, axes, x0, first, max_decodes, stop, seeds)
    decodes = out.decodes
    if out.assessment.failed and not out.out_of_time:
        both = (*axes, *shape_axes(genome, bounds, _has_tail(design)))
        x1, a1 = _extend(out.x, both), out.assessment
        more = _search(brief, req, genome, both, x1, a1, max_shape, stop)
        axes, out, decodes = both, more, decodes + more.decodes
    return _finish(genome, brief, req, axes, first, out, decodes, pinned, before, spend)


def _seeds(
    genome: np.ndarray,
    brief: Brief,
    req: Requirements,
    axes: tuple[Axis, ...],
    x0: tuple[float, ...],
    first: Assessment,
    before: Cruise | None,
) -> tuple[tuple[float, ...], ...]:
    """The shrink moves a finalist failing power, mass or energy tries first (P3b)."""
    if before is None or not set(first.failed) & set(SHRINK_FIRST):
        return ()
    return shrink_seeds(axes, x0, before, brief, req, _ref_area(genome, req, axes))


def _measure(
    brief: Brief, req: Requirements, genome: np.ndarray, axes: tuple[Axis, ...]
) -> Measure:
    """Evaluate a point and read its cruise numbers."""
    look = _designer(brief, req, genome, axes)

    def run(x: tuple[float, ...]) -> tuple[Assessment, Cruise | None]:
        a, design = look(x)
        r = _point(brief, req, genome, axes, x)[1]
        return a, None if design is None else cruise_numbers(design, a, brief, r)

    return run


def _finish(
    genome: np.ndarray,
    brief: Brief,
    req: Requirements,
    axes: tuple[Axis, ...],
    first: Assessment,
    out: SearchOutcome,
    decodes: int,
    pinned: tuple[str, ...],
    before: Cruise | None,
    spend: tuple[int, int],
) -> dict[str, object]:
    """The row of a finished search: a passing finalist first moves toward its best-L/D cruise
    (P3b), then sheds the weight it does not need (T3, files with a finished weight only); every
    row records the cruise numbers before and after. `spend` = the most evaluations for the
    cruise, and for the finalist in all: the lighter version only gets what the others left."""
    max_cruise, most = spend
    used, after = 0, before
    if before is not None and (repaired(out.assessment) or out.x != start_point(axes)):
        after = _measure(brief, req, genome, axes)(out.x)[1]
    if after is not None and repaired(out.assessment):
        area = _ref_area(genome, req, axes)
        measure = _measure(brief, req, genome, axes)
        x, a, after, used = cruise_search(
            axes, out.x, out.assessment, after, measure, brief, req, area, max_cruise
        )
        out = replace(out, x=x, assessment=a)
    lighter = None
    if req.finished_kg is not None and repaired(out.assessment):
        left = min(int(number("refine_lighter_decodes")), most - decodes - used)
        look = _designer(brief, req, genome, axes)
        lighter = lighter_search(axes, out.x, look, brief, left)
        if lighter is not None and lighter.x != out.x:
            r = _point(brief, req, genome, axes, lighter.x)[1]
            after = cruise_numbers(lighter.design, lighter.assessment, brief, r)
            out = replace(out, x=lighter.x, assessment=lighter.assessment)
    row = _row(brief, genome, req, axes, first, out, decodes, pinned)
    kept = after if row["status"] != CANNOT_REPAIR else before
    shed = {} if lighter is None else {"lighter": lighter.record()}
    return {**row, "cruise": cruise_record(before, kept, used), **shed}


def _ref_area(
    genome: np.ndarray, req: Requirements, axes: tuple[Axis, ...]
) -> Callable[[tuple[float, ...]], float]:
    """wing_area_scale of a point (the gene's start plus the axis' move; 1.0 when pinned)."""
    for k, axis in enumerate(axes):
        if axis.name == AREA_AXIS:
            start = axis.genes[0].start
            return functools.partial(_scale_at, k, start)
    return lambda _x: 1.0


def _scale_at(k: int, start: float, x: tuple[float, ...]) -> float:
    return start + x[k]


def _has_tail(design: Design | None) -> bool:
    """True when the design has a second lifting surface (tail volume means something)."""
    return design is not None and len(wing_surfaces(design)) >= 2


def _refine_task(
    genome: np.ndarray, brief: Brief, req: Requirements, limits: RefineLimits = YAML_LIMITS
) -> dict[str, object]:
    """refine_finalist, with the evaluations the wall-clock limit dropped on the way counted."""
    before = wall_cuts()
    row = refine_finalist(genome, brief, req, limits=limits)
    return {**row, "wall_clock_cutoffs": wall_cuts() - before}


def run_refine(
    folder: Path,
    workers: int,
    limits: RefineLimits = YAML_LIMITS,
    pool: ProcessPoolExecutor | None = None,
) -> tuple[dict[str, object], float]:
    """Refine every finalist of a design dir on the worker pool (`pool`: one that others share,
    else its own), within `limits` evaluations each; writes refined.json and refined.md; returns
    the payload and the wall time [s]."""
    b, req = load_folder(folder)
    req = own_requirements(req)
    source = json.loads((folder / FINALISTS_FILE).read_text(encoding="utf-8"))
    finalists = source["finalists"]
    genomes = np.array([f["genome"] for f in finalists]).reshape(len(finalists), -1)
    start = time.perf_counter()
    with nullcontext(pool) if pool else worker_pool(workers) as use:
        fn = functools.partial(_refine_task, brief=b, req=req, limits=limits)
        rows = list(use.map(fn, genomes, chunksize=1))
    wall = time.perf_counter() - start
    payload = refined_payload(finalists, rows, source)
    write_json(folder / REFINED_FILE, payload)
    (folder / REFINED_MD).write_text(refined_md(payload), encoding="utf-8", newline="\n")
    return payload, wall


def refined_payload(finalists: list[dict], rows: list[dict], source: dict) -> dict[str, object]:
    """refined.json content: no wall-clock, so the same inputs give the same bytes."""
    counts: dict[str, int] = {}
    for r in rows:
        counts[str(r["status"])] = counts.get(str(r["status"]), 0) + 1
    return {
        "basis": REFINED_BASIS,
        "seed": source.get("seed"),
        "counts": counts,
        "repaired": sum(n for s, n in counts.items() if s in REPAIRED_STATUSES),
        "wall_clock_cutoffs": sum(int(r.get("wall_clock_cutoffs", 0)) for r in rows),
        "finalists": [{"id": f["id"], **r} for f, r in zip(finalists, rows, strict=True)],
    }


def refine_cmd(folder: Path, workers: int, limits: RefineLimits = YAML_LIMITS) -> Summary:
    """`refine`: refined.json and refined.md in the design dir; stdout carries the wall time."""
    payload, wall = run_refine(folder, workers, limits)
    return {
        "cmd": "refine",
        "counts": payload["counts"],
        "repaired": payload["repaired"],
        "status": {f["id"]: f["status"] for f in payload["finalists"]},  # type: ignore[union-attr]
        "blocking": {
            f["id"]: f["blocking_check"]
            for f in payload["finalists"]  # type: ignore[union-attr]
            if f["blocking_check"]
        },
        "wall_clock_cutoffs": payload["wall_clock_cutoffs"],
        "wall_time_s": round(wall, 1),
        "workers": workers,
        **last_load(),
        "refined_file": str(folder / REFINED_FILE),
    }
