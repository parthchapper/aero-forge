"""Does each type of a team earn its place? (plan 4 T4). Each finished drone, as built, is checked
against the briefs of the other types; the user decides what to do with the answer."""

import json
from dataclasses import dataclass
from pathlib import Path

from aeroforge.checks import CheckReport, run_checks
from aeroforge.constants import number
from aeroforge.mass import BASIS_OWN
from aeroforge.models import Brief, Design, Requirements
from aeroforge.team import Team
from aeroforge.team_size import Size, plain_test

REPORT = "team_report.md"
FITS = "payload_box"  # beside the checks: the other type's payload in this drone's payload place
SPAN = "span"


@dataclass(frozen=True)
class Swap:
    """One finished drone on one brief: its smallest margin and the check it belongs to."""

    margin: float
    check: str


def as_built(req: Requirements, other: Requirements) -> Requirements:
    """The requirements of a finished drone (its battery, motor and weight) with the flight points,
    altitude and baseline of another type's."""
    return req.model_copy(
        update={
            "points": other.points,
            "altitude_m": other.altitude_m,
            "baseline_cruise_ld_tier1": other.baseline_cruise_ld_tier1,
            "baseline_cruise_ld_tier2": other.baseline_cruise_ld_tier2,
        }
    )


def check_as_built(d: Design, req: Requirements, brief: Brief, other: Requirements) -> CheckReport:
    """Every check (tier 2, own mass) of a finished drone doing the job of `brief`, whose own
    finished drone has the requirements `other`. Size, battery and motor stay."""
    from aeroforge.missing_mass import flown_items

    items = flown_items(d, req, brief.payload_mass_kg, BASIS_OWN)
    return run_checks(d, brief, as_built(req, other), 2, items, BASIS_OWN)


def room_margins(d: Design, req: Requirements, brief: Brief) -> dict[str, float]:
    """Whether the other payload fits in this drone's payload place, and this drone in the other
    brief's span limit."""
    from aeroforge.airplane import span_m

    pairs = zip(sorted(req.payload_box_m), sorted(brief.payload_box_m), strict=True)
    return {
        FITS: min((have - need) / need for have, need in pairs),
        SPAN: (brief.span_max_m - span_m(d)) / brief.span_max_m,
    }


def smallest(report: CheckReport, more: dict[str, float]) -> Swap:
    """The smallest margin of all checks."""
    margins = {c.id: c.margin for c in report.checks} | more
    worst = min(margins, key=lambda k: margins[k])
    return Swap(round(margins[worst], 4), worst)


def swap(drone: Path, job: Path) -> Swap | str:
    """A pool task: the finished drone of one type folder on the brief of another (or its own). A
    text says why it could not be checked."""
    from aeroforge.brief import load_brief
    from aeroforge.candidate import CANDIDATE_ERRORS
    from aeroforge.deliver_cli import adopted_requirements
    from aeroforge.physics_cli import DESIGN_FILE, load_design

    d, req = load_design(drone / DESIGN_FILE), adopted_requirements(drone)
    brief = load_brief(job / "brief.yaml")
    try:
        report = check_as_built(d, req, brief, adopted_requirements(job))
    except CANDIDATE_ERRORS as exc:
        return f"{type(exc).__name__}: {exc}"
    return smallest(report, {} if drone == job else room_margins(d, req, brief))


def pairs(team: Team, names: list[str]) -> list[tuple[str, str]]:
    """(drone, job) of every check to make: each type on its own brief and on every other's. A mini
    or a carrier has its place on the other, so only types with the same place are compared."""

    def place(n: str) -> tuple[bool, bool]:
        return bool(team.carriers_of(n)), team.carried(n) is not None

    return [(a, b) for a in names for b in names if place(a) == place(b)]


def advice(swaps: dict[tuple[str, str], Swap | str], sizes: dict[str, Size]) -> list[str]:
    """One line per pair of types where one drone does both jobs about as well."""
    near, out = number("team_swap_margin"), []
    for (a, b), s in swaps.items():
        own = swaps.get((b, b))
        if a == b or not isinstance(s, Swap) or not isinstance(own, Swap):
            continue
        if s.margin >= own.margin - near:
            back = swaps.get((b, a))
            mine = swaps.get((a, a))
            both = isinstance(back, Swap) and isinstance(mine, Swap)
            if both and back.margin >= mine.margin - near and a > b:  # type: ignore[union-attr]
                continue  # said once, from the other side
            n = sizes[a].copies + sizes[b].copies
            out.append(
                f"{a} does the job of {b} about as well as {b} (smallest margin {s.margin:+.2f}"
                f" against {own.margin:+.2f}): one design, {n} copies of {a}, would do. You decide."
            )
    return out


def report_lines(
    team: Team,
    sizes: dict[str, Size],
    swaps: dict[tuple[str, str], Swap | str],
    modules: bool = False,
) -> list[str]:
    """team_report.md: the plain test first, then the counts and the swap test."""
    lines = [plain_test(team, sizes), "", f"# Team: {team.mission or team.job.words()}", ""]
    lines += [f"Job: {team.job.words()}, in {team.job.wind_ms:g} m/s of wind.", "", "## How many"]
    lines += ["", "| type | copies | spares (extra) | achieves | why |", "|---|---|---|---|---|"]
    lines += [
        f"| {n} | {s.copies} | {0 if modules else s.spares} | {s.achieves} | {s.why} |"
        for n, s in sizes.items()
    ]
    if modules:
        lines += ["", "Spares are counted by module below, so no whole drone is spare."]
    if any(a != b for a, b in swaps):
        lines += ["", "## Could one drone do another's job?", ""]
        lines += [
            "Each finished drone as built, checked against the other brief (VLM, own weight).",
            "",
            "| drone | job of | smallest margin | check |",
            "|---|---|---|---|",
        ]
        lines += [
            f"| {a} | {b} | {s.margin:+.3f} | {s.check} |"
            if isinstance(s, Swap)
            else f"| {a} | {b} | cannot fly it | {s[:120]} |"
            for (a, b), s in swaps.items()
        ]
        told = advice(swaps, sizes) or ["No drone does another's job as well: every type stays."]
        lines += ["", *told]
    return lines


def write_report(
    folder: Path,
    team: Team,
    sizes: dict[str, Size],
    swaps: dict[tuple[str, str], Swap | str],
    docked: dict[str, list[str]] | None = None,
    more: list[str] | None = None,
) -> Path:
    """team_report.md and team_size.json of a team folder. docked: the lines on each carrier with
    its minis on; more: the sections on modules and parts."""
    path = folder / REPORT
    lines = report_lines(team, sizes, swaps, bool(more))
    for name, told in (docked or {}).items():
        lines += ["", f"## {name} with its minis", "", *told]
    lines += ["", *more] if more else []
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    data = {
        "counts": {n: vars(s) for n, s in sizes.items()},
        "swaps": [
            {"drone": a, "job": b} | (vars(s) if isinstance(s, Swap) else {"error": s})
            for (a, b), s in swaps.items()
        ],
    }
    (folder / "team_size.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path
