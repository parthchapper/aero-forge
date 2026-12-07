"""U5: resolve_controls, precedence of sources and the search knobs."""

from pathlib import Path

import pytest
import yaml

from aeroforge import resolve as resolve_module
from aeroforge.constants import load_table, number
from aeroforge.controls import ControlError, table
from aeroforge.models import Brief
from aeroforge.resolve import Resolved, ResolvedControls, resolve_controls

SAMPLE = Path(__file__).parent / "fixtures" / "brief_sample.yaml"


def _brief(controls: dict | None = None, **extra: object) -> Brief:
    raw = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    return Brief.model_validate({**raw, **extra, "controls": controls})


def _row(rc: ResolvedControls, name: str) -> Resolved:
    return next(r for r in rc.rows if r.control.name == name)


def _alien_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """constants with an alienness row on the novelty band top (U6 adds the real ones)."""
    consts = {k: dict(v) if isinstance(v, dict) else v for k, v in load_table("constants").items()}
    consts["knob_novelty_band_top"].update(a0=3.0, a1=9.0)
    real = resolve_module.load_table
    monkeypatch.setattr(
        resolve_module, "load_table", lambda n: consts if n == "constants" else real(n)
    )


def test_every_control_has_a_row_with_a_source() -> None:
    rc = resolve_controls(_brief())
    assert [r.control.name for r in rc.rows] == list(table())
    assert all(r.source for r in rc.rows)


def test_no_controls_means_full_ranges_and_the_old_knobs() -> None:
    rc = resolve_controls(_brief(), randomness=0.3)
    assert rc.bounds is None
    assert rc.knobs.band_top == pytest.approx(2.0 + 0.3 * 8.0)
    assert rc.knobs.s_min == number("s_min") and rc.knobs.bomb_cap == number("bomb_cap")
    assert _row(rc, "novelty_band_top").source == "randomness"


def test_a_typed_value_beats_randomness() -> None:
    rc = resolve_controls(_brief({"novelty_band_top": 12}), randomness=0.9)
    assert rc.knobs.band_top == 12 and _row(rc, "novelty_band_top").source == "brief"


def test_a_user_tag_is_reported_as_user() -> None:
    rc = resolve_controls(_brief({"style_floor": {"value": 0.3, "source": "user"}}))
    assert rc.knobs.s_min == 0.3 and _row(rc, "style_floor").source == "user"


def test_alienness_beats_randomness_and_a_typed_value_beats_alienness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _alien_table(monkeypatch)
    by_a = resolve_controls(_brief(alienness=0.5), randomness=0.1)
    assert by_a.knobs.band_top == pytest.approx(6.0)
    assert _row(by_a, "novelty_band_top").source == "alienness"
    typed = resolve_controls(_brief({"novelty_band_top": 4}, alienness=0.5), randomness=0.1)
    assert typed.knobs.band_top == 4 and _row(typed, "novelty_band_top").source == "brief"


def test_the_budget_flag_is_a_user_value_over_the_brief() -> None:
    rc = resolve_controls(_brief({"search_budget": 2000}), budget=1500)
    assert rc.knobs.budget == 1500 and _row(rc, "search_budget").source == "user"
    assert resolve_controls(_brief({"search_budget": 2000})).knobs.budget == 2000


def test_the_randomness_flag_is_a_user_value() -> None:
    rc = resolve_controls(_brief(randomness=0.2), randomness=0.8)
    assert rc.randomness == 0.8 and _row(rc, "randomness").source == "user"
    assert _row(resolve_controls(_brief(randomness=0.2)), "randomness").source == "brief"


def test_a_band_bottom_above_the_top_is_refused() -> None:
    with pytest.raises(ControlError, match="above novelty_band_top"):
        resolve_controls(_brief({"novelty_band_bottom": 5, "novelty_band_top": 3}))


def test_a_range_for_a_one_value_knob_is_refused() -> None:
    with pytest.raises(ValueError, match="one value"):
        _brief({"style_floor": [0.2, 0.4]})


def test_u6_controls_take_effect_and_carry_no_pending_note() -> None:
    rc = resolve_controls(
        _brief({"fin_policy": "none", "exclude_layouts": ["canard"]}, alienness=0.8)
    )
    assert not any("takes effect in U6" in n for n in rc.notes)
    assert rc.bounds is not None and rc.bounds.num["s1_cant_deg"] == (-30.0, 30.0)
    assert rc.knobs.exclude_layouts == ("canard",)  # typed list replaces the dial's families
    assert rc.knobs.bomb_cap == number("bomb_cap")  # the dial leaves the cap alone


def test_gene_controls_become_bounds() -> None:
    rc = resolve_controls(
        _brief({"fam_sweep_deg": [20, 40], "layout": ["canard", "tandem"], "body_section_sides": 6})
    )
    b = rc.bounds
    assert b.num["fam_sweep_deg"] == (20, 40) and b.pick["layout"] == ("canard", "tandem")
    assert b.num["body_section_sides"] == (6.5, 6.5)


def test_the_bomb_cap_is_a_control_with_a_ceiling_never_off() -> None:
    assert resolve_controls(_brief({"bomb_cap": 0.6})).knobs.bomb_cap == 0.6
    with pytest.raises(ValueError):
        _brief({"bomb_cap": 1.0})
    with pytest.raises(ValueError):
        _brief({"bomb_cap": [0.3, 0.6]})


def test_a_flag_that_repeats_the_value_in_force_is_not_a_user_override() -> None:
    """A replay passes --randomness / --budget explicitly; finalists.json must come out the same."""
    plain = resolve_controls(_brief())
    flagged = resolve_controls(_brief(), randomness=0.5, budget=plain.knobs.budget)
    assert [(r.control.name, r.shown, r.source) for r in flagged.rows] == [
        (r.control.name, r.shown, r.source) for r in plain.rows
    ]
