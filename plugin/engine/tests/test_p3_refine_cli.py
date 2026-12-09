"""P3: refine_finalist, run_refine and what verify, check and adopt read from refined.json.

The decode-and-check of a point is replaced by a small stand-in world (a function of the genome and
the requirements), so every case runs in seconds; the real engine is covered by the slow gate test
in test_p3_refine_engine.py. The P1 reference finalists are the genomes."""

import json
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest

import aeroforge.refine_cli as refine_cli
import aeroforge.search_cli as search_cli
from aeroforge.brief import load_brief
from aeroforge.candidate import Candidate
from aeroforge.checks import CheckReport, CheckResult
from aeroforge.constants import number
from aeroforge.errors import SpecError
from aeroforge.genetable import gene_table
from aeroforge.models import Brief, Requirements
from aeroforge.refine_cli import REFINED_MD, refine_finalist, run_refine
from aeroforge.refine_search import (
    ALREADY_PASSES,
    CANNOT_REPAIR,
    LOOK_ADJUSTED,
    PARTIAL,
    REPAIRED,
)
from aeroforge.refined import REFINED_FILE, finalist_inputs, read_refined

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
NAMES = [g.name for g in gene_table()]
BAR = ("static", "trim", "lateral", "stall", "structure", "fit")
KEPT_LOOK = (
    "layout",
    "body_style",
    "facet_coarseness",
    "airfoil_facets",
    "fam_airfoil",
    "edge_alignment",
    "body_on",
)
World = Callable[[np.ndarray, Requirements], dict[str, float]]


@pytest.fixture(scope="module")
def brief() -> Brief:
    return load_brief(FIXTURES / "missions" / "p1_coastline.yaml")


@pytest.fixture(scope="module")
def req() -> Requirements:
    return Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def finalists() -> list[dict]:
    return json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]


def _report(margins: dict[str, float]) -> CheckReport:
    checks = tuple(
        CheckResult(id=k, margin=m, passed=m >= 0.0, detail={}) for k, m in margins.items()
    )
    ok = all(c.passed for c in checks)
    return CheckReport(tier=2, feasible=ok, violation=0.0, checks=checks, passable=ok, bar=BAR[:2])


def _stand_in(world: World) -> Callable[..., tuple[Candidate, None]]:
    """verify_candidate replaced by `world(genome, req) -> margins` (None: the point fails to
    evaluate)."""

    def verify(
        genome: np.ndarray,
        brief: Brief,
        req: Requirements,
        mass_basis: str,
        limit_s: float | None = None,
    ) -> tuple[Candidate, None]:
        assert mass_basis == "own" and limit_s == number("refine_eval_timeout_s")
        g = tuple(float(v) for v in genome)
        margins = world(genome, req)
        if margins is None:
            return Candidate(g, None, 0.0, None, None, "does not decode"), None
        return Candidate(g, None, 0.0, _report(margins), None, None), None

    return verify


def _use(monkeypatch: pytest.MonkeyPatch, world: World) -> None:
    monkeypatch.setattr(refine_cli, "verify_candidate", _stand_in(world))


def _sweep_deg(genome: np.ndarray) -> float:
    row = gene_table()[NAMES.index("fam_sweep_deg")]
    return row.lo + genome[NAMES.index("fam_sweep_deg")] * (row.hi - row.lo)


def _energy_world(need_wh: float) -> World:
    """Energy passes once the battery holds need_wh; everything else always passes."""

    def world(genome: np.ndarray, req: Requirements) -> dict[str, float]:
        return {"static": 0.3, "energy": req.battery_wh / need_wh - 1.0, "mass": 0.2}

    return world


def test_a_finalist_that_already_passes_everything_comes_back_unchanged(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    _use(monkeypatch, lambda g, r: {"static": 0.3, "energy": 0.4, "mass": 0.1})
    g = np.array(finalists[0]["genome"])
    row = refine_finalist(g, brief, req)
    assert row["status"] == ALREADY_PASSES and row["decodes"] == 0
    assert row["genome"] == finalists[0]["genome"] and row["changes"] == []
    assert Requirements.model_validate(row["requirements"]) == req
    assert row["blocking_check"] is None


def test_a_finalist_short_of_energy_is_repaired_with_a_bigger_battery(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["status"] == REPAIRED and row["blocking_check"] is None
    assert not row["shape_changed"] and row["decodes"] <= number("refine_max_decodes")
    new = Requirements.model_validate(row["requirements"])
    assert new.battery_wh >= 2.0 * req.battery_wh
    assert row["changes"][0]["what"] == "battery_wh"
    assert all(r["passed"] for r in row["after"] if r["required"])
    assert any(not r["passed"] for r in row["before"])


def test_a_repair_keeps_layout_body_style_coarseness_and_airfoil_facets(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:
        area = g[NAMES.index("wing_area_scale")]
        return {"static": 0.3, "mass": 0.3 * (1.0 - area) - 0.05, "energy": r.battery_wh / 50 - 1}

    _use(monkeypatch, world)
    for f in finalists:
        g = np.array(f["genome"])
        row = refine_finalist(g, brief, req)
        out = np.array(row["genome"])
        for name in KEPT_LOOK:
            assert out[NAMES.index(name)] == g[NAMES.index(name)], (f["id"], name)


def test_a_mass_shortfall_of_ten_percent_is_repaired_inside_the_decode_cap(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    g0 = np.array(finalists[0]["genome"])
    area0 = g0[NAMES.index("wing_area_scale")]

    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:  # mass -0.10 at the start
        area = g[NAMES.index("wing_area_scale")]
        return {"static": 0.3, "energy": 0.2, "mass": -0.10 + 0.6 * (area0 - area)}

    _use(monkeypatch, world)
    row = refine_finalist(g0, brief, req)
    assert row["status"] == REPAIRED and row["decodes"] <= number("refine_max_decodes")
    assert [c["what"] for c in row["changes"]] == ["wing_area_scale"]
    assert row["changes"][0]["to"] < row["changes"][0]["from"]


def test_a_shape_caused_failure_is_repaired_by_tier_two_and_marked_look_adjusted(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    g0 = np.array(finalists[0]["genome"])
    sweep0 = _sweep_deg(g0)

    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:  # tip stall at this sweep
        return {"static": 0.3, "stall_order": 0.5 if _sweep_deg(g) <= sweep0 - 2.0 else -0.4}

    _use(monkeypatch, world)
    row = refine_finalist(g0, brief, req)
    assert row["status"] == LOOK_ADJUSTED and row["shape_changed"]
    shape = [c for c in row["changes"] if c.get("shape")]
    assert shape and shape[0]["what"] == "fam_sweep_deg"
    assert abs(shape[0]["to"] - shape[0]["from"]) <= number("refine_sweep_delta_deg") + 1e-9
    assert row["decodes"] <= number("refine_max_decodes") + number("refine_shape_decodes")


def test_tier_two_is_not_spent_on_a_finalist_tier_one_repaired(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    _use(monkeypatch, _energy_world(1.5 * req.battery_wh))
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["status"] == REPAIRED and not [c for c in row["changes"] if c.get("shape")]


def test_a_finalist_nothing_repairs_is_cannot_repair_and_names_the_blocking_check(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    _use(monkeypatch, lambda g, r: {"static": 0.3, "energy": -0.5, "mass": -0.1})
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["status"] == CANNOT_REPAIR and row["blocking_check"] == "energy"
    cap = number("refine_max_decodes") + number("refine_shape_decodes")
    assert row["decodes"] <= cap  # the cap holds
    assert row["genome"] == finalists[0]["genome"]  # nothing gained: nothing changed


def test_a_cannot_repair_finalist_keeps_its_original_and_lists_the_best_point_tried(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:
        scale = r.battery_wh / req.battery_wh  # energy needs x2, but mass gives out at x1.33
        return {"static": 0.3, "energy": scale / 2.0 - 1.0, "mass": 0.1 - 0.3 * (scale - 1.0)}

    _use(monkeypatch, world)
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    # the least total shortfall is where energy just passes and mass has given out: still one
    # failing check, so no better than the start; the blocking check is the one that failed there
    assert row["status"] == CANNOT_REPAIR and row["blocking_check"] == "mass"
    assert row["genome"] == finalists[0]["genome"] and row["changes"] == []
    assert Requirements.model_validate(row["requirements"]) == req
    assert row["after"] == row["before"] and not row["shape_changed"]
    tried = {r["id"]: r["margin"] for r in row["best_tried"]}
    before = {r["id"]: r["margin"] for r in row["before"]}
    assert tried["energy"] > before["energy"]  # the search did get closer: it says so


def test_a_finalist_with_fewer_failures_is_partial_and_keeps_the_best_point(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:  # power fails whatever is tried
        return {"static": 0.3, "energy": r.battery_wh / (2.0 * req.battery_wh) - 1.0, "power": -0.2}

    _use(monkeypatch, world)
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["status"] == PARTIAL and row["blocking_check"] == "power"
    assert row["changes"][0]["what"] == "battery_wh" and row["best_tried"] is None
    assert Requirements.model_validate(row["requirements"]).battery_wh > req.battery_wh


def test_a_finalist_that_does_not_evaluate_is_cannot_repair_with_the_reason(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    _use(monkeypatch, lambda g, r: None)
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["status"] == CANNOT_REPAIR
    assert row["blocking_check"] == "evaluation: does not decode"
    assert row["decodes"] == 0 and row["before"] == [] and row["after"] == []


def test_every_check_is_in_the_before_and_after_tables_not_only_the_required_ones(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:
        return {"static": 0.3, "energy": r.battery_wh / 60 - 1.0, "efficiency": -0.45}

    _use(monkeypatch, world)
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    by = {r["id"]: r for r in row["after"]}
    assert by["efficiency"]["passed"] is False and by["efficiency"]["required"] is False
    assert row["status"] == REPAIRED  # efficiency is reported, not required (decision B)
    assert {r["id"] for r in row["before"]} == {"static", "energy", "efficiency"}


def test_a_pinned_axis_is_noted_not_silently_dropped(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    from aeroforge.bounds import Bounds

    row_ = gene_table()[NAMES.index("s0_aspect_ratio")]
    pinned = Bounds(num={"s0_aspect_ratio": (row_.lo + 1.0, row_.lo + 1.0)})
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req, pinned)
    assert row["notes"] == ["s0_aspect_ratio: pinned by a control, left out"]


# --- run_refine: the command ----------------------------------------------------------------


class InlinePool:
    """Stands in for the worker pool: tasks run here, in order."""

    def map(self, fn: Callable, *its: object, chunksize: int = 1) -> Iterator:
        return map(fn, *its)


@pytest.fixture
def design_dir(tmp_path: Path, finalists: list[dict]) -> Path:
    """A design dir with the P1 brief, requirements and the first three finalists."""
    shutil.copy(FIXTURES / "missions" / "p1_coastline.yaml", tmp_path / "brief.yaml")
    shutil.copy(P1_REF / "requirements.json", tmp_path / "requirements.json")
    source = json.loads((P1_REF / "finalists.json").read_text("utf-8"))
    source["finalists"] = source["finalists"][:3]
    (tmp_path / "finalists.json").write_text(json.dumps(source, indent=1), encoding="utf-8")
    return tmp_path


@pytest.fixture
def inline(monkeypatch: pytest.MonkeyPatch) -> None:
    @contextmanager
    def pool(workers: int) -> Iterator[InlinePool]:
        yield InlinePool()

    monkeypatch.setattr(refine_cli, "worker_pool", pool)


def test_refine_never_edits_finalists_json(
    monkeypatch: pytest.MonkeyPatch, inline: None, design_dir: Path, req: Requirements
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    before = (design_dir / "finalists.json").read_bytes()
    run_refine(design_dir, 1)
    assert (design_dir / "finalists.json").read_bytes() == before


def test_refine_writes_refined_json_and_a_readable_refined_md(
    monkeypatch: pytest.MonkeyPatch, inline: None, design_dir: Path, req: Requirements
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    payload, wall = run_refine(design_dir, 1)
    assert wall >= 0.0
    on_disk = json.loads((design_dir / REFINED_FILE).read_text("utf-8"))
    assert on_disk == payload and on_disk["basis"] == "own"
    assert [f["id"] for f in on_disk["finalists"]] == ["f00", "f01", "f02"]
    assert on_disk["counts"] == {REPAIRED: 3} and on_disk["repaired"] == 3
    text = (design_dir / REFINED_MD).read_text("utf-8")
    assert "### f00: REPAIRED" in text and "3 of 3 finalists pass" in text
    assert "battery_wh:" in text and "| energy |" in text


def test_refined_json_has_no_wall_clock_so_the_same_inputs_give_the_same_bytes(
    monkeypatch: pytest.MonkeyPatch, inline: None, design_dir: Path, req: Requirements
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    run_refine(design_dir, 1)
    first = (design_dir / REFINED_FILE).read_bytes()
    run_refine(design_dir, 1)
    assert (design_dir / REFINED_FILE).read_bytes() == first


def test_the_summary_counts_statuses_and_names_the_blockers(
    monkeypatch: pytest.MonkeyPatch, inline: None, design_dir: Path
) -> None:
    def world(g: np.ndarray, r: Requirements) -> dict[str, float]:
        return {"static": 0.3, "energy": -0.5}

    _use(monkeypatch, world)
    summary = refine_cli.refine_cmd(design_dir, 1)
    assert summary["counts"] == {CANNOT_REPAIR: 3} and summary["repaired"] == 0
    assert summary["blocking"] == {"f00": "energy", "f01": "energy", "f02": "energy"}
    assert summary["cmd"] == "refine" and "wall_time_s" in summary


# --- what the later commands read ----------------------------------------------------------------


def test_no_refined_json_means_no_refined_rows_and_the_original_inputs(
    design_dir: Path, req: Requirements, finalists: list[dict]
) -> None:
    refined = read_refined(design_dir)
    assert refined == {}
    genome, new_req, status = finalist_inputs(refined, finalists[0], req)
    assert genome.tolist() == finalists[0]["genome"] and new_req == req and status is None


def test_a_refined_finalist_is_read_with_its_own_genome_requirements_and_status(
    monkeypatch: pytest.MonkeyPatch, inline: None, design_dir: Path, req: Requirements
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    run_refine(design_dir, 1)
    entry = json.loads((design_dir / "finalists.json").read_text("utf-8"))["finalists"][1]
    genome, new_req, status = finalist_inputs(read_refined(design_dir), entry, req)
    assert status == REPAIRED and new_req.battery_wh >= 2.0 * req.battery_wh
    assert genome.tolist() == entry["genome"]  # only requirement values moved here


def test_a_refined_row_made_from_another_genome_is_stale(
    monkeypatch: pytest.MonkeyPatch, inline: None, design_dir: Path, req: Requirements
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    run_refine(design_dir, 1)
    entry = dict(json.loads((design_dir / "finalists.json").read_text("utf-8"))["finalists"][0])
    entry["genome"] = [*entry["genome"][:-1], 0.5 if entry["genome"][-1] != 0.5 else 0.25]
    with pytest.raises(SpecError, match="run refine again"):
        finalist_inputs(read_refined(design_dir), entry, req)


def test_a_broken_refined_json_is_a_spec_error_naming_the_file(design_dir: Path) -> None:
    (design_dir / REFINED_FILE).write_text("{not json", encoding="utf-8")
    with pytest.raises(SpecError, match=REFINED_FILE):
        read_refined(design_dir)


def test_search_cli_and_refine_cli_agree_on_the_files_they_share() -> None:
    assert refine_cli.FINALISTS_FILE == search_cli.FINALISTS_FILE == "finalists.json"


class Clock:
    """A wall clock that advances by `tick` seconds each time it is read."""

    def __init__(self, tick: float) -> None:
        self.now, self.tick = 0.0, tick

    def __call__(self) -> float:
        self.now += self.tick
        return self.now


def test_a_finalist_is_stopped_at_the_time_budget_and_says_so(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    # A repair 2x the battery away needs several decodes; a clock that jumps a budget per read
    # ends the search at its first stop check.
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    monkeypatch.setattr(refine_cli, "_clock", Clock(number("refine_time_budget_s")))
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["time_limited"] is True and row["decodes"] == 0
    assert row["status"] == CANNOT_REPAIR  # nothing was tried: the original comes back
    assert row["genome"] == finalists[0]["genome"]
    assert any("time budget" in n for n in row["notes"])  # type: ignore[union-attr]


def test_a_finalist_inside_the_time_budget_is_not_marked_time_limited(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    _use(monkeypatch, _energy_world(2.0 * req.battery_wh))
    monkeypatch.setattr(refine_cli, "_clock", Clock(0.001))
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["time_limited"] is False and row["status"] == REPAIRED
    assert not any("time budget" in n for n in row["notes"])  # type: ignore[union-attr]


def test_a_time_limited_tier_1_does_not_start_tier_2(
    monkeypatch: pytest.MonkeyPatch, brief: Brief, req: Requirements, finalists: list[dict]
) -> None:
    calls: list[int] = []

    def world(genome: np.ndarray, r: Requirements) -> dict[str, float]:
        calls.append(1)
        return {"static": -0.2, "energy": 0.1}  # no lever helps: patience would end tier 1

    _use(monkeypatch, world)
    clock = Clock(1.0)  # each read is 1 s; the budget is 420 s
    monkeypatch.setattr(refine_cli, "_clock", clock)
    monkeypatch.setattr(
        refine_cli, "number", lambda k: 3.0 if k == "refine_time_budget_s" else number(k)
    )
    row = refine_finalist(np.array(finalists[0]["genome"]), brief, req)
    assert row["time_limited"] is True
    assert len(calls) <= 1 + 4  # the first assessment plus the few evaluations before the stop
