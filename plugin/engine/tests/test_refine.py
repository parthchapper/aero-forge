"""P3 (Fix/plan2.md): refine repairs finalists at their own mass and never edits finalists.json."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from aeroforge.brief import load_brief
from aeroforge.constants import number
from aeroforge.models import Requirements
from aeroforge.refine import REPAIRED, evaluator, failing, refine_one
from aeroforge.refine_cli import refine_cmd
from aeroforge.refined_file import REFINED_FILE, read_refined
from aeroforge.search_cli import run_verify, worker_pool

P1_REF = Path(__file__).parent / "fixtures" / "p1_ref"
PASSING = "f07"  # passes every check but efficiency at own mass once its battery is doubled


def _dir_with(tmp: Path, fid: str, battery_factor: float) -> Path:
    """Design dir holding finalist fid only, with derive's battery times battery_factor."""
    shutil.copy(P1_REF / "brief.yaml", tmp / "brief.yaml")
    req = Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))
    req = req.model_copy(update={"battery_wh": req.battery_wh * battery_factor})
    (tmp / "requirements.json").write_text(req.model_dump_json(indent=1), encoding="utf-8")
    payload = json.loads((P1_REF / "finalists.json").read_text("utf-8"))
    payload["finalists"] = [f for f in payload["finalists"] if f["id"] == fid]
    (tmp / "finalists.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return tmp


@pytest.fixture(scope="module")
def refined(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, bytes]:
    folder = _dir_with(tmp_path_factory.mktemp("refine"), PASSING, 2.0)
    before = (folder / "finalists.json").read_bytes()
    refine_cmd(folder, 1)
    return folder, before


def test_refine_never_edits_finalists_json(refined: tuple[Path, bytes]) -> None:
    folder, before = refined
    assert (folder / "finalists.json").read_bytes() == before
    assert (folder / REFINED_FILE).is_file()


def test_a_finalist_that_already_passes_comes_back_unchanged(refined: tuple[Path, bytes]) -> None:
    folder, _ = refined
    finalist = json.loads((folder / "finalists.json").read_text("utf-8"))["finalists"][0]
    row = (read_refined(folder) or [])[0]
    assert (row["status"], row["evaluations"], row["battery_scale"]) == (REPAIRED, 1, 1.0)
    assert row["genome"] == finalist["genome"]


def test_verify_checks_the_refined_finalist_at_own_mass(refined: tuple[Path, bytes]) -> None:
    folder, _ = refined
    history = folder / "history.jsonl"
    history.write_text("", encoding="utf-8")
    with worker_pool(1) as pool:
        payload, _ = run_verify(pool, folder, history)
    check = json.loads((folder / "finalists" / PASSING / "check.json").read_text("utf-8"))
    assert check["mass_basis"] == "own"
    assert payload["finalists"][0]["failed"] == ["efficiency"]


def test_a_finalist_failing_only_mass_by_ten_percent_is_repaired_within_the_cap() -> None:
    # f07 with 5 x derive's battery weighs 2.20 kg at its own mass; an MTOW of 2.0 kg makes mass
    # closure -10 % and the only failure; the battery lever (down to 0.8 x) is the repair
    brief = load_brief(P1_REF / "brief.yaml")
    req = Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))
    req = req.model_copy(update={"battery_wh": req.battery_wh * 5.0, "mtow_kg": 2.0})
    rows = json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    genome = np.array(next(f["genome"] for f in rows if f["id"] == PASSING), float)
    out = refine_one(genome, evaluator(brief, req))
    closure = next(c for c in out.before.result.report.checks if c.id == "mass").margin
    assert failing(out.before.result.report) == ["mass"] and -0.12 < closure < -0.08
    assert out.status == REPAIRED
    assert out.evaluations <= number("refine_tier1_evals")
