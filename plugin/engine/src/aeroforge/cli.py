"""Command line: `python -m aeroforge <cmd>`; stdout is a JSON summary, artifacts go to disk."""

import argparse
import json
import logging
import sys
import time
from dataclasses import asdict
from datetime import date
from importlib.resources import files
from pathlib import Path

from threadpoolctl import threadpool_limits

from aeroforge.aero import AeroError
from aeroforge.brief import BRIEFS
from aeroforge.constants import number
from aeroforge.controls_cli import add_controls_parser
from aeroforge.derive import InfeasibleError
from aeroforge.errors import GeometryError, InputError, MeshError
from aeroforge.facet_ends import FacetError
from aeroforge.mass import BASIS_BASELINE, MASS_BASES
from aeroforge.migrate import migrate_history, migrate_marks
from aeroforge.paths import DEFAULT_HISTORY, HOME_DIR
from aeroforge.plain import explain
from aeroforge.plan_cli import BRIEF_COMMANDS, add_plan_parser, brief_run
from aeroforge.repair import DecodeError
from aeroforge.team_cli import TEAM_COMMANDS, add_team_parsers, team_run
from aeroforge.timings import append_history, record, stage_of

COMPUTE_ERRORS = (FacetError, AeroError, GeometryError, MeshError, DecodeError, InfeasibleError)
EXIT_FAILED, EXIT_BAD_INPUT, EXIT_ENVIRONMENT = 1, 2, 3
HISTORY_COMMANDS = ("search", "verify", "demo", "report", "team-run", "team-finish")
TIMED_COMMANDS = ("search", "refine", "verify", "tunnel", "build", "render", "report")
log = logging.getLogger("aeroforge")


def _parser() -> argparse.ArgumentParser:
    """Argument parser with one sub-command per action."""
    parser = argparse.ArgumentParser(prog="aeroforge")
    parser.add_argument("-v", "--verbose", action="store_true", help="log progress to stderr")
    sub = parser.add_subparsers(dest="cmd", required=True)
    gallery = sub.add_parser("gallery", help="random genomes -> gallery.html")
    gallery.add_argument("--n", type=int, required=True, help="number of tiles")
    gallery.add_argument("--seed", type=int, required=True, help="genome RNG seed")
    gallery.add_argument("--out", type=Path, default=Path("gallery"), help="output directory")
    gallery.add_argument(
        "--brief", choices=BRIEFS, default="stub", help="stand-in brief until derive (step 3)"
    )
    gallery.add_argument(
        "--body-style",
        choices=("smooth", "faceted"),
        default=None,
        help="pin the body_style gene of every genome (default: drawn at random)",
    )
    gallery.add_argument(
        "--pin",
        action="append",
        default=[],
        metavar="GENE=LABEL",
        help="pin a choice gene of every genome (repeatable); airfoil_facets=faceted gives the "
        "tiles 3, 4, ... 8 facets in turn",
    )
    gallery.add_argument(
        "--top-by-style", action="store_true", help="half top style scores of a pool, half random"
    )
    tune = sub.add_parser("tune-style", help="fit style weights to marks.json files")
    tune.add_argument("marks", type=Path, nargs="+", help="exported marks.json files")
    tune.add_argument(
        "--brief",
        choices=BRIEFS,
        action="append",
        help="brief(s) for files that carry none (repeatable); a file's own brief wins",
    )
    tune.add_argument("--out", type=Path, default=None, help="style.yaml path (default: packaged)")
    validate = sub.add_parser(
        "validate", help="brief.yaml -> exit code; a benchmark dir -> predicted vs published"
    )
    validate.add_argument("brief", type=Path)
    add_controls_parser(sub)
    add_plan_parser(sub)
    add_team_parsers(sub)
    _physics_parsers(sub)
    _search_parsers(sub)
    _deliver_parsers(sub)
    return parser


def _physics_parsers(sub: argparse._SubParsersAction) -> None:
    """derive, check and tunnel sub-commands (P1: check takes a design dir and --mass-basis)."""
    derive = sub.add_parser("derive", help="brief.yaml -> requirements.json")
    derive.add_argument("brief", type=Path)
    derive.add_argument(
        "--out", type=Path, default=None, help="default: requirements.json beside it"
    )
    check = sub.add_parser(
        "check",
        help="design.yaml (+ brief.yaml, requirements.json) or a design dir -> check.json",
    )
    check.add_argument("design", type=Path)
    check.add_argument("--tier", type=int, choices=(1, 2), default=2, help="aero fidelity tier")
    check.add_argument(
        "--mass-basis",
        choices=MASS_BASES,
        default=BASIS_BASELINE,
        help="judge at the derived MTOW (baseline) or the design's own component mass (own)",
    )
    check.add_argument(
        "--finalist", default=None, help="design dir: the finalist to check (default: the pick)"
    )
    tunnel = sub.add_parser(
        "tunnel", help="design dir -> tunnel/<finalist>.json (virtual wind tunnel, P4)"
    )
    tunnel.add_argument("folder", type=Path)
    tunnel.add_argument(
        "--finalist", default=None, help="the finalist to put in the tunnel (default: the pick)"
    )


def _deliver_parsers(sub: argparse._SubParsersAction) -> None:
    """build, render and report sub-commands (SPEC §11, §12)."""
    build = sub.add_parser("build", help="design dir -> parts/*.step, assembly.step, assembly.glb")
    build.add_argument("folder", type=Path)
    build.add_argument("--full", action="store_true", help="add internals (SPEC §10)")
    preview = "preview one verified finalist in finalists/<id>/ (no adopt)"
    build.add_argument("--finalist", default=None, help=preview)
    render = sub.add_parser("render", help="design dir -> views/{iso,top,front,side}.png")
    render.add_argument("folder", type=Path)
    render.add_argument("--finalist", default=None, help="render finalists/<id>/ instead")
    report = sub.add_parser("report", help="design dir -> report.md, viewer.html, wind_tunnel.html")
    report.add_argument("folder", type=Path)
    report.add_argument("--history", type=Path, default=DEFAULT_HISTORY)


def _search_parsers(sub: argparse._SubParsersAction) -> None:
    """search, verify and demo sub-commands (SPEC §12)."""
    workers = int(number("search_workers"))
    search = sub.add_parser("search", help="design dir -> finalists.json")
    search.add_argument("folder", type=Path, help="dir with brief.yaml + requirements.json")
    search.add_argument("--seed", type=int, default=None, help="default: brief seed, else fresh")
    search.add_argument(
        "--randomness", type=float, default=None, help="0 safe .. 1 wild; overrides the brief"
    )
    search.add_argument("--budget", type=int, default=None, help="default: the brief, else 1,500")
    search.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    search.add_argument("--workers", type=int, default=workers)
    refine = sub.add_parser(
        "refine", help="design dir -> refined.json (finalists repaired at their own mass)"
    )
    refine.add_argument("folder", type=Path)
    refine.add_argument("--workers", type=int, default=workers)
    refine.add_argument("--evaluations", type=int, default=None, help="per finalist (default: 50)")
    refine.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    for timed in (search, refine):
        timed.add_argument(
            "--minutes",
            type=float,
            default=None,
            help="time for the whole run: lowers refine, then the search (give the same to both)",
        )
    verify = sub.add_parser("verify", help="design dir -> check.json per finalist")
    verify.add_argument("folder", type=Path)
    verify.add_argument("--history", type=Path, default=DEFAULT_HISTORY)
    verify.add_argument("--workers", type=int, default=workers)
    demo = sub.add_parser("demo", help="brief.yaml -> gallery of N search winners")
    demo.add_argument("brief", type=Path)
    demo.add_argument("--runs", type=int, required=True)
    demo.add_argument("--out", type=Path, default=None, help="default: demo/ beside the brief")
    demo.add_argument("--budget", type=int, default=int(number("search_budget")))
    demo.add_argument("--seed", type=int, default=0, help="run i uses seed + i")
    demo.add_argument(
        "--randomness", type=float, default=None, help="0 safe .. 1 wild; overrides the brief"
    )
    demo.add_argument("--workers", type=int, default=workers)


def _run(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    """Dispatch one parsed command to (summary, exit code); heavy modules load only here."""
    if args.cmd in BRIEF_COMMANDS:
        return brief_run(args)
    if args.cmd in TEAM_COMMANDS:
        return team_run(args)
    if args.cmd == "derive":
        from aeroforge.physics_cli import derive_cmd

        return derive_cmd(args.brief, args.out)
    if args.cmd == "check":
        from aeroforge.physics_cli import check_cmd

        return check_cmd(args.design, args.tier, args.mass_basis, args.finalist)
    if args.cmd == "tunnel":
        from aeroforge.tunnel_cli import tunnel_cmd

        return tunnel_cmd(args.folder, args.finalist)
    if args.cmd in ("search", "refine", "verify", "demo"):
        return _search_run(args)
    if args.cmd in ("build", "render", "report"):
        return _deliver_run(args)
    return _gallery_run(args)


def _deliver_run(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    """Dispatch build, render and report (CAD and render modules load here)."""
    from aeroforge.deliver_cli import build_cmd, render_cmd, report_cmd

    if args.cmd == "build":
        return build_cmd(args.folder, args.full, args.finalist)
    if args.cmd == "render":
        return render_cmd(args.folder, args.finalist)
    return report_cmd(args.folder, args.history)


def _gallery_run(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    """Dispatch gallery and tune-style."""
    from aeroforge.gallery_cli import gallery_cmd, tune_cmd
    from aeroforge.tune import TuneError

    if args.cmd == "gallery":
        if args.n < 1:
            raise InputError("--n must be >= 1")
        pins = dict(p.split("=", 1) for p in args.pin)
        if args.body_style is not None:
            pins["body_style"] = args.body_style
        return gallery_cmd(args.n, args.seed, args.out, args.brief, args.top_by_style, pins), 0
    out = args.out or Path(str(files("aeroforge.data").joinpath("style.yaml")))
    try:
        return tune_cmd(args.marks, args.brief, out), 0
    except TuneError as exc:
        raise InputError(str(exc)) from exc


def _search_run(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    """Dispatch search, verify and demo; counts must be positive."""
    from aeroforge.demo_cli import demo_cmd
    from aeroforge.refine_cli import refine_cmd
    from aeroforge.search_cli import search_cmd, verify_cmd
    from aeroforge.time_split import numbers_for_one, with_evaluations

    budget, limit = getattr(args, "budget", 1), getattr(args, "evaluations", None)
    if getattr(args, "minutes", None) is not None:
        if budget not in (None, 1) or limit is not None:
            raise InputError("--minutes works out the budget and evaluations: give one or other")
        one = numbers_for_one(args.folder, args.minutes, args.history.parent)
        args.budget, limit = one.budget, one.evaluations
        budget = args.budget
    if limit is not None and limit < 1:
        raise InputError("--evaluations must be >= 1")
    if args.workers < 1 or (budget is not None and budget < 1) or getattr(args, "runs", 1) < 1:
        raise InputError("--workers, --budget and --runs must be >= 1")
    if args.cmd == "search":
        summary = search_cmd(
            args.folder, args.seed, args.budget, args.history, args.workers, args.randomness
        )
    elif args.cmd == "refine":
        summary = refine_cmd(args.folder, args.workers, with_evaluations(limit))
        summary |= {"evaluations_per_finalist": limit} if limit is not None else {}
    elif args.cmd == "verify":
        summary = verify_cmd(args.folder, args.history, args.workers)
    else:
        out = args.out or args.brief.parent / "demo"
        summary = demo_cmd(
            args.brief, args.runs, out, args.budget, args.seed, args.workers, args.randomness
        )
    return summary, 0


def _migrate(args: argparse.Namespace) -> list:
    """Stale history (and, in the home folder, marks) moved to dated copies before a command
    reads them; `demo` writes its own fresh history."""
    history = getattr(args, "history", None)
    if args.cmd not in HISTORY_COMMANDS or history is None:
        return []
    day = date.today()
    moved = migrate_history(history, day)
    return moved + (migrate_marks(history.parent, day) if history.parent == HOME_DIR else [])


def _time_stage(args: argparse.Namespace, summary: dict[str, object], wall_s: float) -> None:
    """Record a pipeline command's wall time in D/timings.json (P7); `report` also copies the
    run's stages beside the history, for the next run's estimate."""
    if args.cmd not in TIMED_COMMANDS:
        return
    finalist = getattr(args, "finalist", None)
    extra: dict[str, object] = {"finalist": finalist} if finalist else {}
    if args.cmd == "search":
        extra["budget"] = summary.get("budget_used")
    if summary.get("evaluations_per_finalist"):
        from aeroforge.time_split import full_evaluations

        extra["share"] = round(
            int(str(summary["evaluations_per_finalist"])) / full_evaluations(), 3
        )
    if "cpu_share" in summary:
        extra["cpu_share"] = summary["cpu_share"]
    record(args.folder, stage_of(args.cmd, getattr(args, "full", False), finalist), wall_s, **extra)
    if args.cmd == "report":
        append_history(args.history.parent, args.folder)


def _failure(cmd: str, exc: BaseException, code: int) -> int:
    """Print a failure as JSON (raw error, one-line message, suggested fix) and return its code."""
    plain = explain(exc)
    print(json.dumps({"cmd": cmd, "error": str(exc), "message": plain.message, "fix": plain.fix}))
    return code


def main(argv: list[str] | None = None) -> int:
    """Run one command; exit code 0 ok, 1 failed, 2 bad input, 3 environment."""
    args = _parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr)
    try:
        moved = _migrate(args)
        with threadpool_limits(limits=int(number("blas_threads")), user_api="blas"):
            start = time.perf_counter()
            summary, code = _run(args)
            _time_stage(args, summary, time.perf_counter() - start)
    except InputError as exc:
        return _failure(args.cmd, exc, EXIT_BAD_INPUT)
    except ImportError as exc:
        return _failure(args.cmd, exc, EXIT_ENVIRONMENT)
    except FileNotFoundError as exc:
        return _failure(args.cmd, exc, EXIT_BAD_INPUT)
    except COMPUTE_ERRORS as exc:
        return _failure(args.cmd, exc, EXIT_FAILED)
    if moved:
        summary["migrated"] = [asdict(m) for m in moved]
    print(json.dumps(summary, indent=1))
    return code
