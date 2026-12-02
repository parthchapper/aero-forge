"""P1 (Fix/plan2.md): the flight checks fly at the baseline MTOW or at the design's own mass."""

import json
from pathlib import Path

import numpy as np
import pytest

from aeroforge.brief import load_brief
from aeroforge.checks import CheckReport, evaluate, run_checks
from aeroforge.constants import number
from aeroforge.mass import flight_requirements, mass_items, total_mass_kg
from aeroforge.models import Brief, Design, Requirements
from aeroforge.prepare import prepare_tier2
from aeroforge.resolve import bounds_of

P1_REF = Path(__file__).parent / "fixtures" / "p1_ref"


@pytest.fixture(scope="module")
def brief() -> Brief:
    return load_brief(P1_REF / "brief.yaml")


@pytest.fixture(scope="module")
def req() -> Requirements:
    return Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def finalists() -> list[dict]:
    return json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]


@pytest.fixture(scope="module")
def pick(finalists: list[dict]) -> np.ndarray:
    order = json.loads((P1_REF / "verified.json").read_text("utf-8"))["order"]
    return np.array(next(f["genome"] for f in finalists if f["id"] == order[0]), float)


@pytest.fixture(scope="module")
def pick_design(pick: np.ndarray, brief: Brief, req: Requirements) -> Design:
    return prepare_tier2(pick, req, brief.payload_mass_kg, bounds_of(brief)).design


def _margins(r: CheckReport) -> dict[str, float]:
    return {c.id: c.margin for c in r.checks}


def test_the_baseline_basis_flies_at_the_requirements_themselves(
    pick_design: Design, brief: Brief, req: Requirements
) -> None:
    items = mass_items(pick_design, req, brief.payload_mass_kg)
    assert flight_requirements(req, items, "baseline") is req


def test_baseline_checks_are_byte_identical_to_the_frozen_search_reports(
    finalists: list[dict], brief: Brief, req: Requirements
) -> None:
    # finalists.json was written by the pre-P1 code (main 3bfb73b + CPU timeout) at tier 1
    for f in finalists:
        _, report = evaluate(np.array(f["genome"], float), brief, req, 1, "baseline")
        now = json.dumps(report.model_dump(mode="json")["checks"])
        assert now == json.dumps(f["report"]["checks"]), f["id"]


@pytest.mark.parametrize("mtow_scale", [None, 0.5])
def test_own_mass_moves_stall_and_energy_margins_by_the_sign_of_the_mass_gap(
    pick: np.ndarray, brief: Brief, req: Requirements, mtow_scale: float | None
) -> None:
    # P2 refreeze (user): the pick now weighs less than the frozen MTOW, so the direction is
    # asserted by sign; the 0.5 copy keeps the heavier case. Energy is sized at P2 (baseline) vs
    # P3 (own) for endurance briefs (P1 Deviation), so only the heavier case fixes its direction.
    # Power has no fixed direction: installed power scales with mass while the power required at
    # the fixed flight-point speeds is mostly parasite (P2 Deviation).
    design, _ = evaluate(pick, brief, req, 2, "own")
    own_kg = total_mass_kg(mass_items(design, req, brief.payload_mass_kg, "own"))
    r = req if mtow_scale is None else req.model_copy(update={"mtow_kg": mtow_scale * own_kg})
    design, own = evaluate(pick, brief, r, 2, "own")
    _, base = evaluate(pick, brief, r, 2, "baseline")
    heavier = total_mass_kg(mass_items(design, r, brief.payload_mass_kg, "own")) > r.mtow_kg
    assert heavier == (mtow_scale is not None)
    b, o = _margins(base), _margins(own)
    checked = ("stall", "energy") if heavier else ("stall",)
    assert all((o[c] < b[c]) == heavier for c in checked), {c: (b[c], o[c]) for c in checked}


@pytest.fixture(scope="module")
def equal_mass_pair(
    pick_design: Design, brief: Brief, req: Requirements
) -> tuple[CheckReport, CheckReport]:
    """Both bases on the pick with the baseline MTOW set to its own component sum."""
    items = mass_items(pick_design, req, brief.payload_mass_kg)
    closed = req.model_copy(update={"mtow_kg": total_mass_kg(items)})
    return tuple(  # type: ignore[return-value]
        run_checks(pick_design, brief, closed, 2, items, basis) for basis in ("baseline", "own")
    )


def test_own_mass_equal_to_baseline_gives_identical_checks_except_energy(
    equal_mass_pair: tuple[CheckReport, CheckReport],
) -> None:
    # Deviation (P1): energy is sized at P3 with the own basis, at P2 (loiter) with the baseline
    base, own = equal_mass_pair
    strip = [c for c in base.checks if c.id != "energy"]
    assert strip == [c for c in own.checks if c.id != "energy"]


def test_own_mass_equal_to_baseline_gives_identical_checks_on_a_range_mission(
    pick_design: Design, brief: Brief, req: Requirements
) -> None:
    # P1 audit A5: on a range brief both bases size energy at P3, so every check, energy
    # included, must match at equal mass (16 m/s for 45 min = 43.2 km)
    rng = brief.model_copy(update={"endurance_min": None, "range_km": 43.2})
    items = mass_items(pick_design, req, brief.payload_mass_kg)
    closed = req.model_copy(update={"mtow_kg": total_mass_kg(items)})
    base, own = (run_checks(pick_design, rng, closed, 1, items, b) for b in ("baseline", "own"))
    energy = [next(c for c in r.checks if c.id == "energy") for r in (base, own)]
    assert [c.detail["point"] for c in energy] == ["P3", "P3"]
    assert base.checks == own.checks


def test_energy_at_cruise_needs_at_least_the_loiter_energy_on_the_test_brief(
    equal_mass_pair: tuple[CheckReport, CheckReport],
) -> None:
    base, own = (next(c for c in r.checks if c.id == "energy") for r in equal_mass_pair)
    assert (base.detail["point"], own.detail["point"]) == ("P2", "P3")
    assert float(own.detail["electric_power_w"]) >= float(base.detail["electric_power_w"])


def test_report_md_states_the_basis_of_each_check(
    pick: np.ndarray, brief: Brief, req: Requirements
) -> None:
    from aeroforge.report import _check_rows

    _, own = evaluate(pick, brief, req, 1, "own")
    rows = {r.split("|")[1].strip(): r.split("|")[4].strip() for r in _check_rows(own)[2:]}
    assert rows["stall"] == "own" and rows["fit"] == "geometry"
    assert rows["mass"] == "own sum vs baseline MTOW"


def test_check_on_a_design_dir_keeps_the_delivered_check_json(tmp_path: Path) -> None:
    import shutil

    from aeroforge.physics_cli import check_cmd

    folder = shutil.copytree(P1_REF, tmp_path / "d")
    (folder / "check.json").write_text("delivered", encoding="utf-8")
    for basis in ("baseline", "own"):
        summary, _ = check_cmd(folder, 1, basis)
        assert summary["check"] == str(folder / f"check_{basis}.json")
    assert (folder / "check.json").read_text(encoding="utf-8") == "delivered"


def test_check_on_a_design_dir_checks_the_critics_pick_and_reports_both_bases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # P1 audit A3, A4: build delivers critique.json's pick, so check checks it and names it
    import shutil

    from aeroforge import deliver_cli
    from aeroforge.physics_cli import check_cmd

    folder = shutil.copytree(P1_REF, tmp_path / "d")
    monkeypatch.setattr(deliver_cli, "_order", lambda _f: ["f02", "f01", "f03"])
    summary, _ = check_cmd(folder, 1, "own")
    assert summary["finalist"] == "f02"
    power = summary["installed_power_w"]
    heavier = (
        summary["flight_mass_kg"]
        > json.loads((P1_REF / "requirements.json").read_text())["mtow_kg"]
    )
    # P2 refreeze (user): own installed power follows own mass, above or below the baseline
    assert isinstance(power, dict) and (power["own"] > power["baseline"]) == heavier


def _drive_kg(items: tuple) -> float:
    return sum(it.mass_kg for it in items if it.name.endswith("_drive"))


def test_own_basis_sizes_motor_and_esc_at_the_own_mass_installed_power(
    pick_design: Design, brief: Brief, req: Requirements
) -> None:
    own = mass_items(pick_design, req, brief.payload_mass_kg, "own")
    power_w = number("installed_power_w_per_kg") * total_mass_kg(own)
    per_w = 1 / number("motor_specific_power_w_per_kg") + 1 / number("esc_specific_power_w_per_kg")
    assert _drive_kg(own) == pytest.approx(power_w * per_w, rel=1e-12)


def test_own_basis_changes_only_the_drive_items(
    pick_design: Design, brief: Brief, req: Requirements
) -> None:
    base = mass_items(pick_design, req, brief.payload_mass_kg)
    own = mass_items(pick_design, req, brief.payload_mass_kg, "own")
    assert [it for it in base if not it.name.endswith("_drive")] == [
        it for it in own if not it.name.endswith("_drive")
    ]
