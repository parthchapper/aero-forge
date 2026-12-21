"""P7 end to end: the `/forge new` engine sequence on the test brief (its committed p1_ref
finalists, no search, as every gate) and on one other feasible mission (a small real search).

derive -> [search] -> refine -> verify -> tunnel + build + render of critic_ids -> critique (a
stand-in for the visual critic agent) -> build --full -> render -> report. Slow: refine alone
takes minutes per finalist on a small machine."""

import json
import shutil
from pathlib import Path

import pytest

from aeroforge.brief import load_brief
from aeroforge.cli import main
from aeroforge.derive import InfeasibleError, derive
from aeroforge.refine_search import REPAIRED_STATUSES
from aeroforge.timings import read_timings

pytestmark = pytest.mark.slow
FIXTURES = Path(__file__).parent / "fixtures"
SMALL_BUDGET = 120  # a short search: the test is about the sequence, not the designs
WORKERS = 2


def _critique(ids: list[str]) -> dict:
    """A schema-valid critique.json picking the first id (stand-in for the critic agent)."""
    part = {"score": 3, "why": "stand-in"}
    looks = {k: part for k in ("coherence", "proportion", "strangeness", "defects")}
    looks["fit"] = {**part, "reasons": ["stand-in reason"]}
    return {
        "pick": ids[0],
        "reason": "stand-in",
        "mission": "stand-in",
        "least_torpedo": ids[0],
        "scores": {i: looks for i in ids},
    }


def _run(argv: list[str]) -> int:
    return main(argv)


def _pipeline(d: Path, history: Path, search: bool) -> dict:
    """Run the sequence; return verified.json."""
    assert _run(["derive", str(d / "brief.yaml"), "--out", str(d / "requirements.json")]) == 0
    if search:
        args = ["search", str(d), "--budget", str(SMALL_BUDGET), "--seed", "3"]
        assert _run([*args, "--workers", str(WORKERS), "--history", str(history)]) == 0
    assert _run(["refine", str(d), "--workers", str(WORKERS)]) == 0
    assert _run(["verify", str(d), "--workers", str(WORKERS), "--history", str(history)]) == 0
    verified = json.loads((d / "verified.json").read_text("utf-8"))
    shown = []
    for f in verified["critic_ids"]:
        _run(["tunnel", str(d), "--finalist", f])  # a tunnel failure is a warning
        if _run(["build", str(d), "--finalist", f]) == 0:
            assert _run(["render", str(d), "--finalist", f]) == 0
            shown.append(f)
    assert shown, "no finalist built"
    (d / "critique.json").write_text(json.dumps(_critique(shown)), encoding="utf-8")
    assert _run(["check-critique", str(d), "--ids", *shown]) == 0
    assert _run(["build", str(d), "--full"]) in (0, 1)  # 1 = missing internals, reported
    assert _run(["render", str(d)]) == 0
    assert _run(["report", str(d), "--history", str(history)]) == 0
    return verified


def _check_delivery(d: Path, verified: dict) -> None:
    rows = {r["id"]: r for r in verified["finalists"]}
    repaired = [i for i, r in rows.items() if r["refine"] in REPAIRED_STATUSES]
    if repaired:
        assert set(verified["critic_ids"]) <= set(repaired)
    report = (d / "report.md").read_text("utf-8")
    for section in ("## Wind tunnel", "## Timings"):
        assert section in report
    viewer = (d / "viewer.html").read_text("utf-8")
    pick = json.loads((d / "genome.json").read_text("utf-8"))["finalist"]
    if (d / "tunnel" / f"{pick}.json").is_file():
        assert 'id="tab-tunnel"' in viewer
    stages = {r["stage"] for r in read_timings(d)}
    assert {"refine", "verify", "build", "render", "critic", "build_full", "report"} <= stages


@pytest.fixture
def history(tmp_path: Path) -> Path:
    return tmp_path / "history.jsonl"


def test_the_test_brief_runs_end_to_end_from_its_reference_finalists(
    tmp_path: Path, history: Path
) -> None:
    d = tmp_path / "p1_ref"
    d.mkdir()
    shutil.copy(FIXTURES / "missions" / "p1_coastline.yaml", d / "brief.yaml")
    for name in ("finalists.json", "verified.json"):
        shutil.copy(FIXTURES / "p1_ref" / name, d / name)
    verified = _pipeline(d, history, search=False)
    _check_delivery(d, verified)


def test_another_feasible_mission_runs_end_to_end_with_a_search(
    tmp_path: Path, history: Path
) -> None:
    d = tmp_path / "coastal_quiet"
    d.mkdir()
    shutil.copy(FIXTURES / "missions" / "m07_coastal_quiet.yaml", d / "brief.yaml")
    verified = _pipeline(d, history, search=True)
    _check_delivery(d, verified)
    assert "search" in {r["stage"] for r in read_timings(d)}


def test_the_impossible_brief_is_still_refused_before_the_search() -> None:
    with pytest.raises(InfeasibleError):
        derive(load_brief(FIXTURES / "brief_dash_500ms.yaml"))
