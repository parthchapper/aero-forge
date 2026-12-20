"""P5: validation against real aircraft. Errors are recorded, never held to a threshold."""

from pathlib import Path

import pytest

from aeroforge import benchmarks as bm
from aeroforge.constants import number
from aeroforge.mass import BASIS_BASELINE, BASIS_OWN, mass_items
from aeroforge.missing_mass import GEAR, GLUE, LINKAGES, WIRING, flown_items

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


def test_the_missing_masses_are_itemized_on_the_own_basis_only() -> None:
    b = next(b for b in bm.load_all(ROOT) if b.key == "apprentice_15e")
    req = bm.requirements(b)
    spec = flown_items(b.design, req, 0.0, BASIS_BASELINE)
    own = flown_items(b.design, req, 0.0, BASIS_OWN)
    assert spec == mass_items(b.design, req, 0.0)
    added = {i.name: i.mass_kg for i in own[len(spec) :]}
    assert set(added) == {GLUE, WIRING, LINKAGES, GEAR}
    servos = sum(i.mass_kg for i in spec if i.name.endswith("_servo"))
    count = round(servos / number("servo_mass_kg"))
    assert added[LINKAGES] == pytest.approx(count * number("linkage_mass_per_servo_kg"))
    belly = flown_items(b.design, req.model_copy(update={"recovery": "belly"}), 0.0, BASIS_OWN)
    assert GEAR not in {i.name for i in belly}


def test_every_benchmark_decodes_runs_and_records_its_errors() -> None:
    result = bm.run(ROOT)
    rows = result["benchmarks"]
    assert [r["benchmark"] for r in rows] == [b.key for b in bm.load_all(ROOT)]
    for r in rows:
        for q in bm.QUANTITIES:
            assert (r["error_pct"][q] is None) == (r["published"][q] is None), (r["benchmark"], q)
        assert r["predicted"]["tier2"]["static_margin"] is not None
    # the factors are reported, not applied
    assert set(result["factors"]) >= {"mass_kg", "stall_speed_ms", "cruise_power_w"}
