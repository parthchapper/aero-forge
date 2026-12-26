"""P3 on the real engine: refine two P1 reference finalists (f00, f08), each repaired in a few
decodes. f08 took the place of f04, whose propeller shaft is too long to repair since t9.
Slow: about 1 minute; the stand-in world of test_p3_refine_cli.py covers every other path.
The 10-finalist gate run is done by hand."""

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from aeroforge.constants import number
from aeroforge.genetable import gene_table
from aeroforge.models import Requirements
from aeroforge.refine_cli import REFINED_MD, refine_finalist, run_refine
from aeroforge.refine_cruise import LADDER
from aeroforge.refine_search import ALREADY_PASSES, REPAIRED
from aeroforge.refined import REFINED_FILE, finalist_inputs, read_refined
from aeroforge.search_cli import load_folder

pytestmark = pytest.mark.slow

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
IDS = ("f00", "f08")
NAMES = [g.name for g in gene_table()]
# What refine must never change: the look (layout, body style, coarseness, airfoil facets).
KEPT_LOOK = (
    "layout",
    "body_style",
    "facet_coarseness",
    "airfoil_facets",
    "fam_airfoil",
    "edge_alignment",
    "body_on",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def refined_dir(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """A design dir holding f00 and f08 of the P1 reference run, refined once for the module."""
    folder = tmp_path_factory.mktemp("p3_engine")
    shutil.copy(FIXTURES / "missions" / "p1_coastline.yaml", folder / "brief.yaml")
    shutil.copy(P1_REF / "requirements.json", folder / "requirements.json")
    source = json.loads((P1_REF / "finalists.json").read_text("utf-8"))
    source["finalists"] = [f for f in source["finalists"] if f["id"] in IDS]
    (folder / "finalists.json").write_text(json.dumps(source, indent=1), encoding="utf-8")
    before = _sha(folder / "finalists.json")
    run_refine(folder, 2)
    return folder, before


def test_refine_never_edits_finalists_json(refined_dir: tuple[Path, str]) -> None:
    folder, before = refined_dir
    assert _sha(folder / "finalists.json") == before
    assert (folder / REFINED_FILE).is_file() and (folder / REFINED_MD).is_file()


def test_both_finalists_are_repaired_within_the_decode_cap(refined_dir: tuple[Path, str]) -> None:
    rows = read_refined(refined_dir[0])
    assert set(rows) == set(IDS)
    for row in rows.values():
        assert row["status"] == REPAIRED and row["blocking_check"] is None
        assert 1 <= row["decodes"] <= number("refine_max_decodes")
        assert all(c["passed"] for c in row["after"] if c["required"])
        assert any(not c["passed"] for c in row["before"] if c["required"])


def test_a_repair_keeps_the_look_genes(refined_dir: tuple[Path, str]) -> None:
    rows = read_refined(refined_dir[0])
    for row in rows.values():
        old, new = np.array(row["original_genome"]), np.array(row["genome"])
        assert not np.array_equal(old, new) or row["changes"]
        for name in KEPT_LOOK:
            i = NAMES.index(name)
            assert new[i] == old[i], name


def test_a_refined_finalist_assessed_again_is_already_passing_and_unchanged(
    refined_dir: tuple[Path, str],
) -> None:
    """Refine is idempotent: the wing shrink runs to convergence in the first pass, so a second
    run changes no gene and no cruise number. It may look down the ladder once more: f00 stops just
    under the target share, where the 2 deg alpha sweep ties two best-L/D angles (CHANGELOG, P7)."""
    folder, _ = refined_dir
    brief, base_req = load_folder(folder)
    entry = json.loads((folder / "finalists.json").read_text("utf-8"))["finalists"][0]
    genome, req, _ = finalist_inputs(read_refined(folder), entry, base_req)
    assert isinstance(req, Requirements) and req != base_req  # the refined requirements carry on
    again = refine_finalist(np.array(genome), brief, req)
    assert again["status"] == ALREADY_PASSES and again["decodes"] == 0
    assert again["changes"] == [] and list(again["genome"]) == list(genome)
    assert again["cruise"]["after"] == again["cruise"]["before"]
    assert again["cruise"]["decodes"] <= len(LADDER)
