"""The body_panel_count control (U5): the panel plan that gives N panels, cached (audit F12)."""

from functools import lru_cache

from aeroforge.bounds import Bounds
from aeroforge.constants import number
from aeroforge.facets import NOSES, TAILS, PanelPlan, effective_plan, panel_plan
from aeroforge.models import BodyShape, Family

STRICT_NOSES, STRICT_TAILS = ("point", "blunt"), ("flat",)  # what strict alignment leaves (coerced)


@lru_cache(maxsize=512)
def plan_for_count(
    count: int, shape: BodyShape, strict: bool, ends: tuple[str, str] | None = None
) -> tuple[PanelPlan, bool]:
    """panel_plan for `count` panels nearest the shape's own plan, with the decoder's limits: only
    plans the shape genes express, and the end styles strict alignment leaves. Cached per
    (count, shape, strict, ends): the balance loop decodes one genome about ten times."""
    return panel_plan(
        count,
        effective_plan(shape),
        shape,
        True,
        (ends[0],) if ends else STRICT_NOSES if strict else NOSES,
        (ends[1],) if ends else STRICT_TAILS if strict else TAILS,
    )


def panel_family(
    fam: Family, bounds: Bounds | None, ends: tuple[str, str] | None = None
) -> tuple[Family, tuple[str, ...]]:
    """fam with a flat-panel body of the controlled panel count (nearest reachable) and body
    coarsening off, and the decoder notes saying so; unchanged without the control or for a
    smooth body (the needs-notes report that). `ends` fixes the nose and tail styles (a motor
    plate chose them)."""
    if bounds is None or bounds.panel_count is None or fam.shape.style != "faceted":
        return fam, ()
    count = bounds.panel_count
    plan, exact = plan_for_count(count, fam.shape, fam.edge_alignment == "strict", ends)
    flatten = fam.shape.tail_flatten
    if plan.breaks and flatten < number("facet_break_flatten_min"):
        flatten = number("facet_break_flatten_default")
    shape = replace_shape(fam.shape, plan, flatten if plan.breaks else 0.0)
    verdict = "exact" if exact else "the nearest reachable count"
    note = (
        f"control body_panel_count {count}: {plan.sides} sides, {plan.stations} stations, "
        f"{plan.breaks} break, {plan.nose} nose, {plan.tail} tail ({verdict}); "
        "body coarsening is off"
    )
    return fam.model_copy(update={"shape": shape, "body_panels_fixed": True}), (note,)


def replace_shape(shape: BodyShape, plan: PanelPlan, flatten: float) -> BodyShape:
    """The shape genes that express `plan` (effective_plan reads them back to the same plan)."""
    return shape.model_copy(
        update={
            "sides": plan.sides,
            "stations": plan.stations,
            "nose": plan.nose,
            "tail": plan.tail,
            "tail_flatten": flatten,
        }
    )
