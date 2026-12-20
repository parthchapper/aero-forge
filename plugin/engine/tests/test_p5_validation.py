"""P5: validation against real aircraft. Errors are recorded, never held to a threshold."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from aeroforge import benchmarks as bm
from aeroforge.brief import resolve
from aeroforge.checks import Inputs, check_stall
from aeroforge.corrections import cruise_power_factor, mass_factor, stall_speed_factor
from aeroforge.mass import BASIS_BASELINE, BASIS_OWN, PAYLOAD, MassItem, own_weight_kg
from aeroforge.models import Brief

ROOT = Path(__file__).parent / "fixtures" / "benchmarks"
KINDS = {"manufacturer", "reviewer", "research", "derived"}


def test_every_published_value_names_its_source_and_kind() -> None:
    all_b = bm.load_all(ROOT)
    assert 4 <= len(all_b) <= 6
    for b in all_b:
        for name, entry in b.spec["published"].items():
            if entry["value"] is None:
                continue
            assert entry["kind"] in KINDS, (b.key, name)
            assert b.spec["sources"][entry["source"]].startswith(("https://", "http://")), (
                b.key,
                name,
            )


def test_the_stall_correction_applies_on_the_own_basis_only(sample_brief: Brief) -> None:
    aero = SimpleNamespace(stall_speed_ms=7.0, clmax=1.2)

    def vs(basis: str) -> float:
        x = Inputs(None, resolve(sample_brief), None, (), aero, mass_basis=basis)
        return float(check_stall(x).detail["stall_speed_ms"])

    assert vs(BASIS_BASELINE) == 7.0
    assert vs(BASIS_OWN) == pytest.approx(7.0 * stall_speed_factor())


def test_the_mass_correction_applies_on_the_own_basis_only() -> None:
    items = (MassItem(name="x", mass_kg=2.0, xyz_m=(0.0, 0.0, 0.0)),)
    assert own_weight_kg(items, BASIS_BASELINE) is None
    assert own_weight_kg(items, BASIS_OWN) == pytest.approx(2.0 * mass_factor())
    carried = (*items, MassItem(name=PAYLOAD, mass_kg=0.5, xyz_m=(0.0, 0.0, 0.0)))
    assert own_weight_kg(carried, BASIS_OWN) == pytest.approx(2.0 * mass_factor() + 0.5)


def test_every_benchmark_decodes_runs_and_records_its_errors() -> None:
    result = bm.run(ROOT)
    rows = result["benchmarks"]
    assert [r["benchmark"] for r in rows] == [b.key for b in bm.load_all(ROOT)]
    for r in rows:
        for q in bm.QUANTITIES:
            assert (r["error_pct"][q] is None) == (r["published"][q] is None), (r["benchmark"], q)
        assert r["predicted"]["tier2"]["static_margin"] is not None
    # the factors in checks.yaml are the ones this benchmark set gives
    fitted = {q: f["value"] for q, f in result["factors"].items()}
    assert mass_factor() == pytest.approx(fitted["mass_kg"], abs=0.005)
    assert stall_speed_factor() == pytest.approx(fitted["stall_speed_ms"], abs=0.005)
    assert cruise_power_factor() == pytest.approx(fitted["cruise_power_w"], abs=0.005)
