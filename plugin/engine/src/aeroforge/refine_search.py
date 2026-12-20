"""P3 refine: the coordinate search and the status of a refined finalist (plan2.md P3).

Pure: the caller hands in `evaluate`, so the search is tested without a decode. Moves are tried
axis by axis (compass search): a move that raises the objective is kept and repeated, an axis with
no improving direction is left, a pass with no improvement halves the step. The box-layout choice
is a last resort, tried only when no continuous axis improved. Every evaluation is cached, so a
point reached twice costs one decode."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import numpy as np

from aeroforge.constants import constant, number
from aeroforge.refine_space import CHOICE, Axis, distance

ALREADY_PASSES = "ALREADY PASSES"
REPAIRED, LOOK_ADJUSTED = "REPAIRED", "REPAIRED (LOOK ADJUSTED)"
PARTIAL, CANNOT_REPAIR = "PARTIAL", "CANNOT REPAIR"
REPAIRED_STATUSES = (ALREADY_PASSES, REPAIRED, LOOK_ADJUSTED)  # every required check passes
GAIN_EPS = 1e-9  # an objective gain below this is no improvement
PASS_BONUS = 1.0  # a point that passes every required check outranks any that does not

Point = tuple[float, ...]


@dataclass(frozen=True)
class Assessment:
    """The required checks of one point: margin by check id (empty when it did not evaluate)."""

    margins: dict[str, float]
    ok: bool = True
    reason: str | None = None
    report: object | None = field(default=None, compare=False, repr=False)  # the CheckReport

    @property
    def failed(self) -> tuple[str, ...]:
        """Required checks that fail, in check order."""
        return tuple(k for k, m in self.margins.items() if m < 0.0)

    @property
    def worst(self) -> float:
        """Smallest required margin (-inf when the point did not evaluate)."""
        return min(self.margins.values()) if self.ok and self.margins else -np.inf

    @property
    def shortfall(self) -> float:
        """Sum of the failing required margins, as a positive number (0 when none fails)."""
        return float(sum(-m for m in self.margins.values() if m < 0.0))

    @property
    def blocking(self) -> str | None:
        """The failing check with the worst margin (the evaluation reason when it failed)."""
        if not self.ok:
            return f"evaluation: {self.reason}"
        return min(self.failed, key=lambda k: self.margins[k]) if self.failed else None


Evaluate = Callable[[Point], Assessment]


def required_checks(bar: Iterable[str]) -> frozenset[str]:
    """Checks refine must see pass: the run's passable bar and refine_required_checks."""
    named = constant("constants", "refine_required_checks")
    return frozenset(bar) | frozenset(str(c) for c in named)  # type: ignore[attr-defined]


def objective(axes: tuple[Axis, ...], x: Point, a: Assessment) -> float:
    """What the search maximises: for a point that fails, minus its total shortfall (the sum of
    its failing required margins: every failing check counts, so fixing one while another stays
    stuck still gains); for one that passes every required check, PASS_BONUS (so any pass
    outranks any failure). Both minus refine_distance_weight x the distance moved, which keeps a
    repair near the original. -inf for a point that did not evaluate."""
    if not a.ok:
        return -np.inf
    reach = -a.shortfall if a.failed else PASS_BONUS
    return reach - number("refine_distance_weight") * distance(axes, x)


def repaired(a: Assessment) -> bool:
    """True when every required check passes."""
    return a.ok and not a.failed


@dataclass(frozen=True)
class SearchOutcome:
    """Best point a search found, its assessment, and what it spent."""

    x: Point
    assessment: Assessment
    decodes: int
    failed_evals: int
    out_of_time: bool = False  # the caller's stop() ended the search


class _Search:
    """State of one coordinate search: the best point, the evaluation cache and the budget."""

    def __init__(
        self,
        axes: tuple[Axis, ...],
        x0: Point,
        a0: Assessment,
        evaluate: Evaluate,
        budget: int,
        stop: Callable[[], bool] | None = None,
    ) -> None:
        self.axes, self.evaluate, self.budget, self.stop = axes, evaluate, budget, stop
        self.cache: dict[Point, Assessment] = {x0: a0}
        self.x, self.a = x0, a0
        self.score = objective(axes, x0, a0)
        self.decodes = self.failed_evals = self.since_gain = 0

    def spent(self) -> bool:
        """True when no further evaluation is allowed: the budget is used, the last
        refine_patience evaluations gained nothing, or the caller's stop() says time is up."""
        return (
            self.decodes >= self.budget
            or self.since_gain >= number("refine_patience")
            or self.out_of_time()
        )

    def out_of_time(self) -> bool:
        return self.stop is not None and self.stop()

    def try_point(self, x: Point) -> bool | None:
        """Evaluate x (cached) and keep it when its objective beats the best: True kept, False
        not better, None when the budget is spent and x was never evaluated."""
        if x not in self.cache:
            if self.spent():
                return None
            self.cache[x] = self.evaluate(x)
            self.decodes += 1
            self.since_gain += 1
            self.failed_evals += 0 if self.cache[x].ok else 1
        score = objective(self.axes, x, self.cache[x])
        if score <= self.score + GAIN_EPS:
            return False
        self.x, self.a, self.score = x, self.cache[x], score
        self.since_gain = 0
        return True

    def moved(self, k: int, delta: float) -> Point:
        """The best point with axis k moved by delta, clipped to the axis' window."""
        a = self.axes[k]
        v = float(np.clip(self.x[k] + delta, a.lo, a.hi))
        return (*self.x[:k], v, *self.x[k + 1 :])


def _line(s: _Search, k: int, sign: int, step: float) -> bool:
    """Move axis k in one direction while the objective keeps improving; True when it moved."""
    moved = False
    while not repaired(s.a):
        cand = s.moved(k, sign * step * s.axes[k].width)
        if cand == s.x or not s.try_point(cand):
            return moved
        moved = True
    return moved


def _axis_pass(s: _Search, k: int, prefer: list[int], step: float) -> bool:
    """Try axis k in its preferred direction, then the other; True when either improved."""
    for sign in (prefer[k], -prefer[k]):
        if _line(s, k, sign, step):
            prefer[k] = sign
            return True
    return False


def _choice_pass(s: _Search) -> bool:
    """Try every other label of each choice axis (a last resort); True when one improved."""
    for k, axis in enumerate(s.axes):
        if axis.kind != CHOICE:
            continue
        for label in range(len(axis.labels)):
            cand = (*s.x[:k], float(label), *s.x[k + 1 :])
            if cand != s.x and s.try_point(cand):
                return True
    return False


def coordinate_search(
    axes: tuple[Axis, ...],
    x0: Point,
    a0: Assessment,
    evaluate: Evaluate,
    budget: int,
    stop: Callable[[], bool] | None = None,
    seeds: Iterable[Point] = (),
) -> SearchOutcome:
    """Search from x0 (already assessed as a0) for a point where every required check passes,
    spending at most `budget` evaluations. `seeds` are points tried first (they count against the
    budget). Stops on a repair, an exhausted budget, refine_patience evaluations in a row without
    a gain, a step under refine_step_min_frac, or stop() (checked before every evaluation)
    returning True."""
    s = _Search(axes, x0, a0, evaluate, budget, stop)
    for seed in seeds:
        if not repaired(s.a):
            s.try_point(seed)
    step, prefer = number("refine_step_frac"), [a.prefer for a in axes]
    while not repaired(s.a) and not s.spent() and step >= number("refine_step_min_frac"):
        gained = False
        for k, axis in enumerate(axes):
            if axis.kind != CHOICE and not repaired(s.a):
                gained = _axis_pass(s, k, prefer, step) or gained
        if not gained and not repaired(s.a):
            gained = _choice_pass(s)
        step *= 1.0 if gained else number("refine_step_shrink")
    return SearchOutcome(s.x, s.a, s.decodes, s.failed_evals, s.out_of_time())


def status_of(before: Assessment, after: Assessment, shape_moved: bool) -> str:
    """Status of a finalist: ALREADY PASSES (nothing to repair), REPAIRED or REPAIRED (LOOK
    ADJUSTED) when every required check passes, PARTIAL when fewer fail than before, else
    CANNOT REPAIR."""
    if before.ok and not before.failed:
        return ALREADY_PASSES
    if after.ok and not after.failed:
        return LOOK_ADJUSTED if shape_moved else REPAIRED
    if after.ok and before.ok and len(after.failed) < len(before.failed):
        return PARTIAL
    return CANNOT_REPAIR
