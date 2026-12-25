"""T4: how many drones a job needs, each formula against a case worked out by hand, and whether each
type earns its place."""

import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from aeroforge.checks import CheckReport
from aeroforge.models import Brief, Design, Requirements
from aeroforge.team import Job, TeamError, load_team, parse_team
from aeroforge.team_brief import YOURS, type_brief, write_brief
from aeroforge.team_job import JobError, ground_ms, one_way_ms
from aeroforge.team_size import Flyer, plain_test, sized, spares, work_of
from aeroforge.team_swap import Swap, advice, check_as_built, pairs, report_lines, smallest

TEAMS = Path(__file__).parent / "fixtures" / "teams"
HOOK = Path(__file__).parents[2] / "hooks" / "validate_brief.py"
PLAIN = {
    "payload_mass_kg": 0.2,
    "payload_box_m": [0.05, 0.05, 0.04],
    "span_max_m": 1.6,
    "cruise_speed_ms": 20.0,
    "launch": "hand",
}
NO_WIND = {"wind_ms": 0.0, "turnaround_min": 20.0}


def _folder(
    tmp_path: Path, job: dict[str, Any], types: dict[str, Any], **briefs: dict[str, Any]
) -> Path:
    """A team folder; `briefs` holds what differs from PLAIN for a type."""
    for name in types:
        (tmp_path / name).mkdir(exist_ok=True)
        text = yaml.safe_dump(PLAIN | briefs.get(name, {}))
        (tmp_path / name / "brief.yaml").write_text(text, encoding="utf-8")
    raw = {"mission": "m", "job": job, "types": types}
    (tmp_path / "team.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    return tmp_path


def _job(**job: float | str | bool) -> Job:
    return parse_team({"mission": "m", "job": NO_WIND | job, "types": {"a": {}}}).job


def test_the_wind_slows_a_trip_there_and_back() -> None:
    assert ground_ms(20.0, 0.0) == 20.0
    assert ground_ms(20.0, 10.0) == pytest.approx(15.0)  # (400 - 100) / 20
    assert one_way_ms(20.0, 5.0) == 15.0
    with pytest.raises(JobError, match="as fast as the drone"):
        ground_ms(10.0, 10.0)


def test_a_route_by_hand() -> None:
    # 24 km there and back at 20 m/s = 40 min; every 15 min; 60 min of flight, 20 on the ground
    job = _job(kind="route", length_km=24.0, revisit_min=15.0)
    w = work_of(job, Flyer(20.0, 60.0))
    assert w.exact == pytest.approx(40.0 / 15.0 * 80.0 / 60.0)  # 3.56
    assert w.needed == 4 and "every 13 min" in w.with_copies(4)  # 40 x 80/60 / 4 = 13.3
    loop = _job(kind="route", length_km=24.0, revisit_min=15.0, closed=True)
    assert work_of(loop, Flyer(20.0, 60.0)).needed == 2  # 20 / 15 x 80 / 60 = 1.78


def test_a_route_too_long_for_one_charge_names_the_launch_sites() -> None:
    # 48 km of trip, 20 min x 20 m/s = 24 km per charge
    job = _job(kind="route", length_km=24.0, revisit_min=600.0)
    w = work_of(job, Flyer(20.0, 20.0))
    assert "2 launch sites" in w.why and w.needed == 2


def test_an_area_by_hand() -> None:
    # 20 m/s x 100 m x 0.8 = 1600 m2/s; 60 min limit, 25 min flights, 20 between: 1 flight + 45
    # = second one ends at 70 > 60, so 1 flight x 25 min = 2.4 km2
    job = _job(kind="area", area_km2=5.0, strip_m=100.0, overlap=0.2, time_limit_min=60.0)
    w = work_of(job, Flyer(20.0, 25.0))
    assert w.exact == pytest.approx(5.0 / 2.4) and w.needed == 3
    assert "96 % of the area" in w.with_copies(2)
    two = work_of(job, Flyer(20.0, 20.0))  # 20 + 20 + 20 = 60: two flights just fit
    assert two.exact == pytest.approx(5.0 / 3.84)


def test_points_by_hand() -> None:
    # 1.2 km at 20 m/s = 1 min, + 4 min there: 12 points an hour
    job = _job(kind="points", count=30, spacing_km=1.2, minutes_each=4.0, time_limit_min=60.0)
    w = work_of(job, Flyer(20.0, 60.0))
    assert w.needed == 3 and "24 of 30" in w.with_copies(2) and "30 of 30" in w.with_copies(5)


def test_always_on_by_hand() -> None:
    # 6 km there and back at 20 m/s = 10 min; (60 + 20) / (60 - 10) = 1.6
    job = _job(kind="always_on", distance_km=6.0)
    w = work_of(job, Flyer(20.0, 60.0))
    assert w.exact == pytest.approx(1.6) and w.needed == 2
    assert "62 %" in w.with_copies(1) and "100 %" in w.with_copies(2)
    with pytest.raises(JobError, match="the way to the station"):
        work_of(job, Flyer(20.0, 9.0))


def test_spares_are_one_in_five() -> None:
    assert [spares(n) for n in (1, 5, 6, 10, 11)] == [1, 1, 2, 2, 3]


def test_the_job_gives_the_brief_its_range_or_endurance(tmp_path: Path) -> None:
    route = {"kind": "route", "length_km": 10, "revisit_min": 60, "wind_ms": 10.0}
    folder = _folder(tmp_path, route, {"a": {}, "own": {}}, own={"endurance_min": 7.0})
    team = load_team(folder / "team.yaml")
    b, notes = type_brief(team, folder, "a")
    assert b.range_km == pytest.approx(20.0 * 20.0 / 15.0, abs=0.01)  # 20 km, scaled for wind
    assert any("from the job" in n for n in notes)
    kept, said = type_brief(team, folder, "own")
    assert kept.endurance_min == 7.0  # the user's number wins, and the note says it is short
    assert any("7 min of flight; the job asks 22" in n for n in said)
    area = {"kind": "area", "area_km2": 5, "strip_m": 100, "time_limit_min": 60, "wind_ms": 0.0}
    folder = _folder(tmp_path, area, {"a": {}})
    # 5 km2 at 1600 m2/s = 52 min
    need = type_brief(load_team(folder / "team.yaml"), folder, "a")[0]
    assert need.endurance_min == pytest.approx(52.1, abs=0.05)


def test_a_mini_can_do_its_job_dock_and_still_reach_the_base(tmp_path: Path) -> None:
    job = {"kind": "route", "length_km": 9, "revisit_min": 60, "wind_ms": 5.0}
    types = {"big": {"carries": {"mini": 2}}, "mini": {"job_min": 8.0}}
    folder = _folder(tmp_path, job, types)
    b = type_brief(load_team(folder / "team.yaml"), folder, "mini")[0]
    # into the wind at 15 m/s: 8 + 2 km (2.2 min) + 5 of docking + 9 km (10 min)
    assert b.endurance_min == pytest.approx(25.2, abs=0.05)
    types["mini"]["landing_km"] = 1.8  # 2 min
    folder = _folder(tmp_path, job, types)
    b = type_brief(load_team(folder / "team.yaml"), folder, "mini")[0]
    assert b.endurance_min == pytest.approx(17.2, abs=0.05)
    with pytest.raises(TeamError, match="is for a mini"):
        parse_team({"mission": "m", "job": job, "types": {"big": {"job_min": 3}}})


def test_auto_counts_and_a_given_number_wins(tmp_path: Path) -> None:
    job = {"kind": "route", "length_km": 24, "revisit_min": 15, **NO_WIND}
    types = {"big": {"copies": "auto", "carries": {"mini": 2}}, "mini": {"copies": "auto"}}
    folder = _folder(tmp_path, job, types, big={"endurance_min": 60})
    team, sizes = sized(load_team(folder / "team.yaml"), folder)
    assert (sizes["big"].copies, sizes["mini"].copies) == (4, 8)
    assert team.copies("mini") == 8 and "not planned on" in sizes["mini"].why
    folder = _folder(tmp_path, job, {"a": {"copies": 2}}, a={"endurance_min": 60})
    size = sized(load_team(folder / "team.yaml"), folder)[1]["a"]
    assert (size.copies, size.needed, size.spares) == (2, 4, 1)
    assert "every 27 min" in size.achieves and "the job needs 4" in size.why


def test_auto_is_never_zero_and_an_impossible_job_names_the_block(tmp_path: Path) -> None:
    tiny = {"kind": "route", "length_km": 0.1, "revisit_min": 9000, **NO_WIND}
    folder = _folder(tmp_path, tiny, {"a": {"copies": "auto"}})
    assert sized(load_team(folder / "team.yaml"), folder)[1]["a"].copies == 1
    far = {"kind": "always_on", "distance_km": 50, **NO_WIND}
    folder = _folder(tmp_path, far, {"a": {"copies": "auto"}}, a={"endurance_min": 30})
    with pytest.raises(TeamError, match="the way to the station and back takes 83 min"):
        sized(load_team(folder / "team.yaml"), folder)
    windy = {"kind": "route", "length_km": 5, "revisit_min": 60, "wind_ms": 25.0}
    folder = _folder(tmp_path, windy, {"a": {"copies": "auto"}})
    with pytest.raises(TeamError, match="wind"):
        sized(load_team(folder / "team.yaml"), folder)


def test_the_plain_test_says_when_the_team_is_not_needed(tmp_path: Path) -> None:
    folder = Path(shutil.copytree(TEAMS / "two_minis", tmp_path / "t"))
    team, sizes = sized(load_team(folder / "team.yaml"), folder)
    first = "The patrol needs only the carrier. "
    assert plain_test(team, sizes) == f"{first}The minis take the close photos."
    minis = {**team.types, "mini": team.types["mini"].model_copy(update={"does": None})}
    silent = plain_test(team.model_copy(update={"types": minis}), sizes)
    assert silent == f"{first}The minis do a job of their own, which team.yaml leaves out."
    few = {**sizes, "mini": replace(sizes["mini"], copies=1)}
    assert plain_test(team, few) == f"{first}The mini is there to take the close photos."
    small = {**sizes, "carrier": replace(sizes["carrier"], needed=3)}
    told = "The patrol needs 3 copies of the carrier, and the team has 1: it is too small. The"
    assert plain_test(team, small).startswith(told)
    job = {"kind": "route", "length_km": 24, "revisit_min": 15, **NO_WIND}
    folder = _folder(tmp_path, job, {"a": {"copies": "auto"}}, a={"endurance_min": 60})
    line = plain_test(*sized(load_team(folder / "team.yaml"), folder))
    assert line == "This job needs all 4 copies of a; one alone is not enough."
    folder = _folder(tmp_path, job, {"a": {"copies": 2}}, a={"endurance_min": 60})
    assert "too small" in plain_test(*sized(load_team(folder / "team.yaml"), folder))


def test_a_brief_the_team_wrote_follows_the_job_until_the_user_edits_it(tmp_path: Path) -> None:
    job = {"kind": "route", "length_km": 10, "revisit_min": 60, "wind_ms": 0.0}
    folder = _folder(tmp_path, job, {"a": {}})
    path = folder / "a" / "brief.yaml"
    yours = path.read_bytes()

    def brief() -> Brief:
        return type_brief(load_team(folder / "team.yaml"), folder, "a")[0]

    write_brief(folder / "a", brief())
    assert path.with_name(YOURS).read_bytes() == yours and brief().range_km == 20.0
    text = (
        (folder / "team.yaml").read_text(encoding="utf-8").replace("length_km: 10", "length_km: 7")
    )
    (folder / "team.yaml").write_text(text, encoding="utf-8")
    assert brief().range_km == 14.0  # not the 20 km that team-run wrote into brief.yaml
    write_brief(folder / "a", brief())
    edited = path.read_text(encoding="utf-8").replace("range_km: 14.0", "range_km: 3.0")
    path.write_text(edited, encoding="utf-8")
    assert brief().range_km == 3.0
    write_brief(folder / "a", brief())
    assert path.read_text(encoding="utf-8") == edited  # nothing to add: left alone


def test_the_hook_lets_a_teams_brief_leave_its_range_to_the_job(tmp_path: Path) -> None:
    job = {"kind": "route", "length_km": 10, "revisit_min": 60}
    (tmp_path / "designs" / "t").mkdir(parents=True)
    folder = _folder(tmp_path / "designs" / "t", job, {"a": {}})

    def hook() -> int:
        event = json.dumps({"tool_input": {"file_path": str(folder / "a" / "brief.yaml")}})
        run = subprocess.run(
            [sys.executable, str(HOOK)], input=event, text=True, capture_output=True, check=False
        )
        return run.returncode

    assert hook() == 0
    (folder / "team.yaml").unlink()
    assert hook() == 2


def test_the_advice_and_the_report(tmp_path: Path) -> None:
    job = {"kind": "route", "length_km": 10, "revisit_min": 60}
    briefs = {n: {"endurance_min": 40} for n in ("a", "b", "c")}
    folder = _folder(tmp_path, job, {"a": {}, "b": {"copies": 2}, "c": {}}, **briefs)
    team, sizes = sized(load_team(folder / "team.yaml"), folder)
    swaps: dict[tuple[str, str], Swap | str] = {
        p: Swap(-0.5, "energy") for p in pairs(team, ["a", "b", "c"])
    }
    swaps |= {(n, n): Swap(0.02, "stall") for n in ("a", "b", "c")}
    swaps[("a", "b")] = Swap(-0.02, "energy")
    swaps[("c", "a")] = "AeroError: no lift"
    told = advice(swaps, sizes)
    assert len(told) == 1 and "3 copies of a" in told[0] and "You decide" in told[0]
    lines = report_lines(team, sizes, swaps)
    assert lines[0] == plain_test(team, sizes) and any("cannot fly it" in x for x in lines)
    swaps[("b", "a")] = Swap(0.0, "stall")
    assert len(advice(swaps, sizes)) == 1  # both ways round is still one recommendation


def _finished(**changes: float) -> tuple[Brief, Requirements, Design, CheckReport]:
    """A reference drone finished for a brief, and what verify says about it."""
    from aeroforge.cg_rule import evaluate_placed
    from aeroforge.derive import design_requirements
    from aeroforge.mass import BASIS_OWN
    from aeroforge.reference import reference_genome

    b = Brief.model_validate(PLAIN | changes)
    req = design_requirements(b)
    return b, req, *evaluate_placed(reference_genome("conventional"), b, req, BASIS_OWN)


@pytest.mark.slow
def test_a_finished_drone_on_its_own_brief_and_on_another_kind_of_job() -> None:
    slow = _finished(cruise_speed_ms=14.0, endurance_min=80.0)
    fast = _finished(cruise_speed_ms=24.0, dash_speed_ms=30.0, endurance_min=10.0)
    own = {}
    for key, (b, req, d, verified) in {"slow": slow, "fast": fast}.items():
        again = check_as_built(d, req, b, req)
        for one, two in zip(again.checks, verified.checks, strict=True):
            assert one.id == two.id and one.margin == pytest.approx(two.margin, abs=0.01), one.id
        own[key] = smallest(again, {})
    b, req, d, _ = fast
    on_slow = smallest(check_as_built(d, req, slow[0], slow[1]), {})
    assert on_slow.margin < own["slow"].margin - 0.05  # 10 min of battery is not 80
    swaps: dict[tuple[str, str], Swap | str] = {
        ("fast", "slow"): on_slow,
        ("slow", "slow"): own["slow"],
    }
    assert advice(swaps, {}) == []
    twin = smallest(check_as_built(d, req, b, req), {})  # a second type with the same brief
    assert twin.margin >= own["fast"].margin - 0.05
