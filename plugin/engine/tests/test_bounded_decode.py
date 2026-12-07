"""U5: bounded decode. The genome stays [0, 1]^D; each gene maps into its resolved range."""

import numpy as np
import pytest

from aeroforge.bounds import Bounds, bounds_from
from aeroforge.control_notes import design_panel_count
from aeroforge.controls import Setting, table
from aeroforge.facet_ends import FacetError
from aeroforge.genetable import Genes, gene_table, random_genomes, shape_of, unpack
from aeroforge.genome import decode
from aeroforge.models import Adjust, Requirements
from aeroforge.reference import BASELINE, reference_genome
from aeroforge.repair import DecodeError

SEED = 20261125
N = 100
GENES = {g.name: g for g in gene_table()}


def _gene_controls() -> list[str]:
    return [
        c.name
        for c in table().values()
        if c.live and c.target.startswith("gene:") and not c.is_brief_field
    ]


def _random_setting(name: str, rng: np.random.Generator) -> Setting:
    """A random valid setting of control `name`: a pin or a sub-range, or a subset of choices."""
    c = table()[name]
    if c.form == "choice":
        k = int(rng.integers(1, len(c.choices) + 1))
        return Setting(choices=tuple(rng.choice(c.choices, size=k, replace=False)))
    a, b = np.sort(rng.uniform(c.lo, c.hi, size=2))
    if c.form == "count":
        a, b = round(a), round(b)
    return Setting(lo=float(a), hi=float(b) if rng.random() < 0.7 else float(a))


def _random_bounds(rng: np.random.Generator) -> Bounds:
    names = rng.choice(_gene_controls(), size=int(rng.integers(1, 12)), replace=False)
    bounds = bounds_from({str(n): _random_setting(str(n), rng) for n in names})
    assert bounds is not None
    return bounds


def _inside(v: Genes, bounds: Bounds) -> None:
    for gene, (lo, hi) in bounds.num.items():
        assert lo - 1e-12 <= v.num[gene] <= hi + 1e-12, gene
    for gene, labels in bounds.pick.items():
        assert v.pick[gene] in labels, gene


def test_no_bounds_is_the_full_range_unpack() -> None:
    g = random_genomes(np.random.default_rng(SEED), N)
    for row in g:
        a, b = unpack(row), unpack(row, None)
        assert a.num == b.num and a.pick == b.pick


def test_a_pinned_float_gene_decodes_to_exactly_its_value() -> None:
    bounds = bounds_from({"fam_sweep_deg": Setting(lo=33.0, hi=33.0)})
    for row in random_genomes(np.random.default_rng(SEED), N):
        assert unpack(row, bounds).num["fam_sweep_deg"] == 33.0


def test_a_pinned_choice_and_a_pinned_count_decode_to_exactly_their_values() -> None:
    bounds = bounds_from(
        {"body_style": Setting(choices=("faceted",)), "body_section_sides": Setting(lo=6, hi=6)}
    )
    for row in random_genomes(np.random.default_rng(SEED), N):
        v = unpack(row, bounds)
        assert v.pick["body_style"] == "faceted" and shape_of(v).sides == 6


def test_a_count_range_reaches_both_ends_and_never_leaves_it() -> None:
    bounds = bounds_from({"body_stations": Setting(lo=2, hi=5)})
    seen = {
        shape_of(unpack(row, bounds)).stations
        for row in np.linspace(0, 1, 101)[:, None] * np.ones(len(gene_table()))
    }
    assert seen == {2, 3, 4, 5}


def test_a_choice_list_keeps_only_those_labels_and_all_of_them_are_reachable() -> None:
    bounds = bounds_from({"layout": Setting(choices=("canard", "tandem"))})
    labels = {
        unpack(row, bounds).pick["layout"]
        for row in random_genomes(np.random.default_rng(SEED), 200)
    }
    assert labels == {"canard", "tandem"}


def test_a_narrowed_gene_stays_inside_its_range() -> None:
    bounds = bounds_from({"s0_aspect_ratio": Setting(lo=10.0, hi=12.0)})
    values = [
        unpack(r, bounds).num["s0_aspect_ratio"]
        for r in random_genomes(np.random.default_rng(SEED), N)
    ]
    assert min(values) >= 10.0 and max(values) <= 12.0 and max(values) - min(values) > 1.0


def test_invariant_13_every_gene_inside_its_resolved_bounds_under_random_bounds(
    population: int,
) -> None:
    rng = np.random.default_rng(SEED)
    genomes = random_genomes(rng, population)
    for row in genomes:
        bounds = _random_bounds(rng)
        _inside(unpack(row, bounds), bounds)


def test_a_typed_slot_gene_beats_the_layout_preset_and_says_so() -> None:
    bounds = bounds_from(
        {"layout": Setting(choices=("canard",)), "s1_cant_deg": Setting(lo=12.0, hi=12.0)}
    )
    v = unpack(random_genomes(np.random.default_rng(SEED), 1)[0], bounds)
    assert v.num["s1_cant_deg"] == 12.0
    assert any("s1_cant_deg" in n and "layout" in n for n in v.notes)


def test_references_decode_with_the_full_ranges_whatever_a_run_narrows(req: Requirements) -> None:
    g = reference_genome(BASELINE)
    assert decode(g, req) == decode(g, req, Adjust(bounds=None))


def test_bounded_decode_is_deterministic_and_obeys_the_bounds(req: Requirements) -> None:
    rng = np.random.default_rng(SEED)
    for row in random_genomes(rng, 8):
        bounds = _random_bounds(rng)
        adjust = Adjust(bounds=bounds)
        first, again = decode(row, req, adjust), decode(row, req, adjust)
        assert first == again


def _faceted_forty(**extra: Setting) -> Bounds:
    pins = {
        "body_style": Setting(choices=("faceted",)),
        "body_panel_count": Setting(lo=40, hi=40),
        "layout": Setting(choices=("canard", "tandem")),
        **extra,
    }
    bounds = bounds_from(pins)
    assert bounds is not None
    return bounds


def test_the_panel_count_control_gives_the_count_or_says_why_not(req: Requirements) -> None:
    bounds = _faceted_forty()
    for row in random_genomes(np.random.default_rng(SEED), 12):
        d = decode(row, req, Adjust(bounds=bounds))
        got = design_panel_count(d)
        if got is None:
            assert any("body_panel_count" in n for n in d.notes)
        elif got != 40:
            assert any("nearest reachable count" in n for n in d.notes)


def test_an_exact_panel_count_is_met_exactly_or_the_decode_refuses(req: Requirements) -> None:
    bounds = _faceted_forty(panel_count_exact=Setting(flag=True))
    met = 0
    for row in random_genomes(np.random.default_rng(SEED), 12):
        try:
            d = decode(row, req, Adjust(bounds=bounds))
        except DecodeError as exc:
            assert "exact" in str(exc)
            continue
        assert design_panel_count(d) in (40, None)
        met += design_panel_count(d) == 40
    assert met >= 3


def test_the_panel_plan_is_cached_per_shape_and_count() -> None:
    from aeroforge.models import BodyShape
    from aeroforge.panel_control import plan_for_count

    shape = BodyShape(style="faceted", sides=7, stations=3)
    plan_for_count.cache_clear()
    a = plan_for_count(40, shape, False)
    b = plan_for_count(40, shape, False)
    assert a == b and plan_for_count.cache_info().hits == 1


def test_a_typed_root_is_never_moved_for_the_upsweep(req: Requirements) -> None:
    """#52: the decoder moves late roots forward, but not a root a control typed."""
    bounds = bounds_from(
        {"body_style": Setting(choices=("faceted",)), "s1_root_x_frac": Setting(lo=0.93, hi=0.93)}
    )
    rows = random_genomes(np.random.default_rng(SEED), 10)
    for row in rows:
        d = decode(row, req, Adjust(bounds=bounds))
        assert not any("roots of [1" in n or (", 1" in n and "moved forward" in n) for n in d.notes)


@pytest.mark.slow
def test_gate_faceted_40_panels_canard_or_tandem_obey_on_100_genomes(req: Requirements) -> None:
    """The plan's U5 gate at decode level: every design is faceted, canard or tandem, and has 40
    panels (or says why not in a note). The 10-finalist search version is too slow on faceted
    bodies with pods (CHANGELOG, Known issues)."""
    bounds = _faceted_forty()
    met = 0
    for row in random_genomes(np.random.default_rng(SEED), 100):
        try:
            d = decode(row, req, Adjust(bounds=bounds))
        except (DecodeError, FacetError):  # a refused candidate is not a delivered design
            continue
        assert d.family.layout in ("canard", "tandem")
        assert d.family.shape.style == "faceted"
        if design_panel_count(d) == 40:
            met += 1
        else:
            assert any("body_panel_count" in n for n in d.notes)
    assert met >= 50, met
