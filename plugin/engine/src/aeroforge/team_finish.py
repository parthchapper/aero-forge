"""`team-finish T` (plan 4 T3): the full build, renders and report of every type's pick."""

import time
from pathlib import Path

from aeroforge.critique import CritiqueError, load_critique
from aeroforge.team import TeamError
from aeroforge.team_run_cli import Summary, team_at, type_line
from aeroforge.team_state import RunLock, State
from aeroforge.team_work import DONE
from aeroforge.timings import append_history, record
from aeroforge.workers import worker_pool

CRITIQUE = "critique.json"


def choose(folder: Path, entry: dict) -> tuple[str | None, str]:
    """(finalist, who picked it): the user's choice, else the critic's, else verify's."""
    if entry.get("picked_by") != "user" and (folder / CRITIQUE).is_file():
        try:
            return load_critique(folder / CRITIQUE).pick, "critic"
        except CritiqueError as exc:
            raise TeamError(str(exc), "let the visual critic judge this type again") from exc
    return entry.get("pick"), str(entry.get("picked_by"))


def build_pick(folder: Path, fid: str) -> str:
    """A pool task: make finalist fid the type's design, build it in full and draw it. '' or what
    is wrong with it."""
    from aeroforge.deliver_cli import adopt, build_cmd, render_cmd

    adopt(folder, fid)
    start = time.perf_counter()
    out, code = build_cmd(folder, True)
    record(folder, "build_full", time.perf_counter() - start)
    if out.get("built") is False:
        return f"{fid} could not be built: {out['cad_errors']}"
    start = time.perf_counter()
    render_cmd(folder)
    record(folder, "render_full", time.perf_counter() - start)
    if code != 0:
        return f"missing {out['missing']}, not contained {out['not_contained']}"
    return ""


def report_pick(folder: Path, history: Path) -> bool:
    """A pool task: report.md, viewer.html and wind_tunnel.html; True when every check passes."""
    from aeroforge.deliver_cli import report_cmd

    start = time.perf_counter()
    out, _ = report_cmd(folder, history)
    record(folder, "report", time.perf_counter() - start)
    return bool(out["feasible"])


def _unchanged(folder: Path, entry: dict, fid: str) -> bool:
    """True when the pages of this pick are already made."""
    return entry.get("finished") == fid and (folder / "report.md").is_file()


def team_finish_cmd(folder: Path, history: Path, workers: int) -> tuple[Summary, int]:
    """Finish every designed type whose pick has no pages yet. One failing does not stop the
    others. The builds run side by side, the reports in order (they add to the history)."""
    team = team_at(folder)
    lock = RunLock(folder)
    if not lock.take(3.0):
        raise TeamError("the team is still being designed", "wait for team-run to end")
    try:
        state, lines, picks = State(folder), {}, {}
        for name in team.order():
            entry = state.type(name)
            if entry.get("status") != DONE:
                lines[name] = f"skipped: {type_line(folder, name, entry)}"
                continue
            fid, by = choose(folder / name, entry)
            if fid is None:
                lines[name] = "skipped: no finalist could be built"
                continue
            state.update(name, pick=fid, picked_by=by)
            picks[name] = fid
        todo = {n: f for n, f in picks.items() if not _unchanged(folder / n, state.type(n), f)}
        failed = len(lines)
        with worker_pool(workers) as pool:
            tasks = {n: pool.submit(build_pick, folder / n, f) for n, f in todo.items()}
            for name, task in tasks.items():
                try:
                    wrong = task.result()
                    pool.submit(report_pick, folder / name, history).result()
                except Exception as exc:  # one type failing does not stop the others
                    wrong = f"{type(exc).__name__}: {exc}"
                if wrong:
                    lines[name], failed = f"problem: {wrong[:300]}", failed + 1
                else:
                    state.update(name, finished=todo[name])
        if len(team.types) == 1 and todo:  # a shared pool makes stage times of a team overlap
            append_history(history.parent, folder / next(iter(todo)))
        for name in picks:
            page = f"report, viewer and wind tunnel page in {folder / name}"
            lines.setdefault(name, f"{type_line(folder, name, state.type(name))} {page}")
    finally:
        lock.release()
    order = {n: lines[n] for n in team.order()}
    return {"cmd": "team-finish", "team": folder.resolve().name, "types": order}, int(failed > 0)
