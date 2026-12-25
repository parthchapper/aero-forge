"""Plan 4, T3 item 1: a drone may weigh what it needs when thrust, wing and battery follow."""

import numpy as np
import pytest

import aeroforge.derive as derive_module
from aeroforge.brief import resolve
from aeroforge.checks import evaluate
from aeroforge.constants import number
from aeroforge.derive import InfeasibleError, derive, design_requirements, own_mass_target_kg
from aeroforge.mass import BASIS_BASELINE, BASIS_OWN, installed_power_w
from aeroforge.models import Brief, Requirements
from aeroforge.own_mass import mass_margins, own_requirements
from aeroforge.own_weight import at_weight, battery_seeds, fitted, launch_note
from aeroforge.reference import BASELINE, reference_genome
from aeroforge.refine_search import Assessment
from aeroforge.refine_space import BATTERY, start_point, tier1_axes


@pytest.fixture(scope="module")
def planned(sample_brief: Brief) -> Requirements:
    return design_requirements(sample_brief)


def test_the_plan_is_the_own_mass_target_with_a_battery_for_cruise(
    sample_brief: Brief, planned: Requirements
) -> None:
    light = derive(sample_brief)
    assert planned.mtow_kg == own_mass_target_kg(sample_brief) > light.mtow_kg
    assert planned.finished_kg == planned.mass_target_kg == planned.mtow_kg
    assert planned.battery_wh > light.battery_wh
    # same stall speed, so the wing grows with the weight
    loading = [r.mtow_kg / r.lifting_area_min_m2 for r in (light, planned)]
    assert loading[1] == pytest.approx(loading[0], rel=0.03)
    assert "finished_kg" not in light.model_dump_json()


def test_a_target_that_does_not_close_leaves_the_light_plan_and_says_so(
    sample_brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_b: Brief) -> None:
        raise InfeasibleError("mass", "too heavy")

    monkeypatch.setattr(derive_module, "_at_finished_weight", refuse)
    got = design_requirements(sample_brief)
    assert got.mtow_kg == derive(sample_brief).mtow_kg == got.finished_kg
    assert "too heavy" in got.notes[-1]


def test_weight_alone_fails_nothing_but_the_users_limit_does(planned: Requirements) -> None:
    heavy = 1.4 * planned.mtow_kg
    margins, detail = mass_margins(heavy, planned, None, own=True)
    assert min(margins.values()) >= 0 and detail["closure"] == pytest.approx(-0.4)
    assert mass_margins(heavy, planned, 0.9 * heavy, own=True)[0]["mass_max"] < 0
    assert mass_margins(heavy, planned, None, own=False)[0]["closure"] < 0  # the search keeps it
    old = planned.model_copy(update={"finished_kg": None})
    assert mass_margins(heavy, old, None, own=True)[0]["closure"] < 0  # a 1.1 file


def test_no_check_of_a_fitted_design_reads_the_planned_weight(
    sample_brief: Brief, planned: Requirements
) -> None:
    genome, brief = reference_genome(BASELINE), sample_brief
    own = fitted(genome, planned, brief.payload_mass_kg, None)
    kg = own.finished_kg or 0.0
    assert installed_power_w(own) == number("installed_power_w_per_kg") * kg
    assert own_requirements(own) is own
    d, report = evaluate(genome, brief, own, 1, BASIS_OWN, size_spars=True)
    other = own.model_copy(update={"mtow_kg": 1.5 * own.mtow_kg})
    d2, report2 = evaluate(genome, brief, other, 1, BASIS_OWN, size_spars=True)
    assert d2 == d
    assert [c.margin for c in report2.checks] == [c.margin for c in report.checks]
    real = next(c for c in report.checks if c.id == "mass").detail["component_sum_kg"]
    assert kg == pytest.approx(real, rel=0.05)


def test_the_search_judges_the_plan_as_it_always_judged_its_requirements(
    sample_brief: Brief, planned: Requirements
) -> None:
    genome = reference_genome(BASELINE)
    unmarked = planned.model_copy(update={"finished_kg": None})
    a, b = (evaluate(genome, sample_brief, r, 1, BASIS_BASELINE) for r in (planned, unmarked))
    assert a[0] == b[0] and a[1] == b[1]


def test_a_1_1_file_is_not_fitted(req: Requirements) -> None:
    assert fitted(reference_genome(BASELINE), req, 0.2, None) is req


def test_the_wing_and_the_motor_follow_the_weight(planned: Requirements) -> None:
    twice = at_weight(planned, 2 * planned.mtow_kg)
    assert twice.lifting_area_min_m2 == pytest.approx(2 * planned.lifting_area_min_m2)
    assert installed_power_w(twice) == pytest.approx(2 * installed_power_w(planned))
    assert twice.ref_length_m == planned.ref_length_m


def test_a_wing_that_is_large_enough_does_not_grow_with_the_weight(planned: Requirements) -> None:
    """It used to: more weight, more wing, more weight, until every coastline finalist had the
    largest wing its span allows and weighed twice what the job needs."""
    least, twice = planned.lifting_area_min_m2, 2 * planned.mtow_kg
    assert at_weight(planned, twice, 2.5).lifting_area_min_m2 == pytest.approx(least)
    assert 1.6 * at_weight(planned, twice, 1.6).lifting_area_min_m2 == pytest.approx(2 * least)


class _Check:
    def __init__(self, cid: str, **detail: float) -> None:
        self.id, self.detail = cid, detail


class _Report:
    def __init__(self, *checks: _Check) -> None:
        self.checks = checks


def test_the_first_try_of_a_short_battery_is_the_battery_it_needs(planned: Requirements) -> None:
    axes = tier1_axes(np.full(102, 0.5), planned, None)
    k = [a.kind for a in axes].index(BATTERY)
    usable = number("battery_usable_frac") * 3600.0
    report = _Report(
        _Check("energy", energy_need_j=50.0 * usable, battery_wh=30.0),
        _Check("mass", component_sum_kg=1.4),
    )
    short = Assessment({"energy": -0.4}, True, None, report)
    one, two = battery_seeds(axes, start_point(axes), short)
    assert 50 / 30 < one[k] < two[k] < 2.3  # the need, its own weight, and a reserve
    assert one[:k] + one[k + 1 :] == start_point(axes)[:k] + start_point(axes)[k + 1 :]
    assert battery_seeds(axes, start_point(axes), Assessment({"energy": 0.1}, report=report)) == ()


def test_a_wing_that_cannot_grow_enough_for_a_throw_suggests_a_catapult(
    sample_brief: Brief,
) -> None:
    b = resolve(sample_brief).model_copy(update={"launch": "hand"})
    fails = Assessment({"stall": -0.1}, report=_Report(_Check("stall", stall_speed_ms=10.4)))
    (note,) = launch_note(b, fails)
    assert "10.4 m/s and a throw allows 9.2 m/s" in note and "catapult" in note
    assert launch_note(b.model_copy(update={"launch": "catapult"}), fails) == ()
    assert launch_note(b, Assessment({"stall": 0.1}, report=fails.report)) == ()
