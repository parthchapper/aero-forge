"""P1: the own-mass basis. The search stays on "baseline" (unchanged, byte-identical values);
`check --mass-basis own` and refine judge a design at the sum of its component masses.

The P1 reference finalists (tests/fixtures/p1_ref/) were searched once on the P1 test brief
(missions/p1_coastline.yaml); no test here re-runs a search."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from aeroforge.brief import load_brief
from aeroforge.checks import CheckReport, CheckResult, evaluate, run_checks
from aeroforge.constants import load_table
from aeroforge.derive import derive
from aeroforge.errors import SpecError
from aeroforge.mass import MASS_BASES, installed_power_w, own_weight_kg, total_mass_kg
from aeroforge.models import Brief, Requirements
from aeroforge.physics_cli import (
    BRIEF_FILE,
    CHECK_FILE,
    REQUIREMENTS_FILE,
    check_cmd,
    check_file,
)
from aeroforge.prepare import prepare
from aeroforge.prepared_aero import prepared_aero
from aeroforge.reference import reference_genome, reference_names
from aeroforge.report import _check_rows

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
P1_BRIEF = FIXTURES / "missions" / "p1_coastline.yaml"
GOLDEN = P1_REF / "golden_main_baseline.json"  # 1.0.0 (bbf39f1), refrozen in P2 (user-approved)
TOL = 1e-9


def _p1() -> tuple[Brief, Requirements, list[dict]]:
    """P1 brief, its requirements (committed) and the 10 reference finalists."""
    b = load_brief(P1_BRIEF)
    req = Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))
    finalists = json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    return b, req, finalists


def _same(old: object, new: object, path: str = "") -> None:
    """Every field of the 1.0 value is present and equal (floats to 1e-9 relative)."""
    if isinstance(old, dict):
        assert isinstance(new, dict) and set(old) == set(new), path
        for key, value in old.items():
            _same(value, new[key], f"{path}.{key}")
    elif isinstance(old, list):
        assert isinstance(new, list) and len(old) == len(new), path
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            _same(a, b, f"{path}[{i}]")
    elif isinstance(old, float):
        assert new == pytest.approx(old, rel=TOL, abs=1e-12), path
    else:
        assert old == new, path


def test_the_default_basis_is_baseline_and_adds_nothing(
    sample_brief: Brief, sample_req: Requirements
) -> None:
    g = reference_genome("conventional")
    _, default = evaluate(g, sample_brief, sample_req, 1)
    _, explicit = evaluate(g, sample_brief, sample_req, 1, "baseline")
    assert default.model_dump_json() == explicit.model_dump_json()
    assert all("basis" not in c.detail for c in default.checks) and default.notes == ()


def _golden() -> dict:
    return json.loads(GOLDEN.read_text("utf-8"))


def test_baseline_values_equal_what_the_1_0_code_gave_for_every_reference_at_tier_1(
    sample_brief: Brief,
) -> None:
    golden = _golden()
    req = Requirements.model_validate(golden["req"])  # derive's last digit varies by machine
    assert set(golden["tier1"]) == set(reference_names())
    for name, expected in golden["tier1"].items():
        _, report = evaluate(reference_genome(name), sample_brief, req, 1, "baseline")
        _same(expected, json.loads(report.model_dump_json()), name)


@pytest.mark.slow
def test_baseline_values_equal_what_the_1_0_code_gave_at_tier_2(sample_brief: Brief) -> None:
    """Three references on the sample brief and the P1 finalists f00-f02 on the P1 brief."""
    golden = _golden()
    req = Requirements.model_validate(golden["req"])
    for name, expected in golden["tier2"].items():
        _, report = evaluate(reference_genome(name), sample_brief, req, 2, "baseline")
        _same(expected, json.loads(report.model_dump_json()), name)
    brief, p1_req, finalists = _p1()
    genomes = {f["id"]: np.array(f["genome"]) for f in finalists}
    assert set(golden["p1_tier2"]) == {"f00", "f01", "f02"}
    for fid, expected in golden["p1_tier2"].items():
        _, report = evaluate(genomes[fid], brief, p1_req, 2, "baseline")
        _same(expected, json.loads(report.model_dump_json()), fid)


def test_an_unknown_mass_basis_is_refused(sample_brief: Brief, sample_req: Requirements) -> None:
    """One validator (mass.require_mass_basis) for every layer, refusing before any work."""
    with pytest.raises(ValueError, match="mass_basis"):
        evaluate(reference_genome("conventional"), sample_brief, sample_req, 1, "heavy")
    with pytest.raises(ValueError, match="mass_basis"):
        run_checks(None, sample_brief, sample_req, 1, (), "Own")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="mass_basis"):
        own_weight_kg((), "")
    with pytest.raises(SpecError, match="--mass-basis"):
        check_cmd(Path("nowhere"), 1, "heavy")
    assert MASS_BASES == ("baseline", "own")


def test_own_basis_names_the_basis_of_every_check_and_says_so_in_the_notes(
    sample_brief: Brief, sample_req: Requirements
) -> None:
    _, report = evaluate(reference_genome("conventional"), sample_brief, sample_req, 1, "own")
    assert {c.id: c.detail["basis"] for c in report.checks} == {
        "stall": "own",
        "trim": "own",
        "static": "n/a",
        "lateral": "n/a",
        "mass": "both (component sum vs baseline MTOW)",
        "power": "own",
        "energy": "own",
        "structure": "own",
        "efficiency": "own",
        "fit": "n/a",
    }
    assert any(n.startswith("mass basis: own") for n in report.notes)
    power = next(c for c in report.checks if c.id == "power").detail
    assert power["installed_power_w"] == power["installed_power_w_as_built"]
    assert power["installed_power_w_scaled_to_own_mass"] != power["installed_power_w_as_built"]


def test_the_report_table_shows_a_basis_column_only_for_own_reports() -> None:
    plain = CheckResult(id="stall", margin=0.1, passed=True, detail={"x": 1.0})
    own = CheckResult(id="stall", margin=0.1, passed=True, detail={"x": 1.0, "basis": "own"})

    def rows(c: CheckResult) -> list[str]:
        return _check_rows(
            CheckReport(tier=1, feasible=True, violation=0.0, checks=(c,), passable=True)
        )

    assert rows(plain)[0] == "| check | result | margin | achieved |"
    assert rows(own)[0] == "| check | basis | result | margin | achieved |"
    assert rows(own)[2] == "| stall | own | PASS | +0.1000 | x 1 |"


def _equal_mass_report(brief: Brief, basis: str) -> CheckReport:
    """Tier-1 checks of the conventional reference where the baseline MTOW is exactly the
    component sum (the items are kept; only req.mtow_kg is set to their sum)."""
    req = derive(brief)
    p = prepare(reference_genome("conventional"), req, brief.payload_mass_kg)
    items, _ = prepared_aero(p, req, brief.payload_mass_kg, 1)
    equal = req.model_copy(update={"mtow_kg": total_mass_kg(items)})
    assert installed_power_w(equal) == installed_power_w(req, total_mass_kg(items))
    return run_checks(p.design, brief, equal, 1, items, basis)


def _margins(report: CheckReport) -> dict[str, float]:
    return {c.id: c.margin for c in report.checks}


@pytest.fixture
def no_corrections(monkeypatch: pytest.MonkeyPatch) -> None:
    """P5's validation corrections set to 1: these tests check that nothing else differs."""
    for key in ("correction_mass", "correction_stall_speed", "correction_cruise_power"):
        monkeypatch.setitem(load_table("checks")[key], "value", 1.0)


@pytest.mark.usefixtures("no_corrections")
def test_a_design_whose_mass_equals_the_baseline_gives_the_same_margins_in_both_bases(
    sample_brief: Brief,
) -> None:
    """Range mission: both bases size energy at P3, so every margin is identical."""
    ranged = sample_brief.model_copy(update={"endurance_min": None, "range_km": 30.0})
    base, own = _equal_mass_report(ranged, "baseline"), _equal_mass_report(ranged, "own")
    assert _margins(own) == pytest.approx(_margins(base), rel=1e-12, abs=1e-12)


@pytest.mark.usefixtures("no_corrections")
def test_with_equal_mass_an_endurance_mission_differs_only_in_the_energy_point(
    sample_brief: Brief,
) -> None:
    base, own = (
        _equal_mass_report(sample_brief, "baseline"),
        _equal_mass_report(sample_brief, "own"),
    )
    for c in base.checks:
        if c.id != "energy":
            assert _margins(own)[c.id] == pytest.approx(c.margin, rel=1e-12, abs=1e-12), c.id
    e_base = next(c for c in base.checks if c.id == "energy").detail
    e_own = next(c for c in own.checks if c.id == "energy").detail
    assert (e_base["point"], e_own["point"]) == ("P2", "P3")
    assert _margins(own)["energy"] < _margins(base)["energy"]


@pytest.mark.slow
def test_energy_at_cruise_is_at_least_energy_at_loiter_on_the_test_brief() -> None:
    brief, req, finalists = _p1()
    for f in finalists[:3]:
        _, report = evaluate(np.array(f["genome"]), brief, req, 1, "own")
        e = next(c for c in report.checks if c.id == "energy").detail
        assert e["point"] == "P3" and e["energy_need_j"] >= e["energy_need_loiter_j"]


@pytest.mark.slow
def test_own_margins_are_lower_than_baseline_when_own_mass_exceeds_the_baseline_mass() -> None:
    brief, req, finalists = _p1()
    heavy = 0
    for f in finalists:
        genome = np.array(f["genome"])
        _, base = evaluate(genome, brief, req, 1, "baseline")
        _, own = evaluate(genome, brief, req, 1, "own")
        mass = next(c for c in base.checks if c.id == "mass").detail
        if mass["component_sum_kg"] <= mass["mtow_kg"]:
            continue
        heavy += 1
        b, o = _margins(base), _margins(own)
        for cid in ("stall", "power", "energy"):
            assert o[cid] < b[cid], (f["id"], cid, o[cid], b[cid])
        if heavy == 3:
            break
    assert heavy >= 1, "no reference finalist is heavier than its baseline MTOW"


@pytest.mark.slow
def test_check_on_a_design_dir_writes_check_own_json_and_leaves_check_json(
    tmp_path: Path,
) -> None:
    shutil.copyfile(P1_BRIEF, tmp_path / BRIEF_FILE)
    shutil.copyfile(P1_REF / "requirements.json", tmp_path / REQUIREMENTS_FILE)
    shutil.copyfile(P1_REF / "finalists.json", tmp_path / "finalists.json")
    (tmp_path / "verified.json").write_text(json.dumps({"preferred": ["f01"]}), encoding="utf-8")
    summary, _ = check_cmd(tmp_path, 1, "own")
    assert summary["finalist"] == "f01" and summary["mass_basis"] == "own"
    written = json.loads((tmp_path / "check_own.json").read_text("utf-8"))
    assert all(c["detail"]["basis"] for c in written["checks"])
    assert not (tmp_path / "check.json").exists()
    other, _ = check_cmd(tmp_path, 1, "baseline", "f02")
    assert other["finalist"] == "f02" and (tmp_path / "check_baseline.json").is_file()


def test_check_file_keeps_check_json_only_for_a_baseline_design_yaml() -> None:
    assert check_file("baseline", in_dir=False) == CHECK_FILE
    assert check_file("own", in_dir=False) == "check_own.json"
    assert check_file("baseline", in_dir=True) == "check_baseline.json"
    assert check_file("own", in_dir=True) == "check_own.json"


def test_an_own_check_of_a_design_yaml_leaves_the_delivered_check_json_alone(
    tmp_path: Path, sample_brief: Brief, sample_req: Requirements
) -> None:
    """Audit A4: `check design.yaml --mass-basis own` used to overwrite check.json."""
    shutil.copyfile(FIXTURES / "brief_sample.yaml", tmp_path / BRIEF_FILE)
    (tmp_path / REQUIREMENTS_FILE).write_text(sample_req.model_dump_json(), encoding="utf-8")
    design = tmp_path / "design.yaml"
    design.write_text("reference: conventional\n", encoding="utf-8")
    base, _ = check_cmd(design, 1, "baseline")
    delivered = (tmp_path / CHECK_FILE).read_bytes()
    own, _ = check_cmd(design, 1, "own")
    assert (tmp_path / CHECK_FILE).read_bytes() == delivered
    assert (
        own["check"] == str(tmp_path / "check_own.json") and (tmp_path / "check_own.json").is_file()
    )
    assert (base["mass_basis"], own["mass_basis"]) == ("baseline", "own")
    assert "finalist" not in base
