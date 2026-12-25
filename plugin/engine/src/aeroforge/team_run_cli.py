"""`team-run`, `team-pick` and `team-finish` (plan 4 T3): the commands around the work process."""

import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from aeroforge.constants import number
from aeroforge.paths import TEAM_FILE
from aeroforge.refine_search import CANNOT_REPAIR, PARTIAL
from aeroforge.team import Team, TeamError, load_team
from aeroforge.team_brief import type_brief
from aeroforge.team_state import LOG_FILE, State, is_running, read_state
from aeroforge.team_work import DONE, brief_key
from aeroforge.time_split import Numbers, split
from aeroforge.wishes import told

Summary = dict[str, object]
POLL_S = 1.0
AS_USUAL = Numbers()


def team_at(folder: Path) -> Team:
    """The team of a folder; TeamError with the fix when it has none."""
    if not (folder / TEAM_FILE).is_file():
        raise TeamError(f"{folder} has no {TEAM_FILE}", f"write {TEAM_FILE} there first")
    return load_team(folder / TEAM_FILE)


def _known(team: Team, name: str) -> str:
    if name not in team.types:
        raise TeamError(f"{name!r} is not a type of this team", f"use {', '.join(team.types)}")
    return name


def _to_do(team: Team, folder: Path, only: str | None) -> list[str]:
    """The types a run would work on: `only`, those not done, and those whose brief changed."""
    entries = read_state(folder)["types"]

    def finished(name: str) -> bool:
        entry = entries.get(name, {})
        same = entry.get("key") == brief_key(type_brief(team, folder, name)[0])
        return same and entry.get("status") == DONE

    return [n for n in team.order() if n == only or not finished(n)]


def _numbers(
    team: Team, folder: Path, names: list[str], minutes: float | None, history: Path
) -> dict[str, Numbers]:
    """The numbers of each type to design; empty without --minutes (everything as usual)."""
    from aeroforge.resolve import resolve_controls

    if minutes is None or not names:
        return {}
    budgets = [int(resolve_controls(type_brief(team, folder, n)[0]).knobs.budget) for n in names]
    return dict(zip(names, split(minutes, budgets, history.parent), strict=True))


def _start(folder: Path, args: list[str]) -> subprocess.Popen:
    """The work process, on its own: it lives on when the command that started it is stopped."""
    command = [sys.executable, "-m", "aeroforge", "team-work", str(folder.resolve()), *args]
    with (folder / LOG_FILE).open("ab") as out:
        kwargs = {"stdin": subprocess.DEVNULL, "stdout": out, "stderr": out}
        if sys.platform != "win32":
            return subprocess.Popen(command, start_new_session=True, **kwargs)
        quiet = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:  # out of the caller's job object, which may end every process in it
            return subprocess.Popen(
                command, creationflags=quiet | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kwargs
            )
        except OSError:  # the job does not allow it
            return subprocess.Popen(command, creationflags=quiet, **kwargs)


def _wait(folder: Path, mine: subprocess.Popen | None, limit_s: float) -> bool:
    """Wait until nobody works on the team any more; False when the time ran out first."""
    end = time.monotonic() + limit_s
    while (mine is not None and mine.poll() is None) or is_running(folder):
        if time.monotonic() >= end:
            return False
        time.sleep(POLL_S)
    return True


def type_line(folder: Path, name: str, entry: dict) -> str:
    """One line on a type: its pick, weight and checks, or why there is none."""
    status = entry.get("status", "not started")
    if status != DONE:
        stage = ", ".join(entry.get("stages", {})) or "nothing"
        why = f": {entry['message']}" if entry.get("message") else ""
        return f"{status}{why} (finished: {stage})"
    v = json.loads((folder / name / "verified.json").read_text(encoding="utf-8"))
    pick = entry.get("pick")
    row = next((r for r in v["finalists"] if r["id"] == pick), {"failed": [], "refine": None})
    path = folder / name / "finalists" / str(pick) / "check.json"
    weight = ""
    if path.is_file():
        checks = json.loads(path.read_text(encoding="utf-8")).get("checks", [])
        kg = next((c["detail"]["component_sum_kg"] for c in checks if c["id"] == "mass"), None)
        weight = f", {kg:.2f} kg" if kg else ""
    verdict = v["pick_note"] or (
        f"passes; fails only {', '.join(row['failed'])}" if row["failed"] else "passes every check"
    )
    lacks = told(row, v["finalists"])
    verdict += f" {lacks}" if lacks else ""
    shown = " ".join(entry.get("shown", [])) or "none"
    how = row["refine"] or "not refined"
    if how in (PARTIAL, CANNOT_REPAIR) and not row["failed"]:
        how = "passes with bought parts"
    return f"{pick} ({how}{weight}), {verdict} Built to show: {shown}."


def summary(folder: Path, team: Team, status: str) -> Summary:
    """The result of a run: one line per type, at most 40 lines in all."""
    state = read_state(folder)
    run, entries = state["run"], state["types"]
    used = {n: e["numbers"] for n, e in entries.items() if any((e.get("numbers") or {}).values())}
    end = run.get("ended") or time.time()
    out: Summary = {
        "cmd": "team-run",
        "team": folder.resolve().name,
        "status": status,
        "minutes": round((end - run["started"]) / 60, 1) if run.get("started") else 0,
        "types": {n: type_line(folder, n, entries.get(n, {})) for n in team.order()},
    }
    if used:
        out["numbers"] = {
            n: ", ".join(f"--{k} {v}" for k, v in u.items() if v is not None)
            for n, u in used.items()
        }
    return out


def _result(folder: Path, team: Team) -> tuple[Summary, int]:
    """The summary of an ended run, noted as given."""
    state = State(folder)
    state.change(lambda d: d["run"].update(told=True))
    good = all(state.type(n).get("status") == DONE for n in team.types)
    return summary(folder, team, DONE), 0 if good else 1


def team_run_cmd(
    folder: Path,
    minutes: float | None,
    only: str | None,
    history: Path,
    workers: int,
    given: Numbers = AS_USUAL,
) -> tuple[Summary, int]:
    """`team-run T`: design every type that is not finished, or wait for the process that does.
    `given`: the search budget and refine evaluations to use for every type (to repeat a run)."""
    team = team_at(folder)
    if only is not None:
        _known(team, only)
    asked_at, run = time.time(), read_state(folder)["run"]
    mine = None
    if is_running(folder):
        if run and not run.get("ended") and run.get("only") != only:
            what = f"--only {run['only']}" if run.get("only") else "the whole team"
            raise TeamError(f"another run ({what}) is still going", "wait for it, then try again")
    elif only is not None and run.get("only") == only and run.get("ended") and not run.get("told"):
        return _result(folder, team)  # it ended while nobody waited: do not design it twice
    else:
        names = _to_do(team, folder, only)  # also refuses a brief that cannot be used
        if not names:
            return _result(folder, team)
        numbers = _numbers(team, folder, names, minutes, history)
        if given != AS_USUAL:
            numbers = dict.fromkeys(names, given)
        plan = json.dumps({n: asdict(u) for n, u in numbers.items()})
        args = ["--numbers", plan, "--history", str(history.resolve()), "--workers", str(workers)]
        args += ["--asked", repr(asked_at), *(["--only", only] if only else [])]
        mine = _start(folder, args)
    if not _wait(folder, mine, number("team_wait_min") * 60.0):
        out = summary(folder, team, "still_running")
        return out | {"next": "run the same command again: it goes on waiting"}, 0
    if not read_state(folder)["run"].get("ended"):
        out = summary(folder, team, "stopped")
        fix = "run the same command again: it carries on after the last finished stage"
        return out | {"message": f"the work ended early (see {folder / LOG_FILE})", "fix": fix}, 1
    return _result(folder, team)


def team_pick_cmd(folder: Path, choices: list[str]) -> tuple[Summary, int]:
    """`team-pick T mini=f03`: another finalist of the same run; the other types stay."""
    team = team_at(folder)
    if is_running(folder):
        raise TeamError("the team is still being designed", "wait for team-run to end")
    state = State(folder)
    for choice in choices:
        name, _, fid = choice.partition("=")
        entry = state.data["types"].get(_known(team, name), {})
        if entry.get("status") != DONE:
            raise TeamError(f"{name} has no finished design yet", "run team-run first")
        v = json.loads((folder / name / "verified.json").read_text(encoding="utf-8"))
        ids = [r["id"] for r in v["finalists"]]
        if fid not in ids:
            raise TeamError(f"{name} has no finalist {fid!r}", f"use one of {', '.join(ids)}")
        state.update(name, pick=fid, picked_by="user")
    again = "team-finish makes the pages of the changed types again"
    return summary(folder, team, DONE) | {"cmd": "team-pick", "next": again}, 0
