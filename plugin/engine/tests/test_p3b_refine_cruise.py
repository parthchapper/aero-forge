"""P3b: the wing-shrink step of refine, on a stand-in evaluation (no decode)."""

from types import SimpleNamespace

import pytest

from aeroforge.constants import number
from aeroforge.models import Brief
from aeroforge.refine_cruise import AREA_AXIS, Cruise, cruise_search, shrink_seeds
from aeroforge.refine_search import Assessment
from aeroforge.refine_space import CRUISE, GENES, Axis

REQ = SimpleNamespace(finished_kg=None, lifting_area_min_m2=0.3)
SCALE, AREA, SPEED, STALL, BEST = 2.7, 0.81, 18.0, 6.5, 0.4
AXES = (
    Axis("cruise_speed_ms", CRUISE, 0.8, 1.2, 1.0),
    Axis(AREA_AXIS, GENES, -1.7, 0.3, 0.0),
)


def _cruise(x: tuple[float, ...]) -> Cruise:
    """CL falls with area and speed squared; stall speed rises as the wing shrinks."""
    area, speed = 0.3 * (SCALE + x[1]), SPEED * x[0]
    cl = 0.12 * AREA / area * (SPEED / speed) ** 2
    return Cruise(area, speed, 2.0, 8.0, cl, BEST, STALL * (AREA / area) ** 0.5)


def _measure(stall_max: float):  # noqa: ANN202
    def run(x: tuple[float, ...]) -> tuple[Assessment, Cruise]:
        c = _cruise(x)
        return Assessment({"stall": stall_max - c.stall_ms}), c

    return run


def _search(brief: Brief, measure: object) -> tuple:
    x0 = (1.0, 0.0)
    a0, c0 = measure(x0)  # type: ignore[operator]
    return cruise_search(AXES, x0, a0, c0, measure, brief, REQ, lambda x: SCALE + x[1])


def test_the_tolerance_defaults_to_a_fifth(sample_brief: Brief) -> None:
    assert sample_brief.cruise_speed_tolerance == 0.2


def test_it_shrinks_and_slows_toward_the_target_without_breaking_a_check(
    sample_brief: Brief,
) -> None:
    brief = sample_brief.model_copy(update={"stall_max_ms": 10.0, "launch": "hand"})
    x, a, c, used = _search(brief, _measure(10.0))
    start = _cruise((1.0, 0.0))
    assert c.share > 2 * start.share and c.area_m2 < AREA and c.speed_ms < SPEED
    assert not a.failed and 0.8 <= x[0] <= 1.2
    assert 0 < used <= number("refine_cruise_decodes")


def test_a_second_search_from_the_result_spends_nothing(sample_brief: Brief) -> None:
    brief = sample_brief.model_copy(update={"stall_max_ms": 10.0, "launch": "hand"})
    measure = _measure(10.0)
    x, a, c, used = _search(brief, measure)
    assert used > 0
    again = cruise_search(AXES, x, a, c, measure, brief, REQ, lambda p: SCALE + p[1])
    assert again[0] == x and again[3] == 0


def test_a_move_that_fails_a_check_is_never_kept(sample_brief: Brief) -> None:
    def measure(x: tuple[float, ...]) -> tuple[Assessment, Cruise]:
        margin = 0.0 if x == (1.0, 0.0) else -1.0
        return Assessment({"static": margin}), _cruise(x)

    x, _, c, used = _search(sample_brief, measure)
    assert x == (1.0, 0.0) and c == _cruise(x) and used <= number("refine_cruise_decodes")


def test_a_refused_tunnel_moves_nothing(sample_brief: Brief) -> None:
    def measure(x: tuple[float, ...]) -> tuple[Assessment, Cruise]:
        c = _cruise(x)
        return Assessment({"stall": 1.0}), Cruise(
            *(c.area_m2, c.speed_ms), 2.0, 8.0, c.cl, None, 6.5
        )

    x, _, c, used = _search(sample_brief, measure)
    assert x == (1.0, 0.0) and used == 0 and c.share == pytest.approx(0.0)


def test_the_repair_search_gets_two_shrink_seeds_aimed_at_the_target(sample_brief: Brief) -> None:
    c0 = _cruise((1.0, 0.0))
    seeds = shrink_seeds(AXES, (1.0, 0.0), c0, sample_brief, REQ, lambda x: SCALE + x[1])
    assert len(seeds) == 2 and all(s[0] <= 1.0 and s[1] < 0.0 for s in seeds)
    assert seeds[0][1] < seeds[1][1]  # the full move goes further than the half move


def test_no_seeds_without_a_best_cl(sample_brief: Brief) -> None:
    c = _cruise((1.0, 0.0))
    none = Cruise(c.area_m2, c.speed_ms, c.mass_kg, c.l_over_d, c.cl, None, c.stall_ms)
    assert shrink_seeds(AXES, (1.0, 0.0), none, sample_brief, REQ, lambda x: SCALE + x[1]) == ()
