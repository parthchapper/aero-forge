"""Stage timings of a `/forge new` run (P7).

Every heavy command records its wall time in `D/timings.json`; the critic, which runs outside the
engine, is timed from the last render to `check-critique`. `report` copies the run's stages into
the per-user `timings.jsonl` beside the design history, and `plan` estimates the next run from the
newest recorded run (else from the assumed stage times in constants.yaml)."""

import json
import time
from pathlib import Path

from aeroforge.constants import number
from aeroforge.paths import design_id

TIMINGS_FILE = "timings.json"
HISTORY_TIMINGS = "timings.jsonl"
CRITIC = "critic"
# the stages of `/forge new` in run order, with how many times each runs by default
PIPELINE = (
    ("search", 1),
    ("refine", 1),
    ("verify", 1),
    ("tunnel", 3),
    ("build", 3),
    ("render", 3),
    (CRITIC, 1),
    ("build_full", 1),
    ("render_full", 1),
    ("report", 1),
)


def stage_of(cmd: str, full: bool = False, finalist: str | None = None) -> str:
    """The stage name of a command: the adopted pick's build and render are their own stages."""
    if cmd in ("build", "render") and (full or (cmd == "render" and finalist is None)):
        return f"{cmd}_full"
    return cmd


def read_timings(folder: Path) -> list[dict]:
    """The recorded stages of a design dir ([] when none)."""
    path = folder / TIMINGS_FILE
    if not path.is_file():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return []
    return rows if isinstance(rows, list) else []


def record(folder: Path, stage: str, wall_s: float, **extra: object) -> None:
    """Append one stage's wall time (and its end time) to D/timings.json."""
    if not folder.is_dir():
        return
    rows = read_timings(folder)
    rows.append({"stage": stage, "wall_s": round(wall_s, 1), "end": round(time.time(), 1), **extra})
    (folder / TIMINGS_FILE).write_text(json.dumps(rows, indent=1), encoding="utf-8")


def record_critic(folder: Path) -> float | None:
    """The critic's time: from the end of the last finalist render to now (None without one)."""
    renders = [r for r in read_timings(folder) if r.get("stage") == "render"]
    if not renders:
        return None
    wall = max(0.0, time.time() - float(renders[-1]["end"]))
    kept = [r for r in read_timings(folder) if r.get("stage") != CRITIC]  # a re-run replaces
    (folder / TIMINGS_FILE).write_text(json.dumps(kept, indent=1), encoding="utf-8")
    record(folder, CRITIC, wall)
    return wall


def totals(rows: list[dict]) -> dict[str, float]:
    """Wall seconds per stage (repeats summed), in pipeline order, then any other stage."""
    out: dict[str, float] = {}
    for r in rows:
        out[r["stage"]] = out.get(r["stage"], 0.0) + float(r["wall_s"])
    rank = {s: i for i, (s, _) in enumerate(PIPELINE)}
    return {k: round(out[k], 1) for k in sorted(out, key=lambda s: (rank.get(s, len(rank)), s))}


def budget_of(rows: list[dict]) -> int | None:
    """The search budget the run used, when its search recorded it."""
    used = [r.get("budget") for r in rows if r.get("stage") == "search" and r.get("budget")]
    return int(used[-1]) if used else None


def append_history(history_dir: Path, folder: Path) -> None:
    """Copy a finished run's stage totals into timings.jsonl beside the history (the estimate's
    source for the next run on this machine)."""
    rows = read_timings(folder)
    if not rows or not history_dir.is_dir():
        return
    line = {"design": design_id(folder), "budget": budget_of(rows), "stages": totals(rows)}
    shares = [r["share"] for r in rows if r.get("stage") == "refine" and r.get("share")]
    if shares:  # refine ran with fewer evaluations (--minutes)
        line["refine_share"] = shares[-1]
    with (history_dir / HISTORY_TIMINGS).open("a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")


def last_run(history_dir: Path) -> dict | None:
    """The newest recorded run with a search budget, None when there is none."""
    path = history_dir / HISTORY_TIMINGS
    if not path.is_file():
        return None
    for raw in reversed(path.read_text(encoding="utf-8").splitlines()):
        try:
            run = json.loads(raw)
        except ValueError:
            continue
        if run.get("budget") and run.get("stages", {}).get("search"):
            return run
    return None


def _assumed_s(stage: str) -> float:
    """The assumed seconds of one run of a stage (constants.yaml `time_<stage>_s`)."""
    return number(f"time_{stage}_s")


def stage_seconds(history_dir: Path) -> tuple[float, dict[str, float], str]:
    """(search seconds per evaluation, seconds of every other stage, where they come from): the
    newest recorded run on this machine, else assumed. Refine is given at its full evaluations."""
    run = last_run(history_dir)
    if not run:
        rest = {s: _assumed_s(s) * n for s, n in PIPELINE if s != "search"}
        source = "assumed (constants.yaml time_*; no run recorded on this machine yet)"
        return number("time_search_s_per_eval"), rest, source
    stages = run["stages"]
    rest = {s: float(stages.get(s, _assumed_s(s) * n)) for s, n in PIPELINE if s != "search"}
    rest["refine"] /= float(run.get("refine_share") or 1.0)
    source = f"measured on this machine ({run['design']}, budget {run['budget']})"
    return stages["search"] / run["budget"], rest, source


def estimate(budget: int, history_dir: Path) -> dict[str, object]:
    """Expected wall time of `/forge new` at a budget: search scales with the budget, every other
    stage is taken as is; from the newest recorded run on this machine, else assumed."""
    per_eval, rest, source = stage_seconds(history_dir)
    stages = {"search": per_eval * budget, **rest}
    target = number("run_target_min") * 60
    fits = max(0.0, target - sum(rest.values())) / per_eval
    return {
        "budget": budget,
        "stages_min": {k: round(v / 60, 1) for k, v in stages.items()},
        "total_min": round(sum(stages.values()) / 60, 1),
        "source": source,
        "budget_for_target": int(fits),
        "target_min": number("run_target_min"),
    }
