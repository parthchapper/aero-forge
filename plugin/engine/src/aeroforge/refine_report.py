"""P3 refine: what a refined finalist says about itself: change list, check tables, refined.md."""

import numpy as np

from aeroforge.models import Requirements
from aeroforge.refine_search import REPAIRED_STATUSES, Assessment, required_checks
from aeroforge.refine_space import BATTERY, CHOICE, CRUISE, CRUISE_POINTS, Axis, moved_u

NO_CHANGE = "unchanged"


def check_table(a: Assessment) -> list[dict[str, object]]:
    """Every check of the assessed report (not only the required ones) with its margin."""
    report = a.report
    if report is None:
        return []
    need = required_checks(report.bar)  # type: ignore[attr-defined]
    return [
        {"id": c.id, "margin": round(c.margin, 4), "passed": c.passed, "required": c.id in need}
        for c in report.checks  # type: ignore[attr-defined]
    ]


def _gene_changes(axis: Axis, x: float) -> list[dict[str, object]]:
    """From/to physical values of each gene an axis moved."""
    out = []
    for ref in axis.genes:
        new = ref.lo + moved_u(ref, axis, x) * ref.width
        if not np.isclose(new, ref.start, rtol=0.0, atol=1e-12):
            out.append({"what": ref.name, "from": ref.start, "to": float(new), "shape": axis.shape})
    return out


def describe_point(
    genome: np.ndarray, req: Requirements, axes: tuple[Axis, ...], x: tuple[float, ...]
) -> list[dict[str, object]]:
    """What the point x changed against the finalist: gene values, battery Wh, cruise speed, box
    layout (from, to, and whether it changes the look)."""
    cruise = next(p.speed_ms for p in req.points if p.id == CRUISE_POINTS[0])
    out: list[dict[str, object]] = []
    for axis, v in zip(axes, x, strict=True):
        if v == axis.start:
            continue
        if axis.kind == BATTERY:
            out.append({"what": "battery_wh", "from": req.battery_wh, "to": req.battery_wh * v})
        elif axis.kind == CRUISE:
            out.append({"what": "cruise_speed_ms", "from": cruise, "to": cruise * v})
        elif axis.kind == CHOICE:
            old, new = axis.labels[int(axis.start)], axis.labels[int(v)]
            out.append({"what": axis.name, "from": old, "to": new, "shape": False})
        else:
            out += _gene_changes(axis, v)
    return out


def _fmt(v: object) -> str:
    """A change value for the table."""
    return f"{v:.4g}" if isinstance(v, float) else str(v)


def _mark(row: dict) -> str:
    """Margin and verdict of one check row."""
    return f"{row['margin']:+.3f} {'pass' if row['passed'] else 'FAIL'}"


def _change_line(c: dict) -> str:
    """One change as a list item."""
    return f"- {c['what']}: {_fmt(c['from'])} -> {_fmt(c['to'])}" + (
        " (shape)" if c.get("shape") else ""
    )


def _finalist_md(f: dict) -> list[str]:
    """Section of one finalist: status, blocking check, changes, before/after checks."""
    lines = [f"### {f['id']}: {f['status']}", ""]
    if f["blocking_check"]:
        lines += [f"Blocking check: **{f['blocking_check']}**.", ""]
    look = "; the look was adjusted (shape genes moved)" if f["shape_changed"] else ""
    lines += [f"Evaluations used: {f['decodes']} ({f['failed_evals']} failed){look}.", ""]
    changes = [_change_line(c) for c in f["changes"]]
    lines += ["Changes:", "", *changes] if changes else [f"Changes: {NO_CHANGE}."]
    if f.get("best_tried"):
        worst = sorted(f["best_tried"], key=lambda r: r["margin"])
        fails = ", ".join(f"{r['id']} {r['margin']:+.3f}" for r in worst if not r["passed"])
        lines += ["", f"Best point tried (not kept: no fewer failures): {fails}."]
    lines += _cruise_lines(f.get("cruise"))
    if light := f.get("lighter"):
        kg = f"{light['kg_before']:.2f} -> {light['kg']:.2f} kg"
        lines += ["", f"Lightest version that still passes: {kg} ({light['decodes']} evaluations)."]
    after = {r["id"]: r for r in f["after"]}
    lines += ["", "| check | before | after | required |", "|---|---|---|---|"]
    for r in f["before"]:
        lines.append(
            f"| {r['id']} | {_mark(r)} | {_mark(after.get(r['id'], r))} |"
            f" {'yes' if r['required'] else 'no'} |"
        )
    return [*lines, ""]


def _cruise_lines(c: dict | None) -> list[str]:
    """Wing area, cruise lift against best-L/D lift, L/D and mass before and after (P3b)."""
    if not c or not c["before"] or not c["after"]:
        return []
    rows = (
        ("wing area m2", "area_m2"),
        ("cruise speed m/s", "speed_ms"),
        ("cruise CL", "cl"),
        ("best-L/D CL", "cl_best"),
        ("cruise CL / best", "share"),
        ("cruise L/D", "l_over_d"),
        ("mass kg", "mass_kg"),
    )
    out = ["", "| cruise | before | after |", "|---|---|---|"]
    for name, key in rows:
        pair = (c["before"][key], c["after"][key])
        cells = ("-" if v is None else f"{v:.3g}" for v in pair)
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    verdict = "met" if c["met"] else "not met"
    return [*out, "", f"Target cruise CL / best >= {c['target_share']:g}: {verdict}.", ""]


def refined_md(payload: dict) -> str:
    """refined.md: one section per finalist, with a summary line first."""
    rows = payload["finalists"]
    ok = sum(1 for f in rows if f["status"] in REPAIRED_STATUSES)
    look = sum(1 for f in rows if f["status"] == "REPAIRED (LOOK ADJUSTED)")
    head = [
        "# Refine (own-mass basis)",
        "",
        f"{ok} of {len(rows)} finalists pass every required check ({look} with the look adjusted)."
        " Efficiency is reported, not required.",
        "",
    ]
    return "\n".join(head + [line for f in rows for line in _finalist_md(f)]) + "\n"


LEAN = ("id", "status", "blocking_check", "shape_changed", "decodes", "failed_evals")
LEAN_LISTS = ("changes", "before", "after", "best_tried")


def refine_note(row: dict) -> dict:
    """The part of a refined.json row a delivered design carries (genome.json `refine`): no
    genomes, no requirements."""
    return {**{k: row[k] for k in (*LEAN, *LEAN_LISTS)}, "cruise": row.get("cruise")}


def note_repaired(note: dict | None) -> bool:
    """True when a delivered design's refine note says every required check passes (so it carries
    no LOOKS-ONLY banner); False for a design that was not refined."""
    return note is not None and note["status"] in REPAIRED_STATUSES


def refine_section(note: dict | None) -> str:
    """The "Refine" section of report.md for a refined finalist ("" for any other design)."""
    if note is None:
        return ""
    return "\n## Refine (own-mass basis)\n\n" + "\n".join(_finalist_md(note)) + "\n"
