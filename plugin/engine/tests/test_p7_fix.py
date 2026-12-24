"""P7 release fix: the banner names every failed check, the own-mass target, the pick when nothing
passes, and no absolute path in testUpdate.md."""

import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from progress_log import LOG, relative_arg

import aeroforge.derive as derive_module
import aeroforge.spar_sizing as spar_sizing
from aeroforge.acceptance import accepted, closest_first, critic_ids, none_pass, pick_note
from aeroforge.checks import CheckReport, CheckResult
from aeroforge.constants import number
from aeroforge.derive import Guess, InfeasibleError, own_mass_target_kg
from aeroforge.flyable import LABEL, looks_only_banner
from aeroforge.genome import decode
from aeroforge.known_error import NOTE, known_error_rows, margins_needed
from aeroforge.mass import BASIS_OWN, installed_power_w
from aeroforge.models import Brief, Requirements
from aeroforge.own_mass import mass_margins, mass_target_kg, own_requirements
from aeroforge.reference import reference_genome
from aeroforge.report import _check_rows
from aeroforge.report_extra import with_pick_note
from aeroforge.spar_tubes import with_spar_tubes

FIXTURES = Path(__file__).parent / "fixtures"
F05 = FIXTURES / "p7_f05_check.json"  # check.json of the accepted 1.1 design (coastline-1-1-0)
F04 = FIXTURES / "p7_clean_install_f04_check.json"  # check.json of the 1.1.0 clean-install pick


def _failing(*ids: str) -> CheckReport:
    checks = tuple(CheckResult(id=i, margin=-0.1, passed=False, detail={}) for i in ids)
    return CheckReport(tier=2, feasible=False, violation=0.1, checks=checks, passable=False)


# --- the banner -----------------------------------------------------------------------------------


def test_the_banner_of_the_clean_install_pick_names_its_energy_shortfall() -> None:
    """f04 had under a third of the energy it needs and its banner said only `mass`."""
    report = CheckReport.model_validate_json(F04.read_text("utf-8"))
    margins = {c.id: c.margin for c in report.checks}
    assert margins["energy"] < -0.7 and margins["mass"] < 0.0
    assert looks_only_banner(report) == f"{LABEL}: mass, energy"


@pytest.mark.parametrize(
    "check",
    [
        "stall",
        "trim",
        "static",
        "lateral",
        "stall_order",
        "mass",
        "power",
        "energy",
        "structure",
        "efficiency",
        "fit",
    ],
)
def test_any_failed_check_is_named(check: str) -> None:
    assert looks_only_banner(_failing(check)) == f"{LABEL}: {check}"


# --- the known-error note -------------------------------------------------------------------------


def test_f05_passes_on_paper_only_in_stall_power_and_energy() -> None:
    """The accepted 1.1 design passes every check, three of them inside the P5 error."""
    report = CheckReport.model_validate_json(F05.read_text("utf-8"))
    assert report.feasible and looks_only_banner(report) == ""
    rows = known_error_rows(report)
    assert NOTE == "passes on paper; margin is smaller than the engine's known error"
    assert [r.split()[1].strip("*") for r in rows] == ["stall", "power", "energy"]
    assert all(NOTE in r for r in rows)
    assert _check_rows(report)[-3:] == rows


@pytest.mark.parametrize(
    ("check", "ratio", "margin_of"),
    [
        ("stall", "known_error_stall_speed", lambda limit, real: (limit - real) / limit),
        ("power", "known_error_cruise_power", lambda limit, real: (limit - real) / limit),
        ("energy", "known_error_cruise_power", lambda limit, real: (limit - real) / real),
    ],
)
def test_the_needed_margin_is_the_one_that_just_survives_the_error(
    check: str, ratio: str, margin_of: Callable[[float, float], float]
) -> None:
    """A design at that margin whose real value is off by the P5 ratio sits exactly at its limit."""
    assert margins_needed()[check][0] == pytest.approx(margin_of(number(ratio), 1.0))


def test_only_a_thin_pass_of_a_validated_check_gets_the_note() -> None:
    def rows(check: str, margin: float, **detail: float) -> list[str]:
        c = CheckResult(id=check, margin=margin, passed=margin >= 0.0, detail=detail)
        return known_error_rows(
            CheckReport(tier=2, feasible=True, violation=0.0, checks=(c,), passable=True)
        )

    assert rows("power", 0.43) and not rows("power", 0.45)
    assert rows("energy", 0.78) and not rows("energy", 0.80)
    assert rows("stall", 0.13) and not rows("stall", 0.14)
    assert not rows("power", -0.1), "a failed check does not pass on paper"
    assert not rows("trim", 0.01), "P5 gives no error for trim"
    assert not rows("power", 0.1, power=0.6), "thrust-to-weight is the thin part, not power"


# --- the mass target ------------------------------------------------------------------------------


@pytest.fixture
def req() -> Requirements:
    return Requirements.model_validate_json(
        (FIXTURES / "p1_ref" / "requirements.json").read_text("utf-8")
    )


def test_the_target_is_read_on_the_own_basis_only(req: Requirements) -> None:
    aimed = req.model_copy(update={"mass_target_kg": 2.0})
    assert mass_target_kg(aimed, own=True) == 2.0
    assert mass_target_kg(aimed, own=False) == req.mtow_kg
    assert mass_target_kg(req, own=True) == req.mtow_kg  # a file written before the target


def test_an_unset_target_leaves_the_file_as_it_was(req: Requirements) -> None:
    assert "mass_target_kg" not in json.loads(req.model_dump_json())
    aimed = req.model_copy(update={"mass_target_kg": 2.0})
    assert Requirements.model_validate_json(aimed.model_dump_json()) == aimed


def test_a_design_over_the_users_limit_fails_mass_even_under_the_target(req: Requirements) -> None:
    aimed = req.model_copy(update={"mtow_kg": 0.9, "mass_target_kg": 1.5})
    assert min(mass_margins(1.2, aimed, None, own=True)[0].values()) > 0.0
    margins, detail = mass_margins(1.2, aimed, 1.0, own=True)
    assert margins["closure"] > 0.0 and margins["mass_max"] == pytest.approx(-0.2)
    assert detail["mass_target_kg"] == 1.5


def test_only_refine_fits_the_motor_of_the_target(req: Requirements) -> None:
    aimed = req.model_copy(update={"mtow_kg": 1.0, "mass_target_kg": 1.5})
    per_kg = number("installed_power_w_per_kg")
    assert installed_power_w(aimed) == pytest.approx(per_kg)  # what the search reads
    assert installed_power_w(own_requirements(aimed)) == pytest.approx(1.5 * per_kg)
    assert own_requirements(req) == req  # a file written before the target


def test_the_target_never_passes_the_users_limit(
    sample_brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = []

    def closure(b: Brief, vs: float, ceiling: float, basis: str) -> tuple[Guess, float]:
        seen.append(basis)
        return Guess(1.5, 20.0, 1.0, 11.0), 11.0

    monkeypatch.setattr(derive_module, "_closure", closure)
    free = sample_brief.model_copy(update={"mass_max_kg": None})
    assert own_mass_target_kg(free) == 1.5
    assert own_mass_target_kg(free.model_copy(update={"mass_max_kg": 1.1})) == 1.1
    assert seen == [BASIS_OWN, BASIS_OWN]


def test_a_baseline_that_does_not_close_gives_no_target(
    sample_brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_a: object) -> None:
        raise InfeasibleError("stall", "too heavy")

    monkeypatch.setattr(derive_module, "_closure", refuse)
    assert own_mass_target_kg(sample_brief) is None


# --- the pick when nothing passes -----------------------------------------------------------------


def _row(fid: str, short: dict[str, float] | None, style: float = 0.5) -> dict:
    return {"id": fid, "refine": "PARTIAL", "feasible": False, "style": style, "short": short}


def test_the_closest_finalist_is_picked_not_the_first_or_the_best_looking() -> None:
    """The clean-install run: f04 (energy -0.71) was shown, f05 (mass -0.33) was not."""
    rows = [
        _row("f00", {"energy": 0.737, "mass": 0.519, "power": 0.439}, 0.99),
        _row("f04", {"energy": 0.711, "mass": 0.061}, 0.98),
        _row("f05", {"mass": 0.334}),
        _row("f06", None),
    ]
    order = closest_first(rows)
    assert none_pass(rows) and order == ["f05", "f04", "f00"]
    assert critic_ids(order, rows, 3) == ["f05"]
    assert "No finalist passes" in pick_note(rows) and "f05 (mass -0.33)" in pick_note(rows)


def test_looks_choose_only_among_equally_close_finalists() -> None:
    tie = number("pick_tie_shortfall") / 2
    rows = [
        _row("f00", {"mass": 0.10}),
        _row("f01", {"mass": 0.10 + tie}),
        _row("f02", {"mass": 0.30}, 0.99),
        _row("f03", {"mass": 0.10}, 0.9),
    ]
    assert closest_first(rows) == ["f03", "f00", "f01", "f02"]
    assert critic_ids(closest_first(rows), rows, 3) == ["f03", "f00", "f01"]


def test_a_repaired_finalist_late_in_the_list_is_kept() -> None:
    """Only f09 was repaired, and verify kept the first three passable ones instead."""
    rows = [
        {"id": f"f0{i}", "passable": True, "failed": ["power"], "refine": "PARTIAL"}
        for i in range(9)
    ]
    rows.append({"id": "f09", "passable": True, "failed": [], "refine": "REPAIRED"})
    assert accepted(rows, 9, 3) == ["f09", "f00", "f01"]
    assert critic_ids(["f09", "f00", "f01"], rows, 3) == ["f09"]


def test_the_rule_is_off_when_a_finalist_passes_or_none_was_refined() -> None:
    rows = [_row("f00", {"mass": 0.1}), {**_row("f01", {}), "refine": "REPAIRED"}]
    assert not none_pass(rows) and pick_note(rows) == ""
    assert critic_ids(["f01", "f00"], rows, 3) == ["f01"]
    old = [{"id": i, "refine": None, "feasible": False} for i in ("f00", "f01")]
    assert not none_pass(old) and critic_ids(["f01", "f00"], old, 1) == ["f01"]


def test_the_report_says_so_under_the_banner(tmp_path: Path) -> None:
    banner = f"{LABEL}: mass"
    text = f"{banner}\n\n# report\n"
    assert with_pick_note(text, banner, tmp_path) == text
    (tmp_path / "verified.json").write_text(json.dumps({"pick_note": "none pass"}), "utf-8")
    assert with_pick_note(text, banner, tmp_path) == f"{banner}\n\nnone pass\n\n# report\n"


# --- a fin added between two spar sizing passes ---------------------------------------------------


def test_a_fin_the_second_balance_adds_is_sized_too(
    sample_req: Requirements, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It stopped the whole refine of the 2026-12-24 run with KeyError 'surface1'."""
    full = decode(reference_genome("conventional"), sample_req)
    late = full.surfaces[-1].name
    first = full.model_copy(update={"surfaces": full.surfaces[:-1]})

    def prep(*args: object) -> SimpleNamespace:
        tubes = args[4] if len(args) > 4 else ()
        return SimpleNamespace(design=with_spar_tubes(full, tubes) if tubes else first)

    monkeypatch.setattr(spar_sizing, "prepare", prep)
    monkeypatch.setattr(spar_sizing, "_sizing_aero", lambda *_a: None)
    monkeypatch.setattr(spar_sizing, "side_loads_n", lambda *_a: {})
    tubes, _ = spar_sizing.sized_spars(np.zeros(3), sample_req, 0.2, None, 1)
    assert late in {t.surface for t in tubes}


# --- testUpdate.md --------------------------------------------------------------------------------


def test_the_log_writes_no_absolute_path() -> None:
    inside = LOG.parent / "plugin" / "engine" / "tests" / "test_checks.py"
    assert relative_arg(str(inside)) == "plugin/engine/tests/test_checks.py"
    assert relative_arg("--basetemp=C:\\Users\\someone\\Temp\\bt0") == "--basetemp=<outside>/bt0"
    assert relative_arg("/home/someone/x/") == "<outside>/x"
    for same in ("tests/test_checks.py::test_x", "-m", "not slow", "-q", "--durations=0"):
        assert relative_arg(same) == same
