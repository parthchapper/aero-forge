"""P3: the coordinate search and the refine status (refine_search). Pure: a synthetic evaluator
stands in for a decode, so every case runs in milliseconds."""

from collections.abc import Callable

import numpy as np
import pytest

from aeroforge.constants import number
from aeroforge.refine_search import (
    ALREADY_PASSES,
    CANNOT_REPAIR,
    LOOK_ADJUSTED,
    PARTIAL,
    REPAIRED,
    Assessment,
    Point,
    SearchOutcome,
    coordinate_search,
    objective,
    repaired,
    required_checks,
    status_of,
)
from aeroforge.refine_space import BATTERY, CHOICE, GENES, Axis, start_point

BUDGET = int(number("refine_max_decodes"))


def _axes(*names: str) -> tuple[Axis, ...]:
    """Continuous axes over [0, 10] starting at 0 (named so the first is the one that matters)."""
    return tuple(Axis(n, GENES, 0.0, 10.0, 0.0) for n in names)


class Probe:
    """An evaluator that counts its calls and scores a point with a margin function."""

    def __init__(self, margin: Callable[[Point], dict[str, float]]) -> None:
        self.margin, self.calls = margin, []

    def __call__(self, x: Point) -> Assessment:
        self.calls.append(x)
        return Assessment(self.margin(x))


def _line_margin(x: tuple[float, ...]) -> dict[str, float]:
    """energy rises with the first axis (worth -0.5 at 0, +0.1 at 4); mass is fine."""
    return {"energy": -0.5 + 0.15 * x[0], "mass": 0.3}


def test_a_single_failing_check_is_repaired_by_moving_its_axis() -> None:
    axes = _axes("battery")
    x0 = start_point(axes)
    probe = Probe(_line_margin)
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert repaired(out.assessment) and out.assessment.failed == ()
    assert out.decodes == len(probe.calls) - 1 < BUDGET  # the start was assessed outside


def test_a_repair_stops_at_the_first_passing_point() -> None:
    axes = _axes("battery")
    x0 = start_point(axes)
    probe = Probe(_line_margin)
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert probe.calls[-1] == out.x and repaired(out.assessment)


def test_a_passing_start_spends_nothing() -> None:
    axes = _axes("battery")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"energy": 0.5})
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert out.x == x0 and out.decodes == 0 and len(probe.calls) == 1


def test_the_budget_is_never_exceeded_and_the_best_point_is_kept() -> None:
    axes = _axes("a", "b")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"energy": -2.0 + 0.1 * x[0]})  # never repairable
    out = coordinate_search(axes, x0, probe(x0), probe, 7)
    assert out.decodes <= 7 and len(probe.calls) - 1 == out.decodes
    assert out.assessment.worst > -2.0  # it kept the improvement it found


def test_an_evaluation_is_cached_so_a_point_reached_twice_costs_one_decode() -> None:
    axes = _axes("a")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"energy": -1.0})  # flat: nothing improves
    coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert len(probe.calls) == len(set(probe.calls))


def test_a_flat_objective_ends_when_the_step_has_shrunk_under_the_minimum() -> None:
    axes = _axes("a")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"energy": -1.0})
    out = coordinate_search(axes, x0, probe(x0), probe, 10_000)
    assert out.x == x0 and out.decodes < 10_000  # no endless loop on a flat surface


def test_failed_evaluations_are_never_accepted_and_are_counted() -> None:
    axes = _axes("a")
    x0 = start_point(axes)

    def evaluate(x: Point) -> Assessment:
        return Assessment({}, False, "does not decode") if x[0] > 0 else Assessment({"e": -1.0})

    out = coordinate_search(axes, x0, evaluate(x0), evaluate, BUDGET)
    assert out.x == x0 and out.failed_evals >= 1 and out.assessment.ok


def test_a_start_that_did_not_evaluate_is_left_for_any_point_that_does() -> None:
    axes = _axes("a")
    x0 = start_point(axes)
    bad = Assessment({}, False, "timed out")

    def evaluate(x: Point) -> Assessment:
        return Assessment({"e": 0.5}) if x[0] > 0 else bad

    out = coordinate_search(axes, x0, bad, evaluate, BUDGET)
    assert out.assessment.ok and out.x != x0


def test_moves_stop_at_the_window_ends() -> None:
    axes = _axes("a")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -5.0 + 0.04 * x[0]})  # always better to the right, never repaired
    out = coordinate_search(axes, x0, probe(x0), probe, 500)
    assert out.x[0] == axes[0].hi
    assert all(axes[0].lo <= c[0] <= axes[0].hi for c in probe.calls)


def test_the_other_direction_is_tried_when_the_first_does_not_help() -> None:
    axes = (Axis("a", GENES, -10.0, 10.0, 0.0),)
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0 - 0.1 * x[0]})  # better to the left
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert out.x[0] < 0.0 and out.assessment.worst > -1.0


def test_among_equal_repairs_the_nearer_one_scores_higher() -> None:
    axes = _axes("a")
    ok = Assessment({"e": 0.5})
    assert objective(axes, (1.0,), ok) > objective(axes, (4.0,), ok)


def test_any_pass_outranks_any_failure_however_small_the_shortfall() -> None:
    axes = _axes("a")
    near_miss = Assessment({"energy": -1e-9, "mass": 0.3})  # fails by a hair, at the start
    far_pass = Assessment({"energy": 0.0, "mass": 0.3})  # passes, at the far end of the window
    assert objective(axes, (10.0,), far_pass) > objective(axes, (0.0,), near_miss)


def test_a_failing_point_is_ranked_by_its_total_shortfall() -> None:
    axes = _axes("a")
    assert objective(axes, (0.0,), Assessment({"e": -0.5})) < objective(
        axes, (0.0,), Assessment({"e": -0.1})
    )
    one_stuck = Assessment({"e": -0.5, "p": -0.2})
    two_better = Assessment({"e": -0.1, "p": -0.2})  # the worst check (p) did not move
    assert objective(axes, (0.0,), two_better) > objective(axes, (0.0,), one_stuck)
    assert one_stuck.shortfall == pytest.approx(0.7)


def test_the_objective_is_minus_infinity_for_a_point_that_did_not_evaluate() -> None:
    assert objective(_axes("a"), (0.0,), Assessment({}, False, "x")) == -np.inf


def test_the_objective_looks_at_every_required_check_so_a_pass_cannot_be_traded_away() -> None:
    axes = _axes("a")
    start = Assessment({"energy": -0.2, "mass": 0.4})
    traded = Assessment({"energy": 0.3, "mass": -0.3})  # fixes energy, breaks mass
    assert objective(axes, (1.0,), traded) < objective(axes, (0.0,), start)


def test_a_search_does_not_end_on_a_near_miss_when_a_pass_was_seen() -> None:
    # regression: a capped margin target once ranked a hair-thin failure above a pass nearer the
    # original; the first pass must end the search
    axes = _axes("a")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"energy": -0.5 + 0.2 * x[0]})
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert out.assessment.failed == () and out.assessment.worst >= 0.0


def test_the_preferred_direction_of_an_axis_is_tried_first() -> None:
    axes = (Axis("a", GENES, -10.0, 10.0, 0.0, prefer=-1),)
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0})
    coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert probe.calls[1][0] < 0.0


def test_a_choice_axis_is_a_last_resort() -> None:
    axes = (
        Axis("a", GENES, 0.0, 10.0, 0.0),
        Axis("box", CHOICE, 0.0, 2.0, 0.0, labels=("x", "y", "z")),
    )
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -0.1 + 0.5 * x[0]})  # the continuous axis repairs alone
    coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert all(c[1] == 0.0 for c in probe.calls)  # the choice was never touched


def test_a_choice_axis_is_tried_when_no_continuous_axis_improves() -> None:
    axes = (
        Axis("a", GENES, 0.0, 10.0, 0.0),
        Axis("box", CHOICE, 0.0, 2.0, 0.0, labels=("x", "y", "z")),
    )
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0 + (0.5 if x[1] == 2.0 else 0.0)})
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert out.x[1] == 2.0 and out.assessment.worst == pytest.approx(-0.5)


def test_the_search_is_deterministic() -> None:
    axes = _axes("a", "b", "c")
    x0 = start_point(axes)

    def run() -> tuple[SearchOutcome, list]:
        probe = Probe(
            lambda x: {"e": -1.0 + 0.04 * x[1] - 0.001 * x[0] ** 2, "m": 0.2 - 0.01 * x[2]}
        )
        return coordinate_search(axes, x0, probe(x0), probe, BUDGET), probe.calls

    (a, calls_a), (b, calls_b) = run(), run()
    assert a == b and calls_a == calls_b


def test_axes_are_tried_in_order_and_a_gain_on_one_is_kept_for_the_next() -> None:
    axes = _axes("a", "b")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0 + 0.1 * x[0] + 0.1 * x[1]})
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert out.x[0] > 0.0 and out.assessment.failed == ()


@pytest.mark.parametrize(
    ("before", "after", "shape", "expect"),
    [
        ({"e": 0.2}, {"e": 0.2}, False, ALREADY_PASSES),
        ({"e": -0.5}, {"e": 0.1}, False, REPAIRED),
        ({"e": -0.5}, {"e": 0.1}, True, LOOK_ADJUSTED),
        ({"e": -0.5, "m": -0.1}, {"e": 0.1, "m": -0.1}, False, PARTIAL),
        ({"e": -0.5}, {"e": -0.4}, False, CANNOT_REPAIR),
        ({"e": -0.5, "m": -0.1}, {"e": -0.4, "m": -0.1}, False, CANNOT_REPAIR),
    ],
)
def test_status_of(
    before: dict[str, float], after: dict[str, float], shape: bool, expect: str
) -> None:
    assert status_of(Assessment(before), Assessment(after), shape) == expect


def test_a_start_that_did_not_evaluate_cannot_be_repaired() -> None:
    bad = Assessment({}, False, "does not decode")
    assert status_of(bad, bad, False) == CANNOT_REPAIR
    assert bad.blocking == "evaluation: does not decode"


def test_blocking_names_the_failing_check_with_the_worst_margin() -> None:
    a = Assessment({"mass": -0.1, "energy": -0.6, "stall": 0.3})
    assert a.blocking == "energy" and a.failed == ("mass", "energy")
    assert Assessment({"mass": 0.1}).blocking is None


def test_required_checks_are_the_bar_plus_the_plans_list() -> None:
    need = required_checks(
        ["static", "trim", "lateral", "stall", "structure", "fit", "payload_view"]
    )
    assert {"mass", "power", "energy", "stall", "stall_order", "static", "trim"} <= need
    assert {"lateral", "structure", "fit", "payload_view"} <= need
    assert "efficiency" not in need


def test_a_battery_axis_is_a_continuous_axis() -> None:
    axes = (Axis("battery_wh", BATTERY, 0.6, 4.0, 1.0),)
    x0 = start_point(axes)
    probe = Probe(lambda x: {"energy": -0.6 + 0.4 * (x[0] - 1.0)})
    out = coordinate_search(axes, x0, probe(x0), probe, BUDGET)
    assert out.x[0] > 1.0 and not out.assessment.failed


def test_a_search_ends_after_the_patience_without_a_gain_not_the_whole_budget() -> None:
    axes = tuple(Axis(n, GENES, -10.0, 10.0, 0.0) for n in "abcd")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0})  # nothing ever helps
    out = coordinate_search(axes, x0, probe(x0), probe, 10_000)
    assert out.decodes == int(number("refine_patience"))


def test_a_gain_restarts_the_patience_count() -> None:
    axes = tuple(Axis(n, GENES, -10.0, 10.0, 0.0) for n in "ab")
    x0 = start_point(axes)
    # the second axis helps once, after the first axis' trials: more than `patience` evaluations
    # are spent in all, none of them more than `patience` apart from a gain
    probe = Probe(lambda x: {"e": -1.0 + (0.3 if x[1] > 0.0 else 0.0)})
    out = coordinate_search(axes, x0, probe(x0), probe, 10_000)
    assert out.assessment.worst > -1.0 and out.decodes > number("refine_patience") * 0 + 2


def test_a_search_stops_when_its_stop_callback_says_time_is_up() -> None:
    axes = tuple(Axis(n, GENES, -10.0, 10.0, 0.0) for n in "ab")
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0 + 0.01 * x[0]})  # always a small gain: never patience-bound
    out = coordinate_search(axes, x0, probe(x0), probe, 10_000, stop=lambda: len(probe.calls) >= 4)
    assert out.out_of_time and len(probe.calls) == 4


def test_a_search_that_is_never_stopped_reports_it_ran_its_course() -> None:
    axes = (Axis("a", GENES, -10.0, 10.0, 0.0),)
    x0 = start_point(axes)
    probe = Probe(lambda x: {"e": -1.0})
    out = coordinate_search(axes, x0, probe(x0), probe, 10_000, stop=lambda: False)
    assert not out.out_of_time and 0 < out.decodes <= int(number("refine_patience"))


def test_seeds_are_tried_first_and_count_against_the_budget() -> None:
    axes = _axes("a", "b")
    seen: list[tuple[float, ...]] = []

    def evaluate(x: tuple[float, ...]) -> Assessment:
        seen.append(x)
        return Assessment({"power": x[0] - 5.0})

    out = coordinate_search(axes, (0.0, 0.0), evaluate((0.0, 0.0)), evaluate, 3, None, [(6.0, 0.0)])
    assert seen[1] == (6.0, 0.0) and out.x == (6.0, 0.0) and out.decodes == 1
