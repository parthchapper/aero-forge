"""CLI handler of `plan` (U8): the review a user sees before any search: the brief's controls
with the words each came from, feasibility from `derive`, and a dry run that decodes N genomes
inside the controls' bounds. Writes nothing."""

import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np

from aeroforge.brief import BriefError, load_brief
from aeroforge.constants import number
from aeroforge.controls import BRIEF, USER, ControlError, table
from aeroforge.controls_cli import controls_cmd
from aeroforge.critique import CritiqueError, load_critique
from aeroforge.derive import InfeasibleError, design_requirements
from aeroforge.errors import SpecError
from aeroforge.genome import DecodeError, decode, random_genomes
from aeroforge.models import Adjust, Brief, Requirements
from aeroforge.paths import HOME_DIR
from aeroforge.physics_cli import _plain_fields, validate_cmd
from aeroforge.project import project
from aeroforge.resolve import ResolvedControls, resolve_controls
from aeroforge.timings import estimate, record_critic

Summary = dict[str, object]
EXIT_OK, EXIT_INFEASIBLE = 0, 1
TAG = re.compile(r"^\s*([A-Za-z0-9_]+):.*#\s*(?:from|asked):\s*(.+?)\s*$")
NOTES_SHOWN = 8
WARN_PREFIXES = ("power:",)  # derive notes that the plan shows as warnings before "go"
BRIEF_COMMANDS = ("validate", "controls", "plan", "check-critique")
CRITIQUE_FILE = "critique.json"
EITHER_OR_FIELDS = ("endurance_min", "range_km")  # one of them is always given: the mission


def add_plan_parser(sub: argparse._SubParsersAction) -> None:
    """Register `plan BRIEF [--decode N] [--seed S]`."""
    p = sub.add_parser("plan", help="review a brief's controls, dry-run decode (writes nothing)")
    p.add_argument("brief", type=Path)
    p.add_argument("--decode", type=int, default=None, help="genomes to decode (default: 20)")
    p.add_argument("--seed", type=int, default=None, help="seed of the dry run's genomes")
    c = sub.add_parser("check-critique", help="validate the visual critic's critique.json")
    c.add_argument("folder", type=Path)
    c.add_argument("--ids", nargs="+", required=True, help="the finalists the critic was given")


def reasons_of(path: Path) -> dict[str, str]:
    """Words each line of the brief was tagged with (`# from: "..."` or `# asked: ...`)."""
    found = (TAG.match(line) for line in path.read_text(encoding="utf-8").splitlines())
    return {m.group(1): m.group(2) for m in found if m}


def control_rows(
    rc: ResolvedControls, tags: dict[str, str], written: set[str]
) -> list[dict[str, str]]:
    """The controls the brief itself set (brief or user source), rank order, with their reason."""
    out = []
    for r in rc.rows:
        c = table()[r.control.name]
        field = Brief.model_fields.get(c.name)
        core = field is not None and (field.is_required() or c.name in EITHER_OR_FIELDS)
        if r.source not in (BRIEF, USER) or core or c.name not in written:
            continue
        out.append(
            {
                "name": c.name,
                "rank": str(c.rank),
                "value": r.shown,
                "reason": tags.get(c.name, ""),
                "wired_in": c.step if c.live else f"not yet ({c.step})",
            }
        )
    return out


def _decode_run(b: Brief, rc: ResolvedControls, req: Requirements, n: int, seed: int) -> Summary:
    """Decode n seeded genomes inside the bounds; count successes and what they came out as."""
    rng = np.random.default_rng(seed)
    adjust = Adjust(bounds=rc.bounds)
    styles: Counter[str] = Counter()
    notes: Counter[str] = Counter()
    failed: Counter[str] = Counter()
    ok = 0
    for g in random_genomes(rng, n):
        try:
            d = decode(project(g, rc.bounds), req, adjust)
        except DecodeError as exc:
            failed[str(exc)[:120]] += 1
            continue
        ok += 1
        styles[d.family.shape.style] += 1
        notes.update(d.notes)
    return {
        "genomes": n,
        "decoded": ok,
        "body_styles": dict(sorted(styles.items())),
        "failures": dict(failed.most_common(NOTES_SHOWN)),
        "notes": dict(notes.most_common(NOTES_SHOWN)),
    }


def plan_cmd(path: Path, decode_n: int | None, seed: int | None) -> tuple[Summary, int]:
    """Review of a brief: controls with reasons, derive's verdict, optional dry-run decode."""
    b = load_brief(path)
    try:
        rc = resolve_controls(b)
    except ControlError as exc:
        raise BriefError(f"{path}: {exc}") from exc
    tags = reasons_of(path)
    written = set(b.controls or {}) | b.model_fields_set
    rows = control_rows(rc, tags, written)
    limit = int(number("mission_controls_max"))
    out: Summary = {
        "cmd": "plan",
        "brief": str(path),
        "controls": rows,
        "controls_set": len(rows),
        "controls_limit": limit,
        "over_limit": len(rows) > limit,
        "untagged": [r["name"] for r in rows if not r["reason"]],
        "notes": [n for n in rc.notes if n.split(":")[0] in {r["name"] for r in rows}],
    }
    try:
        req = design_requirements(b)
    except InfeasibleError as exc:
        out |= {"feasible": False, "check": exc.check, "reason": str(exc), **_plain_fields(exc)}
        return out, EXIT_INFEASIBLE
    out |= {
        "feasible": True,
        "mtow_kg": round(req.mtow_kg, 3),
        "span_max_m": round(req.span_max_m, 3),
        "derive_notes": list(req.notes),
        "warnings": [n for n in req.notes if n.startswith(WARN_PREFIXES)],
        "time_estimate": estimate(int(rc.knobs.budget), HOME_DIR),
    }
    n = decode_n if decode_n is not None else int(number("plan_decode_count"))
    if n > 0:
        s = seed if seed is not None else int(number("plan_decode_seed"))
        out["dry_run"] = _decode_run(b, rc, req, n, s)
    return out, EXIT_OK


def check_critique_cmd(folder: Path, ids: list[str]) -> Summary:
    """Validate critique.json (schema v2: fit with reasons, least_torpedo) and that it scores
    exactly the finalists the critic was given; SpecError (exit 2) names what is wrong."""
    try:
        c = load_critique(folder / CRITIQUE_FILE)
    except CritiqueError as exc:
        raise SpecError(str(exc)) from exc
    if sorted(c.scores) != sorted(ids):
        raise SpecError(f"{CRITIQUE_FILE} scores {sorted(c.scores)}, expected {sorted(ids)}")
    record_critic(folder)
    return {"cmd": "check-critique", "valid": True, "pick": c.pick}


def brief_run(args: argparse.Namespace) -> tuple[Summary, int]:
    """Dispatch the commands that read one brief: validate, controls, plan."""
    if args.cmd == "validate":
        return validate_cmd(args.brief)
    if args.cmd == "check-critique":
        return check_critique_cmd(args.folder, args.ids), EXIT_OK
    if args.cmd == "controls":
        return controls_cmd(args.group, args.brief, args.randomness), EXIT_OK
    return plan_cmd(args.brief, args.decode, args.seed)
