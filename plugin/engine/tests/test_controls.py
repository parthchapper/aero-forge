"""U5: the controls table, validation, the brief fields and the hook (Fix/plan.md U5)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from aeroforge.controls import Control, ControlError, check_controls, entry, table
from aeroforge.genetable import gene_table
from aeroforge.models import Brief

SAMPLE = Path(__file__).parent / "fixtures" / "brief_sample.yaml"
HOOK = Path(__file__).resolve().parents[2] / "hooks" / "validate_brief.py"
BRIEF_FIELDS = frozenset(Brief.model_fields)
COUNT_GENES = {"body_section_sides", "body_stations"}


def _brief(**extra: object) -> dict:
    return {**yaml.safe_load(SAMPLE.read_text(encoding="utf-8")), **extra}


def _writable() -> list[Control]:
    return [c for c in table().values() if not c.is_brief_field]


def _example(c: Control) -> object:
    """A valid non-default value of control c."""
    if c.form == "float":
        return c.lo + 0.25 * (c.hi - c.lo)
    if c.form == "count":
        return int(c.lo)
    if c.form == "choice":
        return list(c.choices[-1:])
    if c.form == "bool":
        return True
    return [1.0, 0.5, 0.4]


def test_the_table_has_105_ranked_rows_in_order() -> None:
    rows = list(table().values())
    assert [r.rank for r in rows] == list(range(1, 106))  # 101 + the four P8 build controls


def test_every_live_gene_control_names_a_gene_and_stays_inside_its_range() -> None:
    genes = {g.name: g for g in gene_table()}
    for c in table().values():
        if not (c.live and c.target.startswith("gene:")):
            continue
        g = genes[c.target.split(":", 1)[1]]
        if g.kind == "choice":
            assert set(c.choices) == set(g.choices), c.name
        else:
            assert g.lo <= c.lo <= c.hi <= g.hi + (1 if c.name in COUNT_GENES else 0), c.name


def test_every_control_validates_and_round_trips_through_yaml() -> None:
    controls = {c.name: _example(c) for c in _writable()}
    brief = Brief.model_validate(_brief(controls=controls))
    again = Brief.model_validate(yaml.safe_load(yaml.safe_dump(brief.model_dump())))
    assert again == brief


def test_brief_fields_are_the_only_controls_that_may_not_be_written_under_controls() -> None:
    names = {c.name for c in table().values() if c.is_brief_field}
    assert {"payload_mass_kg", "randomness", "seed", "alienness"} <= names
    for name in names:
        with pytest.raises(ControlError, match="brief field"):
            entry(name, 1, BRIEF_FIELDS)


def test_range_km_is_rejected_as_a_brief_field() -> None:
    with pytest.raises(ControlError, match="brief field"):
        check_controls({"range_km": 10}, BRIEF_FIELDS)


@pytest.mark.parametrize(
    ("controls", "message"),
    [
        ({"bogus": 1}, "unknown control"),
        ({"fam_sweep_deg": 70}, "outside"),
        ({"fam_sweep_deg": [40, 20]}, "above"),
        ({"body_section_sides": 4.5}, "whole numbers"),
        ({"layout": ["canard", "nope"]}, "not in"),
        ({"body_style": []}, "not in"),
        ({"panel_count_exact": "yes"}, "true or false"),
        ({"stowage_box_m": [1, 2]}, "length, width, height"),
        ({"bomb_cap": 0.9}, "outside"),
    ],
)
def test_bad_controls_are_rejected_with_one_plain_message(controls: dict, message: str) -> None:
    with pytest.raises(ControlError, match=message):
        check_controls(controls, BRIEF_FIELDS)


def test_a_misspelt_name_suggests_the_nearest_control() -> None:
    with pytest.raises(ControlError, match="did you mean fam_sweep_deg"):
        check_controls({"fam_sweep_dg": 30}, BRIEF_FIELDS)


def test_yaml_on_and_off_read_as_choice_labels() -> None:
    assert entry("s1_active", True, BRIEF_FIELDS).choices == ("on",)
    assert entry("pods_on", False, BRIEF_FIELDS).choices == ("off",)
    assert entry("airfoil_facets", [0, 3], BRIEF_FIELDS).choices == ("smooth", "3")


def test_a_tagged_entry_carries_its_source_and_the_words_it_came_from() -> None:
    s = entry("fam_sweep_deg", {"value": [25, 55], "source": "user", "from": "dash"}, BRIEF_FIELDS)
    assert (s.lo, s.hi, s.source, s.cue) == (25.0, 55.0, "user", "dash")
    assert entry("fam_sweep_deg", 30, BRIEF_FIELDS).source == "brief"


def test_the_bomb_cap_cannot_be_raised_past_its_ceiling() -> None:
    c = table()["bomb_cap"]
    assert c.hi < 1.0
    with pytest.raises(ControlError):
        entry("bomb_cap", c.hi + 0.01, BRIEF_FIELDS)


def test_alienness_is_a_brief_field_in_the_unit_interval() -> None:
    assert Brief.model_validate(_brief(alienness=0.7)).alienness == 0.7
    with pytest.raises(ValueError):
        Brief.model_validate(_brief(alienness=1.5))


def test_the_hook_reports_an_unknown_control_in_one_line(tmp_path: Path) -> None:
    folder = tmp_path / "designs" / "uav"
    folder.mkdir(parents=True)
    path = folder / "brief.yaml"
    path.write_text(yaml.safe_dump(_brief(controls={"bogus": 1})), encoding="utf-8")
    event = {"tool_name": "Write", "tool_input": {"file_path": str(path)}}
    run = subprocess.run(
        [sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True
    )
    problems = [ln for ln in run.stderr.splitlines() if "unknown control" in ln]
    assert run.returncode == 2 and len(problems) == 1
