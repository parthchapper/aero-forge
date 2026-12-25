"""Plan 4, T3 item 2: a check remembers what it already worked out, and no result moves by a bit."""

from collections.abc import Callable

import numpy as np
import pytest

import aeroforge.genome as genome_module
from aeroforge.checks import evaluate
from aeroforge.genome import decode
from aeroforge.mass import BASIS_OWN
from aeroforge.models import Adjust, Brief, Requirements
from aeroforge.reference import BASELINE, reference_genome
from aeroforge.remember import Recent, forget_all


def test_the_oldest_result_goes_first_and_an_error_is_not_kept() -> None:
    kept: Recent[int] = Recent(2)
    assert [kept.get(k, lambda k=k: k * 10) for k in (1, 2, 1, 3)] == [10, 20, 10, 30]
    assert list(kept.kept) == [1, 3] and (kept.hits, kept.misses) == (1, 3)

    def fails() -> int:
        raise ValueError("no")

    with pytest.raises(ValueError, match="no"):
        kept.get(4, fails)
    assert kept.get(4, lambda: 40) == 40


def test_a_design_is_decoded_once_for_the_same_input_only(
    req: Requirements, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    real: Callable = genome_module._decode
    monkeypatch.setattr(genome_module, "_decode", lambda *a: calls.append(1) or real(*a))
    g = reference_genome(BASELINE)
    first = decode(g, req)
    assert decode(np.array(g), req) is first and len(calls) == 1
    decode(g, req, Adjust(body_shift_m=0.01))
    decode(g, req.model_copy(update={"battery_wh": req.battery_wh * 1.1}))
    assert len(calls) == 3


@pytest.mark.parametrize("tier", [1, 2])
def test_a_check_gives_the_same_bytes_with_and_without_its_memory(
    tier: int, sample_req: Requirements, sample_brief: Brief, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run() -> tuple[str, str]:
        d, r = evaluate(genome, sample_brief, sample_req, tier, BASIS_OWN, size_spars=True)
        return d.model_dump_json(), r.model_dump_json()

    from aeroforge.prepare import _prepare_memo, _tier2_memo

    genome = reference_genome(BASELINE)
    with_memory = run()
    forget_all()
    _prepare_memo.cache_clear()
    _tier2_memo.cache_clear()
    monkeypatch.setattr(Recent, "get", lambda _self, _key, make: make())
    assert run() == with_memory
