"""team.md, the report of a whole team (plan 4 T7): the plain test first, one table of the types,
then docking, modules, parts, a timeline of the mission and the limits. A section appears only when
its results exist."""

import json
from dataclasses import dataclass
from pathlib import Path

from aeroforge.constants import number
from aeroforge.models import Requirements
from aeroforge.team import Team
from aeroforge.team_job import minutes, travel_min
from aeroforge.team_size import Flyer, Size
from aeroforge.team_swap import Swap, report_lines

REPORT = "team.md"


@dataclass(frozen=True)
class Fact:
    """One finished type, as built."""

    name: str
    finalist: str
    job: str
    copies: int
    kg: float
    battery_wh: float
    flight_min: float  # what its battery gives, by the engine's numbers
    asked_min: float
    failed: tuple[str, ...]
    banner: str  # LOOKS-ONLY and why, or ''


def read_fact(team: Team, folder: Path, name: str, size: Size) -> Fact:
    """The numbers of a finished type from its own files."""
    from aeroforge.checks import CheckReport
    from aeroforge.deliver_cli import CHECK_FILE, GENOME_FILE, adopted_requirements
    from aeroforge.flyable import looks_only_banner
    from aeroforge.refine_report import note_repaired
    from aeroforge.team_brief import flight_min, type_brief

    home = folder / name
    report = CheckReport.model_validate_json((home / CHECK_FILE).read_text(encoding="utf-8"))
    gen = json.loads((home / GENOME_FILE).read_text(encoding="utf-8"))
    by_id = {c.id: c for c in report.checks}
    asked = flight_min(type_brief(team, folder, name)[0])
    lead = team.carriers_of(name)
    return Fact(
        name=name,
        finalist=str(gen.get("finalist") or name),
        job=f"small jobs away from {' and '.join(lead)}" if lead else team.job.words(),
        copies=size.copies,
        kg=float(by_id["mass"].detail["component_sum_kg"]),
        battery_wh=adopted_requirements(home).battery_wh,
        flight_min=asked * max(0.0, 1.0 + by_id["energy"].margin),
        asked_min=asked,
        failed=tuple(c.id for c in report.checks if not c.passed),
        banner=looks_only_banner(report, note_repaired(gen.get("refine"))),
    )


def banner_lines(facts: list[Fact]) -> list[str]:
    """Every LOOKS-ONLY banner of a type, for the top of the report."""
    return [f"**{f.name}: {f.banner}**" for f in facts if f.banner]


def type_table(facts: list[Fact]) -> list[str]:
    """One row per type."""
    rows = [
        "| type | job | copies | weight | battery | flies (asked) | failed checks |",
        "|---|---|---|---|---|---|---|",
    ]
    return rows + [
        f"| {f.name} ({f.finalist}) | {f.job} | {f.copies} | {f.kg:.2f} kg | {f.battery_wh:.0f}"
        f" Wh | {f.flight_min:.0f} min ({f.asked_min:.0f}) | {', '.join(f.failed) or 'none'} |"
        for f in facts
    ]


def _minis(c: Requirements, out_min: float, land_min: float) -> list[tuple[float, str]]:
    """What the minis of one carrier do during its flight."""
    m = c.carries
    if m is None:
        return []
    who = f"its {m.count} {m.name}" if m.count > 1 else f"its {m.name}"
    told = [(out_min, f"{who} can leave for a job; each is away {m.away_min:.0f} min")]
    back = out_min + m.away_min
    if not m.air_docking:
        return [*told, (back, f"{m.name} lands by itself: there is no docking in the air")]
    if back < land_min:
        told.append((back, f"{m.name} docks at the wingtip again and charges"))
    return told


def timeline(
    team: Team, sizes: dict[str, Size], flyers: dict[str, Flyer], reqs: dict[str, Requirements]
) -> list[str]:
    """The first round of the mission, by the minute."""
    job, events = team.job, []
    for name, f in flyers.items():
        if team.carriers_of(name):
            continue
        n, turn = sizes[name].copies, job.turnaround_min
        staggered = job.kind in ("route", "always_on")
        gap = (f.flight_min + turn) / n if staggered else 0.0
        way = 0.0 if job.kind == "route" else travel_min(job, f.cruise_ms) / 2.0
        docked = " with its minis on" if reqs[name].carries is not None else ""
        first = f"{name} 1" if n > 1 else name
        start = f"{first} takes off{docked}"
        if n > 1 and not staggered:
            start = f"all {n} {name} take off{docked}"
        events.append((0.0, start))
        if way > 0.0:
            events.append((way, f"{first} reaches the job"))
        events += _minis(reqs[name], way, f.flight_min)
        for k in range(1, n if staggered else 1):
            events.append((k * gap, f"{name} {k + 1} takes off{docked}"))
        limit = getattr(job, "time_limit_min", None)
        land = f.flight_min if limit is None else min(f.flight_min, limit)
        events.append((land, f"{first} is back at the base; its battery is changed"))
        if limit is None or land + turn < limit:
            events.append((land + turn, f"{first} takes off again"))
        if limit is not None:
            events.append((limit, "the time for the job is over"))
    if not events:
        return []
    rows = ["| minute | what happens |", "|---|---|"]
    seen = sorted(dict.fromkeys(events), key=lambda e: e[0])
    rows += [f"| {at:.0f} | {what} |" for at, what in seen]
    if job.kind == "route":
        one = minutes(job.length_km, next(iter(flyers.values())).cruise_ms)
        rows += ["", f"One way along the route takes about {one:.0f} min without wind."]
    return rows


def limit_lines(docks: bool) -> list[str]:
    """What this report does not promise."""
    stall, power = number("known_error_stall_speed"), number("known_error_cruise_power")
    lines = [
        "- Nothing here has been flight-tested. All numbers are calculated.",
        "- This is no permission to fly. Look up the rules for your place, weight and distance.",
        f"- Against real aircraft the engine was too hopeful: the real stall speed was {stall:g} x"
        f" the predicted one, the real cruise power {power:g} x (one aircraft each). Expect less"
        " flight time than the table says.",
        "- Weights were too low on some real aircraft as well. Weigh the first one you build.",
    ]
    if docks:
        lines.append(
            "- Docking in the air is unproven. The plan works without it: a mini must be able to"
            " fly home or to a landing place by itself. aero-forge does not write the software."
        )
    return lines


def write_report(
    folder: Path,
    team: Team,
    sizes: dict[str, Size],
    swaps: dict[tuple[str, str], Swap | str],
    facts: list[Fact],
    docked: dict[str, list[str]] | None = None,
    parts: list[str] | None = None,
    times: list[str] | None = None,
) -> Path:
    """team.md and team_size.json of a team folder. docked: the lines on each carrier with its
    minis on; parts: the sections on modules and parts; times: the timeline."""
    lines = report_lines(team, sizes, swaps, bool(parts))
    at = lines.index("## How many")
    top = banner_lines(facts)
    head = [*[x for t in top for x in (t, "")], *(type_table(facts) if facts else []), ""]
    if facts:
        head += ["Everything side by side, and taken apart: open `team.html`.", ""]
    lines[at:at] = head
    for name, told in (docked or {}).items():
        lines += ["", f"## {name} with its minis", "", *told]
    lines += ["", *parts] if parts else []
    lines += ["", "## Timeline", "", *times] if times else []
    lines += ["", "## Limits", "", *limit_lines(bool(docked))]
    path = folder / REPORT
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    data = {
        "counts": {n: vars(s) for n, s in sizes.items()},
        "swaps": [
            {"drone": a, "job": b} | (vars(s) if isinstance(s, Swap) else {"error": s})
            for (a, b), s in swaps.items()
        ],
    }
    (folder / "team_size.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path
