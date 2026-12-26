"""T5: minis on the wingtips: the docking checks, the docked page's words, and what is done again
when the mini changes. The two fixtures are real designs: a twin-engine carrier with two minis, and
with one on the right."""

import dataclasses
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
from test_t3_team_run import fake_stages

from aeroforge import dock_checks, dock_path, dock_state, mini_file, team_stages, team_work
from aeroforge.acceptance import accepted, critic_ids, feasible_first
from aeroforge.brief import load_brief
from aeroforge.checks import CheckReport, evaluate
from aeroforge.constants import number
from aeroforge.dock_checks import judged, with_docking
from aeroforge.dock_page import words
from aeroforge.docked import BOTH, LEFT, RIGHT, docked_design, main_wing, tip, tip_spar_m
from aeroforge.internals import _spar_items
from aeroforge.mass import BASIS_OWN
from aeroforge.mini_file import with_mini, write_mini
from aeroforge.models import Brief, Carries, Design, Requirements
from aeroforge.physics_cli import load_design
from aeroforge.reference import reference_genome
from aeroforge.team import load_team
from aeroforge.team_brief import type_brief
from aeroforge.team_state import read_state
from aeroforge.tunnel_page import UNITS, units_for
from aeroforge.wishes import misses, told

FIXTURES = Path(__file__).parent / "fixtures"
Carrier = tuple[Design, CheckReport, Brief, Requirements]


def _carrier(name: str) -> Carrier:
    home = FIXTURES / "docked" / name
    text = (home / "requirements.json").read_text(encoding="utf-8")
    req = with_mini(home, Requirements.model_validate_json(text))
    report = CheckReport.model_validate_json((home / "check.json").read_text(encoding="utf-8"))
    own = [c for c in report.checks if not c.id.startswith("dock_")]
    bar = [i for i in report.bar if not i.startswith("dock_")]
    report = report.model_copy(update={"checks": tuple(own), "bar": tuple(bar)})
    return load_design(home / "design.yaml"), report, load_brief(home / "brief.yaml"), req


@pytest.fixture(scope="module")
def two() -> Carrier:
    return _carrier("two")


@pytest.fixture(scope="module")
def one() -> Carrier:
    return _carrier("one")


def test_two_minis_leave_no_roll_and_no_yaw(two: Carrier) -> None:
    results, info = judged(*two)
    assert [r.id for r in results if not r.passed] == []
    docked, *_, alone = info.states
    assert (docked.name, alone.name) == ("docked", "alone")
    assert abs(docked.aileron_deg) < 0.02 and abs(docked.cg_m[1]) < 1e-9
    pull = docked.thrust_n
    assert pull["prop1_L"] == pytest.approx(pull["prop1_R"], rel=1e-3)
    assert pull["mini left prop0"] == pytest.approx(pull["mini right prop0"], rel=1e-3)
    text = "\n".join(words("carrier", two[3].carries, results, info))  # type: ignore[arg-type]
    for said in ("| docked |", "| one mini left |", "| alone |", "Docking in the air", "catapult"):
        assert said in text


def test_one_mini_is_held_by_aileron_and_motors_and_joins_the_bar(one: Carrier) -> None:
    d, report, b, req = one
    out = with_docking(d, report, b, req)
    ids = {r.id for r in out.checks}
    assert out.feasible and {"dock_lopsided", "dock_path", "dock_failed"} <= ids
    assert {"dock_lopsided", "dock_path"} <= set(out.bar)
    lop = next(r for r in out.checks if r.id == "dock_lopsided").detail
    assert 0.3 < abs(float(lop["aileron_cruise_deg"])) < 5.0  # type: ignore[arg-type]
    assert abs(float(lop["aileron_slow_deg"])) > abs(float(lop["aileron_cruise_deg"]))  # type: ignore[arg-type]


@pytest.mark.parametrize("side", [LEFT, RIGHT])
def test_the_mini_sits_against_the_wingtip(one: Carrier, side: str) -> None:
    d, req = one[0], one[3]
    assert req.carries is not None
    whole = docked_design(d, req.carries.design, side, 0.0)
    added = [s for s in whole.surfaces if s.name.startswith("mini_")]
    ys = [sec.le_m[1] for s in added for sec in s.sections]
    end = tip(main_wing(d)).le_m[1]
    near, far = (min(ys), max(ys)) if side == RIGHT else (-max(ys), -min(ys))
    assert near == pytest.approx(end, abs=0.03) and far > end + 0.3
    assert not any(s.mirrored for s in added)


@pytest.mark.parametrize("side", [LEFT, RIGHT, BOTH])
@pytest.mark.parametrize("angle_deg", [-4.0, 0.0, 4.0])
def test_the_spar_tubes_meet_at_the_joint(
    two: Carrier, one: Carrier, side: str, angle_deg: float
) -> None:
    """The drawn tubes, on wings with camber, twist and incidence, at any angle of the mini."""
    for d, _, _, req in (two, one):
        assert req.carries is not None
        wing, c = main_wing(d), req.carries.design
        bent = tuple(
            x.model_copy(update={"twist_deg": x.twist_deg - 3.0 * k})
            for k, x in enumerate(wing.sections)
        )
        turned = wing.model_copy(update={"sections": bent, "incidence_deg": 2.0})
        d = d.model_copy(update={"surfaces": tuple(turned if s is wing else s for s in d.surfaces)})
        whole = docked_design(d, c, side, angle_deg)
        name = f"mini_{main_wing(c).name}_in"
        inner = next(s for s in whole.surfaces if s.name == name)
        end, own = (np.array(_spar_items(s)[0].path_m[-1]) for s in (inner, turned))
        assert np.allclose(own, tip_spar_m(turned), atol=1e-9)
        own = own * ([1.0, -1.0, 1.0] if side == LEFT else [1.0, 1.0, 1.0])
        assert np.linalg.norm(end - own) < 0.0005


def test_the_path_ends_with_the_pin_clear_of_the_funnel() -> None:
    ends = [out for _, out in dock_path.path_places()][-2:]
    assert ends == [pytest.approx(number("dock_pin_m") + 0.01)] * 2
    assert number("dock_pin_m") == 0.04


def test_a_propeller_too_close_to_the_line_fails_the_path(
    one: Carrier, monkeypatch: pytest.MonkeyPatch
) -> None:
    d, _, b, req = one
    x = dock_checks._case(d, b, req)
    good = {r.id: r for r in dock_checks.docking(x, dock_checks.Docking())}["dock_path"]
    real = dock_path.sampled

    def near_the_tip(design: Design, c: Carries) -> dock_path.Points:
        p = real(design, c)
        beside = tip(main_wing(design)).le_m + np.array([0.1, -0.05, 0.0])
        return dataclasses.replace(p, carrier_props=np.vstack([p.carrier_props, beside]))

    monkeypatch.setattr(dock_checks, "sampled", near_the_tip)
    bad = {r.id: r for r in dock_checks.docking(x, dock_checks.Docking())}["dock_path"]
    assert good.passed and not bad.passed


def test_a_carrier_that_flies_only_with_its_minis_on_fails_its_own_checks(two: Carrier) -> None:
    """The carrier's own checks are always made without the minis, whose motors would help."""
    d, _, b, req = two
    weak = req.model_copy(update={"battery_wh": 0.3 * req.battery_wh})
    report = evaluate(reference_genome("twin_engine"), b, weak, 2, BASIS_OWN)[1]
    assert not next(r for r in report.checks if r.id == "energy").passed
    out = with_docking(d, report, b, req)
    assert not out.feasible and next(r for r in out.checks if r.id == "dock_way_out").passed


def test_a_drone_that_carries_nothing_has_no_trace_of_docking(req: Requirements) -> None:
    assert req.carries is None and "dock" not in req.model_dump_json()
    assert "carries" not in req.model_dump_json()
    team = load_team(FIXTURES / "teams" / "one_drone" / "team.yaml")
    b, _ = type_brief(team, FIXTURES / "teams" / "one_drone", "scout")
    assert b.dock_kg is None and "dock" not in b.model_dump_json()


def test_another_mini_repeats_only_the_last_stages_of_the_carrier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, one: Carrier
) -> None:
    folder = Path(shutil.copytree(FIXTURES / "teams" / "one_mini", tmp_path / "one_mini"))
    monkeypatch.setattr(team_work, "STAGES", fake_stages() | {"mini": team_stages.STAGES["mini"]})
    monkeypatch.setattr(team_work, "SETTLE_S", 0.0)
    monkeypatch.setattr(team_work, "worker_pool", lambda _n: _Threads(1))
    made: list[str] = []
    monkeypatch.setattr(mini_file, "measure", lambda _home, fid: {"finalist": fid})
    monkeypatch.setattr(mini_file, "carried", lambda *_: one[3].carries)

    def stamp(_team: object, _name: str, finalist: Path) -> str:
        made.append(finalist.name)
        return (finalist.parents[1] / "search.txt").read_text(encoding="utf-8")

    monkeypatch.setattr(mini_file, "stamp", stamp)

    def run(only: str | None = None) -> None:
        team_work.work(folder, only, {}, tmp_path / "history.jsonl", 1, time.time())
        assert {t["status"] for t in read_state(folder)["types"].values()} == {"done"}

    def calls(name: str) -> int:
        return (folder / "calls.txt").read_text(encoding="utf-8").split("\n").count(name)

    run()
    keep = {n: (folder / "carrier" / n).read_bytes() for n in ("finalists.json", "search.txt")}
    assert json.loads((folder / "carrier" / "mini.json").read_text(encoding="utf-8"))
    run()  # the same mini: nothing is repeated
    assert calls("carrier verify") == 1
    run("mini")
    assert {n: (folder / "carrier" / n).read_bytes() for n in keep} == keep
    assert [calls(f"carrier {s}") for s in ("search", "refine", "verify", "show")] == [1, 1, 2, 2]
    assert (folder / "carrier" / "older" / "1" / "verified.json").is_file()
    assert not (folder / "carrier" / "older" / "1" / "finalists.json").exists()


class _Threads(ThreadPoolExecutor):
    """The part of a worker pool that a stand-in stage uses, in this process."""

    def wait_for_idle_worker(self, _limit_s: float) -> bool:
        return True


def test_the_mini_file_is_rewritten_only_when_it_changes(tmp_path: Path, one: Carrier) -> None:
    c = one[3].carries
    assert c is not None
    assert write_mini(tmp_path, c) and not write_mini(tmp_path, c)
    assert write_mini(tmp_path, c.model_copy(update={"mass_kg": c.mass_kg + 0.1}))


def test_the_weight_table_of_a_carrier_names_its_joints_and_adds_up(two: Carrier) -> None:
    from aeroforge.mass import total_mass_kg
    from aeroforge.mass_report import mass_breakdown_rows, part_masses_kg
    from aeroforge.missing_mass import flown_items

    d, _, b, req = two
    parts = part_masses_kg(d, req, b.payload_mass_kg)
    assert parts["wingtip_joints"] == req.dock_kg
    assert sum(parts.values()) == pytest.approx(total_mass_kg(flown_items(d, req, 0.2)), rel=1e-9)
    assert any("wingtip_joints" in row for row in mass_breakdown_rows(d, req, 0.2))


def test_no_state_is_listed_twice(two: Carrier, one: Carrier) -> None:
    for x in (two, one):
        states = [(s.name, round(s.speed_ms, 1)) for s in judged(*x)[1].states]
        assert len(set(states)) == len(states)


def _row(fid: str, style: float = 0.5, **more: object) -> dict:
    row = {"id": fid, "refine": "REPAIRED", "passable": True, "feasible": True, "failed": []}
    return row | {"short": {}, "style": style} | more


def test_finalists_with_the_asked_propellers_come_first(two: Carrier) -> None:
    twin = two[0]
    assert misses(twin, 2) == {} == misses(twin, None)
    lacks = misses(twin, 1)
    assert lacks == {"propellers": "has 2 propellers of its own, not the 1 asked for"}
    broken = {"refine": "BEST_EFFORT", "failed": ["power"], "short": {"power": 0.1}}
    rows = [
        _row("f00", misses=lacks),
        _row("f01", misses=lacks),
        _row("f02", **broken),
        _row("f03"),
        _row("f04"),
    ]
    assert accepted(rows, 9, 3) == ["f03", "f04", "f00"]  # one that fails never moves up
    order = feasible_first([r["id"] for r in rows], rows, False)
    assert order == ["f03", "f04", "f00", "f01", "f02"]
    assert critic_ids(order, rows, 3) == ["f03", "f04"]  # looks choose among those that have them
    none = [_row("f00", misses=lacks), _row("f01", misses=lacks)]
    assert critic_ids(["f01", "f00"], none, 3) == ["f01", "f00"]
    assert told(rows[3], rows) == ""
    assert told(rows[0], rows) == "It has 2 propellers of its own, not the 1 asked for."
    assert "no finalist that passes does better" in told(none[0], none)


def test_air_lines_fit_the_page_at_any_size() -> None:
    assert units_for([-0.2, 0.6, 1.5]) == UNITS  # a drone: the format of every page so far
    for span in (4.5, 6.0, 40.0):
        assert 32767 * 0.99 < units_for([-0.2, 0.9, span]) * max(span, 0.9 + 0.8 * span) <= 32767


def test_a_balance_point_off_the_middle_takes_the_same_aileron_docked_and_alone(
    two: Carrier,
) -> None:
    d, _, b, req = two
    x = dock_checks._case(d, b, req)
    first, *rest = x.items
    beside = first.model_copy(update={"xyz_m": (first.xyz_m[0], -0.1, first.xyz_m[2])})
    x = dataclasses.replace(x, items=(beside, *rest))
    v = x.cruise_ms
    here, both = dock_state.alone(x), dock_state.Held(x, BOTH, v).at(v)[1]
    assert here.cg_m[1] < 0 < here.aileron_deg  # heavy on the left: hold the left wing up
    assert here.aileron_deg == pytest.approx(both.aileron_deg, abs=0.05)
