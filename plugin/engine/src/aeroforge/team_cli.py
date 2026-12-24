"""CLI handler of `team-plan` (plan 4, T2): the review of a whole team before any design run.
It checks team.yaml, runs the feasibility check of each type's brief (minis first) and returns one
table. It starts no search and writes nothing."""

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aeroforge.team import Team

Summary = dict[str, object]
TEAM_COMMANDS = ("team-plan",)
EXIT_OK, EXIT_INFEASIBLE = 0, 1
HEAD = ("type", "job", "copies", "propellers", "carried by", "minutes", "weight", "verdict")


def add_team_parsers(sub: argparse._SubParsersAction) -> None:
    """Register `team-plan T`."""
    p = sub.add_parser("team-plan", help="review a team.yaml: one table, no search, no files")
    p.add_argument("team", type=Path, help="the team's folder (or its team.yaml)")


def team_run(args: argparse.Namespace) -> tuple[Summary, int]:
    """Dispatch the team commands."""
    return team_plan(args.team)


def table_lines(rows: list[tuple[str, ...]]) -> list[str]:
    """The rows as text columns under HEAD."""
    cells = [HEAD, *rows]
    wide = [max(len(r[k]) for r in cells) for k in range(len(HEAD))]
    return ["  ".join(c.ljust(w) for c, w in zip(r, wide, strict=True)).rstrip() for r in cells]


def team_plan(path: Path) -> tuple[Summary, int]:
    """The team's table: type, job, copies, who carries it, expected minutes, weight, verdict.
    Minutes are for designing a type once: copies cost nothing."""
    from aeroforge.team import TEAM_FILE, load_team

    folder = path if path.is_dir() else path.parent
    team = load_team(folder / TEAM_FILE if path.is_dir() else path)
    types = [_type_plan(team, folder, name) for name in team.order()]
    lines = [
        (
            str(t["type"]),
            team.job.words(),
            str(t["copies"]),
            _propeller_words(team, str(t["type"])),
            str(t["carried_by"] or "-"),
            f"{t['expected_min']:g}",
            f"{t['mtow_kg']:.2f} kg" if t["feasible"] else "-",
            "can be done" if t["feasible"] else f"no: {t['check']}",
        )
        for t in types
    ]
    ok = all(t["feasible"] for t in types)
    return {
        "cmd": "team-plan",
        "team": folder.resolve().name,
        "mission": team.mission,
        "job": team.job.model_dump(),
        "table": table_lines(lines),
        "types": types,
        "expected_min": round(sum(float(str(t["expected_min"])) for t in types), 1),
        "feasible": ok,
    }, EXIT_OK if ok else EXIT_INFEASIBLE


def _propeller_words(team: "Team", name: str) -> str:
    """'2 (4 docked)' for a carrier, its own count for another type, 'any' when it is free."""
    own, load = team.own_propellers(name), team.carried(name)
    if load is None or own is None:
        return "any" if own is None else str(own)
    return f"{own} ({own + load[1] * (team.own_propellers(load[0]) or 1)} docked)"


def _carrying(team: "Team", name: str) -> str:
    """'2 x mini, one on each wingtip, docking in the air' of a carrier, '' for another type."""
    load = team.carried(name)
    if load is None:
        return ""
    side = team.side(name)
    where = "one on each wingtip" if side == "both" else f"on the {side} wingtip"
    air = "docking in the air" if team.air_docking(name) else "no docking in the air"
    return f"{load[1]} x {load[0]}, {where}, {air}"


def _type_plan(team: "Team", folder: Path, name: str) -> Summary:
    """One type: its place in the team, derive's verdict and the expected design time."""
    from aeroforge.controls import ControlError
    from aeroforge.derive import InfeasibleError, design_requirements
    from aeroforge.paths import HOME_DIR
    from aeroforge.physics_cli import _plain_fields
    from aeroforge.resolve import resolve_controls
    from aeroforge.team import TeamError, type_brief
    from aeroforge.timings import estimate

    b, notes = type_brief(team, folder, name)
    try:
        rc = resolve_controls(b)
    except ControlError as exc:
        raise TeamError(f"{name}: {exc}", "correct that control (`/forge controls`)") from exc
    out: Summary = {
        "type": name,
        "copies": team.copies(name),
        "carried_by": ", ".join(team.carriers_of(name)),
        "carries": _carrying(team, name),
        "propellers": team.own_propellers(name),
        "expected_min": estimate(int(rc.knobs.budget), HOME_DIR)["total_min"],
        "notes": notes,
    }
    try:
        req = design_requirements(b)
    except InfeasibleError as exc:
        return out | {"feasible": False, "check": exc.check, **_plain_fields(exc)}
    return out | {
        "feasible": True,
        "mtow_kg": round(req.mtow_kg, 3),
        "warnings": [n for n in req.notes if n.startswith("power:")],
    }
