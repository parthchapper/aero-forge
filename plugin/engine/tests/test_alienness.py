"""U6: the alienness dial moves the knobs of the plan's table; what you set yourself wins."""

from pathlib import Path

import pytest
import yaml

from aeroforge.alienness import excluded_families, randomness_floor
from aeroforge.brief import effective_randomness
from aeroforge.constants import number
from aeroforge.controls import table
from aeroforge.models import Brief
from aeroforge.resolve import Knobs, resolve_controls

SAMPLE = Path(__file__).parent / "fixtures" / "brief_sample.yaml"
DEFAULT_R = number("randomness_default")


def _brief(controls: dict | None = None, **extra: object) -> Brief:
    raw = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    return Brief.model_validate({**raw, **extra, "controls": controls})


def _knobs(a: float | None, controls: dict | None = None, **extra: object) -> Knobs:
    return resolve_controls(_brief(controls, alienness=a, **extra)).knobs


def test_alienness_0_half_and_1_match_the_plan_table() -> None:
    lo, mid, hi = _knobs(0.0), _knobs(0.5), _knobs(1.0)
    assert (lo.bomb_cap, mid.bomb_cap, hi.bomb_cap) == pytest.approx(
        (0.45, 0.45, 0.45)
    )  # the dial leaves the cap alone
    assert (lo.min_conventional_distance, mid.min_conventional_distance) == (0.0, 3.0)
    assert hi.min_conventional_distance == 6.0
    assert (lo.rank_weight, mid.rank_weight, hi.rank_weight) == pytest.approx((0.2, 0.6, 1.0))
    weights = (lo.critic_weight, mid.critic_weight, hi.critic_weight)
    assert weights == pytest.approx((0.25, 0.875, 1.5))  # the weights the critic really uses
    assert (lo.exclude_layouts, mid.exclude_layouts) == ((), ("conventional",))
    assert hi.exclude_layouts == ("conventional", "canard", "tandem", "three_surface")


def test_the_randomness_floor_is_as_set_at_0_then_0_7_then_1() -> None:
    assert randomness_floor(0.0) == 0.0 and randomness_floor(0.5) == pytest.approx(0.7)
    assert randomness_floor(1.0) == 1.0
    assert effective_randomness(_brief(alienness=0.0)) == DEFAULT_R
    assert effective_randomness(_brief(alienness=0.5)) == pytest.approx(0.7)
    assert effective_randomness(_brief(alienness=1.0)) == 1.0


def test_a_randomness_you_set_beats_the_dial_and_the_source_says_so() -> None:
    assert effective_randomness(_brief(alienness=1.0, randomness=0.2)) == 0.2
    assert effective_randomness(_brief(alienness=1.0), 0.3) == 0.3
    rc = resolve_controls(_brief(alienness=0.5))
    row = next(r for r in rc.rows if r.control.name == "randomness")
    assert row.source == "alienness" and rc.randomness == pytest.approx(0.7)


def test_a_typed_knob_or_filter_beats_the_dial() -> None:
    k = _knobs(
        1.0, {"bomb_cap": 0.5, "min_conventional_distance": 1.0, "exclude_layouts": ["tandem"]}
    )
    assert (k.bomb_cap, k.min_conventional_distance, k.exclude_layouts) == (0.5, 1.0, ("tandem",))
    assert _knobs(1.0, {"novelty_style_weight": 0.1}).rank_weight == 0.1


def test_the_dial_never_removes_or_exceeds_the_bomb_cap_range() -> None:
    ceiling = table()["bomb_cap"].hi
    for a in (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0):
        assert _knobs(a).bomb_cap == number("bomb_cap")  # never lowered by the dial
        assert table()["bomb_cap"].lo <= _knobs(a).bomb_cap <= ceiling
    with pytest.raises(ValueError, match="outside"):
        _knobs(0.5, {"bomb_cap": 0.9})


def test_a_layout_you_asked_for_stays_when_the_dial_would_exclude_it() -> None:
    k = _knobs(1.0, {"layout": ["canard", "tandem"]})
    assert k.exclude_layouts == ("conventional", "three_surface")


def test_families_grow_with_the_dial() -> None:
    sizes = [len(excluded_families(a / 10)) for a in range(11)]
    assert sizes == sorted(sizes) and sizes[0] == 0 and sizes[-1] == 4


def test_no_dial_means_no_filters_and_the_old_cap() -> None:
    k = resolve_controls(_brief()).knobs
    assert k.exclude_layouts == () and k.min_conventional_distance == 0.0
    assert k.bomb_cap == number("bomb_cap") and k.tip_joins_allowed and k.surfaces is None
