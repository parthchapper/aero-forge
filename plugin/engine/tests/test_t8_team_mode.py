"""T8: `/forge team`. The instructions name real commands and fields, and a whole team goes from
team.yaml to its pages at small budgets."""

import json
import re
import shutil
import time
from pathlib import Path

import pytest
import yaml
from conftest import use_small_grid
from pydantic import ValidationError
from test_t3_team_run import _keep_one

from aeroforge import team_stages, team_work
from aeroforge.controls import table
from aeroforge.models import Brief
from aeroforge.team import DroneType, parse_team
from aeroforge.team_cli import TEAM_COMMANDS
from aeroforge.team_stages import STAGES, Job
from aeroforge.time_split import Numbers

PLUGIN = Path(__file__).resolve().parents[2]
SKILL = PLUGIN / "skills" / "forge" / "SKILL.md"
GUIDE = PLUGIN / "skills" / "forge" / "controls-guide.md"
TEAMS = Path(__file__).parent / "fixtures" / "teams"


def _part_d() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    return text.split("## D. A team")[1].split("## Cue table")[0]


def test_the_team_file_of_the_guide_is_a_good_one() -> None:
    raw = yaml.safe_load(_part_d().split("```yaml\n")[1].split("```")[0])
    team = parse_team(raw)
    assert team.carried("carrier") == ("mini", 2) and team.types["mini"].alienness == 0.8


def test_the_guide_names_real_jobs_and_fields() -> None:
    text = _part_d()
    rows = re.findall(r"^\| .* \| `kind: (\w+)`(.*) \|$", text, re.M)
    assert {k for k, _ in rows} == {"route", "area", "points", "always_on"}
    for kind, rest in rows:
        job = {n: 1 for n in re.findall(r"`(\w+)`", rest)}
        parse_team({"mission": "m", "job": {"kind": kind} | job, "types": {"a": {}}})
    told = set(re.findall(r"^   - `(\w+)`", text, re.M)) | {"side", "air_docking", "landing_km"}
    assert told <= set(DroneType.model_fields)
    for name in re.findall(r"`(\w+_\w+)`", text):
        known = name in table() or name in Brief.model_fields or name in DroneType.model_fields
        assert known or name in {"plain_test", "expected_min", "always_on"} | _job_fields(), name


def _job_fields() -> set[str]:
    out = {"length_km", "revisit_min", "area_km2", "strip_m", "time_limit_min", "spacing_km"}
    return out | {"minutes_each", "distance_km", "turnaround_min"}


def test_the_skill_has_the_team_mode_and_only_real_commands() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert "## team" in text and len(text.splitlines()) <= 100
    assert "/forge team" in yaml.safe_load(text.split("---")[1])["description"]
    used = set(re.findall(r"team-\w+", text + _part_d()))
    assert used <= set(TEAM_COMMANDS) and {"team-plan", "team-run", "team-finish"} <= used
    new = text.split("## new")[1].split("\n## ")[0]
    assert "one drone or a team?" in new
    team = text.split("## team")[1].split("\n## ")[0]
    assert "at most 3" in team and "go" in team


def test_the_readme_says_what_a_team_is_and_where_it_ends() -> None:
    text = (PLUGIN / "README.md").read_text(encoding="utf-8")
    part = text.split("## Teams")[1].split("## Outputs")[0]
    for word in ("--minutes", "copies: auto", "team.html", "unproven", "permission to fly"):
        assert word in part


def test_a_job_with_a_wrong_field_is_refused() -> None:
    from aeroforge.team import TeamError

    with pytest.raises((TeamError, ValidationError)):
        parse_team({"mission": "m", "job": {"kind": "route", "km": 3}, "types": {"a": {}}})


@pytest.mark.slow
@pytest.mark.parametrize("name", ["ten_copies", "two_types", "two_minis"])
def test_a_team_from_its_file_to_its_pages(name: str, tmp_path: Path) -> None:
    """The real stages at small budgets, one finalist of each type. (one_mini: test_t3_team_run)"""
    from aeroforge.team_finish import team_finish_cmd

    # seed 5 leaves two_minis one hopeless mini, too thin for its battery hatch: nothing to build
    seed = 6 if name == "two_minis" else 5

    def search_short(job: Job) -> None:
        job.state.update(job.name, seed=seed)
        team_stages.search_stage(job)
        _keep_one(job.folder)

    folder, history = tmp_path / name, tmp_path / "history.jsonl"
    shutil.copytree(TEAMS / name, folder)
    team = yaml.safe_load((folder / "team.yaml").read_text(encoding="utf-8"))
    stages = {k: v for k, v in STAGES.items() if k != "show"} | {"search": search_short}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(team_work, "STAGES", stages)
        patch.setattr(team_work, "SETTLE_S", 0.0)
        use_small_grid(patch)
        numbers = dict.fromkeys(team["types"], Numbers(20, 2))
        assert team_work.work(folder, None, numbers, history, 2, time.time()) == 0
    out, _ = team_finish_cmd(folder, history, 2)
    types = dict(out["types"])  # type: ignore[call-overload]
    assert set(types) == set(team["types"])
    assert not [t for t in types.values() if t.startswith(("skipped", "problem"))], types
    text = (folder / "team.md").read_text(encoding="utf-8")
    assert text.startswith(str(out["note"])) and "## Limits" in text
    page = (folder / "team.html").read_text(encoding="utf-8")
    held = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)
    assert held is not None
    drawn = {t["name"]: t for t in json.loads(held.group(1))["types"]}
    assert set(drawn) == set(types)
    apart = len(types) > 1
    assert (folder / "team_parts.csv").is_file() == apart
    assert all((len(t["modules"]) > 1) == apart for t in drawn.values())
    for kind in types:
        assert {w for _, w in drawn[kind]["links"]} >= {"3D viewer", "wind tunnel", "report"}
    if name == "ten_copies":
        assert [t["copies"] for t in drawn.values()] == [10]
    if name == "two_minis":
        assert drawn["carrier"]["docks"]["sides"] == [1, -1] and drawn["mini"]["copies"] == 2
        assert "docked, in the wind tunnel" in {w for _, w in drawn["carrier"]["links"]}
