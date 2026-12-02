"""P3 (Fix/plan2.md): refine edits a genome only through its coordinates; the look genes stay."""

import itertools
import json
from pathlib import Path

import numpy as np
import pytest

from aeroforge.bounds import Bounds
from aeroforge.genetable import gene_table
from aeroforge.refine import (
    KEPT_GENES,
    TAIL,
    TAIL_GENES,
    apply,
    deltas,
    shape_coords,
    size_coords,
)

P1_REF = Path(__file__).parent / "fixtures" / "p1_ref"


@pytest.fixture(scope="module")
def genomes() -> list[np.ndarray]:
    rows = json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    return [np.array(f["genome"], float) for f in rows]


def _corners(genome: np.ndarray) -> list[tuple[list, tuple[float, ...]]]:
    out = []
    for coords in (size_coords(genome), shape_coords(genome)):
        out += [(coords, x) for x in itertools.product(*((c.lo, c.hi) for c in coords))]
    return out


def test_layout_body_style_coarseness_and_airfoil_facets_never_change(
    genomes: list[np.ndarray],
) -> None:
    idx = {g.name: i for i, g in enumerate(gene_table())}
    for g in genomes:
        for coords, x in _corners(g):
            moved, _ = apply(coords, x, g, 1.0)
            assert [moved[idx[n]] for n in KEPT_GENES] == [g[idx[n]] for n in KEPT_GENES]


def test_only_the_coordinate_genes_change(genomes: list[np.ndarray]) -> None:
    idx = {g.name: i for i, g in enumerate(gene_table())}
    for g in genomes:
        for coords, x in _corners(g):
            moved, _ = apply(coords, x, g, 1.0)
            names = {c.name for c in coords}
            if TAIL in names:
                names = (names - {TAIL}) | set(TAIL_GENES)
            allowed = {idx[n] for n in names if n in idx}
            assert set(np.flatnonzero(moved != g)) <= allowed


def test_every_coordinate_stays_inside_its_gene_range(genomes: list[np.ndarray]) -> None:
    for g in genomes:
        for coords, x in _corners(g):
            moved, battery = apply(coords, x, g, 1.0)
            assert ((moved >= 0.0) & (moved <= 1.0)).all()
            assert 0.8 <= battery <= 2.0


def test_shape_deltas_are_within_the_plan_limits(genomes: list[np.ndarray]) -> None:
    span = {g.name: float(g.hi - g.lo) for g in gene_table() if g.kind == "float"}
    for g in genomes:
        for c in shape_coords(g):
            if c.name == "fam_sweep_deg":
                assert (c.hi - c.lo) * span[c.name] <= 10.0 + 1e-9
            if c.name == "s0_twist_deg":
                assert (c.hi - c.lo) * span[c.name] <= 6.0 + 1e-9


def test_deltas_use_the_briefs_bounds_when_it_narrows_a_gene(genomes: list[np.ndarray]) -> None:
    g0 = genomes[0]
    idx = {g.name: i for i, g in enumerate(gene_table())}
    g1 = g0.copy()
    g1[idx["fam_sweep_deg"]] = min(1.0, g0[idx["fam_sweep_deg"]] + 0.1)
    step = g1[idx["fam_sweep_deg"]] - g0[idx["fam_sweep_deg"]]
    narrow = Bounds(num={"fam_sweep_deg": (10.0, 20.0)})
    got = deltas(g0, tuple(g1), ("fam_sweep_deg",), narrow)
    assert got["fam_sweep_deg"] == pytest.approx(step * 10.0)
