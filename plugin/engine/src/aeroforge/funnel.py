"""The search funnel (U6, SPEC §9): how many designs each check and filter removed, and why.

Every evaluated design is run through the same stages as `qualifies`, but all stages are reported
(not the first that fails): `removed` counts the designs that fail a stage, `sole` those that fail
only that stage, so they would qualify if the stage were relaxed. Pure: no I/O."""

from collections import Counter
from collections.abc import Iterable, Sequence

from aeroforge.candidate import OVER_CAP, WALL_CLOCK, passable_bar
from aeroforge.constants import number
from aeroforge.filters import BOMB_CAP, FILTERS, References, failed_filters, filter_why
from aeroforge.plain import explain_text
from aeroforge.resolve import Knobs, default_knobs
from aeroforge.search import Scored, SearchResult, band_gap, novelty_band, over_bomb_cap, qualifies

EVALUATION, STYLE = "evaluation", "style_floor"
TIMEOUT, NO_DECODE, EVAL_ERROR = "evaluation:timeout", "evaluation:decode", "evaluation:error"
WALL_STAGE = "evaluation:wall_clock"
EVALUATION_WHY = {
    WALL_STAGE: "the PC gave the candidate too little CPU: dropped by the wall-clock safety limit",
    TIMEOUT: "a candidate took longer than candidate_timeout_s and was dropped",
    NO_DECODE: "the genome did not decode inside the control bounds",
    EVAL_ERROR: "the design decoded but its evaluation raised an error (see the reasons)",
}
BAND_LOW, BAND_HIGH = "novelty_band_bottom", "novelty_band_top"
CHECK = "check:"
CONTROL_OF_CHECK = {"stowage": "stowage_box_m", "payload_view": "payload_view"}
TOP_REMOVERS = 2
REASON_CHARS = 160


def _no_report_stage(reason: str | None) -> str:
    """The stage of a candidate with no check report, from its reason: the bomb cap (rejected
    before any check), a timeout (CPU or wall clock), a genome that does not decode, or an
    evaluation error."""
    text = reason or ""
    if text.startswith(OVER_CAP):
        return BOMB_CAP
    if text.startswith(WALL_CLOCK):
        return WALL_STAGE
    if text.startswith("timed out"):
        return TIMEOUT
    return NO_DECODE if text.startswith("genome does not decode") else EVAL_ERROR


def stage_failures(
    s: Scored, d_min: float, s_min: float, k: Knobs, refs: References | None
) -> tuple[str, ...]:
    """Every stage a design fails: EVALUATION (no report), `check:<id>` for each failed check of
    the run's bar, the style floor, the novelty band and the filters."""
    c = s.candidate
    if c.report is None:
        return (_no_report_stage(c.reason),)
    bar = frozenset(c.report.bar) or passable_bar()
    out = [CHECK + r.id for r in c.report.checks if r.id in bar and not r.passed]
    if c.style < s_min:
        out.append(STYLE)
    if band_gap(s.novelty, d_min, k) > 0.0:
        out.append(BAND_LOW if s.novelty < novelty_band(k)[0] * d_min else BAND_HIGH)
    return (*out, *failed_filters(c.desc, k, refs, d_min))


def _control(stage: str) -> str | None:
    """The control a user would change to relax a stage (None for physics and evaluation)."""
    if stage.startswith(CHECK):
        return CONTROL_OF_CHECK.get(stage[len(CHECK) :])
    return None if stage.startswith(EVALUATION) else stage


def _why(stage: str, d_min: float, s_min: float, k: Knobs) -> str:
    if stage in FILTERS:
        return filter_why(stage, k, d_min)
    lo, hi = novelty_band(k)
    return {
        **EVALUATION_WHY,
        STYLE: f"style score under {s_min:g}",
        BAND_LOW: f"novelty below {lo:g} d_min ({lo * d_min:.3f})",
        BAND_HIGH: f"novelty above {hi:g} d_min ({hi * d_min:.3f})",
    }.get(stage, f"check {stage[len(CHECK) :]} failed")


def funnel(
    evaluated: Sequence[Scored],
    d_min: float,
    s_min: float,
    k: Knobs,
    refs: References | None,
) -> dict[str, dict[str, object]]:
    """Per stage: designs removed, designs removed by it alone, why and the control behind it."""
    fails = [stage_failures(s, d_min, s_min, k, refs) for s in evaluated]
    removed = Counter(stage for f in fails for stage in f)
    sole = Counter(f[0] for f in fails if len(f) == 1)
    return {
        stage: {
            "removed": removed[stage],
            "sole": sole[stage],
            "why": _why(stage, d_min, s_min, k),
            "control": _control(stage),
        }
        for stage in sorted(removed)
    }


def top_removers(stages: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    """The TOP_REMOVERS stages with a control that removed the most (sole first, then removed)."""
    named = [(n, v) for n, v in stages.items() if v["control"] is not None and v["removed"]]
    named.sort(key=lambda nv: (-int(nv[1]["sole"]), -int(nv[1]["removed"]), nv[0]))  # type: ignore[call-overload]
    return [{"stage": n, **v} for n, v in named[:TOP_REMOVERS]]


def shortfall(result: SearchResult, stages: dict[str, dict[str, object]]) -> str:
    """Plain sentence when fewer finalists than requested were delivered ('' when enough)."""
    want, got = int(number("search_finalists")), len(result.finalists)
    if got >= want and not result.fallback:
        return ""
    names = ", ".join(f"{r['control']} ({r['removed']} removed)" for r in top_removers(stages))
    used = f"{result.budget_used} evaluations{', budget doubled' if result.doubled else ''}"
    if result.fallback:
        head = (
            f"No design qualified in {used}; the {got} delivered are the closest and their"
            " failures are shown."
        )
    else:
        head = f"Only {got} of {want} finalists requested were delivered ({used})."
    return f"{head} The controls that removed the most: {names or 'none named'}."


def _short(reason: str | None) -> str:
    """A failure reason without its numbers' noise: its first REASON_CHARS characters."""
    return (reason or "no reason recorded")[:REASON_CHARS]


def by_lineage(evaluated: Iterable[Scored]) -> dict[str, dict[str, int]]:
    """Per lineage (random, reference, refine, explore, cross): evaluations and early bomb-cap
    rejects, so a too-wide sampling prior shows where it comes from."""
    total: Counter[str] = Counter()
    capped: Counter[str] = Counter()
    for s in evaluated:
        total[s.lineage.split(":")[0]] += 1
        capped[s.lineage.split(":")[0]] += _no_report_stage(s.candidate.reason) == BOMB_CAP and (
            s.candidate.report is None
        )
    return {k: {"evaluated": total[k], "over_bomb_cap": capped[k]} for k in sorted(total)}


def failure_notes(reasons: Iterable[str | None]) -> list[str]:
    """One plain line with a fix per kind of failure seen (FacetError, AeroError, timeouts)."""
    notes = {plain.line() for r in reasons if (plain := explain_text(r or "")) is not None}
    return sorted(notes)


def search_funnel(result: SearchResult, refs: References | None = None) -> dict[str, object]:
    """Counts along the selection filter, what each check and filter removed and why (U6), and
    the lineage of the finalists."""
    ev = result.evaluated
    passable = [s for s in ev if s.candidate.passable]
    styled = [s for s in passable if s.candidate.style >= result.s_min]
    cap = result.knobs.bomb_cap if result.knobs is not None else None
    k = result.knobs or default_knobs(result.randomness)
    stages = funnel(ev, result.d_min, result.s_min, k, refs)
    failures = [  # no report and not an early bomb-cap reject: every one is named by its reason
        s
        for s in ev
        if s.candidate.report is None and _no_report_stage(s.candidate.reason) != BOMB_CAP
    ]
    return {
        "evaluated": len(ev),
        "failed": len(failures),
        "failure_reasons": dict(Counter(_short(s.candidate.reason) for s in failures)),
        "wall_clock_cutoffs": {
            "candidates": sum((s.candidate.reason or "").startswith(WALL_CLOCK) for s in failures),
            "grid_samples": result.sample_cutoffs,
        },
        "by_lineage": by_lineage(ev),
        "failure_notes": failure_notes(s.candidate.reason for s in failures),
        "passable": len(passable),
        "passable_styled": len(styled),
        "over_bomb_cap": sum(over_bomb_cap(s.candidate, cap) for s in styled),
        "novel": sum(s.novelty >= result.d_min for s in styled),
        "qualifying": sum(
            qualifies(s, result.d_min, result.s_min, result.knobs or result.randomness, refs)
            for s in styled
        ),
        "qualifiers": result.qualifiers,
        "requested": int(number("search_finalists")),
        "delivered": len(result.finalists),
        "stages": stages,
        "top_removers": top_removers(stages),
        "shortfall": shortfall(result, stages),
        "finalist_lineage": dict(sorted(Counter(s.lineage for s in result.finalists).items())),
    }
