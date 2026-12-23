"""U6: each filter removes exactly the right designs from a fixture archive, and the funnel's
counts add up."""

from dataclasses import replace

import numpy as np
import pytest
from test_search import _report, _scored

from aeroforge.candidate import Candidate
from aeroforge.descriptor import DESC_SIZE, NAMES
from aeroforge.filters import (
    BOMB_CAP,
    EXCLUDE,
    MIN_CONVENTIONAL,
    References,
    failed_filters,
    families,
)
from aeroforge.funnel import funnel as stages_of
from aeroforge.funnel import shortfall, stage_failures, top_removers
from aeroforge.reference import reference_names
from aeroforge.resolve import Knobs, default_knobs
from aeroforge.search import Scored, SearchResult, fallback, novelty_band, qualifiers, select

D_MIN = 0.2
R = 0.5


def _pad(head: list[float]) -> list[float]:
    return [*head, *[0.0] * (DESC_SIZE - len(head))]


def _refs() -> References:
    rows = [_pad([0.0]), _pad([1.0]), _pad([0.5, 0, 0, 0, 0, 3.0])]
    return References(("conventional", "canard", "tandem"), np.array(rows))


def _design(index: int, x: float, **fields: float) -> Scored:
    """A passable, styled design at lift_x_1 = x, apart from the others (own lift_y_1 slot)."""
    d = _pad([x, 0, 0, 0, 0, 0.5 * (index % 2)])
    for name, value in fields.items():
        d[NAMES.index(name)] = value
    lo, hi = novelty_band(R)
    return _scored(0.1 * (index + 1), index, (lo + hi) / 2 * D_MIN, desc=tuple(d))


def _archive() -> list[Scored]:
    return [
        _design(0, 0.0),  # nearest conventional, on it
        _design(1, 0.35),  # nearest conventional, 0.35 + the y slot away
        _design(2, 0.7),  # nearest canard
        _design(3, 1.0),  # nearest canard, on it
        _design(4, 0.55, body_top_share=0.5),  # over the default cap
        _design(5, 0.62, surface_count=0.25, joined_count=1 / 3),  # 1 surface, one joined tip
    ]


def _picked(knobs: Knobs) -> set[int]:
    return {s.index for s in qualifiers(_archive(), D_MIN, 0.6, knobs, _refs())}


def test_without_filters_only_the_bomb_cap_removes_a_design() -> None:
    assert _picked(default_knobs(R)) == {0, 1, 2, 3, 5}


def test_bomb_cap_removes_the_designs_over_it() -> None:
    assert _picked(replace(default_knobs(R), bomb_cap=0.6)) == {0, 1, 2, 3, 4, 5}
    assert _picked(replace(default_knobs(R), bomb_cap=0.2)) == {0, 1, 2, 3, 5}


def test_exclude_layouts_removes_designs_whose_nearest_aircraft_is_in_the_family() -> None:
    got = _picked(replace(default_knobs(R), exclude_layouts=("conventional",)))
    assert {0, 1} & got == set() and {2, 3, 5} <= got
    got = _picked(replace(default_knobs(R), exclude_layouts=("canard",)))
    assert {2, 3} & got == set() and {0, 1} <= got


def test_min_conventional_distance_removes_designs_closer_than_that_many_d_min() -> None:
    got = _picked(replace(default_knobs(R), min_conventional_distance=1.0))  # 0.2
    assert 0 not in got and 1 in got
    got = _picked(replace(default_knobs(R), min_conventional_distance=3.2))  # 0.64
    assert {0, 1} & got == set() and {2, 3} <= got


def test_surfaces_allowed_keeps_only_designs_in_the_range() -> None:
    assert _picked(replace(default_knobs(R), surfaces=(1, 1))) == {5}
    both = replace(default_knobs(R), surfaces=(1, 1), tip_joins_allowed=False)
    assert _picked(both) == set()


def test_tip_joins_allowed_false_removes_a_joined_design() -> None:
    assert 5 not in _picked(replace(default_knobs(R), tip_joins_allowed=False))


def test_a_family_filter_without_references_is_refused() -> None:
    k = replace(default_knobs(R), exclude_layouts=("canard",))
    with pytest.raises(ValueError, match="reference"):
        failed_filters(np.zeros(DESC_SIZE), k, None, D_MIN)


def test_every_reference_has_a_family() -> None:
    assert set(families()) == set(reference_names())


def _two_filters() -> Knobs:
    return replace(
        default_knobs(R), exclude_layouts=("conventional",), min_conventional_distance=1.0
    )


def test_the_funnel_counts_add_up() -> None:
    k, ev = _two_filters(), _archive()
    stages = stages_of(ev, D_MIN, 0.6, k, _refs())
    fails = [stage_failures(s, D_MIN, 0.6, k, _refs()) for s in ev]
    assert sum(1 for f in fails if not f) == len(qualifiers(ev, D_MIN, 0.6, k, _refs()))
    for name, v in stages.items():
        assert v["removed"] == sum(name in f for f in fails)
        assert v["sole"] == sum(f == (name,) for f in fails) <= v["removed"]
    assert stages[BOMB_CAP]["removed"] == 1 and stages[EXCLUDE]["removed"] == 2
    assert stages[MIN_CONVENTIONAL]["removed"] == 1 and stages[EXCLUDE]["why"]


def test_a_failed_bar_check_is_a_stage_and_a_missing_report_is_evaluation() -> None:
    bad = Candidate((0.1,), tuple(_pad([0.0])), 0.9, _report({"trim": -0.2}), None, None)
    gone = Candidate((0.2,), None, 0.0, None, None, "boom")
    k = default_knobs(R)
    assert stage_failures(Scored(0, bad, 0.5, "x"), D_MIN, 0.6, k, None) == ("check:trim",)
    assert stage_failures(Scored(1, gone, 0.0, "x"), D_MIN, 0.6, k, None) == ("evaluation:error",)


def test_the_two_controls_that_removed_the_most_are_named() -> None:
    top = top_removers(stages_of(_archive(), D_MIN, 0.6, _two_filters(), _refs()))
    assert len(top) == 2 and top[0]["removed"] >= top[1]["removed"]
    assert all(t["control"] for t in top)


def test_a_short_list_says_so_plainly_with_the_two_controls() -> None:
    k, ev = _two_filters(), _archive()
    picked = tuple(select(ev, D_MIN, 0.6, k, _refs()))
    result = SearchResult(tuple(ev), picked, len(ev), True, False, D_MIN, 0.6, R, k, len(picked))
    text = shortfall(result, stages_of(ev, D_MIN, 0.6, k, _refs()))
    assert text.startswith(f"Only {len(picked)} of 10 finalists requested were delivered")
    assert "budget doubled" in text and "controls that removed the most" in text


def test_enough_finalists_give_no_shortfall_text() -> None:
    k = default_knobs(R)
    ev = [_design(i, 0.25 * i) for i in range(12)]
    picked = tuple(select(ev, D_MIN, 0.6, k, None))
    result = SearchResult(tuple(ev), picked, len(ev), False, False, D_MIN, 0.6, R, k, len(picked))
    assert len(picked) >= 10 and shortfall(result, {}) == ""


def test_the_fallback_lists_filter_breakers_last_and_never_drops_them() -> None:
    k = replace(default_knobs(R), exclude_layouts=("conventional", "canard"))
    got = fallback(_archive(), D_MIN, 0.6, k, _refs())
    assert len(got) == 6 and got[-1].index == 4  # the over-cap design sorts last


def test_a_no_report_candidate_is_counted_with_its_reason() -> None:
    k = default_knobs(R)

    def stage(reason: str) -> tuple[str, ...]:
        gone = Candidate((0.2,), tuple(_pad([0.0])), 0.0, None, None, reason)
        return stage_failures(Scored(1, gone, 0.0, "x"), D_MIN, 0.6, k, None)

    assert stage("timed out after 120 s") == ("evaluation:timeout",)
    assert stage("timed out on the wall clock after 360 s") == ("evaluation:wall_clock",)
    assert stage("genome does not decode") == ("evaluation:decode",)
    assert stage("DecodeError: nope") == ("evaluation:error",)
    assert stage("body_top_share over bomb_cap 0.45") == (BOMB_CAP,)


def test_a_bigger_bomb_gets_a_lower_objective_than_any_other_failure() -> None:
    from aeroforge.search import objective

    def bomb(over: float) -> Candidate:
        return Candidate((0.1,), tuple(_pad([0.0])), 0.0, None, None, "over", over)

    plain = Candidate((0.1,), None, 0.0, None, None, "boom")
    assert objective(bomb(0.2)) < objective(bomb(0.05)) < objective(plain)
