"""`--minutes M` (plan 4 T3): the search budget and refine evaluations that fit a time.

Refine takes most of a run, so its evaluations per finalist go down first, then the search budget.
Refining fewer finalists would save nothing: they run side by side."""

from dataclasses import dataclass
from pathlib import Path

from aeroforge.constants import number
from aeroforge.errors import InputError
from aeroforge.refine_limits import YAML_LIMITS, RefineLimits
from aeroforge.timings import stage_seconds

RUN_STAGES = ("verify", "tunnel", "build", "render")  # what team-run does besides search and refine


class TooShortError(InputError):
    """The time asked for is shorter than the shortest run."""

    def __init__(self, minutes: float, shortest: int) -> None:
        super().__init__(f"{minutes:g} minutes is too short; the shortest run takes {shortest}")
        self.shortest, self.fix = shortest, f"use --minutes {shortest} or more, or fewer types"


@dataclass(frozen=True)
class Numbers:
    """What one type's design run may spend. None = the brief's budget / the yaml limits."""

    budget: int | None = None
    evaluations: int | None = None  # refine, per finalist (sizes and shape together)

    @property
    def share(self) -> float:
        """Refine evaluations as a share of the full number."""
        return 1.0 if self.evaluations is None else self.evaluations / full_evaluations()

    def limits(self) -> RefineLimits:
        """The refine limits: the size, shape and cruise parts go down together."""
        if self.evaluations is None:
            return YAML_LIMITS
        size, _, cruise = YAML_LIMITS.resolved()
        part = round(size * self.share)
        return RefineLimits(part, self.evaluations - part, round(cruise * self.share))


def full_evaluations() -> int:
    """Refine evaluations per finalist without --minutes (sizes and shape)."""
    size, shape, _ = YAML_LIMITS.resolved()
    return size + shape


def split(
    minutes: float, budgets: list[int], history_dir: Path, whole: bool = False
) -> list[Numbers]:
    """The numbers of each type (its normal search budget in `budgets`) that fit `minutes` in
    total; `whole`: with the critic, the full build and the report too. TooShortError names the
    shortest time that works."""
    per_eval, rest, _ = stage_seconds(history_dir)
    stages = [s for s in rest if s != "refine"] if whole else RUN_STAGES
    fixed = sum(rest[s] for s in stages) * len(budgets)
    refine = rest["refine"] * len(budgets) / full_evaluations()
    top, low = full_evaluations(), int(number("minutes_refine_floor"))
    floors = [min(b, int(number("minutes_search_floor"))) for b in budgets]
    have = minutes * 60.0 / number("minutes_margin")
    least = fixed + refine * low + per_eval * sum(floors)
    if have < least:
        raise TooShortError(minutes, int(least * number("minutes_margin") // 60) + 1)
    evaluations = min(top, max(low, int((have - fixed - per_eval * sum(budgets)) / refine)))
    left = have - fixed - refine * evaluations - per_eval * sum(floors)
    room = per_eval * (sum(budgets) - sum(floors))
    part = 1.0 if room <= 0.0 else min(1.0, left / room)
    return [
        Numbers(floor + int(part * (b - floor)), evaluations)
        for b, floor in zip(budgets, floors, strict=True)
    ]


def numbers_for_one(folder: Path, minutes: float, history_dir: Path) -> Numbers:
    """`search --minutes M` and `refine --minutes M` of one drone: M covers its whole run. Both
    commands work out the same numbers."""
    from aeroforge.brief import load_brief
    from aeroforge.resolve import resolve_controls

    b = load_brief(folder / "brief.yaml")
    return split(minutes, [int(resolve_controls(b).knobs.budget)], history_dir, whole=True)[0]


def with_evaluations(evaluations: int | None) -> RefineLimits:
    """The refine limits for a number of evaluations per finalist (None: as usual)."""
    return Numbers(evaluations=evaluations).limits()
