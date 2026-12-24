"""Which verified finalists are delivered (P3: repaired ones first).

Pure helpers of `verify`, split out of search_cli.py (400-line rule). search_cli re-exports them."""

from pathlib import Path

from aeroforge.checks import CheckReport
from aeroforge.constants import knob, number
from aeroforge.errors import SpecError
from aeroforge.refine_search import REPAIRED_STATUSES, required_checks


def accept_other_failures_max(r: float) -> int:
    """Most failed checks outside the bar a finalist may carry at tier 2: 2 at r = 0, every check
    at r = 1 (user, novelty plan step 8; was a fixed 2 sorted by failure count)."""
    return int(knob("knob_accept_other_failures_max", r))


def payload_randomness(payload: dict, source: Path) -> float:
    """Search randomness recorded in finalists.json (searches before step 7 lack it)."""
    if "randomness" not in payload:
        raise SpecError(f"{source}: no randomness recorded (written before step 7; search again)")
    return float(payload["randomness"])


def accepted(rows: list[dict], max_other: int, limit: int) -> list[str]:
    """Passable rows with at most max_other failed checks, in finalist (score) order; repaired
    ones first, so the limit never cuts a repaired finalist in favour of a failing one (P7)."""
    ok = [r for r in rows if r["passable"] and len(r["failed"]) <= max_other]
    ok.sort(key=lambda r: r.get("refine") not in REPAIRED_STATUSES)
    return [r["id"] for r in ok][:limit]


def feasible_first(order: list[str], rows: list[dict], by_feasible: bool = True) -> list[str]:
    """`order` with the repaired finalists (P3: every required check passes) first, then (when
    by_feasible) the ones that pass every check, each stable: the ones to deliver. Without a
    refine every finalist counts as not repaired, so only the feasible ones move up."""
    ok = {r["id"] for r in rows if r["feasible"] and by_feasible}
    fixed = {r["id"] for r in rows if r.get("refine") in REPAIRED_STATUSES}
    return sorted(order, key=lambda i: (i not in fixed, i not in ok))


def required_shortfalls(report: CheckReport) -> dict[str, float]:
    """How far each failing required check is from passing (its margin below 0), worst first."""
    need = required_checks(report.bar)
    short = {c.id: -c.margin for c in report.checks if c.id in need and not c.passed}
    return dict(sorted(short.items(), key=lambda kv: -kv[1]))


def _gap(row: dict) -> float:
    """Summed shortfall of a refined finalist (inf when it did not evaluate)."""
    return sum(row["short"].values()) if row.get("short") is not None else float("inf")


def none_pass(rows: list[dict]) -> bool:
    """True when the finalists were refined and not one passes every required check."""
    refined = [r for r in rows if "short" in r]
    return bool(refined) and all(_gap(r) > 0.0 for r in refined)


def closest_first(rows: list[dict]) -> list[str]:
    """Every evaluated finalist, closest to passing first (P7, user), then by style."""
    ok = [r for r in rows if _gap(r) < float("inf")]
    return [r["id"] for r in sorted(ok, key=lambda r: (_gap(r), -(r["style"] or 0.0), r["id"]))]


def pick_note(rows: list[dict]) -> str:
    """The line verify and report.md carry when no finalist passes; '' otherwise."""
    if not none_pass(rows):
        return ""
    first = next((r for r in rows if r["id"] in closest_first(rows)[:1]), None)
    if first is None:
        return "No finalist passes every required check, and none could be evaluated."
    gaps = ", ".join(f"{k} {-v:+.2f}" for k, v in first["short"].items())
    return (
        "No finalist passes every required check. The pick comes from those closest to passing:"
        f" {first['id']} ({gaps}); looks only choose between those within a tie of it."
    )


def critic_ids(preferred: list[str], rows: list[dict], n: int) -> list[str]:
    """The finalists to build, tunnel and show the critic (P7): only REPAIRED ones (either kind)
    when any exist; when none passes, only the closest to passing and those that tie with it;
    else (not refined) the first of `preferred` as in 1.0; at most n."""
    if none_pass(rows):
        best = min(_gap(r) for r in rows if "short" in r)
        near = {r["id"] for r in rows if _gap(r) <= best + number("pick_tie_shortfall")}
        return [i for i in preferred if i in near][:n]
    fixed = {r["id"] for r in rows if r.get("refine") in REPAIRED_STATUSES}
    pool = [i for i in preferred if i in fixed] or preferred
    return pool[:n]
