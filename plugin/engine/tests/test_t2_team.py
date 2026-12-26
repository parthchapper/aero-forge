"""Plan 4, T2: the team file, its refusals, `team-plan`, the hook, and the avionics weight."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from aeroforge.brief import load_brief
from aeroforge.cli import main
from aeroforge.derive import derive
from aeroforge.models import Brief, Requirements
from aeroforge.search_cli import brief_hash
from aeroforge.team import TeamError, load_team, parse_team
from aeroforge.team_brief import LEVEL_TIPS, type_brief

FIXTURES = Path(__file__).parent / "fixtures"
TEAMS = FIXTURES / "teams"
HOOK = Path(__file__).resolve().parents[2] / "hooks" / "validate_brief.py"
JOB = {"kind": "route", "length_km": 10, "revisit_min": 60}


def _team(job: dict | None = None, **types: dict) -> dict:
    return {"mission": "m", "job": job or JOB, "types": types}


REFUSED = {
    "mini_carries": (
        _team(a={"carries": {"b": 2}}, b={"carries": {"c": 1}}, c={}),
        "b is carried by a, so it cannot carry a drone itself",
    ),
    "carries_itself": (_team(a={"carries": {"a": 1}}), "a is carried by a"),
    "unknown_type": (
        _team(carrier={"carries": {"mni": 2}}, mini={}),
        "carrier carries 'mni', which is not a type of this team",
    ),
    "propellers": (
        _team(carrier={"propellers": 2, "carries": {"mini": 2}}, mini={}),
        "2 propellers do not add up: 2 x mini with 1 each leaves 0 for carrier",
    ),
    "pattern": (
        _team(a={"propellers": 1, "controls": {"prop_pattern": "pods"}}),
        "its own 1 propeller(s) mean prop_pattern 'centre'",
    ),
    "single_with_five": (_team(a={"propellers": 5}), "a: 5 propellers; 1, 2 or 3 are possible"),
    "zero_copies": (_team(a={"copies": 0}), "a: 0 copies; a type needs at least 1"),
    "three_minis": (_team(a={"carries": {"b": 3}}, b={}), "only 1 or 2 fit"),
    "two_mini_types": (_team(a={"carries": {"b": 1, "c": 1}}, b={}, c={}), "2 types of mini"),
    "too_few_minis": (
        _team(a={"copies": 3, "carries": {"b": 2}}, b={"copies": 5}),
        "b: 5 copies, but the carriers hold 6",
    ),
    "side_of_two": (_team(a={"carries": {"b": 2}, "side": "left"}, b={}), "for a single mini"),
    "side_of_none": (_team(a={"side": "left"}), "`side` is for a carrier"),
    "seven_types": (_team(**{f"t{k}": {} for k in range(7)}), "7 types; a team has at most 6"),
    "no_types": (_team(), "the team has no types"),
    "folder_name": (_team(**{"../x": {}}), "cannot be a type name"),
    "unknown_setting": (_team(a={"copys": 2}), "types.a.copys: there is no such setting"),
    "job_kind": (_team({"kind": "race"}, a={}), "its kind must be route, area, points or always"),
    "job_field": (_team({"kind": "route", "length_km": 3}, a={}), "revisit_min: Field required"),
}


@pytest.mark.parametrize("case", REFUSED)
def test_a_wrong_team_is_refused_with_a_plain_message_and_a_fix(case: str) -> None:
    raw, message = REFUSED[case]
    with pytest.raises(TeamError) as caught:
        parse_team(raw)
    assert message in str(caught.value) and "\n" not in str(caught.value)
    assert len(caught.value.fix) > 5


def test_the_fix_of_a_wrong_propeller_count_works() -> None:
    raw = REFUSED["propellers"][0]
    with pytest.raises(TeamError) as caught:
        parse_team(raw)
    assert caught.value.fix == "set `propellers` to 3 or 4 or 5"
    for count, own in ((3, 1), (4, 2), (5, 3)):
        raw["types"]["carrier"]["propellers"] = count
        assert parse_team(raw).own_propellers("carrier") == own


@pytest.mark.parametrize(
    ("job", "words"),
    [
        (JOB | {"closed": True}, "10 km loop"),
        ({"kind": "area", "area_km2": 4, "strip_m": 80, "time_limit_min": 60}, "4 km2 in 80 m"),
        (
            {
                "kind": "points",
                "count": 8,
                "spacing_km": 1,
                "minutes_each": 2,
                "time_limit_min": 60,
            },
            "8 points 1 km apart",
        ),
        ({"kind": "always_on", "distance_km": 3, "turnaround_min": 10}, "3 km away"),
    ],
)
def test_every_kind_of_job_loads_with_its_assumed_values(job: dict, words: str) -> None:
    got = parse_team(_team(job, a={})).job
    assert got.wind_ms == 5.0 and words in got.words()
    assert getattr(got, "overlap", 0.2) == 0.2 and getattr(got, "closed", True) in (True, False)


def test_what_the_file_leaves_out() -> None:
    team = parse_team(_team(carrier={"copies": 3, "carries": {"mini": 2}}, mini={}, scout={}))
    assert (team.copies("mini"), team.copies("scout")) == (6, 1)
    assert team.air_docking("carrier") and not team.air_docking("scout")
    assert (team.side("carrier"), team.side("scout")) == ("both", None)
    assert [team.own_propellers(n) for n in ("carrier", "mini", "scout")] == [2, 1, None]
    assert team.order() == ["mini", "scout", "carrier"]
    one = parse_team(_team(carrier={"carries": {"mini": 1}, "air_docking": False}, mini={}))
    assert one.side("carrier") == "right" and not one.air_docking("carrier")


LEVEL = {k: list(v) if isinstance(v, tuple) else v for k, v in LEVEL_TIPS.items()}
THICK = {"fam_tc": [0.135, 0.15]}  # room for the joint in the tip (t9)


def test_a_mini_takes_the_carriers_launch_and_speed_and_the_choices_of_the_team() -> None:
    folder = TEAMS / "two_minis"
    team = load_team(folder / "team.yaml")
    mini, notes = type_brief(team, folder, "mini")
    own, lead = (load_brief(folder / n / "brief.yaml") for n in ("mini", "carrier"))
    assert (own.launch, own.cruise_speed_ms) == ("hand", 15)
    assert (mini.launch, mini.cruise_speed_ms) == (lead.launch, lead.cruise_speed_ms)
    assert (mini.avionics_kg, mini.alienness) == (0.05, 0.8)
    # T5 adds the level wingtips a joint needs, to the mini and the carrier
    assert mini.controls == {"prop_pattern": "centre"} | dict(LEVEL) | THICK
    assert any("launch is catapult" in n for n in notes)
    carrier = type_brief(team, folder, "carrier")[0]
    assert carrier.controls == {"prop_pattern": "pods"} | dict(LEVEL) | THICK


@pytest.mark.parametrize("asked", [0.1, [0.1, 0.12], 0.14])
def test_a_thickness_the_user_chose_wins_over_the_one_for_the_joint(asked: object) -> None:
    folder = TEAMS / "two_minis"
    raw = yaml.safe_load((folder / "team.yaml").read_text("utf-8"))
    raw["types"]["mini"]["controls"] = {"fam_tc": asked}
    team = parse_team(raw)
    mini, notes = type_brief(team, folder, "mini")
    assert mini.controls["fam_tc"] == asked
    assert any("may not fit" in n for n in notes) == (asked != 0.14)
    assert type_brief(team, folder, "carrier")[0].controls["fam_tc"] == THICK["fam_tc"]


def test_a_drone_that_never_docks_keeps_every_wing_thickness() -> None:
    folder = TEAMS / "one_drone"
    team = load_team(folder / "team.yaml")
    for name in team.types:
        assert "fam_tc" not in (type_brief(team, folder, name)[0].controls or {})


def _plan(capsys: pytest.CaptureFixture, team: str) -> dict:
    assert main(["team-plan", str(TEAMS / team)]) == 0
    return json.loads(capsys.readouterr().out)


def _files() -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in TEAMS.rglob("*") if p.is_file()}


def test_ten_copies_give_the_plan_and_the_minutes_of_one(capsys: pytest.CaptureFixture) -> None:
    before = _files()
    one, ten = _plan(capsys, "one_drone"), _plan(capsys, "ten_copies")
    assert ten["types"][0].pop("copies") == 10 and one["types"][0].pop("copies") == 1
    assert one["types"] == ten["types"] and one["expected_min"] == ten["expected_min"] > 0
    assert _files() == before  # it writes nothing


def test_the_plan_puts_minis_first_and_says_who_carries_them(
    capsys: pytest.CaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    import aeroforge.search as search

    monkeypatch.setattr(search, "run_search", lambda *_a, **_k: pytest.fail("a search"), False)
    before = _files()
    two, one = _plan(capsys, "two_minis"), _plan(capsys, "one_mini")
    for plan, copies, load in (
        (two, 2, "2 x mini, one on each wingtip, docking in the air"),
        (one, 1, "1 x mini, on the right wingtip, docking in the air"),
    ):
        mini, carrier = plan["types"]
        assert (mini["type"], mini["copies"], mini["carried_by"]) == ("mini", copies, "carrier")
        assert (carrier["carries"], carrier["propellers"]) == (load, 2)
        assert plan["feasible"] and len(plan["table"]) == 3
        assert f"2 ({2 + copies} docked)" in plan["table"][2]
        assert plan["table"][1].startswith("mini") and "10 km route" in plan["table"][1]
    assert _files() == before


def test_a_type_without_a_brief_and_a_refusal_exit_2_with_their_fix(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    (tmp_path / "team.yaml").write_text(json.dumps(_team(scout={})), encoding="utf-8")
    assert main(["team-plan", str(tmp_path)]) == 2
    out = json.loads(capsys.readouterr().out)
    assert "scout has no brief yet" in out["message"] and "write scout/brief.yaml" in out["fix"]


def _hook(path: Path) -> subprocess.CompletedProcess:
    event = json.dumps({"tool_input": {"file_path": str(path)}})
    return subprocess.run([sys.executable, str(HOOK)], input=event, capture_output=True, text=True)


def test_the_hook_checks_a_team_file_under_designs(tmp_path: Path) -> None:
    path = tmp_path / "designs" / "coast" / "team.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(_team(a={})), encoding="utf-8")
    assert _hook(path).returncode == 0
    path.write_text(yaml.safe_dump(_team(a={"copies": 0})), encoding="utf-8")
    bad = _hook(path)
    assert bad.returncode == 2 and "0 copies" in bad.stderr and "fix: " in bad.stderr
    assert len(bad.stderr.strip().splitlines()) <= 5


def test_lighter_avionics_make_a_lighter_drone_and_unset_ones_change_nothing() -> None:
    raw = yaml.safe_load((TEAMS / "two_minis" / "mini" / "brief.yaml").read_text("utf-8"))
    plain, same, light = (
        derive(Brief.model_validate(raw | extra))
        for extra in ({}, {"avionics_kg": 0.15}, {"avionics_kg": 0.05})
    )
    assert same.mtow_kg == plain.mtow_kg and light.mtow_kg < 0.85 * plain.mtow_kg
    assert "avionics_kg" not in plain.model_dump_json() and light.avionics_kg == 0.05
    assert Requirements.model_validate_json(light.model_dump_json()) == light


def test_the_hash_of_a_brief_without_avionics_is_the_one_of_1_1() -> None:
    b = load_brief(FIXTURES / "missions" / "p1_coastline.yaml")
    assert "avionics" not in b.model_dump_json()
    assert brief_hash(b) != brief_hash(b.model_copy(update={"avionics_kg": 0.05}))
