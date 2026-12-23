"""Which verified finalists are delivered (P3: repaired ones first).

Pure helpers of `verify`, split out of search_cli.py (400-line rule). search_cli re-exports them."""

from pathlib import Path

from aeroforge.constants import knob
from aeroforge.errors import SpecError
from aeroforge.refine_search import REPAIRED_STATUSES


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
    """Passable rows with at most max_other failed checks, in finalist (score) order."""
    ok = [r for r in rows if r["passable"] and len(r["failed"]) <= max_other]
    return [r["id"] for r in ok][:limit]


def feasible_first(order: list[str], rows: list[dict], by_feasible: bool = True) -> list[str]:
    """`order` with the repaired finalists (P3: every required check passes) first, then (when
    by_feasible) the ones that pass every check, each stable: the ones to deliver. Without a
    refine every finalist counts as not repaired, so only the feasible ones move up."""
    ok = {r["id"] for r in rows if r["feasible"] and by_feasible}
    fixed = {r["id"] for r in rows if r.get("refine") in REPAIRED_STATUSES}
    return sorted(order, key=lambda i: (i not in fixed, i not in ok))


def critic_ids(preferred: list[str], rows: list[dict], n: int) -> list[str]:
    """The finalists to build, tunnel and show the critic (P7): only REPAIRED ones (either kind)
    when any exist, else the first of `preferred` as in 1.0; at most n."""
    fixed = {r["id"] for r in rows if r.get("refine") in REPAIRED_STATUSES}
    pool = [i for i in preferred if i in fixed] or preferred
    return pool[:n]
