"""Novelty plan step 10 guards: what the decoder produced before any new gene or the area interface.

The frozen JSON in fixtures/baseline_pre_step10/ was written by the step-9 code. These tests must
pass on the untouched decoder and stay green through every stage of step 10 (a Design may gain
fields; shared fields are compared with a float tolerance).
"""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from aeroforge.brief import brief_requirements
from aeroforge.genome import decode
from aeroforge.models import Design, Requirements
from aeroforge.reference import encode, reference_genome, reference_names

FROZEN = Path(__file__).parent / "fixtures" / "baseline_pre_step10"
# The pre-step-10 derive of the sample brief: the requirement the frozen designs were decoded on.
# P2's lighter mass model derives a smaller aircraft, so requirements_sample.json was refrozen
# (user-approved, for the derive test below) and the decode tests keep this input.
DECODE_REQUIREMENTS = {"sample": "requirements_sample_1_0.json", "stub": "requirements_stub.json"}
REL = 1e-9
ABS = 1e-12
# A stopping rule in derive ends one step earlier or later when the last digit of an airfoil result
# differs, and that digit depends on the processor. GitHub's machines have several kinds, so the
# derive test compares to 1e-5 there and to REL everywhere else (the user's choice, 2026-12-25).
CLOUD_REL = 1e-5


def _derive_rel() -> float:
    return CLOUD_REL if os.environ.get("GITHUB_ACTIONS") == "true" else REL


def _load(name: str) -> dict:
    return json.loads((FROZEN / name).read_text(encoding="utf-8"))


def _renamed(raw: dict) -> dict:
    """Frozen Requirements JSON through the step-10 field rename (lifting_area_m2 → _min_m2)."""
    return {("lifting_area_min_m2" if k == "lifting_area_m2" else k): v for k, v in raw.items()}


def _migrated_requirements(raw: dict) -> Requirements:
    return Requirements.model_validate(_renamed(raw))


FAMILY_DEFAULTS = {
    "body_nose_frac": 0.22,
    "body_tail_frac": 0.40,
    "body_width_ratio": 1.0,
    "body_tail_upsweep_deg": 0.0,
    "box_layout": "inline",
    "layout": "free",
}


def _migrated_design(raw: dict, lifting_area_m2: float) -> Design:
    """Frozen Design JSON with what step 10 added: the Family fields at their reference defaults
    and the design's own lifting area (the old requirements' S: wing_area_scale 1)."""
    family = {**FAMILY_DEFAULTS, **raw["family"]}
    return Design.model_validate({**raw, "family": family, "lifting_area_m2": lifting_area_m2})


def _off(old: object, new: object, rel: float, path: str = "") -> list[str]:
    """Every field of the frozen value that is missing or different in the new one."""
    if isinstance(old, dict):
        if not isinstance(new, dict):
            return [f"{path}: {new!r} is no table"]
        lost = [f"{path}.{k} is missing" for k in old if k not in new]
        return lost + [
            x for k, v in old.items() if k in new for x in _off(v, new[k], rel, f"{path}.{k}")
        ]
    if isinstance(old, list):
        if not isinstance(new, list) or len(old) != len(new):
            return [f"{path}: {new!r}, frozen {old!r}"]
        pairs = enumerate(zip(old, new, strict=True))
        return [x for i, (a, b) in pairs for x in _off(a, b, rel, f"{path}[{i}]")]
    if isinstance(old, float):
        return [] if new == pytest.approx(old, rel=rel, abs=ABS) else [f"{path}: {new}, not {old}"]
    return [] if old == new else [f"{path}: {new!r}, not {old!r}"]


def _same(old: object, new: object, path: str = "", rel: float = REL) -> None:
    """Every field of the frozen value is present and equal in the new one; new keys are fine."""
    off = _off(old, new, rel, path)
    assert not off, "; ".join(off)


def _requirements(label: str) -> Requirements:
    return _migrated_requirements(_load(DECODE_REQUIREMENTS[label]))


@pytest.mark.parametrize("label", ["sample", "stub"])
def test_every_reference_decodes_to_the_same_design_as_before_step_10(label: str) -> None:
    req = _requirements(label)
    frozen = _load(f"references_{label}.json")["designs"]
    assert set(frozen) == set(reference_names())
    for name in reference_names():
        design = decode(reference_genome(name), req)
        _same(frozen[name], design.model_dump(mode="json"), name)


def test_the_stub_requirements_are_unchanged() -> None:
    _same(
        _renamed(_load("requirements_stub.json")),
        brief_requirements("stub").model_dump(mode="json"),
    )


def test_derive_on_the_sample_brief_reproduces_the_frozen_requirements(
    sample_req: Requirements,
) -> None:
    frozen = _renamed(_load("requirements_sample.json"))
    _same(frozen, sample_req.model_dump(mode="json"), rel=_derive_rel())


def test_only_the_cloud_compares_the_derived_numbers_loosely(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The deviation seen on GitHub (6e-7) passes there and fails here; 2e-5 fails on both. Every
    field that is off is named, not only the first."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert _derive_rel() == 1e-9
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert _derive_rel() == 1e-5
    old = {"ld": 12.298333308034055, "deep": [{"wh": 1.0}]}
    seen = {"ld": 12.29832630563507, "deep": [{"wh": 1.0}]}
    assert _off(old, seen, 1e-5) == []
    assert len(_off(old, seen, 1e-9)) == 1
    assert len(_off(old, {"ld": 12.2986, "deep": [{"wh": 1.00002}]}, 1e-5)) == 2


def test_random_genomes_keep_their_body_length_when_the_new_genes_sit_at_their_defaults() -> None:
    """The frozen physical values re-encoded into today's table decode to the frozen body0 length
    (after step 10: new genes at ref_default, box_layout inline, wing_area_scale 1)."""
    frozen = _load("random20_stub.json")
    req = brief_requirements("stub")
    for physical, length in zip(frozen["physical"], frozen["body0_length_m"], strict=True):
        design = decode(encode({**physical["num"], **physical["pick"]}), req)
        body0 = next(b for b in design.bodies if b.name == "body0")
        assert body0.length_m == pytest.approx(length, rel=REL)


def test_frozen_designs_validate_as_designs() -> None:
    sample = _load("references_stub.json")["designs"]["conventional"]
    assert isinstance(_migrated_design(sample, _requirements("stub").lifting_area_min_m2), Design)
    assert np.isfinite(_load("random20_stub.json")["body0_length_m"]).all()
