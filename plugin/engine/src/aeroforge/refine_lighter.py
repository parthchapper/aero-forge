"""Plan 4 T3: once a finalist passes, refine looks for its lightest version that still passes.

The new weight rule plans a heavier drone, so the search has room for big wings and a passing
finalist keeps wing and battery it does not need. Each move takes some of that away: the wing goes
toward the area that just meets stall and launch, the battery to what the cruise needs. A
lighter version counts only when every required check passes and no check fails that passed before.
Evaluations are counted, never timed, so a busy machine finds the same drone."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from aeroforge.checks import launch_speed_ms
from aeroforge.constants import number
from aeroforge.models import Brief, Design
from aeroforge.refine_search import Assessment, Point, repaired
from aeroforge.refine_space import BATTERY, CRUISE, TIER1_GENES, Axis

AREA_AXIS, ASPECT_AXIS = TIER1_GENES
Evaluate = Callable[[Point], tuple[Assessment, Design | None]]


@dataclass(frozen=True)
class Lighter:
    """The lightest passing point found, what it weighs, and the evaluations it took."""

    x: Point
    assessment: Assessment
    design: Design
    kg_before: float
    kg: float
    decodes: int

    def record(self) -> dict[str, float | int]:
        """The `lighter` entry of a refined.json row."""
        return {"kg_before": self.kg_before, "kg": self.kg, "decodes": self.decodes}


def _detail(a: Assessment, check: str, key: str) -> float:
    """One number of the assessed report."""
    return float(next(c for c in a.report.checks if c.id == check).detail[key])  # type: ignore[union-attr]


def weight_kg(a: Assessment) -> float:
    """What the assessed drone weighs."""
    return _detail(a, "mass", "component_sum_kg")


def _passed(a: Assessment) -> set[str]:
    """Every check that passes, the ones that are only reported too."""
    return {c.id for c in a.report.checks if c.passed}  # type: ignore[attr-defined]


def _least_area(a: Assessment, brief: Brief) -> float:
    """The least wing that still meets stall and launch, as a share of the wing now."""
    launch = launch_speed_ms(brief) / number("launch_speed_stall_ratio", "checks")
    allow = min(float(brief.stall_max_ms or np.inf), launch)
    share = (_detail(a, "stall", "stall_speed_ms") / allow) ** 2
    return min(1.0, share * number("refine_stall_area_margin"))


def _battery_share(a: Assessment) -> float:
    """The battery the cruise needs, with a little over, as a share of the battery now."""
    need_wh = _detail(a, "energy", "energy_need_j") / (number("battery_usable_frac") * 3600.0)
    spare = 1.0 + number("own_weight_battery_reserve")
    return min(1.0, need_wh * spare / _detail(a, "energy", "battery_wh"))


def _aspect(d: Design) -> float:
    """Span squared over area of the main wing as built: under a span limit the gene asks for more
    span than the wing gets."""
    s = d.surfaces[0]
    tip = np.subtract(s.sections[s.n_structural - 1].le_m, s.sections[0].le_m)
    return float((2.0 * np.hypot(tip[1], tip[2])) ** 2 / s.area_m2)


@dataclass(frozen=True)
class _Now:
    """The lightest point so far and what the moves start from."""

    x: Point
    a: Assessment
    d: Design
    kg: float


def _moved(axes: tuple[Axis, ...], now: _Now, move: "Move", reach: float, brief: Brief) -> Point:
    """now.x with the move done `reach` of the way to its limit, inside every axis' window."""
    area = 1.0 - reach * (1.0 - _least_area(now.a, brief)) if move.wing else 1.0
    speed = 1.0 - reach * move.slower
    cells = 1.0 - reach * (1.0 - _battery_share(now.a) * speed)
    out = list(now.x)
    for k, axis in enumerate(axes):
        value = now.x[k] + (axis.genes[0].start if axis.genes else 0.0)
        if axis.kind == BATTERY:
            value *= cells
        elif axis.kind == CRUISE:
            value *= speed
        elif axis.name == AREA_AXIS:
            value *= area
        elif axis.name == ASPECT_AXIS and move.wing and area < 1.0:
            value = min(value, _aspect(now.d) * area**move.aspect)
        else:
            continue
        value -= axis.genes[0].start if axis.genes else 0.0
        out[k] = float(np.clip(value, axis.lo, axis.hi))
    return tuple(out)


@dataclass(frozen=True)
class Move:
    """One way to lose weight: a smaller wing (its aspect ratio times the area share to a power),
    always with the battery that is left over, or a slower cruise that needs less battery."""

    wing: bool = False
    aspect: float = 0.0
    slower: float = 0.0


MOVES = (
    Move(wing=True, aspect=1.0),  # a shorter wing of the same chord
    Move(wing=True),  # the same shape, smaller
    Move(),  # only the battery
    Move(wing=True, aspect=-1.0),  # a narrower wing of the same span
    Move(slower=0.1),
)


def lighter_search(
    axes: tuple[Axis, ...],
    x0: Point,
    evaluate: Evaluate,
    brief: Brief,
    budget: int,
) -> Lighter | None:
    """Take weight off x0 (it passes) until no move helps or `budget` evaluations are spent, the
    one of x0 included. Each move first goes the whole way to what the checks allow; one that does
    not help goes half as far the next time, down to refine_lighter_step_min of the way. None when
    there is no room for a try, or x0 does not pass."""
    if budget < 2:
        return None
    a0, d0 = evaluate(x0)
    if d0 is None or not repaired(a0):
        return None
    now, used, tried = _Now(x0, a0, d0, weight_kg(a0)), 1, {x0}
    must, before = _passed(a0), now.kg
    reach = dict.fromkeys(MOVES, 1.0)
    gain, least = number("refine_lighter_gain"), number("refine_lighter_step_min")
    while live := [m for m, r in reach.items() if r >= least]:
        for move in live:
            if used >= budget:
                return Lighter(now.x, now.a, now.d, before, now.kg, used)
            cand = _moved(axes, now, move, reach[move], brief)
            better = None
            if cand not in tried:
                tried.add(cand)
                used += 1
                a, d = evaluate(cand)
                if d is not None and repaired(a) and must <= _passed(a):
                    better = _Now(cand, a, d, weight_kg(a))
            if better is not None and better.kg < now.kg * (1.0 - gain):
                now = better
            else:
                reach[move] /= 2.0
    return Lighter(now.x, now.a, now.d, before, now.kg, used)
