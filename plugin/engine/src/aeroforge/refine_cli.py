"""CLI handler for refine (P3): repair every finalist on the worker pool, write refined.json and
refine.md (before / after table); finalists.json is never edited."""

import functools
import json
import time
from pathlib import Path

import numpy as np

from aeroforge.balance import ON_TARGET
from aeroforge.checks import CheckReport
from aeroforge.models import Brief, Requirements
from aeroforge.refine import (
    LOOK_ADJUSTED,
    REPAIRED,
    SHAPE_GENES,
    SIZE_GENES,
    deltas,
    evaluator,
    failing,
    not_repaired,
    refine_one,
)
from aeroforge.refined_file import REFINED_FILE, read_refined
from aeroforge.resolve import bounds_of
from aeroforge.search_cli import FINALISTS_FILE, load_folder, worker_pool, write_json

Summary = dict[str, object]
REFINE_MD = "refine.md"
FIXABLE = ("static", "trim")  # the checks a box slide moves


def _margins(report: CheckReport | None) -> dict[str, float]:
    return {} if report is None else {c.id: c.margin for c in report.checks}


def is_repaired(status: str) -> bool:
    """REPAIRED of either kind."""
    return status in (REPAIRED, LOOK_ADJUSTED)


def refine_entry(entry: dict, brief: Brief, req: Requirements) -> dict[str, object]:
    """refined.json row of one finalist (runs in a worker)."""
    g0 = np.array(entry["genome"], float)
    bounds = bounds_of(brief)
    o = refine_one(g0, evaluator(brief, req), bounds)
    kept, rep = o.kept, o.kept.result.report
    after, skip = failing(rep), not_repaired()
    fixed = is_repaired(o.status)
    return {
        "id": entry["id"],
        "status": o.status,
        "blocking": [] if fixed else after,
        "not_repaired": sorted(skip)
        if rep is None
        else [c.id for c in rep.checks if c.id in skip and not c.passed],
        "evaluations": o.evaluations,
        "genome": list(kept.genome),
        "battery_scale": kept.battery_scale,
        "battery_wh": req.battery_wh * kept.battery_scale,
        "gene_deltas": deltas(g0, kept.genome, SIZE_GENES, bounds),
        "shape_deltas": deltas(g0, kept.genome, SHAPE_GENES, bounds),
        "before": _margins(o.before.result.report),
        "after": _margins(rep),
        "balance": kept.result.balance,
        "box_clamped_trials": o.fit_limited,
        "fit_limit_blocked": not fixed
        and kept.result.balance != ON_TARGET
        and any(c in FIXABLE for c in after),
        "reason": kept.result.reason,
    }


def ranked(rows: list[dict]) -> list[dict]:
    """REPAIRED (either kind) first, each group in finalists.json's looks order."""
    return [r for r in rows if is_repaired(r["status"])] + [
        r for r in rows if not is_repaired(r["status"])
    ]


def _cell(cid: str, margins: dict[str, float], skip: frozenset[str]) -> str:
    if cid not in margins:
        return "-"
    m = margins[cid]
    word = "pass" if m >= 0 else ("not repaired" if cid in skip else "FAIL")
    return f"{m:+.3f} {word}"


def table_rows(r: dict) -> list[str]:
    """Status line, battery and the before / after check table of one finalist (markdown)."""
    skip = not_repaired()
    block = f"; blocking: {', '.join(r['blocking'])}" if r["blocking"] else ""
    left = ", ".join(r["not_repaired"]) or "none"
    lines = [
        f"Status: **{r['status']}**{block}. Not repaired: {left}.",
        f"Battery {r['battery_wh']:.1f} Wh ({r['battery_scale']:.2f} x derived); "
        f"{r['evaluations']} evaluations; box slide {r['balance'] or 'n/a'}.",
        "",
        "| check | before | after |",
        "|---|---|---|",
    ]
    ids = list(dict.fromkeys([*r["before"], *r["after"]]))
    lines += [
        f"| {c} | {_cell(c, r['before'], skip)} | {_cell(c, r['after'], skip)} |" for c in ids
    ]
    changes = {**r["gene_deltas"], **r["shape_deltas"]}
    if changes:
        lines += [
            "",
            "| gene | change |",
            "|---|---|",
            *(f"| {k} | {v:+.4g} |" for k, v in changes.items()),
        ]
    return lines


def refine_md(rows: list[dict]) -> str:
    """refine.md: every finalist's status and before / after table."""
    n = sum(1 for r in rows if is_repaired(r["status"]))
    look = sum(1 for r in rows if r["status"] == LOOK_ADJUSTED)
    lines = [
        "# Refine (own mass, tier 2)",
        "",
        f"REPAIRED {n} of {len(rows)} ({look} LOOK ADJUSTED).",
        "",
    ]
    for r in rows:
        lines += [f"## {r['id']}", "", *table_rows(r), ""]
    return "\n".join(lines)


def refine_cmd(folder: Path, workers: int) -> Summary:
    """`refine`: refined.json and refine.md beside finalists.json."""
    b, req = load_folder(folder)
    finalists = json.loads((folder / FINALISTS_FILE).read_text(encoding="utf-8"))["finalists"]
    t0 = time.monotonic()
    with worker_pool(workers) as pool:
        fn = functools.partial(refine_entry, brief=b, req=req)
        rows = ranked(list(pool.map(fn, finalists, chunksize=1)))
    wall = time.monotonic() - t0
    write_json(
        folder / REFINED_FILE,
        {"mass_basis": "own", "battery_wh_derived": req.battery_wh, "finalists": rows},
    )
    (folder / REFINE_MD).write_text(refine_md(rows), encoding="utf-8", newline="\n")
    return {
        "cmd": "refine",
        "wall_s": round(wall, 1),
        "status": {r["id"]: r["status"] for r in rows},
        "repaired": sum(1 for r in rows if is_repaired(r["status"])),
        "look_adjusted": sum(1 for r in rows if r["status"] == LOOK_ADJUSTED),
        "fit_limit_blocked": [r["id"] for r in rows if r["fit_limit_blocked"]],
        "refined": str(folder / REFINED_FILE),
    }


def refine_rows(folder: Path, fid: str) -> list[str]:
    """report.md rows of the delivered finalist (empty when refine has not run)."""
    rows = read_refined(folder)
    row = next((r for r in rows or [] if r["id"] == fid), None)
    return [] if row is None else table_rows(row)


def any_repaired(folder: Path) -> bool | None:
    """Whether refine repaired any finalist (None when refine has not run)."""
    rows = read_refined(folder)
    return None if rows is None else any(is_repaired(r["status"]) for r in rows)
