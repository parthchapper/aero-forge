"""Mission checks that exist only when the brief sets their control (U6): stowage and
payload_view. Each returns (worst margin, detail); a margin >= 0 passes. They join the passable
bar of that run (SPEC §8). Pure."""

import numpy as np

from aeroforge.constants import number
from aeroforge.models import Brief, Design
from aeroforge.payload_view import payload_gap_m
from aeroforge.resolve import settings_of
from aeroforge.shapes import component_points

STOWAGE, PAYLOAD_VIEW = "stowage", "payload_view"
MISSION_CHECKS = (STOWAGE, PAYLOAD_VIEW)


def design_sizes_m(d: Design) -> tuple[float, ...]:
    """Bounding-box edges of the whole design, propellers included, longest first [m]."""
    pts = np.vstack(list(component_points(d, include_props=True).values()))
    return tuple(sorted((float(v) for v in pts.max(axis=0) - pts.min(axis=0)), reverse=True))


def stowage_margin(d: Design, box_m: tuple[float, ...]) -> tuple[float, dict[str, float | str]]:
    """Sorted bounding-box sizes against the sorted stowage box: min (box - size) / box."""
    size, room = design_sizes_m(d), tuple(sorted(box_m, reverse=True))
    margins = [(r - s) / r for s, r in zip(size, room, strict=True)]
    detail: dict[str, float | str] = {
        "design_m": " x ".join(f"{s:.3f}" for s in size),
        "box_m": " x ".join(f"{r:.3f}" for r in room),
    }
    return float(min(margins)), detail


def payload_view_margin(d: Design, view: str) -> tuple[float, dict[str, float | str]]:
    """1 - gap / tolerance, floored at -1: 0 or more when the payload box rests within the
    touch tolerance of the face; -1 when it rides in the wing (no body face)."""
    tol = number("payload_touch_tol_m")
    gap = payload_gap_m(d, view)
    if gap is None:
        return -1.0, {"view": view, "gap_m": "no body face: the payload rides in the wing"}
    return float(max(-1.0, 1.0 - gap / tol)), {"view": view, "gap_m": gap, "tolerance_m": tol}


def mission_margins(d: Design, brief: Brief) -> dict[str, tuple[float, dict[str, float | str]]]:
    """Margin and detail of each mission check the brief set, by check id."""
    s = settings_of(brief)
    out = {}
    if "stowage_box_m" in s:
        out[STOWAGE] = stowage_margin(d, s["stowage_box_m"].box)
    view = s["payload_view"].choices[0] if "payload_view" in s else "none"
    if view != "none":
        out[PAYLOAD_VIEW] = payload_view_margin(d, view)
    return out


def effective_span_max_m(brief: Brief) -> tuple[float, tuple[str, ...]]:
    """The span limit derive works to: the brief's, lowered to the longest side of the stowage box
    (a wing longer than the box cannot fit it), with a note saying so."""
    s = settings_of(brief)
    if "stowage_box_m" not in s:
        return brief.span_max_m, ()
    longest = max(s["stowage_box_m"].box)
    if longest >= brief.span_max_m:
        return brief.span_max_m, ()
    return longest, (
        f"span limit lowered from {brief.span_max_m:g} m to {longest:g} m: the longest side of"
        " the stowage box",
    )
