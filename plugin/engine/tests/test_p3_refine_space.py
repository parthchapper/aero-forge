"""P3: the genes and requirement values refine may move (refine_space). Fast: no decode.

The P1 reference finalists (tests/fixtures/p1_ref/) are the genomes; the P1 brief gives the
bounds."""

import json
from pathlib import Path

import numpy as np
import pytest

from aeroforge.bounds import Bounds
from aeroforge.brief import load_brief
from aeroforge.constants import number, numbers
from aeroforge.genetable import gene_table
from aeroforge.models import Brief, Requirements
from aeroforge.refine_space import (
    BATTERY,
    CHOICE,
    CRUISE,
    GENES,
    TWIST_GENES,
    WEIGHTS,
    Axis,
    _cruise_points,
    build_point,
    distance,
    shape_axes,
    start_point,
    tier1_axes,
)
from aeroforge.resolve import bounds_of

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"
NAMES = [g.name for g in gene_table()]
# the genes refine may ever write: tier 1 and tier 2 (the look-keeping rule of plan2 P3)
MAY_CHANGE = {
    "wing_area_scale",
    "s0_aspect_ratio",
    "box_layout",
    "fam_sweep_deg",
    *TWIST_GENES,
    "s1_area_weight",
    "s2_area_weight",
    "s3_area_weight",
}
KEPT_LOOK = (
    "layout",
    "body_style",
    "facet_coarseness",
    "airfoil_facets",
    "fam_airfoil",
    "edge_alignment",
    "body_on",
    "nose_style",
    "tail_style",
)


@pytest.fixture(scope="module")
def req() -> Requirements:
    return Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def genomes() -> list[np.ndarray]:
    rows = json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    return [np.array(r["genome"], float) for r in rows]


@pytest.fixture(scope="module")
def bounds() -> Bounds | None:
    return bounds_of(load_brief(FIXTURES / "missions" / "p1_coastline.yaml"))


def _all_axes(g: np.ndarray, req: Requirements, bounds: Bounds | None) -> tuple[Axis, ...]:
    return (*tier1_axes(g, req, bounds), *shape_axes(g, bounds, True))


def _by_name(axes: tuple[Axis, ...]) -> dict[str, Axis]:
    return {a.name: a for a in axes}


def test_tier_one_axes_are_battery_cruise_area_span_and_box_layout(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    names = [a.name for a in tier1_axes(genomes[0], req, bounds)]
    assert names == [
        "battery_wh",
        "cruise_speed_ms",
        "wing_area_scale",
        "s0_aspect_ratio",
        "box_layout",
    ]
    assert not any(a.shape for a in tier1_axes(genomes[0], req, bounds))


def test_each_axis_starts_in_the_direction_that_usually_helps(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    prefer = {a.name: a.prefer for a in tier1_axes(genomes[0], req, bounds)}
    assert prefer == {
        "battery_wh": 1,
        "cruise_speed_ms": -1,
        "wing_area_scale": -1,
        "s0_aspect_ratio": 1,
        "box_layout": 1,
    }


def test_shape_axes_are_sweep_twist_and_tail_volume_and_all_marked_shape(
    genomes: list[np.ndarray], bounds: Bounds | None
) -> None:
    axes = shape_axes(genomes[0], bounds, True)
    assert [a.name for a in axes] == ["sweep_deg", "twist_deg", "tail_volume"]
    assert all(a.shape for a in axes)
    by = _by_name(axes)
    assert (by["sweep_deg"].lo, by["sweep_deg"].hi) == (
        -number("refine_sweep_delta_deg"),
        number("refine_sweep_delta_deg"),
    )
    assert by["twist_deg"].hi == number("refine_twist_delta_deg")
    assert (by["tail_volume"].lo, by["tail_volume"].hi) == numbers("refine_tail_volume_scale")


def test_tail_volume_needs_a_second_lifting_surface(
    genomes: list[np.ndarray], bounds: Bounds | None
) -> None:
    assert "tail_volume" not in [a.name for a in shape_axes(genomes[0], bounds, False)]


def test_the_start_point_changes_nothing_bit_for_bit(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    for g in genomes:
        axes = _all_axes(g, req, bounds)
        out, new_req = build_point(g, req, axes, start_point(axes))
        assert out.tobytes() == g.tobytes()
        assert new_req == req


def test_random_moves_write_only_the_refine_genes_and_keep_the_look(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    rng = np.random.default_rng(3)
    allowed = {NAMES.index(n) for n in MAY_CHANGE}
    for g in genomes:
        axes = _all_axes(g, req, bounds)
        for _ in range(25):
            x = tuple(float(rng.uniform(a.lo, a.hi)) for a in axes)
            x = tuple(
                float(round(v)) if a.kind == CHOICE else v for a, v in zip(axes, x, strict=True)
            )
            out, _ = build_point(g, req, axes, x)
            changed = set(np.flatnonzero(out != g).tolist())
            assert changed <= allowed
            assert all(out[NAMES.index(n)] == g[NAMES.index(n)] for n in KEPT_LOOK)
            assert np.all((out >= 0.0) & (out <= 1.0))


def test_a_gene_axis_moves_the_physical_value_by_the_delta(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    g = genomes[0]
    axes = tier1_axes(g, req, bounds)
    area = _by_name(axes)["wing_area_scale"]
    ref = area.genes[0]
    delta = 0.1 * area.hi
    out, _ = build_point(g, req, axes, tuple(delta if a is area else a.start for a in axes))
    new_value = ref.lo + out[ref.index] * ref.width
    assert new_value == pytest.approx(ref.start + delta)


def test_a_gene_axis_window_is_the_whole_gene_range_and_clips_at_its_ends(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    g = genomes[0]
    axes = tier1_axes(g, req, bounds)
    area = _by_name(axes)["wing_area_scale"]
    ref = area.genes[0]
    assert ref.start + area.lo == pytest.approx(ref.lo)
    assert ref.start + area.hi == pytest.approx(ref.hi)
    out, _ = build_point(g, req, axes, tuple(area.hi * 10 if a is area else a.start for a in axes))
    assert out[ref.index] == 1.0  # beyond the window: clipped to the gene's range


def test_battery_scales_the_requirements_battery_and_nothing_else(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    g = genomes[0]
    axes = tier1_axes(g, req, bounds)
    bat = _by_name(axes)["battery_wh"]
    assert bat.kind == BATTERY and (bat.lo, bat.hi) == numbers("refine_battery_frac")
    out, new = build_point(g, req, axes, tuple(2.0 if a is bat else a.start for a in axes))
    assert new.battery_wh == pytest.approx(2.0 * req.battery_wh)
    assert new.model_copy(update={"battery_wh": req.battery_wh}) == req
    assert out.tobytes() == g.tobytes()


def test_cruise_scales_the_cruise_flight_points_only(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    g = genomes[0]
    axes = tier1_axes(g, req, bounds)
    cruise = _by_name(axes)["cruise_speed_ms"]
    assert cruise.kind == CRUISE
    _, new = build_point(g, req, axes, tuple(0.9 if a is cruise else a.start for a in axes))
    before, after = {p.id: p.speed_ms for p in req.points}, {p.id: p.speed_ms for p in new.points}
    for pid in ("P3", "P6"):
        assert after[pid] == pytest.approx(0.9 * before[pid])
    assert all(after[p] == before[p] for p in ("P1", "P2", "P4", "P5"))
    assert [p.load_factor for p in new.points] == [p.load_factor for p in req.points]
    assert [p.gust_ms for p in new.points] == [p.gust_ms for p in req.points]


def test_cruise_window_stays_in_the_range_and_over_the_launch_and_loiter_speeds(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    cruise = _by_name(tier1_axes(genomes[0], req, bounds))["cruise_speed_ms"]
    tol = Brief.model_fields["cruise_speed_tolerance"].default
    lo, hi = 1.0 - tol, 1.0 + tol
    speeds = {p.id: p.speed_ms for p in req.points}
    assert hi == cruise.hi and cruise.lo >= lo
    assert cruise.lo * speeds["P3"] >= max(speeds["P1"], speeds["P2"]) - 1e-9
    slow = req.model_copy(
        update={
            "points": tuple(
                p.model_copy(update={"speed_ms": 17.9}) if p.id == "P2" else p for p in req.points
            )
        }
    )
    tight = _by_name(tier1_axes(genomes[0], slow, bounds))["cruise_speed_ms"]
    assert tight.lo * 18.0 == pytest.approx(17.9)  # the loiter speed is the floor


def test_cruise_window_of_a_slowed_finalist_is_the_briefs_window(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    """Anchored on the brief's speed: a refined (slowed) finalist has the same absolute window."""
    base = next(p.speed_ms for p in req.points if p.id == "P3")
    slowed = _cruise_points(req, 0.9)
    plain = _by_name(tier1_axes(genomes[0], req, bounds))["cruise_speed_ms"]
    again = _by_name(tier1_axes(genomes[0], slowed, bounds, base_speed_ms=base))["cruise_speed_ms"]
    assert again.hi * 0.9 * base == pytest.approx(plain.hi * base)
    assert again.lo * 0.9 * base == pytest.approx(plain.lo * base)


def test_a_gene_a_control_pins_gets_no_axis(genomes: list[np.ndarray], req: Requirements) -> None:
    index = NAMES.index("s0_aspect_ratio")
    row = gene_table()[index]
    pinned = Bounds(num={"s0_aspect_ratio": (row.lo + 1.0, row.lo + 1.0)})
    names = [a.name for a in tier1_axes(genomes[0], req, pinned)]
    assert "s0_aspect_ratio" not in names and "wing_area_scale" in names


def test_a_narrowed_gene_range_narrows_the_window(
    genomes: list[np.ndarray], req: Requirements
) -> None:
    row = gene_table()[NAMES.index("wing_area_scale")]
    narrow = Bounds(num={"wing_area_scale": (row.lo, row.lo + 0.5)})
    area = _by_name(tier1_axes(genomes[0], req, narrow))["wing_area_scale"]
    assert area.hi - area.lo == pytest.approx(0.5)


def test_the_box_layout_axis_lists_the_labels_the_controls_allow(
    genomes: list[np.ndarray], req: Requirements
) -> None:
    only_one = Bounds(pick={"box_layout": ("inline",)})
    assert "box_layout" not in [a.name for a in tier1_axes(genomes[0], req, only_one)]
    two = Bounds(pick={"box_layout": ("inline", "stacked")})
    box = _by_name(tier1_axes(genomes[0], req, two))["box_layout"]
    assert box.kind == CHOICE and box.labels == ("inline", "stacked")


@pytest.mark.parametrize("label", ["inline", "side_by_side", "stacked", "wing_root"])
def test_a_box_layout_move_decodes_to_the_label_asked_for(
    genomes: list[np.ndarray], req: Requirements, label: str
) -> None:
    from aeroforge.genetable import unpack

    g = genomes[0]
    box = _by_name(tier1_axes(g, req, None))["box_layout"]
    out, _ = build_point(g, req, (box,), (float(box.labels.index(label)),))
    assert unpack(out).pick["box_layout"] == label


def test_twist_axis_moves_every_twist_gene_by_the_same_degrees(
    genomes: list[np.ndarray], bounds: Bounds | None
) -> None:
    g = genomes[0]
    axes = shape_axes(g, bounds, True)
    twist = _by_name(axes)["twist_deg"]
    out, _ = build_point(
        g,
        Requirements.model_validate_json((P1_REF / "requirements.json").read_text()),
        axes,
        tuple(1.5 if a is twist else a.start for a in axes),
    )
    for ref in twist.genes:
        assert ref.lo + out[ref.index] * ref.width == pytest.approx(min(ref.start + 1.5, ref.hi))


def test_tail_volume_scales_the_area_weights_of_the_later_surfaces(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    g = genomes[0]
    axes = shape_axes(g, bounds, True)
    tail = _by_name(axes)["tail_volume"]
    assert tail.kind == WEIGHTS and {r.name for r in tail.genes} <= {
        "s1_area_weight",
        "s2_area_weight",
        "s3_area_weight",
    }
    out, _ = build_point(g, req, axes, tuple(1.2 if a is tail else a.start for a in axes))
    for ref in tail.genes:
        expect = np.clip(ref.start * 1.2, ref.lo, ref.hi)
        assert ref.lo + out[ref.index] * ref.width == pytest.approx(expect)


def test_distance_is_zero_at_the_start_and_grows_with_each_move(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    axes = _all_axes(genomes[0], req, bounds)
    x0 = start_point(axes)
    assert distance(axes, x0) == 0.0
    k = [a.name for a in axes].index("battery_wh")
    near = (*x0[:k], 1.5, *x0[k + 1 :])
    far = (*x0[:k], 3.0, *x0[k + 1 :])
    assert 0.0 < distance(axes, near) < distance(axes, far)
    assert distance(axes, near) == pytest.approx(0.5 / axes[k].width)


def test_a_changed_choice_counts_as_a_move_of_one(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    axes = tier1_axes(genomes[0], req, bounds)
    k = [a.name for a in axes].index("box_layout")
    x = list(start_point(axes))
    x[k] = (axes[k].start + 1) % len(axes[k].labels)
    assert distance(axes, tuple(x)) == pytest.approx(1.0)


def test_axis_kinds_are_the_documented_ones(
    genomes: list[np.ndarray], req: Requirements, bounds: Bounds | None
) -> None:
    kinds = {a.kind for a in _all_axes(genomes[0], req, bounds)}
    assert kinds == {GENES, WEIGHTS, BATTERY, CRUISE, CHOICE}
