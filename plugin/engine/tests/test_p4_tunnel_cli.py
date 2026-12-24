"""P4: `tunnel D [--finalist F]` end to end on the P1 reference finalists (the plan's gate
design is f00), the plan's runtime and schema tests, and the engine cross-checks."""

import json
import shutil
import time
from pathlib import Path

import numpy as np
import pytest

from aeroforge.cli import main
from aeroforge.constants import number, numbers
from aeroforge.mass import BASIS_OWN, cg_range, mass_items, own_weight_kg
from aeroforge.models import Requirements
from aeroforge.prepare import prepare_tier2
from aeroforge.reference import reference_genome
from aeroforge.tier2 import tier2
from aeroforge.trim import tier1
from aeroforge.tunnel import analyse
from aeroforge.tunnel_cli import TUNNEL_DIR, run_tunnel, tunnel_path
from aeroforge.tunnel_compare import cruise_aft
from aeroforge.tunnel_model import TunnelResult

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
RUNTIME_S = number("tunnel_runtime_target_s")


@pytest.fixture()
def folder(tmp_path: Path) -> Path:
    """A design dir made of the P1 reference files (brief beside them, as `check` reads it)."""
    for name in ("finalists.json", "verified.json", "requirements.json"):
        shutil.copy(P1_REF / name, tmp_path / name)
    shutil.copy(FIXTURES / "missions" / "p1_coastline.yaml", tmp_path / "brief.yaml")
    return tmp_path


def test_the_command_writes_the_pick_s_file_and_prints_its_headline(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["tunnel", str(folder)]) == 0
    summary = json.loads(capsys.readouterr().out)
    pick = json.loads((folder / "verified.json").read_text("utf-8"))["preferred"][0]
    assert summary["finalist"] == pick
    assert Path(summary["tunnel_file"]) == tunnel_path(folder, pick)
    assert (folder / TUNNEL_DIR / f"{pick}.json").is_file()
    assert summary["wall_time_s"] < RUNTIME_S
    assert all(f["reason"] for f in summary["flagged"])  # a flagged gap always has a reason line


def test_the_file_is_valid_against_the_schema_and_names_the_design(folder: Path) -> None:
    result, out = run_tunnel(folder, "f01")
    again = TunnelResult.model_validate_json(out.read_text("utf-8"))
    assert again == result
    assert (result.design, result.finalist, result.mass_basis) == (folder.name, "f01", "own")
    assert out == folder / "tunnel" / "f01.json"


def test_the_same_inputs_give_the_same_bytes(folder: Path) -> None:
    _, out = run_tunnel(folder, "f00")
    first = out.read_bytes()
    run_tunnel(folder, "f00")
    assert out.read_bytes() == first


def test_an_unknown_finalist_is_a_bad_input(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["tunnel", str(folder), "--finalist", "f99"]) == 2
    assert "f99" in capsys.readouterr().out
    assert not (folder / TUNNEL_DIR).exists()


def test_a_folder_without_a_brief_is_a_bad_input(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "brief.yaml").unlink()
    assert main(["tunnel", str(folder)]) == 2
    capsys.readouterr()


def test_a_conventional_reference_has_a_stable_static_margin_where_check_static_passes() -> None:
    """Plan P4 test: the tunnel's static margin has the sign check_static judges by (positive,
    inside the band) on a conventional reference, and lies in the engine's neighbourhood."""
    req = Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))
    design = prepare_tier2(reference_genome("conventional"), req, 0.2, None).design
    items = mass_items(design, req, 0.2)
    cgs, w = cg_range(items), own_weight_kg(items, BASIS_OWN)
    engine = cruise_aft(tier2(design, req, cgs, w)).static_margin
    band_lo, band_hi = numbers("static_margin_band", "checks")
    assert band_lo <= engine <= band_hi  # check_static passes at the aft CG
    result = analyse(design, req, 0.2, "ref", "conventional")
    assert result.derived.static_margin > 0.0
    assert abs(result.derived.static_margin - engine) < 0.1
    # tier 1 is not the oracle here: the P2 note records its neutral point 0.58 MAC off
    assert tier1(design, req, cgs, w).tier == 1


@pytest.mark.timing
@pytest.mark.slow
def test_three_finalists_each_run_under_the_runtime_target(folder: Path) -> None:
    ids = json.loads((folder / "verified.json").read_text("utf-8"))["preferred"][:3]
    assert len(ids) == 3
    for fid in ids:
        start = time.perf_counter()
        result, _ = run_tunnel(folder, fid)
        assert time.perf_counter() - start < RUNTIME_S, fid
        assert np.isfinite(result.derived.static_margin)


def test_a_refined_finalist_is_flown_with_its_refined_requirements(folder: Path) -> None:
    """P3 hands a repaired finalist its own genome and requirements (battery Wh): the tunnel
    reads them like `check` does, so its weight follows the heavier battery."""
    plain, _ = run_tunnel(folder, "f01")
    finalists = json.loads((folder / "finalists.json").read_text("utf-8"))["finalists"]
    row = next(f for f in finalists if f["id"] == "f01")
    req = json.loads((folder / "requirements.json").read_text("utf-8"))
    req["battery_wh"] *= 1.5
    refined = {
        "finalists": [
            {
                "id": "f01",
                "status": "REPAIRED",
                "original_genome": row["genome"],
                "genome": row["genome"],
                "requirements": req,
            }
        ]
    }
    (folder / "refined.json").write_text(json.dumps(refined), encoding="utf-8")
    heavier, _ = run_tunnel(folder, "f01")
    assert heavier.flow.weight_n > plain.flow.weight_n


def test_a_refined_file_made_from_another_search_is_refused(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    refined = {"finalists": [{"id": "f01", "status": "REPAIRED", "original_genome": [0.0]}]}
    (folder / "refined.json").write_text(json.dumps(refined), encoding="utf-8")
    assert main(["tunnel", str(folder), "--finalist", "f01"]) == 2
    assert "run refine again" in capsys.readouterr().out


def test_the_markdown_carries_the_table_every_reason_and_the_limitations(folder: Path) -> None:
    result, out = run_tunnel(folder, "f00")
    text = out.with_suffix(".md").read_text("utf-8")
    for row in result.comparison:
        assert row.quantity in text
        for why in (row.reason_tier1, row.reason_tier2):
            assert why is None or why in text
    for line in result.limitations:
        assert line in text
    assert "## Comparison with the engine" in text
