"""P3: what verify, check, build and report read from refined.json.

Judging a point is replaced by a stand-in that records what it was given, so these tests show which
genome, requirements and mass basis each command passes on, in seconds. The decodes that check
and adopt do on their own (to prove a genome valid, to write design.yaml) are real."""

import json
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pytest

import aeroforge.checks as checks_module
import aeroforge.deliver_cli as deliver_cli
import aeroforge.search_cli as search_cli
from aeroforge.brief import load_brief
from aeroforge.candidate import Candidate
from aeroforge.checks import CheckReport, CheckResult
from aeroforge.errors import SpecError
from aeroforge.genome import decode
from aeroforge.models import Brief, Design, Requirements
from aeroforge.physics_cli import _folder_genome, check_cmd, write_design
from aeroforge.refine_report import note_repaired, refine_note, refine_section
from aeroforge.refine_search import (
    ALREADY_PASSES,
    CANNOT_REPAIR,
    LOOK_ADJUSTED,
    PARTIAL,
    REPAIRED,
)
from aeroforge.refined import REFINED_FILE
from aeroforge.report import _opening_rows
from aeroforge.search_cli import feasible_first, run_verify

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
N_FINALISTS = 3
BAR = ("static", "trim")


def _report(passing: bool = True) -> CheckReport:
    margins = {"static": 0.3, "trim": 0.4, "energy": 0.1 if passing else -0.2}
    checks = tuple(
        CheckResult(id=k, margin=m, passed=m >= 0.0, detail={}) for k, m in margins.items()
    )
    return CheckReport(
        tier=2,
        feasible=passing,
        violation=0.0,
        checks=checks,
        passable=True,
        bar=BAR,
        body_shift_m=0.01,
        fin_scale=1.0,
        added_fin=False,
        incidence_deg=0.5,
    )


class Recorder:
    """A stand-in for verify_candidate that records its inputs and passes every candidate."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[float, ...], float, str]] = []

    def __call__(
        self,
        genome: np.ndarray,
        brief: Brief,
        req: Requirements,
        mass_basis: str = "baseline",
        limit_s: float | None = None,
    ) -> tuple[Candidate, Design | None]:
        g = tuple(float(v) for v in genome)
        self.calls.append((g, req.battery_wh, mass_basis))
        return Candidate(g, None, 0.5, _report(), None, None), None


class InlinePool:
    def map(self, fn: Callable, *its: object, chunksize: int = 1) -> Iterator:
        return map(fn, *its)


@pytest.fixture(scope="module")
def req() -> Requirements:
    return Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))


@pytest.fixture
def design_dir(tmp_path: Path) -> Path:
    shutil.copy(FIXTURES / "missions" / "p1_coastline.yaml", tmp_path / "brief.yaml")
    shutil.copy(P1_REF / "requirements.json", tmp_path / "requirements.json")
    source = json.loads((P1_REF / "finalists.json").read_text("utf-8"))
    source["finalists"] = source["finalists"][:N_FINALISTS]
    (tmp_path / "finalists.json").write_text(json.dumps(source, indent=1), encoding="utf-8")
    return tmp_path


def _finalists(folder: Path) -> list[dict]:
    return json.loads((folder / "finalists.json").read_text("utf-8"))["finalists"]


def _write_refined(
    folder: Path, req: Requirements, statuses: tuple[str, ...], battery: float = 2.0
) -> dict[str, dict]:
    """A refined.json whose finalists carry battery x `battery` and the given statuses; the genome
    of a refined finalist is its original with the last entry nudged (so it is told apart)."""
    rows = []
    for entry, status in zip(_finalists(folder), statuses, strict=True):
        kept = status != CANNOT_REPAIR
        genome = list(entry["genome"])
        if kept:
            genome[-1] = 0.5 if genome[-1] != 0.5 else 0.25
        new = req.model_copy(update={"battery_wh": req.battery_wh * (battery if kept else 1.0)})
        rows.append(
            {
                "id": entry["id"],
                "status": status,
                "blocking_check": None if kept else "energy",
                "shape_changed": status == LOOK_ADJUSTED,
                "decodes": 3,
                "failed_evals": 0,
                "original_genome": entry["genome"],
                "genome": genome,
                "requirements": new.model_dump(mode="json"),
                "changes": [{"what": "battery_wh", "from": req.battery_wh, "to": new.battery_wh}]
                if kept
                else [],
                "before": [{"id": "energy", "margin": -0.5, "passed": False, "required": True}],
                "after": [{"id": "energy", "margin": 0.1, "passed": True, "required": True}],
                "best_tried": None,
                "notes": [],
            }
        )
    payload = {"basis": "own", "finalists": rows}
    (folder / REFINED_FILE).write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return {r["id"]: r for r in rows}


# --- verify ------------------------------------------------------------------------------


def test_verify_without_refined_json_is_the_1_0_verify(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path
) -> None:
    rec = Recorder()
    monkeypatch.setattr(search_cli, "verify_candidate", rec)
    payload, _ = run_verify(InlinePool(), design_dir, design_dir / "history.jsonl")  # type: ignore[arg-type]
    finalists = _finalists(design_dir)
    assert [c[0] for c in rec.calls] == [tuple(f["genome"]) for f in finalists]
    assert {c[2] for c in rec.calls} == {"baseline"}
    assert [c[1] for c in rec.calls] == [pytest.approx(28.892042694448882)] * 3
    assert payload["basis"] == "baseline" and payload["order"] == ["f00", "f01", "f02"]
    assert all(r["refine"] is None for r in payload["finalists"])  # type: ignore[union-attr]


def test_verify_checks_a_refined_finalist_at_its_refined_genome_requirements_and_own_mass(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    rows = _write_refined(design_dir, req, (REPAIRED, ALREADY_PASSES, LOOK_ADJUSTED))
    rec = Recorder()
    monkeypatch.setattr(search_cli, "verify_candidate", rec)
    payload, _ = run_verify(InlinePool(), design_dir, design_dir / "history.jsonl")  # type: ignore[arg-type]
    assert [c[0] for c in rec.calls] == [tuple(rows[i]["genome"]) for i in ("f00", "f01", "f02")]
    assert [c[1] for c in rec.calls] == [pytest.approx(2.0 * req.battery_wh)] * 3
    assert {c[2] for c in rec.calls} == {"own"} and payload["basis"] == "own"
    status = {r["id"]: r["refine"] for r in payload["finalists"]}  # type: ignore[union-attr]
    assert status == {"f00": REPAIRED, "f01": ALREADY_PASSES, "f02": LOOK_ADJUSTED}


def test_a_finalist_refine_could_not_repair_is_verified_at_its_original_but_at_own_mass(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    rows = _write_refined(design_dir, req, (CANNOT_REPAIR, REPAIRED, REPAIRED))
    rec = Recorder()
    monkeypatch.setattr(search_cli, "verify_candidate", rec)
    run_verify(InlinePool(), design_dir, design_dir / "history.jsonl")  # type: ignore[arg-type]
    assert rec.calls[0][0] == tuple(_finalists(design_dir)[0]["genome"])
    assert rec.calls[0][1] == pytest.approx(req.battery_wh) and rec.calls[0][2] == "own"
    assert rec.calls[1][0] == tuple(rows["f01"]["genome"])


def test_repaired_finalists_rank_first_then_the_search_order(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    _write_refined(design_dir, req, (CANNOT_REPAIR, REPAIRED, ALREADY_PASSES))
    monkeypatch.setattr(search_cli, "verify_candidate", Recorder())
    payload, _ = run_verify(InlinePool(), design_dir, design_dir / "history.jsonl")  # type: ignore[arg-type]
    assert payload["order"] == ["f01", "f02", "f00"] == payload["preferred"]
    assert payload["passing"] == ["f01", "f02", "f00"]
    on_disk = json.loads((design_dir / "verified.json").read_text("utf-8"))
    assert on_disk["order"] == ["f01", "f02", "f00"]


def test_a_stale_refined_json_stops_verify_with_a_spec_error(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    _write_refined(design_dir, req, (REPAIRED, REPAIRED, REPAIRED))
    source = json.loads((design_dir / "finalists.json").read_text("utf-8"))
    source["finalists"][1]["genome"][0] = 0.123  # a later search made another f01
    (design_dir / "finalists.json").write_text(json.dumps(source), encoding="utf-8")
    monkeypatch.setattr(search_cli, "verify_candidate", Recorder())
    with pytest.raises(SpecError, match="run refine again"):
        run_verify(InlinePool(), design_dir, design_dir / "history.jsonl")  # type: ignore[arg-type]


def _row(i: str, feasible: bool, refine: str | None = None) -> dict:
    return {"id": i, "feasible": feasible, "refine": refine}


def test_feasible_first_is_unchanged_without_a_refine() -> None:
    rows = [_row("a", False), _row("b", True), _row("c", False), _row("d", True)]
    assert feasible_first(["a", "b", "c", "d"], rows) == ["b", "d", "a", "c"]
    old_style = [{"id": "a", "feasible": False}, {"id": "b", "feasible": True}]
    assert feasible_first(["a", "b"], old_style) == ["b", "a"]  # rows from before P3


def test_feasible_first_puts_repaired_ahead_of_feasible_then_keeps_order() -> None:
    rows = [
        _row("a", False, CANNOT_REPAIR),
        _row("b", True, CANNOT_REPAIR),
        _row("c", False, REPAIRED),
        _row("d", False, LOOK_ADJUSTED),
        _row("e", False, ALREADY_PASSES),
    ]
    assert feasible_first(list("abcde"), rows) == ["c", "d", "e", "b", "a"]
    assert feasible_first(list("abcde"), rows, False) == ["c", "d", "e", "a", "b"]


# --- check and adopt ---------------------------------------------------------------------


class Evaluate:
    """A stand-in for checks.evaluate that records the genome, requirements and basis."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[float, ...], float, str, bool]] = []

    def __call__(
        self,
        genome: np.ndarray,
        brief: Brief,
        req: Requirements,
        tier: int,
        mass_basis: str = "baseline",
        size_spars: bool = False,
    ) -> tuple[None, CheckReport]:
        self.calls.append((tuple(float(v) for v in genome), req.battery_wh, mass_basis, size_spars))
        return None, _report()


def test_check_judges_a_refined_finalist_at_its_refined_genome_and_requirements(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    rows = _write_refined(design_dir, req, (REPAIRED, REPAIRED, REPAIRED))
    ev = Evaluate()
    monkeypatch.setattr(checks_module, "evaluate", ev)
    summary, _ = check_cmd(design_dir, 2, "own", "f01")
    assert summary["finalist"] == "f01" and summary["mass_basis"] == "own"
    genome, battery, basis, sized = ev.calls[0]
    assert genome == tuple(rows["f01"]["genome"]) and basis == "own" and sized
    assert battery == pytest.approx(2.0 * req.battery_wh)


def test_check_without_refined_json_uses_the_original_genome_and_requirements(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    ev = Evaluate()
    monkeypatch.setattr(checks_module, "evaluate", ev)
    check_cmd(design_dir, 2, "own", "f01")
    genome, battery, _, _ = ev.calls[0]
    assert genome == tuple(_finalists(design_dir)[1]["genome"])
    assert battery == pytest.approx(req.battery_wh)


def _stage_finalist(folder: Path, fid: str, design: Design) -> None:
    """What verify leaves for finalist fid: finalists/<fid>/design.yaml and check.json."""
    target = folder / "finalists" / fid
    target.mkdir(parents=True)
    write_design(target / "design.yaml", design)
    (target / "check.json").write_text(
        json.dumps(_report().model_dump(), indent=1), encoding="utf-8"
    )


def test_adopting_a_refined_finalist_keeps_its_requirements_and_changes_in_genome_json(
    design_dir: Path, req: Requirements
) -> None:
    rows = _write_refined(design_dir, req, (REPAIRED, REPAIRED, REPAIRED))
    refined_req = Requirements.model_validate(rows["f00"]["requirements"])
    design = decode(np.array(rows["f00"]["genome"]), refined_req)
    _stage_finalist(design_dir, "f00", design)
    deliver_cli._adopt(design_dir, "f00", design)
    adopted = json.loads((design_dir / "genome.json").read_text("utf-8"))
    assert adopted["genome"] == rows["f00"]["genome"] and adopted["finalist"] == "f00"
    assert Requirements.model_validate(adopted["requirements"]) == refined_req
    assert adopted["refine"]["status"] == REPAIRED and adopted["refine"]["changes"]
    assert "genome" not in adopted["refine"] and "requirements" not in adopted["refine"]
    assert deliver_cli.adopted_requirements(design_dir) == refined_req


def test_adopting_an_unrefined_finalist_writes_what_it_always_wrote(
    design_dir: Path, req: Requirements
) -> None:
    entry = _finalists(design_dir)[0]
    design = decode(np.array(entry["genome"]), req)
    _stage_finalist(design_dir, "f00", design)
    deliver_cli._adopt(design_dir, "f00", design)
    adopted = json.loads((design_dir / "genome.json").read_text("utf-8"))
    assert set(adopted) == {"finalist", "seed", "randomness", "genome", "adjust", "controls"}
    assert adopted["genome"] == entry["genome"]
    assert deliver_cli.adopted_requirements(design_dir) == req


def test_check_after_adoption_reads_the_adopted_requirements(
    monkeypatch: pytest.MonkeyPatch, design_dir: Path, req: Requirements
) -> None:
    rows = _write_refined(design_dir, req, (REPAIRED, REPAIRED, REPAIRED))
    refined_req = Requirements.model_validate(rows["f00"]["requirements"])
    design = decode(np.array(rows["f00"]["genome"]), refined_req)
    _stage_finalist(design_dir, "f00", design)
    deliver_cli._adopt(design_dir, "f00", design)
    genome, fid, got = _folder_genome(design_dir, None, req)
    assert fid == "f00" and genome.tolist() == rows["f00"]["genome"] and got == refined_req


def test_a_refined_finalist_decodes_under_its_own_requirements(
    design_dir: Path, req: Requirements
) -> None:
    rows = _write_refined(design_dir, req, (REPAIRED, REPAIRED, REPAIRED), battery=2.0)
    refined_req = Requirements.model_validate(rows["f00"]["requirements"])
    assert refined_req.battery_wh == pytest.approx(2.0 * req.battery_wh)
    design = decode(np.array(rows["f00"]["genome"]), refined_req)
    assert design.surfaces and design.boxes  # the bigger battery box still fits and decodes


# --- the report section ------------------------------------------------------------------


def test_a_design_that_was_not_refined_has_no_refine_section() -> None:
    assert refine_section(None) == ""


def test_the_refine_section_names_the_status_the_changes_and_the_before_after_checks(
    design_dir: Path, req: Requirements
) -> None:
    row = _write_refined(design_dir, req, (REPAIRED, CANNOT_REPAIR, REPAIRED))["f00"]
    text = refine_section(refine_note(row))
    assert "## Refine (own-mass basis)" in text and "### f00: REPAIRED" in text
    assert "battery_wh:" in text and "| energy | -0.500 FAIL | +0.100 pass | yes |" in text


def test_the_note_a_delivered_design_carries_has_no_genomes_or_requirements() -> None:
    row = {
        "id": "f00",
        "status": REPAIRED,
        "blocking_check": None,
        "shape_changed": False,
        "decodes": 4,
        "failed_evals": 0,
        "genome": [0.1],
        "original_genome": [0.2],
        "requirements": {},
        "changes": [],
        "before": [],
        "after": [],
        "best_tried": None,
        "notes": [],
    }
    note = refine_note(row)
    assert "genome" not in note and "original_genome" not in note and "requirements" not in note
    assert note["status"] == REPAIRED and note["decodes"] == 4


# --- the LOOKS-ONLY banner (P3 gate ruling: shown only when the design was not repaired) -----


@pytest.fixture
def brief() -> Brief:
    return load_brief(FIXTURES / "missions" / "p1_coastline.yaml")


def _efficiency_fails() -> CheckReport:
    checks = (
        CheckResult(id="static", margin=0.3, passed=True, detail={}),
        CheckResult(id="efficiency", margin=-0.4, passed=False, detail={}),
    )
    return CheckReport(tier=2, feasible=False, violation=0.0, checks=checks, passable=True, bar=BAR)


@pytest.mark.parametrize(
    ("status", "banner"),
    [
        (REPAIRED, False),
        (LOOK_ADJUSTED, False),
        (ALREADY_PASSES, False),
        (PARTIAL, True),
        (CANNOT_REPAIR, True),
    ],
)
def test_the_banner_follows_the_refine_status_of_the_delivered_design(
    status: str, banner: bool, brief: Brief, req: Requirements
) -> None:
    note = {"status": status}
    assert note_repaired(note) is not banner
    lines = _opening_rows(
        brief, req, _efficiency_fails(), (7, 0.5, "f00"), None, None, note_repaired(note)
    )
    assert lines[0].startswith("LOOKS-ONLY") is banner


def test_a_design_that_was_not_refined_keeps_the_banner(brief: Brief, req: Requirements) -> None:
    assert note_repaired(None) is False
    lines = _opening_rows(brief, req, _efficiency_fails(), (7, 0.5, "f00"), None, None, False)
    assert lines[0] == "LOOKS-ONLY — NOT FLYABLE: efficiency"
