"""U7 style score: how it ranks the 44 reference aircraft, and the direction of each new feature.

Expected orderings. Orderings 2 and 3 are taste priors (bends and exotic tails read less clean);
I looked at the retuned model's reference scores before writing them, so they confirm that U7 did
not break what the user's 0.3 marks fit already said, they do not prove the new weights. The 13
old weights are that fit, the 8 new ones are assumed in style.yaml until a marks round on 1.0
designs refits them:
 1. Known aircraft pass the style floor: every reference scores at least s_min.
 2. Bends read as less clean: gull_wing, inverted_gull and polyhedral score below `conventional`.
 3. A plain tail beats an exotic one: `conventional` scores at least as high as x_tail, y_tail,
    inverted_v_tail, v_tail_pusher and twin_boom_inverted_v.
 4. No reference is a bomb-shaped outlier: the spread of the 44 scores stays under half the scale,
    so the score cannot hide a known aircraft behind a design it likes better by a wide margin.
 5. Each new feature moves the score the way its sign says (crease, panel count, body top share
    and body width ratio lower it; edge alignment raises it); fineness never raises it.
"""

import numpy as np
import pytest

from aeroforge.brief import brief_requirements
from aeroforge.constants import number
from aeroforge.genome import decode
from aeroforge.reference import reference_genome, reference_names
from aeroforge.style import FEATURES, features, packaged_model, score, scores

SPREAD_MAX = 0.5


@pytest.fixture(scope="module")
def ref_scores() -> dict[str, float]:
    req = brief_requirements("stub")
    model = packaged_model()
    return {n: score(features(decode(reference_genome(n), req)), model) for n in reference_names()}


def test_there_are_44_references(ref_scores: dict[str, float]) -> None:
    assert len(ref_scores) == 44


def test_every_known_aircraft_passes_the_style_floor(ref_scores: dict[str, float]) -> None:
    assert min(ref_scores.values()) >= number("s_min")


def test_bent_wings_score_below_the_plain_conventional(ref_scores: dict[str, float]) -> None:
    for name in ("gull_wing", "inverted_gull", "polyhedral"):
        assert ref_scores[name] < ref_scores["conventional"], name


def test_a_plain_tail_scores_at_least_as_high_as_an_exotic_one(
    ref_scores: dict[str, float],
) -> None:
    exotic = ("x_tail", "y_tail", "inverted_v_tail", "v_tail_pusher", "twin_boom_inverted_v")
    for name in exotic:
        assert ref_scores["conventional"] >= ref_scores[name], name


def test_no_reference_is_a_wide_outlier(ref_scores: dict[str, float]) -> None:
    values = np.array(list(ref_scores.values()))
    assert values.max() - values.min() < SPREAD_MAX


def _score_with(model_features: np.ndarray, **moves: float) -> float:
    x = model_features.copy()
    for name, delta in moves.items():
        x[FEATURES.index(name)] += delta
    return float(scores(packaged_model(), x[None, :])[0])


@pytest.fixture(scope="module")
def centre() -> np.ndarray:
    return packaged_model().mean.copy()


@pytest.mark.parametrize(
    ("name", "lowers"),
    [
        ("crease_max_deg", True),
        ("panel_count_norm", True),
        ("body_top_share", True),
        ("body_width_ratio", True),
        ("edge_alignment_score", False),
    ],
)
def test_each_feature_moves_the_score_the_way_its_sign_says(
    centre: np.ndarray, name: str, lowers: bool
) -> None:
    std = packaged_model().std[FEATURES.index(name)]
    up = _score_with(centre, **{name: std})
    base = _score_with(centre)
    assert (up < base) if lowers else (up > base)


def test_body_fineness_is_never_rewarded(centre: np.ndarray) -> None:
    std = packaged_model().std[FEATURES.index("body_fineness")]
    assert _score_with(centre, body_fineness=3 * std) <= _score_with(centre)
