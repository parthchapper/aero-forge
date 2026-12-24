"""CLI handlers for search and verify (SPEC §9, §12): worker pool, history file, finalists.json.

Candidates are evaluated in spawned worker processes; `map` keeps the input order, so results
do not depend on scheduling (RULES determinism)."""

import functools
import hashlib
import json
import logging
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

import numpy as np

from aeroforge.acceptance import (
    accept_other_failures_max,
    accepted,
    closest_first,
    critic_ids,
    feasible_first,
    none_pass,
    payload_randomness,
    pick_note,
    required_shortfalls,
)
from aeroforge.areas import areas
from aeroforge.bounds import Bounds
from aeroforge.brief import effective_randomness, load_brief
from aeroforge.candidate import (
    WALL_CLOCK,
    WALL_CUT,
    Candidate,
    decoded_desc,
    evaluate_candidate,
    pool_desc,
    verify_candidate,
)
from aeroforge.constants import number
from aeroforge.descriptor import DESC_SIZE, DESC_VERSION, median_nearest, novelty
from aeroforge.filters import References
from aeroforge.funnel import search_funnel
from aeroforge.genome import decode, random_genomes
from aeroforge.mass import BASIS_BASELINE
from aeroforge.mini_file import with_mini
from aeroforge.models import Brief, Design, Requirements
from aeroforge.physics_cli import (
    BRIEF_FILE,
    CHECK_FILE,
    DESIGN_FILE,
    REQUIREMENTS_FILE,
    SpecError,
    write_design,
)
from aeroforge.project import project
from aeroforge.reference import reference_genome, reference_names
from aeroforge.refined import REFINED_BASIS, finalist_inputs, read_refined
from aeroforge.resolve import ResolvedControls, controls_payload, resolve_controls
from aeroforge.search import BatchFn, Run, Scored, SearchResult, search
from aeroforge.workers import last_load, worker_pool

log = logging.getLogger(__name__)
FINALISTS_FILE, VERIFIED_FILE = "finalists.json", "verified.json"

Summary = dict[str, object]


def history_rows(path: Path) -> list[dict[str, object]]:
    """The rows of a history.jsonl that carry the current descriptor (U4: rows of the 0.3
    descriptor are skipped, with a warning; the file is never rewritten). Empty without the file."""
    if not path.is_file():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    kept = [
        r for r in rows if r.get("desc_version") == DESC_VERSION and len(r["desc"]) == DESC_SIZE
    ]
    if len(kept) < len(rows):
        log.warning("%s: %d rows of an older descriptor skipped", path, len(rows) - len(kept))
    return kept


def read_history(path: Path) -> np.ndarray:
    """Descriptors of the current version in a history.jsonl (empty when there are none)."""
    rows = history_rows(path)
    return np.array([r["desc"] for r in rows]).reshape(-1, DESC_SIZE)


def append_history(path: Path, entry: dict[str, object]) -> None:
    """Append one delivered design (id, seed, brief hash, desc) to history.jsonl, tagged with the
    descriptor version."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({**entry, "desc_version": DESC_VERSION}, sort_keys=True) + "\n")


def brief_hash(b: Brief) -> str:
    """SHA-256 of the brief's canonical JSON."""
    return hashlib.sha256(b.model_dump_json().encode()).hexdigest()


def load_folder(folder: Path) -> tuple[Brief, Requirements]:
    """brief.yaml + requirements.json of a design dir."""
    b = load_brief(folder / BRIEF_FILE)
    try:
        req = Requirements.model_validate_json(
            (folder / REQUIREMENTS_FILE).read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise SpecError(f"{folder / REQUIREMENTS_FILE}: {exc} (run derive first)") from exc
    return b, with_mini(folder, req)


def _descs(
    pool: ProcessPoolExecutor, genomes: np.ndarray, req: Requirements, bounds: Bounds | None = None
) -> list[tuple[float, ...] | None]:
    """Decoded descriptors in input order (None for genomes that do not decode); references pass
    no bounds (full ranges), search samples the run's bounds."""
    fn = functools.partial(pool_desc, req=req, bounds=bounds)
    return list(pool.map(fn, genomes, chunksize=8))


def resolve_seed(seed: int | None, b: Brief) -> int:
    """Search seed: the explicit one, else the brief's, else fresh OS entropy (user, novelty plan:
    the same brief gives a different design every run; the seed is recorded for replay)."""
    if seed is not None:
        return seed
    if b.seed is not None:
        return b.seed
    return int(np.random.SeedSequence().entropy)


def make_run(
    pool: ProcessPoolExecutor,
    req: Requirements,
    history: np.ndarray,
    budget: int,
    seed: int,
    randomness: float,
    rc: ResolvedControls | None = None,
) -> Run:
    """Seeds = reference genomes projected into the run's bounds; known = references (full
    ranges) + history; d_min from the references; centroid samples decode inside the bounds."""
    bounds = rc.bounds if rc is not None else None
    names = reference_names()
    raw = np.array([reference_genome(n) for n in names])
    seeds = np.array([project(g, bounds) for g in raw])
    refs = _descs(pool, raw, req)
    if WALL_CUT in refs:
        raise SpecError(f"a reference configuration {WALL_CLOCK}: the PC is overloaded, run again")
    if any(r is None for r in refs):
        raise SpecError("a reference configuration does not decode under these requirements")
    ref_arr = np.array(refs)
    rng = np.random.default_rng(seed)
    pool_genomes = random_genomes(rng, int(number("search_centroid_samples")))
    drawn = _descs(pool, pool_genomes, req, bounds)
    samples = [x for x in drawn if x is not None and x != WALL_CUT]
    return Run(
        seeds=seeds,
        seed_names=names,
        known=np.vstack([ref_arr, history]),
        centroid_samples=np.vstack([np.array(samples), ref_arr]),
        d_min=median_nearest(ref_arr),
        budget=budget,
        seed=seed,
        randomness=randomness,
        knobs=rc.knobs if rc is not None else None,
        refs=References(names, ref_arr),
        sample_cutoffs=drawn.count(WALL_CUT),
    )


def batch_fn(pool: ProcessPoolExecutor, b: Brief, req: Requirements) -> BatchFn:
    """Ordered tier-1 evaluation of a batch in the pool."""
    fn = functools.partial(evaluate_candidate, brief=b, req=req, tier=1)
    return lambda genomes: list(pool.map(fn, genomes, chunksize=1))


def finalist_areas(c: Candidate, req: Requirements) -> dict[str, float] | None:
    """Shadow areas of a finalist's decoded design (None when its evaluation failed)."""
    if c.report is None or c.adjust is None:
        return None
    shadow = areas(decode(np.array(c.genome), req, c.adjust))
    return {
        "top_area_m2": shadow.top_m2,
        "frontal_area_m2": shadow.frontal_m2,
        "body_top_share": shadow.body_top_share,
    }


def finalist_entry(k: int, s: Scored, req: Requirements) -> dict[str, object]:
    """finalists.json row: genome, descriptor, novelty, style, lineage and every check row."""
    c = s.candidate
    return {
        "id": f"f{k:02d}",
        "evaluation": s.index,
        "lineage": s.lineage,
        "novelty": s.novelty,
        "style": c.style,
        "passable": c.passable,
        "areas": finalist_areas(c, req),
        "bar_violation": c.bar_violation if c.report is not None else None,
        "violation": c.report.violation if c.report is not None else None,
        "genome": list(c.genome),
        "desc": list(c.desc) if c.desc is not None else None,
        "adjust": c.adjust.model_dump() if c.adjust is not None else None,
        "report": c.report.model_dump() if c.report is not None else None,
        "reason": c.reason,
    }


def search_payload(
    result: SearchResult,
    b: Brief,
    req: Requirements,
    seed: int,
    budget: int,
    rc: ResolvedControls | None = None,
    refs: References | None = None,
) -> dict[str, object]:
    """finalists.json content (no wall-clock: same inputs give the same bytes); the controls the
    run resolved to, with their sources, ride along for verify and the report."""
    return {
        "seed": seed,
        "randomness": result.randomness,
        "budget": budget,
        "budget_used": result.budget_used,
        "doubled": result.doubled,
        "fallback": result.fallback,
        "d_min": result.d_min,
        "s_min": result.s_min,
        "brief_hash": brief_hash(b),
        "controls": controls_payload(rc) if rc is not None else [],
        "knobs": asdict(result.knobs) if result.knobs is not None else None,
        "funnel": search_funnel(result, refs),
        "finalists": [finalist_entry(k, s, req) for k, s in enumerate(result.finalists)],
    }


def run_search(
    pool: ProcessPoolExecutor,
    folder: Path,
    seed: int,
    budget: int,
    history: Path,
    randomness: float,
    rc: ResolvedControls | None = None,
) -> tuple[dict[str, object], float]:
    """Search one design dir; writes finalists.json; returns its content and wall time [s]."""
    b, req = load_folder(folder)
    rc = rc or resolve_controls(b, randomness, budget)
    start = time.perf_counter()
    run = make_run(pool, req, read_history(history), budget, seed, randomness, rc)
    result = search(run, batch_fn(pool, b, req))
    payload = search_payload(result, b, req, seed, budget, rc, run.refs)
    write_json(folder / FINALISTS_FILE, payload)
    return payload, time.perf_counter() - start


def write_json(path: Path, payload: object) -> None:
    """Indented JSON, LF line ends."""
    path.write_text(json.dumps(payload, indent=1), encoding="utf-8", newline="\n")


def _funnel_summary(f: dict[str, object]) -> dict[str, object]:
    """The funnel without the per-stage table (finalists.json has it) so stdout stays short."""
    return {k: v for k, v in f.items() if k not in ("stages", "finalist_lineage")}


def search_cmd(
    folder: Path,
    seed: int | None,
    budget: int | None,
    history: Path,
    workers: int,
    randomness: float | None,
) -> Summary:
    """`search`: finalists.json in the design dir; stdout carries the wall time.

    seed and randomness are resolved here, once, from the flags, the brief and the defaults.
    """
    b, _ = load_folder(folder)
    resolved_seed, r = resolve_seed(seed, b), effective_randomness(b, randomness)
    rc = resolve_controls(b, randomness, budget)
    with worker_pool(workers) as pool:
        payload, wall = run_search(pool, folder, resolved_seed, rc.knobs.budget, history, r, rc)
    return {
        "cmd": "search",
        **{
            k: payload[k]
            for k in ("seed", "randomness", "budget_used", "doubled", "fallback", "d_min")
        },
        "funnel": _funnel_summary(payload["funnel"]),  # type: ignore[arg-type]
        "finalists": [(f["id"], round(f["novelty"], 4)) for f in payload["finalists"]],
        "wall_time_s": round(wall, 1),
        "workers": workers,
        **last_load(),
        "finalists_file": str(folder / FINALISTS_FILE),
    }


def _verified_row(
    entry: dict, c: Candidate, known: np.ndarray, refine: str | None = None
) -> dict[str, object]:
    """verified.json row of one finalist at tier 2 (`refine`: its P3 status, None when not
    refined). A refined one also carries `short`: how far each failing required check is off."""
    short = required_shortfalls(c.report) if refine and c.report is not None else None
    return {
        "id": entry["id"],
        "refine": refine,
        "passable": c.passable,
        "feasible": c.report is not None and c.report.feasible,
        "novelty": novelty(np.array(c.desc), known) if c.desc is not None else 0.0,
        "style": c.style,
        "failed": [] if c.report is None else [k.id for k in c.report.checks if not k.passed],
        "reason": c.reason,
        **({"short": short} if refine else {}),
    }


def _verify_one(
    genome: np.ndarray, req: Requirements, brief: Brief, mass_basis: str
) -> tuple[Candidate, Design | None]:
    """verify_candidate with the requirements as the second argument (a pool task: the
    requirements differ per refined finalist)."""
    return verify_candidate(genome, brief, req, mass_basis)


def run_verify(
    pool: ProcessPoolExecutor, folder: Path, history: Path
) -> tuple[dict[str, object], dict[str, tuple[Candidate, Design | None]]]:
    """Tier 2 on every finalist (ordered); check.json per finalist; accepted ones kept. With a
    refined.json (P3) a finalist is checked at its refined genome and requirements, at its own
    mass; without one, as in 1.0 (baseline mass)."""
    b, req = load_folder(folder)
    payload_in = json.loads((folder / FINALISTS_FILE).read_text(encoding="utf-8"))
    finalists = payload_in["finalists"]
    r = payload_randomness(payload_in, folder / FINALISTS_FILE)
    refined = read_refined(folder)
    inputs = [finalist_inputs(refined, f, req) for f in finalists]
    basis = REFINED_BASIS if refined else BASIS_BASELINE
    fn = functools.partial(_verify_one, brief=b, mass_basis=basis)
    checked = list(pool.map(fn, [i[0] for i in inputs], [i[1] for i in inputs], chunksize=1))
    names = reference_names()
    refs = np.array([decoded_desc(reference_genome(n), req) for n in names])
    known = np.vstack([refs, read_history(history)])
    rows, out = [], {}
    for entry, (c, design), (_, _, status) in zip(finalists, checked, inputs, strict=True):
        target = folder / "finalists" / entry["id"] / CHECK_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        write_json(target, c.report.model_dump() if c.report is not None else {"error": c.reason})
        if design is not None:
            write_design(target.parent / DESIGN_FILE, design)
        rows.append(_verified_row(entry, c, known, status))
        out[entry["id"]] = (c, design)
    knobs = payload_in.get("knobs")
    max_other = knobs["accept_other_max"] if knobs else accept_other_failures_max(r)
    passing = accepted(rows, max_other, int(number("search_winners")))
    order = passing or [
        e["id"]
        for e, _ in sorted(
            zip(finalists, checked, strict=True),
            key=lambda ec: (ec[1][0].bar_violation, ec[0]["id"]),
        )
    ]
    order = feasible_first(order, rows, False)  # repaired finalists first (P3), else unchanged
    if none_pass(rows):
        order = closest_first(rows) or order
    payload = {
        "basis": basis,
        "finalists": rows,
        "passing": feasible_first(passing, rows, False),
        "order": order,
        "preferred": feasible_first(order, rows),
        "fallback": not passing,
        "wall_clock_cutoffs": sum(str(r["reason"] or "").startswith(WALL_CLOCK) for r in rows),
    }
    payload["pick_note"] = pick_note(rows)
    payload["critic_ids"] = critic_ids(payload["preferred"], rows, int(number("critic_finalists")))
    write_json(folder / VERIFIED_FILE, payload)
    return payload, out


def verify_cmd(folder: Path, history: Path, workers: int) -> Summary:
    """`verify`: check.json per finalist, verified.json with the accepted finalists."""
    with worker_pool(workers) as pool:
        payload, _ = run_verify(pool, folder, history)
    return {
        "cmd": "verify",
        "passing": payload["passing"],
        "preferred": payload["preferred"],
        "critic_ids": payload["critic_ids"],
        "pick_note": payload["pick_note"],
        "fallback": payload["fallback"],
        "failed": {r["id"]: r["failed"] for r in payload["finalists"]},
        "wall_clock_cutoffs": payload["wall_clock_cutoffs"],
        **last_load(),
        "verified": str(folder / VERIFIED_FILE),
    }
