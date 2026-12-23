"""U8: mission sentence -> controls. The ten gate briefs stand for what the skill writes from a
mission sentence (tests/fixtures/missions); the engine side is `plan`, `controls` and validation."""

import re
from pathlib import Path

import pytest
import yaml

from aeroforge.brief import BriefError, load_brief
from aeroforge.constants import number
from aeroforge.controls import table
from aeroforge.controls_cli import controls_cmd
from aeroforge.models import Brief
from aeroforge.plan_cli import control_rows, plan_cmd, reasons_of
from aeroforge.resolve import resolve_controls

MISSIONS = Path(__file__).parent / "fixtures" / "missions"
PLUGIN = Path(__file__).resolve().parents[2]
GUIDE = PLUGIN / "skills" / "forge" / "controls-guide.md"
ALL = sorted(p.name for p in MISSIONS.glob("m*.yaml"))
CONFLICT = "m06_conflict_tail.yaml"
# the plan's worked examples: the controls each sentence must produce
EXPECTED = {
    "m01_farmland_boot.yaml": {
        "alienness",
        "payload_view",
        "stowage_box_m",
        "body_style",
        "body_panel_count",
        "wing_area_scale",
        "s0_aspect_ratio",
    },
    "m02_stealth_dash.yaml": {
        "dash_speed_ms",
        "alienness",
        "body_style",
        "edge_alignment",
        "airfoil_facets",
        "fin_policy",
        "fam_sweep_deg",
        "wing_area_scale",
    },
    "m03_strangest_2kg.yaml": {"alienness"},
}
# `plan` verdicts without a search: (feasible, failing check)
VERDICT = {
    "m01_farmland_boot.yaml": (False, "stall"),
    "m04_impossible_500ms.yaml": (False, "power"),
    # user, P2: the 0.18 kg/m2 sheet gives a 0.88 kg baseline with 132 W; 100 m/s needs 10.1 x
    "m11_coastline_dash.yaml": (False, "power"),
}


def _rows(name: str) -> list[dict[str, str]]:
    path = MISSIONS / name
    b = load_brief(path)
    written = set(b.controls or {}) | b.model_fields_set
    return control_rows(resolve_controls(b), reasons_of(path), written)


def test_there_are_eleven_mission_sentences() -> None:
    assert len(ALL) == 11
    first = [(MISSIONS / n).read_text(encoding="utf-8").splitlines()[0] for n in ALL]
    assert all(line.startswith("# mission:") for line in first)


@pytest.mark.parametrize("name", [n for n in ALL if n != CONFLICT])
def test_every_mission_validates_like_the_cli(name: str) -> None:
    resolve_controls(load_brief(MISSIONS / name))


def test_a_conflicting_request_is_named_before_any_run() -> None:
    with pytest.raises(BriefError, match="fin_policy none conflicts with layout conventional"):
        plan_cmd(MISSIONS / CONFLICT, 0, None)


@pytest.mark.parametrize("name", [n for n in ALL if n != CONFLICT])
def test_each_mission_sets_at_most_the_limit_and_tags_every_control(name: str) -> None:
    rows = _rows(name)
    assert len(rows) <= number("mission_controls_max")
    assert [r["name"] for r in rows if not r["reason"]] == []


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_worked_examples_give_the_expected_control_set(name: str) -> None:
    assert {r["name"] for r in _rows(name)} == EXPECTED[name]


def test_the_vague_mission_sets_no_control() -> None:
    assert _rows("m05_vague.yaml") == []


def test_tags_are_read_from_comments() -> None:
    tags = reasons_of(MISSIONS / "m01_farmland_boot.yaml")
    assert tags["body_panel_count"] == '"about 40 flat panels"'
    assert tags["payload_view"] == '"camera looking down"'


def test_the_listing_has_every_control_with_range_default_and_wiring() -> None:
    out = controls_cmd(None, None, None)
    rows = out["controls"]
    assert out["count"] == len(table()) == 101
    assert [r["rank"] for r in rows] == sorted(r["rank"] for r in rows)
    assert all(r["range"] and r["default"] and r["wired_in"] for r in rows)


def test_a_control_that_is_not_live_is_listed_as_not_wired() -> None:
    wired = {r["name"]: r["wired_in"] for r in controls_cmd(None, None, None)["controls"]}
    dead = [n for n, c in table().items() if not c.live]
    assert dead and all(wired[n].startswith("not yet") for n in dead)
    assert wired["body_panel_count"] == "U1"


def test_the_listing_states_that_dial_zero_is_not_conventional() -> None:
    rows = {r["name"]: r for r in controls_cmd(None, None, None)["controls"]}
    assert "float genes only" in rows["alienness"]["effect"]


def test_guide_cue_table_names_real_controls() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    cue_table = text.split("## Cue table")[1].split("## Worked examples")[0]
    names = set(re.findall(r"`([a-z][a-z0-9_]*)(?::|`)", cue_table))
    known = set(table()) | set(Brief.model_fields)
    assert names and names <= known, sorted(names - known)


def test_skill_points_to_the_guide_and_lists_the_modes() -> None:
    skill = (PLUGIN / "skills" / "forge" / "SKILL.md").read_text(encoding="utf-8")
    head = skill.split("---")[1]
    assert yaml.safe_load(head)["name"] == "forge"
    assert "controls-guide.md" in skill and len(skill.splitlines()) <= 100
    assert all(f"## {m}" in skill for m in ("setup", "new", "dry", "controls", "status"))


@pytest.mark.slow
@pytest.mark.parametrize("name", [n for n in ALL if n != CONFLICT])
def test_plan_flags_what_cannot_be_built_and_decodes_the_rest(name: str) -> None:
    out, code = plan_cmd(MISSIONS / name, None, None)
    feasible, check = VERDICT.get(name, (True, None))
    assert out["feasible"] is feasible
    if not feasible:
        assert code == 1 and out["check"] == check and out["reason"]
        assert "dry_run" not in out
        return
    assert code == 0
    run = out["dry_run"]
    assert run["decoded"] == run["genomes"] == number("plan_decode_count")
    assert not out["untagged"] and not out["over_limit"]


@pytest.mark.slow
def test_the_coastline_dash_brief_is_flagged_before_any_run_with_power_and_fixes(
    tmp_path: Path,
) -> None:
    # user, P2: 100 m/s is over the 10 x limit since the lighter sheet; 95 m/s keeps the warning
    text = (MISSIONS / "m11_coastline_dash.yaml").read_text(encoding="utf-8")
    assert "dash_speed_ms: 100" in text
    brief = tmp_path / "m11_dash95.yaml"
    brief.write_text(text.replace("dash_speed_ms: 100", "dash_speed_ms: 95"), encoding="utf-8")
    out, code = plan_cmd(brief, 0, None)
    assert code == 0 and out["feasible"] is True
    assert out["mtow_kg"] == pytest.approx(0.88, abs=0.01)
    (warning,) = out["warnings"]
    assert "at the 95 m/s dash" in warning and "W is installed at 0.88 kg MTOW" in warning
    assert all(f"({i})" in warning for i in (1, 2, 3))
