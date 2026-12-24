"""P7: the CG rule of verify and refine, and the stability and limits sections of report.md."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import aeroforge.cg_rule as rule
from aeroforge.brief import load_brief
from aeroforge.checks import CheckReport, CheckResult, evaluate
from aeroforge.constants import number, numbers
from aeroforge.models import Brief, Requirements
from aeroforge.report_extra import LIMITS
from aeroforge.stability import GLIDE, Stability, _range_lines, stability, stability_section

NO_LOAD = SimpleNamespace(carries=None)  # requirements of a drone that carries no other

FIXTURES = Path(__file__).parent / "fixtures"
BRIEF = FIXTURES / "missions" / "p1_coastline.yaml"


def _report(static: float | None, failed: tuple[str, ...] = ()) -> CheckReport:
    """A report with the given lowest static margin and failing checks."""
    ids = ("stall", "trim", "static", "power", "efficiency")
    detail = {} if static is None else {"static_margin_min": static}
    rows = tuple(
        CheckResult(
            id=c,
            margin=-1.0 if c in failed else 1.0,
            passed=c not in failed,
            detail=detail if c == "static" else {},
        )
        for c in ids
        if c != "static" or static is not None
    )
    bar = ("static", "trim", "stall")
    return CheckReport(
        tier=2, feasible=not failed, violation=0.0, checks=rows, passable=True, bar=bar
    )


class World:
    """Stand-in for checks.evaluate and the tier-1 margin: margins follow the balance target,
    tier 1 `gap` below tier 2; past `cap` static fails."""

    def __init__(self, gap: float, cap: float = 0.20) -> None:
        self.gap, self.cap, self.targets, self.at = gap, cap, [], 0.125

    def evaluate(self, *_: object, placed: tuple | None = None, **__: object) -> tuple:
        self.at = placed[0] if placed else 0.125
        self.targets.append(self.at)
        return _Design(), _report(self.at, ("static",) if self.at > self.cap else ())

    def tier1(self, *_: object) -> float:
        return self.at - self.gap


class _Design:
    surfaces = ()
    notes = ()

    def model_copy(self, update: dict) -> "_Design":
        return self


def _judge(monkeypatch: pytest.MonkeyPatch, world: World) -> CheckReport:
    monkeypatch.setattr(rule.checks, "evaluate", world.evaluate)
    monkeypatch.setattr(rule, "_tier1_low", world.tier1)
    return rule.evaluate_placed(np.zeros(1), None, NO_LOAD, "own")[1]  # type: ignore[arg-type]


def test_a_design_both_tiers_call_stable_is_left_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World(gap=0.05)
    assert _judge(monkeypatch, world).notes == ()
    assert world.targets == [0.125]


def test_the_cg_moves_only_as_far_as_the_lower_tier_needs(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World(gap=0.12)
    report = _judge(monkeypatch, world)
    floor, tol = numbers("static_margin_band", "checks")[0], number("cg_rule_tol", "checks")
    assert floor <= world.tier1() <= floor + tol
    assert len(world.targets) == 2 and report.notes[-1].startswith(rule.MOVED)


def test_a_move_that_breaks_a_check_is_dropped_and_flagged(monkeypatch: pytest.MonkeyPatch) -> None:
    report = _judge(monkeypatch, World(gap=0.18))
    assert report.notes[-1].startswith(rule.DISPUTED) and "static" in report.notes[-1]
    static = next(c for c in report.checks if c.id == "static")
    assert static.passed and static.detail["static_margin_min"] == 0.125


def test_a_design_that_already_fails_static_at_tier_2_is_not_moved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rule.checks, "evaluate", lambda *_, **__: (_Design(), _report(0.01)))
    assert rule.evaluate_placed(np.zeros(1), None, NO_LOAD, "own")[1].notes == ()  # type: ignore[arg-type]


def test_losing_an_optional_check_does_not_block_a_move() -> None:
    before = _report(0.125)
    assert rule._lost(before, _report(0.15, ("efficiency",))) == []
    assert rule._lost(before, _report(0.15, ("power", "trim"))) == ["trim", "power"]


def test_the_limits_are_stated_plainly() -> None:
    for words in (
        "No aero-forge design has been flown",
        "vortex-lattice (VLM)",
        "CFD is unvalidated",
        "stability methods disagree",
        "within 15 % on 3 of 5 real aircraft",
    ):
        assert words in LIMITS


def _stability(**change: object) -> Stability:
    base = {
        "margins": {1: {"P3": 0.02}, 2: {"P3": 0.12}},
        "cg_fwd_x": 0.39,
        "cg_aft_x": 0.40,
        "nose_x": 0.10,
        "c_ref_m": 0.15,
        "fwd_limit_x": 0.38,
        "aft_limit_x": 0.395,
        "cap_x": 0.385,
        "flies": True,
    }
    return Stability(**{**base, **change})  # type: ignore[arg-type]


def test_the_range_is_in_mm_behind_the_nose_and_flags_a_cg_behind_it() -> None:
    text = "\n".join(_range_lines(_stability()))
    assert "280 to 295 mm behind the nose" in text
    assert "Nose-heavy ahead of 285 mm" in text
    assert "5 mm behind the aft limit: move the battery forward" in text
    assert "inside the aft limit" in "\n".join(_range_lines(_stability(cg_aft_x=0.394)))
    assert "CG range to use: none" in "\n".join(_range_lines(_stability(flies=False)))


@pytest.fixture(scope="module")
def f00() -> tuple[np.ndarray, Brief, Requirements]:
    row = json.loads((FIXTURES / "p7" / "refined_f00.json").read_text("utf-8"))
    req = Requirements.model_validate(row["requirements"])
    return np.array(row["genome"]), load_brief(BRIEF), req


@pytest.mark.slow
def test_the_rule_brings_the_refined_f00_to_5_percent_in_both_tiers(
    f00: tuple[np.ndarray, Brief, Requirements],
) -> None:
    """Tier 1 put its neutral point ahead of the CG (-3 %) while tier 2 read 12.5 %."""
    genome, brief, req = f00
    before, plain = evaluate(genome, brief, req, 2, "own", size_spars=True)
    assert min(stability(before, brief, req).margins[1].values()) < 0.0
    design, report = rule.evaluate_placed(genome, brief, req, "own")
    lo, hi = numbers("static_margin_band", "checks")
    s = stability(design, brief, req)
    values = [v for m in s.margins.values() for v in m.values()]
    assert lo - 1e-6 <= min(values) and max(values) <= hi
    was = {c.id: c.passed for c in plain.checks}
    assert all(c.passed for c in report.checks if was[c.id])
    text = stability_section(design, brief, req, None)
    assert GLIDE in text and "inside the aft limit" in text and "differ by" in text
