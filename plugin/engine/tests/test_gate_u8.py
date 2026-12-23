"""U8 gate fixes: LOOKS-ONLY label, feasible-first, critic schema check, critic weight."""

import json
from pathlib import Path

import pytest

from aeroforge.checks import CheckReport, CheckResult
from aeroforge.critique import Critique, best_id, strangeness_weight
from aeroforge.flyable import LABEL, looks_only_banner
from aeroforge.physics_cli import SpecError
from aeroforge.plan_cli import check_critique_cmd
from aeroforge.search_cli import feasible_first
from aeroforge.viewer import viewer_html


def _report(failed: tuple[str, ...]) -> CheckReport:
    ids = ("stall", "mass", "power", "efficiency", "trim")
    checks = tuple(
        CheckResult(id=i, margin=-1.0 if i in failed else 1.0, passed=i not in failed, detail={})
        for i in ids
    )
    return CheckReport(
        tier=2, feasible=not failed, violation=0.0, checks=checks, passable=True, bar=()
    )


def _scores(total_bias: int) -> dict:
    s = {"score": 3, "why": "w"}
    return {
        "coherence": s,
        "proportion": s,
        "strangeness": {"score": total_bias, "why": "w"},
        "defects": s,
        "fit": {"score": 3, "why": "w", "reasons": ["r"]},
    }


def _critique(**extra: object) -> dict:
    return {
        "pick": "f00",
        "reason": "r",
        "mission": "m",
        "alienness": 0.0,
        "least_torpedo": "f00",
        "scores": {"f00": _scores(1), "f01": _scores(5)},
    } | extra


def test_a_design_failing_mass_power_or_efficiency_gets_the_looks_only_banner() -> None:
    assert looks_only_banner(_report(("mass", "efficiency"))) == f"{LABEL}: mass, efficiency"


def test_a_design_failing_only_other_checks_gets_the_banner_too() -> None:
    """User, P7: every failed check is named (U8 named only mass, power and efficiency)."""
    assert looks_only_banner(_report(("trim",))) == f"{LABEL}: trim"
    assert looks_only_banner(_report(())) == ""


def test_the_viewer_page_carries_the_banner_at_the_top_of_the_side_panel() -> None:
    page = viewer_html("t", b"glb", {}, f"{LABEL}: power")
    assert f'<div id="side"><div id="banner">{LABEL}: power</div><h1>' in page
    assert 'id="banner">' not in viewer_html("t", b"glb", {})


def test_finalists_that_pass_every_check_are_preferred_and_the_rest_keep_their_order() -> None:
    rows = [{"id": i, "feasible": i == "f03"} for i in ("f00", "f01", "f03", "f07")]
    assert feasible_first(["f00", "f01", "f03", "f07"], rows) == ["f03", "f00", "f01", "f07"]
    assert feasible_first(["f01", "f00"], [{"id": "f00", "feasible": False}] * 2) == ["f01", "f00"]


def test_the_critic_weight_the_brief_sets_replaces_the_dial_weight() -> None:
    assert best_id(Critique.model_validate(_critique(pick="f01", strangeness_weight=3.0))) == "f01"
    low = Critique.model_validate(_critique(pick="f00", strangeness_weight=0.0))
    assert best_id(low) == "f00" and strangeness_weight(0.0) == pytest.approx(0.25)


def _write(tmp: Path, payload: dict) -> Path:
    (tmp / "critique.json").write_text(json.dumps(payload), encoding="utf-8")
    return tmp


def test_check_critique_names_a_missing_fit_so_the_critic_can_be_asked_again(
    tmp_path: Path,
) -> None:
    bad = _critique(pick="f01")
    del bad["scores"]["f01"]["fit"]
    with pytest.raises(SpecError, match="fit"):
        check_critique_cmd(_write(tmp_path, bad), ["f00", "f01"])


def test_check_critique_rejects_a_file_without_least_torpedo(tmp_path: Path) -> None:
    bad = _critique(pick="f01")
    del bad["least_torpedo"]
    with pytest.raises(SpecError, match="least_torpedo"):
        check_critique_cmd(_write(tmp_path, bad), ["f00", "f01"])


def test_check_critique_rejects_a_file_that_does_not_score_the_given_ids(tmp_path: Path) -> None:
    with pytest.raises(SpecError, match="expected"):
        check_critique_cmd(_write(tmp_path, _critique(pick="f01")), ["f00", "f01", "f03"])


def test_check_critique_accepts_a_valid_file(tmp_path: Path) -> None:
    out = check_critique_cmd(_write(tmp_path, _critique(pick="f01")), ["f00", "f01"])
    assert out == {"cmd": "check-critique", "valid": True, "pick": "f01"}


def test_a_repaired_design_carries_no_banner_even_when_efficiency_fails() -> None:
    """P3 gate ruling: the banner shows only when the design was not repaired."""
    failing = _report(("efficiency",))
    assert looks_only_banner(failing) == f"{LABEL}: efficiency"
    assert looks_only_banner(failing, repaired=True) == ""
    assert looks_only_banner(_report(()), repaired=True) == ""
