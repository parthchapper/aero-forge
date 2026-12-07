"""Control notes (U5): every control that is set but did not act, or that a decoder rule beat,
leaves a line in Design.notes naming the control (no silent dead controls, SPEC §4 precedence)."""

from aeroforge.bounds import Bounds
from aeroforge.constants import number
from aeroforge.controls import Control, table
from aeroforge.facets import effective_plan, panel_count, section_polygon
from aeroforge.genetable import Genes, surface_count
from aeroforge.models import Design, Requirements
from aeroforge.repair import DecodeError

AR_TOL = 0.02  # a typed aspect ratio that differs by more than this share was overridden


def design_panel_count(d: Design) -> int | None:
    """Panels of the design's flat-panel centre body by the plan formula (None: no such body)."""
    if not any(b.facets is not None for b in d.bodies):
        return None
    shape = d.family.shape
    plan = effective_plan(shape)
    return panel_count(plan, section_polygon(shape, plan.sides))


def effective_labels(v: Genes, d: Design) -> dict[str, str]:
    """The labels the finished design has where the decoder may differ from the genes: whether a
    body, pods and each surface are present, and the body style."""
    eff = dict(v.pick)
    eff["body_on"] = "on" if any(b.name == "body0" for b in d.bodies) else "off"
    eff["pods_on"] = "on" if any(b.name.startswith("pod") for b in d.bodies) else "off"
    names = {s.name for s in d.surfaces}
    for i in range(1, surface_count()):
        eff[f"s{i}_active"] = "on" if f"surface{i}" in names else "off"
    eff["body_style"] = d.family.shape.style
    return eff


def _holds(eff: dict[str, str], v: Genes, gene: str, cond: object) -> bool:
    """One needs-condition of a gene: allowed labels, or a numeric bound read from constants."""
    if isinstance(cond, dict):
        ((kind, const),) = cond.items()
        x = v.num[gene]
        return x < number(const) if kind == "below" else x >= number(const)
    return eff[gene] in cond if gene in eff else True


def _needs_note(c: Control, v: Genes, d: Design) -> str | None:
    """A note when no group of the control's `needs` holds (it cannot act on this design)."""
    eff = effective_labels(v, d)
    if not c.needs or any(all(_holds(eff, v, g, x) for g, x in grp.items()) for grp in c.needs):
        return None
    want = " or ".join(", ".join(f"{g} {x}" for g, x in grp.items()) for grp in c.needs)
    return f"control {c.name} has no effect on this design: it needs {want}"


def _beaten(c: Control, d: Design) -> list[str]:
    """Notes naming c for every decoder note that says a rule beat it."""
    hits = [n for n in d.notes if any(p in n for p in c.overridden_by)]
    return [f"control {c.name} overridden by the decoder: {n}" for n in hits]


def _surface_notes(d: Design, v: Genes, bounds: Bounds, req: Requirements) -> list[str]:
    """Surface controls whose surface the decoder dropped, area scale held by the span limit, and
    aspect ratios that came out different."""
    out, names = [], {s.name: s for s in d.surfaces}
    for i in range(1, surface_count()):
        used = [
            g
            for g in (*bounds.num, *bounds.pick)
            if g.startswith(f"s{i}_") and g not in bounds.derived
        ]
        if used and v.pick[f"s{i}_active"] == "on" and f"surface{i}" not in names:
            out.append(
                f"control {', '.join(sorted(used))} has no effect: the decoder dropped surface{i}"
            )
    for i in range(surface_count()):
        s, gene = names.get(f"surface{i}"), f"s{i}_aspect_ratio"
        if s is not None and bounds.typed(gene) and abs(s.aspect_ratio / v.num[gene] - 1) > AR_TOL:
            out.append(
                f"control {gene} overridden by the decoder: aspect ratio {s.aspect_ratio:.2f}"
                f" (span limit, tip joins or taper repair)"
            )
    asked = v.num["wing_area_scale"] * req.lifting_area_min_m2
    if bounds.typed("wing_area_scale") and d.lifting_area_m2 < asked * (1 - AR_TOL / 10):
        out.append(
            f"control wing_area_scale overridden by the span limit: area {d.lifting_area_m2:.4f} "
            f"m2, asked {asked:.4f} m2"
        )
    return out


def _body_notes(d: Design, v: Genes, bounds: Bounds, req: Requirements) -> list[str]:
    """Body length is a lower bound (the box fit may lengthen it); the propeller pattern falls
    back to the centre without pods: say so when the control did not get its way."""
    out = []
    body = next((b for b in d.bodies if b.name == "body0"), None)
    want = v.num["body_length_frac"] * req.ref_length_m
    if bounds.typed("body_length_frac") and body is not None and abs(body.length_m - want) > 1e-6:
        out.append(
            f"control body_length_frac is a lower bound: the body is {body.length_m:.3f} m, "
            f"asked {want:.3f} m (box fit, roots or motor plates)"
        )
    pods = any(b.name.startswith("pod") for b in d.bodies)
    if bounds.typed("prop_pattern") and v.pick["prop_pattern"] != "centre" and not pods:
        out.append("control prop_pattern overridden by the decoder: no pods, one centre motor")
    return out


def _panel_notes(d: Design, bounds: Bounds) -> list[str]:
    """The panel count the body really has against the one asked for (exact refuses)."""
    want, got = bounds.panel_count, design_panel_count(d)
    if want is None or got == want:
        return []
    if got is None:
        return [f"control body_panel_count {want}: the design has no flat-panel body to count"]
    if bounds.panel_exact:
        raise DecodeError(f"body_panel_count {want} is exact but the body has {got} panels")
    return [f"control body_panel_count {want} not met: the body has {got} panels (end styles kept)"]


def with_control_notes(d: Design, v: Genes, bounds: Bounds | None, req: Requirements) -> Design:
    """d with a note for every set control that is dead on it or that a decoder rule beat."""
    if bounds is None:
        return d
    named = [
        c
        for c in table().values()
        if (bounds.typed(c.name) and c.name not in bounds.derived) or c.name == "body_panel_count"
    ]
    notes = [n for c in named if (n := _needs_note(c, v, d))]
    live = [c for c in named if _needs_note(c, v, d) is None]
    for c in live:
        notes += _beaten(c, d)
        if c.always_note:
            notes.append(f"control {c.name}: {c.always_note}")
    notes += _surface_notes(d, v, bounds, req) + _body_notes(d, v, bounds, req)
    notes += _panel_notes(d, bounds)
    return d.model_copy(update={"notes": (*d.notes, *dict.fromkeys(notes))}) if notes else d
