"""T3: once a finalist passes, refine takes off the weight it does not need (stand-in drones)."""

from types import SimpleNamespace

import numpy as np
import pytest

from aeroforge import refine_cli
from aeroforge.constants import number
from aeroforge.models import Brief
from aeroforge.refine_lighter import AREA_AXIS, ASPECT_AXIS, Lighter, lighter_search
from aeroforge.refine_search import Assessment, Point, SearchOutcome, repaired
from aeroforge.refine_space import BATTERY, CRUISE, GENES, Axis, GeneRef

SCALE, ASPECT = 2.0, 12.0
AXES = (
    Axis("battery_wh", BATTERY, 0.5, 1.5, 1.0),
    Axis("cruise_speed_ms", CRUISE, 0.8, 1.2, 1.0),
    Axis(AREA_AXIS, GENES, -1.5, 0.5, 0.0, (GeneRef(AREA_AXIS, 0, 0.5, 2.5, 0.75),)),
    Axis(ASPECT_AXIS, GENES, -8.0, 8.0, 0.0, (GeneRef(ASPECT_AXIS, 1, 4.0, 20.0, 0.5),)),
)
X0: Point = (1.0, 1.0, 0.0, 0.0)


def _wing(area_m2: float, aspect: float) -> SimpleNamespace:
    half = (area_m2 * aspect) ** 0.5 / 2
    ends = (SimpleNamespace(le_m=(0.0, 0.0, 0.0)), SimpleNamespace(le_m=(0.0, half, 0.0)))
    return SimpleNamespace(
        surfaces=[SimpleNamespace(sections=ends, n_structural=2, area_m2=area_m2)]
    )


class World:
    """A drone whose weight is its wing and battery; it needs some of each."""

    def __init__(self, area_need: float = 0.5, aspect_max: float = 99.0) -> None:
        self.area_need, self.aspect_max = area_need, aspect_max
        self.seen: list[Point] = []

    def __call__(self, x: Point) -> tuple[Assessment, SimpleNamespace]:
        self.seen.append(x)
        area, aspect, wh = (SCALE + x[2]) / SCALE, ASPECT + x[3], 100.0 * x[0]
        need_wh = 60.0 * x[1]
        stall = 10.0 * (self.area_need / area) ** 0.5
        margins = {
            "stall": 1.0 - stall / 10.0,
            "energy": wh / need_wh - 1.0,
            "structure": self.aspect_max * area / aspect - 1.0,
        }
        share = number("battery_usable_frac") * 3600.0
        rows = {
            "mass": {"component_sum_kg": 1.0 + area + wh / 100.0},
            "stall": {"stall_speed_ms": stall},
            "energy": {"energy_need_j": need_wh * share, "battery_wh": wh},
            "structure": {},
            "efficiency": {},  # only reported: passes while the wing is slender
        }
        passed = {k: margins.get(k, aspect - 6.0) >= 0.0 for k in rows}
        checks = [SimpleNamespace(id=k, detail=d, passed=passed[k]) for k, d in rows.items()]
        report = SimpleNamespace(checks=checks)
        return Assessment(margins, report=report), _wing(area, aspect)


@pytest.fixture()
def brief(sample_brief: Brief) -> Brief:
    return sample_brief.model_copy(update={"stall_max_ms": 10.0, "launch": "catapult"})


def _search(brief: Brief, world: World, budget: int = 30) -> Lighter | None:
    return lighter_search(AXES, X0, world, brief, budget)  # type: ignore[arg-type]


def test_it_takes_off_wing_and_battery_and_every_check_still_passes(brief: Brief) -> None:
    out = _search(brief, World())
    assert out is not None and out.kg < 0.75 * out.kg_before
    assert repaired(out.assessment)
    assert out.kg == pytest.approx(World()(out.x)[0].report.checks[0].detail["component_sum_kg"])  # type: ignore[union-attr]
    assert all(a.lo <= v <= a.hi for a, v in zip(AXES, out.x, strict=True))


def test_a_check_that_passed_before_still_passes_the_reported_ones_too(brief: Brief) -> None:
    out = _search(brief, World(aspect_max=14.0))
    assert out is not None and out.kg < out.kg_before
    assert all(c.passed for c in out.assessment.report.checks)  # type: ignore[union-attr]


def test_it_never_spends_more_than_its_budget(brief: Brief) -> None:
    for budget in (2, 5, 30):
        world = World()
        out = _search(brief, world, budget)
        assert out is not None and out.decodes == len(world.seen) <= budget
        assert len(set(world.seen)) == len(world.seen)
    world = World()
    assert _search(brief, world, 1) is None and not world.seen


def test_a_drone_that_does_not_pass_or_has_nothing_to_lose_stays(brief: Brief) -> None:
    world = World(area_need=1.2)
    assert _search(brief, world) is None and len(world.seen) == 1
    tight = World(area_need=0.99, aspect_max=12.0)
    out = _search(brief, tight)
    assert out is not None and out.x[2:] == X0[2:]


@pytest.mark.parametrize("finished_kg", [None, 1.5])
def test_only_a_drone_designed_for_its_real_weight_is_made_lighter(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, finished_kg: float | None
) -> None:
    first = World()(X0)[0]
    asked: list[int] = []

    def lighter(axes: object, x: Point, look: object, b: Brief, budget: int) -> None:
        asked.append(budget)

    monkeypatch.setattr(refine_cli, "lighter_search", lighter)
    monkeypatch.setattr(refine_cli, "_designer", lambda *a: None)
    monkeypatch.setattr(refine_cli, "_row", lambda *a: {"status": "OK"})
    req = SimpleNamespace(finished_kg=finished_kg)
    out = SearchOutcome(X0, first, 0, 0)
    row = refine_cli._finish(np.zeros(2), brief, req, AXES, first, out, 45, (), None, (0, 50))  # type: ignore[arg-type]
    assert asked == ([] if finished_kg is None else [5])  # what the repair left of the 50
    assert "lighter" not in row
