"""U7: rule-based mission fit (named reasons, no opaque score) and the critic's critique.json."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from aeroforge.critique import (
    Critique,
    CritiqueError,
    best_id,
    load_critique,
    pick_total,
    strangeness_weight,
)
from aeroforge.genome import decode
from aeroforge.mission_fit import mission_fit
from aeroforge.models import Brief, Design, Requirements
from aeroforge.reference import reference_genome

FIXTURE = Path(__file__).parent / "fixtures" / "critique_u7.json"


def _brief(**changes: object) -> Brief:
    base = dict(
        payload_mass_kg=0.5,
        payload_box_m=(0.18, 0.1, 0.07),
        span_max_m=2.2,
        cruise_speed_ms=18.0,
        endurance_min=120,
        launch="hand",
    )
    return Brief.model_validate({**base, **changes})


def test_a_loiter_mission_rewards_the_sailplane_over_the_stubby_wing(
    sample_req: Requirements,
) -> None:
    glider = decode(reference_genome("sailplane"), sample_req)
    stubby = decode(reference_genome("delta"), sample_req)
    b = _brief()
    assert mission_fit(b, glider).score > mission_fit(b, stubby).score


def test_every_fit_score_names_at_least_one_reason(designs: list[Design]) -> None:
    for d in designs[:60]:
        fit = mission_fit(_brief(endurance_min=90, cruise_speed_ms=30.0), d)
        assert fit.reasons and all(
            r.text and r.verdict in {"good", "ok", "poor"} for r in fit.reasons
        )
        assert 1.0 <= fit.score <= 5.0


def test_a_mission_with_no_shape_trait_says_so_and_scores_the_middle(conventional: Design) -> None:
    fit = mission_fit(_brief(endurance_min=10), conventional)
    assert fit.score == 3.0 and "neutral" in fit.reasons[0].text


def test_the_long_endurance_reason_is_spelled_out(conventional: Design) -> None:
    texts = [r.text for r in mission_fit(_brief(endurance_min=120), conventional).reasons]
    assert any("long mission" in t and "aspect" in t for t in texts)


def _scores(defects: int = 5, fit: int = 3, strange: int = 3) -> dict:
    def one(n: int) -> dict:
        return {"score": n, "why": "because"}

    return {
        "coherence": one(4),
        "proportion": one(4),
        "strangeness": one(strange),
        "defects": one(defects),
        "fit": {"score": fit, "why": "w", "reasons": ["long endurance -> high aspect wing: good"]},
    }


def _critique(**changes: object) -> dict:
    base = {
        "pick": "a",
        "reason": "r",
        "mission": "loiter",
        "alienness": 0.5,
        "least_torpedo": "b",
        "scores": {"a": _scores(fit=5), "b": _scores(fit=3, strange=5)},
    }
    return {**base, **changes}


def test_a_valid_critique_loads_and_its_pick_is_the_recomputed_top() -> None:
    c = Critique.model_validate(_critique())
    assert best_id(c) == c.pick == "a"


def test_a_pick_that_is_not_the_top_total_is_rejected() -> None:
    with pytest.raises(ValidationError, match="not the top total"):
        Critique.model_validate(_critique(pick="b"))


def test_a_fit_score_without_named_reasons_is_rejected() -> None:
    bad = _critique()
    bad["scores"]["a"]["fit"]["reasons"] = []
    with pytest.raises(ValidationError):
        Critique.model_validate(bad)


def test_an_empty_why_is_rejected() -> None:
    bad = _critique()
    bad["scores"]["a"]["coherence"]["why"] = "  "
    with pytest.raises(ValidationError):
        Critique.model_validate(bad)


def test_a_broken_looking_design_cannot_win_whatever_else_it_scores() -> None:
    scores = {"a": _scores(defects=1, fit=5, strange=5), "b": _scores(defects=4, fit=1, strange=1)}
    c = Critique.model_validate(_critique(pick="b", scores=scores))
    assert pick_total(c.scores["a"], 1.0) < pick_total(c.scores["b"], 1.0)


def test_strangeness_counts_more_as_the_dial_rises() -> None:
    assert strangeness_weight(0.0) < strangeness_weight(1.0)
    assert strangeness_weight(None) == 1.0


def test_the_dial_can_turn_the_pick_towards_the_stranger_design() -> None:
    scores = {"a": _scores(fit=5, strange=1), "b": _scores(fit=3, strange=5)}
    calm = Critique.model_validate(_critique(alienness=0.0, scores=scores))
    wild = Critique.model_validate(_critique(alienness=1.0, pick="b", scores=scores))
    assert best_id(calm) == "a" and best_id(wild) == "b"


def test_a_missing_or_broken_file_is_a_critique_error(tmp_path: Path) -> None:
    (tmp_path / "critique.json").write_text(json.dumps({"pick": "a"}), encoding="utf-8")
    with pytest.raises(CritiqueError):
        load_critique(tmp_path / "critique.json")
    with pytest.raises(CritiqueError):
        load_critique(tmp_path / "absent.json")


def test_the_real_critics_output_for_three_renders_is_valid() -> None:
    c = load_critique(FIXTURE)
    assert len(c.scores) >= 3 and c.least_torpedo in c.scores
    assert all(s.fit.reasons for s in c.scores.values())
