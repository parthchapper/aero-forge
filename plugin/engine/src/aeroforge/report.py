"""report.md (SPEC §11): brief vs achieved per check, novelty, seed, assumed constants, fidelity."""

from dataclasses import dataclass

from aeroforge.areas import Areas, areas
from aeroforge.checks import CheckReport
from aeroforge.coarse_metrics import coarse_rows
from aeroforge.constants import constant, load_table
from aeroforge.edge_report import edge_rows
from aeroforge.fit_report import fit_rows
from aeroforge.flyable import looks_only_banner
from aeroforge.known_error import known_error_rows
from aeroforge.mass_report import mass_breakdown_rows
from aeroforge.models import Brief, Design, Requirements
from aeroforge.report_extra import LIMITS

ASSUMED_TABLES = ("constants", "checks")


@dataclass(frozen=True)
class Novelty:
    """Distances in descriptor space: nearest reference and nearest past delivered design."""

    d_min: float
    reference: str
    reference_distance: float
    past: str | None
    past_distance: float | None
    contributors: tuple[tuple[str, float], ...] = ()


def _fmt(v: object) -> str:
    """Compact value text (4 significant digits for floats)."""
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, list | tuple):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    return str(v)


def _brief_rows(b: Brief, req: Requirements) -> list[str]:
    """Brief fields as given, then the derived requirements."""
    rows = ["| field | value |", "|---|---|"]
    rows += [
        f"| {k} | {_fmt(v)} |"
        for k, v in b.model_dump(exclude={"controls"}).items()
        if v is not None
    ]
    derived = req.model_dump(exclude={"points", "payload_box_m", "span_max_m", "recovery", "notes"})
    rows += [f"| derived {k} | {_fmt(v)} |" for k, v in derived.items() if v is not None]
    rows += [
        f"| point {p.id} | {_fmt(p.speed_ms)} m/s, n {_fmt(p.load_factor)} |" for p in req.points
    ]
    return rows


def controls_rows(controls: list[dict[str, str]] | None) -> list[str]:
    """The Controls section: every control set in the brief or a CLI flag and every live knob, with
    the value in force, its source (user, brief, alienness, randomness, default) and any note."""
    if not controls:
        return ["No controls recorded for this design (a search run before U5)."]
    rows = ["| control | value | source | note |", "|---|---|---|---|"]
    rows += [f"| {c['name']} | {c['value']} | {c['source']} | {c['note']} |" for c in controls]
    rows.append("")
    rows.append(
        "Every control not listed is at its default (the full range). Precedence, highest first:"
        " user, brief, alienness, randomness, default."
    )
    return rows


def funnel_rows(funnel: dict | None) -> list[str]:
    """The Search funnel section (U6): what each check and filter removed and why, and the plain
    sentence when fewer finalists than requested were delivered."""
    if not funnel or "stages" not in funnel:
        return ["No funnel recorded for this design (a search run before U6)."]
    rows = [
        f"{funnel['evaluated']} designs evaluated ({funnel['failed']} did not decode or evaluate),"
        f" {funnel['qualifiers']} qualified, {funnel['delivered']} of {funnel['requested']}"
        " finalists delivered. A design can fail several stages: `removed` counts every design"
        " that fails the stage, `alone` those that fail only it (they would qualify if it were"
        " relaxed).",
        "",
        "| stage | removed | alone | why | control |",
        "|---|---|---|---|---|",
    ]
    rows += [
        f"| {n} | {v['removed']} | {v['sole']} | {v['why']} | {v['control'] or '-'} |"
        for n, v in funnel["stages"].items()
    ]
    cut = sum((funnel.get("wall_clock_cutoffs") or {}).values())
    if cut:
        rows += ["", f"**{cut} dropped by the wall-clock limit, not on merit: see Cut-offs.**"]
    if funnel.get("shortfall"):
        rows += ["", f"**{funnel['shortfall']}**"]
    return rows


def _check_rows(report: CheckReport) -> list[str]:
    """One row per check: PASS/FAIL, margin and the achieved values behind it."""
    own = any("basis" in c.detail for c in report.checks)  # P1: own-mass reports name each basis
    rows = (
        ["| check | basis | result | margin | achieved |", "|---|---|---|---|---|"]
        if own
        else ["| check | result | margin | achieved |", "|---|---|---|---|"]
    )
    for c in report.checks:
        detail = ", ".join(f"{k} {_fmt(v)}" for k, v in c.detail.items() if k != "basis")
        basis = f" {c.detail.get('basis', '')} |" if own else ""
        rows.append(
            f"| {c.id} |{basis} {'PASS' if c.passed else 'FAIL'} | {c.margin:+.4f} | {detail} |"
        )
    thin = known_error_rows(report)
    return [*rows, "", *thin] if thin else rows


def assumed_constants() -> list[str]:
    """Every data-table entry whose source note says it is assumed: `name = value unit (source)`."""
    out = []
    for table in ASSUMED_TABLES:
        for name, entry in load_table(table).items():
            source = str(entry.get("source", "")) if isinstance(entry, dict) else ""
            if source.lower().startswith("assumed"):
                out.append(f"- {name} = {_fmt(entry['value'])} {entry.get('unit', '')} ({source})")
    return out


def _novelty_rows(n: Novelty) -> list[str]:
    """Nearest reference by name and nearest past design, in d_min units too."""
    rows = [
        f"- Nearest reference: {n.reference}, distance {n.reference_distance:.4f}"
        f" ({n.reference_distance / n.d_min:.2f} x d_min, d_min {n.d_min:.4f}).",
    ]
    if n.past is None or n.past_distance is None:
        rows.append("- Nearest past design: none in the history.")
    else:
        rows.append(
            f"- Nearest past design: {n.past}, distance {n.past_distance:.4f}"
            f" ({n.past_distance / n.d_min:.2f} x d_min)."
        )
    if n.contributors:
        top = ", ".join(f"{name} ({share:.0%})" for name, share in n.contributors)
        rows.append(
            f"- Descriptor numbers that set the distance to the nearest known design: {top}."
        )
    return rows


def area_rows(shadow: Areas) -> list[str]:
    """Report lines for the shadow areas (top-down, frontal, body share of the top-down one)."""
    return [
        f"- Top-down shadow area {shadow.top_m2:.4f} m2;"
        f" the body is {shadow.body_top_share:.0%} of it.",
        f"- Frontal shadow area {shadow.frontal_m2:.4f} m2.",
    ]


def _coarse_section(design: Design) -> list[str]:
    """Facet coarseness section, empty for a design with no faceted part."""
    faceted = any(b.facets is not None for b in design.bodies) or any(
        s.airfoil_facets for s in design.surfaces
    )
    return ["## Facet coarseness (measured)", *coarse_rows(design), ""] if faceted else []


def _faceted_fidelity(design: Design) -> list[str]:
    """The faceted sentences of the fidelity statement: flat-panel body, polygon wing sections."""
    out = []
    if any(b.facets is not None for b in design.bodies):
        out.append(str(constant("constants", "report_fidelity_faceted")))
    if any(s.airfoil_facets for s in design.surfaces):
        out.append(str(constant("constants", "report_fidelity_faceted_wing")))
    return out


def decoder_note_rows(design: Design) -> list[str]:
    """What the decoder changed on the way from the genome (dropped controls, moved roots, ...)."""
    return [f"- {n}" for n in design.notes] or ["- none"]


def report_md(
    b: Brief,
    req: Requirements,
    design: Design,
    report: CheckReport,
    novelty: Novelty,
    seed: int,
    randomness: float,
    finalist: str,
    controls: list[dict[str, str]] | None = None,
    funnel: dict | None = None,
    looks: list[str] | None = None,
    repaired: bool = False,
) -> str:
    """Markdown report of one delivered design (`repaired`: refine repaired it, no LOOKS-ONLY
    banner)."""
    lines = [
        *_opening_rows(b, req, report, (seed, randomness, finalist), controls, funnel, repaired),
        "## Checks (brief vs achieved)",
        *_check_rows(report),
        "",
        "## Mass breakdown (own mass by part)",
        *mass_breakdown_rows(design, req, b.payload_mass_kg),
        "",
        *_balance_rows(report),
        "",
        *(["## Looks and mission fit", *looks, ""] if looks else []),
        "## Decoder notes (controls the decoder dropped or moved)",
        *decoder_note_rows(design),
        "",
        *_closing_rows(design, req, novelty),
    ]
    return "\n".join(lines)


def _opening_rows(
    b: Brief,
    req: Requirements,
    report: CheckReport,
    run: tuple[int, float, str],
    controls: list[dict[str, str]] | None,
    funnel: dict | None,
    repaired: bool = False,
) -> list[str]:
    """Title, verdict line, brief, controls and search funnel; run = (seed, randomness, name)."""
    seed, randomness, finalist = run
    verdict = "feasible" if report.feasible else "NOT feasible (FAIL rows below)"
    banner = looks_only_banner(report, repaired)
    return [
        *([banner, ""] if banner else []),
        f"# aero-forge design report — {finalist}",
        "",
        f"Tier-{report.tier} checks: {verdict}; total violation {report.violation:.4f}."
        f" Search seed {seed}, randomness {randomness:g}"
        f"{'' if b.alienness is None else f', alienness {b.alienness:g}'}.",
        "",
        *LIMITS.splitlines(),
        "",
        "## Brief",
        *_brief_rows(b, req),
        "",
        "## Controls",
        *controls_rows(controls),
        "",
        "## Search funnel",
        *funnel_rows(funnel),
        "",
    ]


def _balance_rows(report: CheckReport) -> list[str]:
    """Balance and adjustments: the shifts, fin scale, incidence and the check notes."""
    return [
        "## Balance and adjustments",
        f"- body shift {report.body_shift_m:+.4f} m ({report.shift_outcome}), battery shift"
        f" {report.battery_shift_m:+.4f} m, stack shift {report.stack_shift_m:+.4f} m"
        f" ({report.balance}); fin scale {report.fin_scale:.3f}; incidence"
        f" {report.incidence_deg:+.2f} deg ({report.incidence_rule}).",
        *[f"- note: {n}" for n in report.notes],
    ]


def _closing_rows(design: Design, req: Requirements, novelty: Novelty) -> list[str]:
    """Fit of internals, edges, coarseness, shadow areas, novelty, assumed constants, fidelity."""
    return [
        "## Fit of internals (motor plates, hatches, servo trays)",
        *fit_rows(design, req.recovery),
        "",
        "## Outline edges seen from above (measured)",
        *edge_rows(design),
        "",
        *_coarse_section(design),
        "## Shadow areas",
        *area_rows(areas(design)),
        "",
        "## Novelty",
        *_novelty_rows(novelty),
        "",
        "## Assumed constants",
        *assumed_constants(),
        "",
        "## Fidelity",
        str(constant("constants", "report_fidelity")),
        *_faceted_fidelity(design),
        "",
    ]
