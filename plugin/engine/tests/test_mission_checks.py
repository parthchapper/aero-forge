"""U6: the stowage and payload_view checks, the payload placement and the derive span note."""

from itertools import pairwise

import numpy as np
import pytest
import yaml
from conftest import SAMPLE_BRIEF

from aeroforge.bounds import bounds_from
from aeroforge.brief import brief_requirements
from aeroforge.checks import evaluate
from aeroforge.constants import number
from aeroforge.controls import Setting
from aeroforge.fitcheck import box_margin
from aeroforge.genome import decode
from aeroforge.mission_checks import (
    design_sizes_m,
    effective_span_max_m,
    payload_view_margin,
    stowage_margin,
)
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.payload_view import payload_gap_m
from aeroforge.reference import reference_genome

TOL = number("payload_touch_tol_m")


@pytest.fixture(scope="module")
def req() -> Requirements:
    return brief_requirements("stub")


def _brief(controls: dict | None = None) -> Brief:
    raw = yaml.safe_load(SAMPLE_BRIEF.read_text(encoding="utf-8"))
    return Brief.model_validate({**raw, "controls": controls})


def _placed(req: Requirements, view: str | None, name: str = "conventional") -> Design:
    bounds = bounds_from({"payload_view": Setting(choices=(view,))}) if view else None
    return decode(reference_genome(name), req, Adjust(bounds=bounds))


def test_stowage_passes_exactly_at_the_box_edge_and_fails_a_millimetre_inside(
    req: Requirements,
) -> None:
    d = _placed(req, None)
    sizes = design_sizes_m(d)
    shuffled = (sizes[2], sizes[0], sizes[1])  # the box is compared sorted, whatever its order
    margin, detail = stowage_margin(d, shuffled)
    assert margin == pytest.approx(0.0, abs=1e-12) and detail["design_m"]
    tight = (sizes[0] - 0.001, sizes[1], sizes[2])
    assert stowage_margin(d, tight)[0] < 0.0
    assert stowage_margin(d, tuple(s * 1.5 for s in sizes))[0] > 0.0


def test_stowage_compares_sorted_sizes_so_a_long_thin_design_needs_a_long_box(
    req: Requirements,
) -> None:
    d = _placed(req, None)
    long_, mid, short = design_sizes_m(d)
    assert stowage_margin(d, (long_, mid, short))[0] >= 0.0
    assert stowage_margin(d, (mid, mid, short))[0] < 0.0


def test_derive_lowers_the_span_limit_to_the_longest_box_side_and_says_so() -> None:
    plain = _brief()
    assert effective_span_max_m(plain) == (plain.span_max_m, ())
    box = [plain.span_max_m / 2, 0.3, 0.2]
    span, notes = effective_span_max_m(_brief({"stowage_box_m": box}))
    assert span == box[0] and "stowage box" in notes[0]
    assert effective_span_max_m(_brief({"stowage_box_m": [plain.span_max_m * 2, 1, 1]}))[1] == ()


@pytest.mark.parametrize("view", ["down", "forward", "side"])
def test_payload_view_puts_the_payload_box_against_the_face_inside_the_body(
    req: Requirements, view: str
) -> None:
    d = _placed(req, view)
    assert payload_gap_m(d, view) <= TOL
    assert payload_view_margin(d, view)[0] >= 0.0
    assert box_margin(d) == 0.0  # still inside its host (invariant 5)


def test_payload_view_down_touches_the_floor_and_the_other_boxes_stay_apart(
    req: Requirements,
) -> None:
    placed = _placed(req, "down")
    plain = _placed(req, None)
    pay = next(b for b in placed.boxes if b.name == "payload")
    was = next(b for b in plain.boxes if b.name == "payload")
    assert pay.centre_m[2] <= was.centre_m[2] and pay.centre_m[:2] == was.centre_m[:2]
    boxes = sorted(placed.boxes, key=lambda b: b.centre_m[0])
    for a, b in pairwise(boxes):
        assert b.centre_m[0] - b.size_m[0] / 2 >= a.centre_m[0] + a.size_m[0] / 2 - 1e-9


def test_payload_view_forward_moves_the_payload_to_the_front_of_the_stack(
    req: Requirements,
) -> None:
    d = _placed(req, "forward")
    front = min(d.boxes, key=lambda b: b.centre_m[0] - b.size_m[0] / 2)
    assert front.name == "payload"


def test_a_payload_in_the_wing_has_no_body_face_and_fails_the_check(req: Requirements) -> None:
    d = _placed(req, None, "flying_wing")
    if any(b.host.startswith("body") for b in d.boxes):
        pytest.skip("this stand-in flying wing keeps a body")
    assert payload_view_margin(d, "down")[0] == -1.0


def test_a_check_you_set_joins_the_passable_bar_for_that_run(
    sample_brief: Brief, sample_req: Requirements
) -> None:
    g = np.asarray(reference_genome("conventional"))
    _, base = evaluate(g, sample_brief, sample_req, 1)
    sizes = design_sizes_m(_placed(sample_req, None))
    box = [s * 0.5 for s in sizes]
    tight = sample_brief.model_copy(update={"controls": {"stowage_box_m": box}})
    _, report = evaluate(g, tight, sample_req, 1)
    assert "stowage" not in base.bar and "stowage" in report.bar
    row = next(c for c in report.checks if c.id == "stowage")
    assert not row.passed and not report.passable
    assert [c.id for c in report.checks if c.id != "stowage"] == [c.id for c in base.checks]


def test_the_search_rejects_a_design_over_the_bomb_cap_before_any_check(
    sample_brief: Brief, sample_req: Requirements
) -> None:
    from aeroforge.candidate import OVER_CAP, evaluate_candidate
    from aeroforge.descriptor import body_top_share, desc
    from aeroforge.reference import reference_names

    capped = sample_brief.model_copy(update={"controls": {"bomb_cap": 0.2}})
    for name in reference_names():
        g = np.asarray(reference_genome(name))
        share = body_top_share(desc(decode(g, sample_req)))
        if share > 0.2:
            got = evaluate_candidate(g, capped, sample_req, 1)
            assert got.report is None and got.desc is not None and got.reason.startswith(OVER_CAP)
            return
    pytest.skip("no reference has a body over 0.2 of the top view")
