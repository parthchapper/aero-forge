"""The U7 style features (SPEC §7): shape numbers the 0.3 score could not see (flat-panel bodies,
edge alignment, layout family). Split from style.py to keep both files short."""

import numpy as np

from aeroforge.body_terms import body_terms
from aeroforge.edges import alignment_score
from aeroforge.facet_metrics import largest_section_half_extents_m
from aeroforge.models import Design, Surface
from aeroforge.style import _root_mid_x


def _layout_flags(wings: tuple[Surface, ...]) -> tuple[float, float]:
    """(tailless, front surface): one lifting surface; another surface ahead of the main wing.
    Read from the geometry, not the layout gene, so the 44 references (layout `free`) count too."""
    x_main = _root_mid_x(wings[0])
    return (
        float(len(wings) == 1),
        float(any(_root_mid_x(s) < x_main for s in wings[1:])),
    )


def _body_width_ratio(d: Design, span_m: float) -> float:
    """Widest centre-body section width over the span (0 without a centre body)."""
    centre = [b for b in d.bodies if not b.mirrored]
    if not centre or span_m <= 0.0:
        return 0.0
    b = centre[0]
    half_w = largest_section_half_extents_m(b.facets)[0] if b.facets else b.half_width_m
    return 2.0 * half_w / span_m


def _edge_score(d: Design) -> float:
    """Alignment of the top-view edges; 0 when the edge_alignment gene is off (no alignment asked
    for, so none is rewarded: off designs keep the U3 meaning)."""
    return 0.0 if d.family.edge_alignment == "off" else alignment_score(d)


def new_terms(
    d: Design, wings: tuple[Surface, ...], span_over_length: float, span_m: float
) -> np.ndarray:
    """The eight new values in style.FEATURES order (span_over_length: planform span / length)."""
    d = d.model_copy(update={"surfaces": wings})  # fin panels are invisible to every feature
    body = body_terms(d)
    values = (
        float(np.log(span_over_length)) if span_over_length > 0.0 else 0.0,
        float(body[0]),
        _body_width_ratio(d, span_m),
        *_layout_flags(wings),
        float(body[6]),
        _edge_score(d),
        float(body[5]),
    )
    return np.array(values, dtype=float)
