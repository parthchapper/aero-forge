"""U6 decode-level gate: the same 100 genomes decoded at alienness 0 / 0.5 / 1 get more novel and
more body-heavy on average as the dial rises (the dial pulls float genes toward `conventional`)."""

from pathlib import Path

import numpy as np
import pytest
import yaml

from aeroforge.brief import brief_requirements
from aeroforge.descriptor import body_top_share, desc, median_nearest, novelty
from aeroforge.genome import decode, random_genomes
from aeroforge.models import Adjust, Brief, Requirements
from aeroforge.reference import reference_genome, reference_names
from aeroforge.resolve import bounds_of

SAMPLE = Path(__file__).parent / "fixtures" / "brief_sample.yaml"
SEED, N = 20261129, 100
DIALS = (0.0, 0.5, 1.0)


def _mean_stats(
    a: float, genomes: np.ndarray, refs: np.ndarray, req: Requirements
) -> tuple[float, float]:
    raw = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    bounds = bounds_of(Brief.model_validate({**raw, "alienness": a}))
    descs = [desc(decode(g, req, Adjust(bounds=bounds))) for g in genomes]
    return (
        float(np.mean([novelty(x, refs) for x in descs])),
        float(np.mean([body_top_share(x) for x in descs])),
    )


@pytest.mark.slow
def test_novelty_and_body_top_share_rise_with_the_dial_on_100_genomes() -> None:
    req = brief_requirements("stub")
    refs = np.array([desc(decode(reference_genome(n), req)) for n in reference_names()])
    assert median_nearest(refs) > 0.0
    genomes = random_genomes(np.random.default_rng(SEED), N)
    stats = [_mean_stats(a, genomes, refs, req) for a in DIALS]
    novelties, shares = zip(*stats, strict=True)
    assert list(novelties) == sorted(novelties) and len(set(novelties)) == len(DIALS)
    assert list(shares) == sorted(shares) and len(set(shares)) == len(DIALS)
