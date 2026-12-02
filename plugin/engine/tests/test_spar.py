"""P2 (Fix/plan2.md): load-based spar sizing from the stock catalogue."""

from pathlib import Path

import numpy as np
import pytest

from aeroforge.brief import load_brief
from aeroforge.checks import evaluate
from aeroforge.constants import constant, number
from aeroforge.derive import derive
from aeroforge.models import Spar
from aeroforge.reference import reference_genome
from aeroforge.spar import smallest_tube, spar_margins
from aeroforge.style import wing_surfaces

SPAN_M = 0.8
BIG = Spar(od_m=0.025, id_m=0.022, chord_frac=0.3)


def _stock() -> list[tuple[float, float]]:
    tubes = constant("constants", "spar_tubes_m")
    assert isinstance(tubes, list)
    return sorted((float(o), float(i)) for o, i in tubes)


def test_spar_diameter_never_shrinks_as_the_load_grows() -> None:
    ods = [smallest_tube([load], SPAN_M, BIG).od_m for load in np.linspace(0.0, 400.0, 81)]
    assert ods == sorted(ods)
    assert ods[0] == number("spar_min_od_m") and ods[-1] > ods[0]


def test_the_chosen_tube_passes_and_the_next_smaller_stock_tube_fails() -> None:
    load = 120.0
    chosen = smallest_tube([load], SPAN_M, BIG)
    assert min(spar_margins(load, SPAN_M, chosen.od_m, chosen.id_m)) >= 0
    stock = _stock()
    smaller = stock[stock.index((chosen.od_m, chosen.id_m)) - 1]
    assert smaller[0] < number("spar_min_od_m") or min(spar_margins(load, SPAN_M, *smaller)) < 0


def test_a_load_no_fitting_tube_carries_keeps_the_largest_fitting_tube() -> None:
    fit = Spar(od_m=0.008, id_m=0.006, chord_frac=0.3)
    assert smallest_tube([1e5], SPAN_M, fit) == fit


def test_a_fit_under_the_floor_is_kept() -> None:
    fit = Spar(od_m=0.004, id_m=0.003, chord_frac=0.3)
    assert smallest_tube([0.0], SPAN_M, fit) == fit


@pytest.mark.parametrize("name", ["conventional", "canard_delta"])
def test_sized_wings_pass_the_structure_check_and_fins_carry_the_floor(name: str) -> None:
    b = load_brief(Path(__file__).parent / "fixtures" / "brief_sample.yaml")
    d, report = evaluate(reference_genome(name), b, derive(b), 1)
    assert next(c for c in report.checks if c.id == "structure").passed
    wings = {s.name for s in wing_surfaces(d)}
    assert all(s.spar.od_m <= number("spar_min_od_m") for s in d.surfaces if s.name not in wings)
