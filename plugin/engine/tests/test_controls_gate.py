"""U5 gate: every control set to a non-default value changes the design or says why it did not.

Gene controls: the same genome decodes to a different design (notes aside) or a note names the
control. Knobs, filters, checks and requirements: the resolved setting changes, or the pending
note says when it will. No control is silent (user, U5)."""

import numpy as np
import pytest
import yaml

from aeroforge.bounds import Bounds, bounds_from
from aeroforge.brief import brief_requirements
from aeroforge.control_notes import effective_labels
from aeroforge.controls import Control, Setting, table
from aeroforge.facet_ends import FacetError
from aeroforge.genetable import gene_table, genome_length, random_genomes, unpack
from aeroforge.genome import decode
from aeroforge.models import Adjust, Design, Requirements
from aeroforge.repair import DecodeError
from aeroforge.resolve import KNOB_FIELDS, ResolvedControls, resolve_controls

SEED = 20261128
GENOMES = 3
GENES = {g.name: g for g in gene_table()}


def _gene_controls() -> list[Control]:
    return [c for c in table().values() if c.live and c.target.startswith("gene:")]


def _far_setting(c: Control, raw: np.ndarray, plain: Design) -> Setting:
    """A pin of control c far from the value the genome has without it (after the layout)."""
    gene = c.target.split(":", 1)[1]
    v = unpack(raw)
    if c.form == "choice":
        here = effective_labels(v, plain).get(gene, v.pick[gene])
        other = [x for x in c.choices if x != here]
        return Setting(choices=(other[-1],))
    value = c.hi if v.num[gene] < (c.lo + c.hi) / 2 else c.lo
    return Setting(lo=value, hi=value)


def _geometry(d: Design) -> Design:
    return d.model_copy(update={"notes": ()})


@pytest.fixture(scope="module")
def base() -> list[tuple[np.ndarray, Design]]:
    req = brief_requirements("stub")
    rows = random_genomes(np.random.default_rng(SEED), GENOMES)
    return [(g, decode(g, req)) for g in rows]


def _check(c: Control, base: list[tuple[np.ndarray, Design]]) -> list[str]:
    """Problems of control c over the genomes: the control changed nothing and said nothing."""
    req: Requirements = brief_requirements("stub")
    bad = []
    for k, (genome, plain) in enumerate(base):
        setting = _far_setting(c, genome, plain)
        bounds = bounds_from({c.name: setting})
        try:
            d = decode(genome, req, Adjust(bounds=bounds))
        except (DecodeError, FacetError):
            continue  # refused with a reason: not silent
        said = any(f"control {c.name}" in n or c.name in n for n in d.notes)
        if _geometry(d) == _geometry(plain) and not said:
            bad.append(f"{c.name} genome {k}: pinned to {setting.show()} changed nothing, no note")
    return bad


def _chunks(items: list[Control], n: int) -> list[list[Control]]:
    return [items[i::n] for i in range(n)]


@pytest.mark.slow
@pytest.mark.parametrize("part", range(6))
def test_every_gene_control_changes_the_design_or_says_why(
    part: int, base: list[tuple[np.ndarray, Design]]
) -> None:
    problems = [p for c in _chunks(_gene_controls(), 6)[part] for p in _check(c, base)]
    assert not problems, "\n".join(problems)


def _brief(**extra: object) -> object:
    raw = yaml.safe_load(
        open("tests/fixtures/brief_sample.yaml", encoding="utf-8").read()  # noqa: SIM115
    )
    from aeroforge.models import Brief

    return Brief.model_validate({**raw, **extra})


def _typed_value(c: Control) -> object:
    """A valid value of a non-gene control that differs from its default."""
    if c.form == "float":
        return c.lo + 0.3 * (c.hi - c.lo)
    if c.form == "count":
        return int(c.hi)
    if c.form == "choice":
        return [c.choices[-1]]
    if c.form == "bool":
        return c.default != "true"
    return [1.0, 0.9, 0.4]


def _changed(rc: ResolvedControls, plain: ResolvedControls, c: Control) -> bool:
    """True when control c, set, changed what the run resolves to (knobs, bounds, a check)."""
    if c.name in KNOB_FIELDS:
        field = KNOB_FIELDS[c.name]
        return getattr(rc.knobs, field) != getattr(plain.knobs, field)
    if c.name in ("exclude_layouts", "surfaces_allowed", "tip_joins_allowed"):
        return rc.knobs != plain.knobs
    return rc.bounds is not None and rc.bounds != plain.bounds  # fin_policy, payload_view, exact


def test_every_knob_filter_and_check_control_changes_its_setting_or_is_noted_as_pending() -> None:
    plain = resolve_controls(_brief())
    for c in table().values():
        if c.is_brief_field or c.target.startswith("gene:") or c.target == "panel_count":
            continue
        extra = {"body_panel_count": 40} if c.name == "panel_count_exact" else {}
        rc = resolve_controls(_brief(controls={c.name: _typed_value(c), **extra}))
        if c.live and c.name == "stowage_box_m":
            assert rc.rows, c.name  # a check: it acts in checks.py (tests/test_mission_checks.py)
        elif c.live:
            assert _changed(rc, plain, c), c.name
        else:
            assert any(n.startswith(f"{c.name}:") for n in rc.notes), c.name


def test_alienness_changes_the_knobs_it_drives() -> None:
    plain = resolve_controls(_brief())
    rc = resolve_controls(_brief(alienness=0.9))
    assert not any(n.startswith("alienness:") for n in rc.notes)
    assert rc.knobs.bomb_cap == plain.knobs.bomb_cap and rc.knobs.exclude_layouts == (
        "conventional",
    )


def test_gene_controls_cover_every_live_gene_target() -> None:
    targets = {c.target.split(":", 1)[1] for c in _gene_controls()}
    assert targets <= {g.name for g in gene_table()} and genome_length() > len(targets)


def test_a_brief_requirement_field_changes_the_resolved_brief() -> None:
    """B controls are brief fields: a non-default value reaches `derive` through the Brief."""
    base_brief = _brief()
    changed = {
        "payload_mass_kg": 0.9,
        "span_max_m": 1.7,
        "cruise_speed_ms": 22.0,
        "stall_max_ms": 9.0,
        "dash_speed_ms": 30.0,
        "n_limit": 6.0,
        "gust_ms": 9.0,
        "altitude_m": 1500.0,
        "mass_max_kg": 5.0,
        "efficiency_floor": 0.6,
        "recovery": "skid",
        "launch": "catapult",
    }
    for name, value in changed.items():
        other = _brief(**{name: value})
        assert getattr(other, name) != getattr(base_brief, name), name
        row = next(r for r in resolve_controls(other).rows if r.control.name == name)
        assert row.source == "brief" and row.shown != "-", name


def test_bounds_object_round_trips_through_json() -> None:
    b = bounds_from(
        {"fam_sweep_deg": Setting(lo=10.0, hi=20.0), "layout": Setting(choices=("canard",))}
    )
    assert Bounds.model_validate_json(b.model_dump_json()) == b
