"""`team-finish T` (plan 4 T3): the full build, renders and report of every type's pick."""

import time
from pathlib import Path

from aeroforge.critique import CritiqueError, load_critique
from aeroforge.team import Team, TeamError
from aeroforge.team_page import TEAM_PAGE
from aeroforge.team_parts import (
    PARTS_CSV,
    Drone,
    module_table,
    read_drone,
    size_joints,
    write_shopping,
)
from aeroforge.team_report import REPORT, Fact, read_fact, timeline, write_report
from aeroforge.team_run_cli import Summary, team_at, type_line
from aeroforge.team_size import flyer, sized
from aeroforge.team_stages import STAGES, Job
from aeroforge.team_state import RunLock, State
from aeroforge.team_swap import Swap, pairs, swap
from aeroforge.team_work import DONE
from aeroforge.timings import append_history, record
from aeroforge.workers import WorkerPool, worker_pool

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


def follow(job: Job) -> None:
    """A carrier whose mini is another one now (the critic or the user chose it) checks its
    finalists with that mini before anything is built. Its own pick stays."""
    STAGES["mini"](job)
    if "verify" in job.state.type(job.name)["stages"]:
        return  # the same mini as before
    for stage in ("verify", "show"):
        start = time.perf_counter()
        STAGES[stage](job)
        job.state.finish(job.name, stage, time.perf_counter() - start)


def give_parts(job: Job, fid: str, used: list[str]) -> None:
    """Plan 4 T6: the pick of a type gets parts that can be bought, if its brief asks for them;
    the names go to `used`, for the types after it."""
    from aeroforge.brief import load_brief
    from aeroforge.parts_files import fit_finalist

    if load_brief(job.folder / "brief.yaml").real_parts != "on":
        return
    before = (job.folder / "finalists" / fid / "design.yaml").read_bytes()
    used += job.pool.submit(fit_finalist, job.folder, fid, tuple(used)).result()
    if (job.folder / "finalists" / fid / "design.yaml").read_bytes() != before:
        job.state.update(job.name, finished=None)


def _parts_lines(folder: Path, copies: dict[str, int], drones: list[Drone]) -> list[str]:
    """The team report's part on modules and parts, and team_parts.csv."""
    if not drones:
        return []
    for x in drones:
        x.copies = copies[x.name]
    buy = write_shopping(folder / PARTS_CSV, drones)
    return ["## Modules", "", *module_table(drones), "", "## Parts to buy", "", *buy]


def take_apart(
    folder: Path, picks: dict[str, str], pool: WorkerPool
) -> tuple[list[Drone], list[str]]:
    """(every pick that comes apart, the types whose modules.yaml is another one now). The picks
    become the designs of their folders first."""
    from aeroforge.deliver_cli import adopt, adopted_requirements

    for name, fid in picks.items():
        adopt(folder / name, fid)
    on = [n for n in picks if adopted_requirements(folder / n).modules is not None]
    drones = [t.result() for t in [pool.submit(read_drone, folder / n) for n in on]]
    return drones, size_joints(folder, drones) if drones else []


def _docked_lines(
    folder: Path, team: Team, ready: list[str], todo: dict[str, str], pool: WorkerPool
) -> dict[str, list[str]]:
    """The docked pages of every finished carrier; a page that fails is a line of the report."""
    from aeroforge.dock_page import WORDS, dock_pages

    out: dict[str, list[str]] = {}
    for name in (n for n in ready if team.carried(n)):
        try:
            if name in todo or not (folder / name / WORDS).is_file():
                pool.submit(dock_pages, folder / name).result()
            out[name] = (folder / name / WORDS).read_text(encoding="utf-8").split("\n")[2:-1]
        except Exception as exc:
            out[name] = [f"no docked page: {type(exc).__name__}: {exc}"]
    return out


def _unchanged(folder: Path, entry: dict, fid: str) -> bool:
    """True when the pages of this pick are already made."""
    return entry.get("finished") == fid and (folder / "report.md").is_file()


def team_report(
    folder: Path,
    team: Team,
    ready: list[str],
    pool: WorkerPool,
    docked: dict[str, list[str]],
    drones: list[Drone],
) -> tuple[str, list[Fact]]:
    """Write team.md and team.html from the finished types; the first line of team.md. A drone
    that cannot be checked is a line of the report, never a stop."""
    from aeroforge.deliver_cli import adopted_requirements
    from aeroforge.team_brief import type_brief

    reqs = {n: adopted_requirements(folder / n) for n in ready}
    speeds = {n: next(p.speed_ms for p in reqs[n].points if p.id == "P3") for n in ready}
    team, sizes = sized(team, folder, speeds)
    tasks = {(a, b): pool.submit(swap, folder / a, folder / b) for a, b in pairs(team, ready)}
    swaps: dict[tuple[str, str], Swap | str] = {}
    for pair, task in tasks.items():
        try:
            swaps[pair] = task.result()
        except Exception as exc:  # the report goes on without this pair
            swaps[pair] = f"{type(exc).__name__}: {exc}"
    apart = [x for x in drones if x.name in ready]
    more = _parts_lines(folder, {n: s.copies for n, s in sizes.items()}, apart)
    facts = [read_fact(team, folder, n, sizes[n]) for n in ready]
    flyers = {n: flyer(type_brief(team, folder, n)[0], speeds[n]) for n in ready}
    times = timeline(team, sizes, flyers, reqs)
    path = write_report(folder, team, sizes, swaps, facts, docked, more, times)
    return path.read_text(encoding="utf-8").split("\n")[0], facts


def team_page(folder: Path, team: Team, facts: list[Fact], note: str, pool: WorkerPool) -> str:
    """team.html; what is wrong with it, or ''. The report stands without it."""
    from aeroforge.team_page import page_data, type_shapes, write_team_page

    try:
        tasks = [pool.submit(type_shapes, folder / f.name) for f in facts]
        rows = [(f, t.result()) for f, t in zip(facts, tasks, strict=True)]
        write_team_page(folder, page_data(folder, team.mission or team.job.words(), note, rows))
    except Exception as exc:
        return f"no team page: {type(exc).__name__}: {exc}"
    return ""


def team_finish_cmd(folder: Path, history: Path, workers: int) -> tuple[Summary, int]:
    """Finish every designed type whose pick has no pages yet. One failing does not stop the
    others. The builds run side by side, the reports in order (they add to the history)."""
    team = team_at(folder)
    lock = RunLock(folder)
    if not lock.take(3.0):
        raise TeamError("the team is still being designed", "wait for team-run to end")
    try:
        state, lines, picks, used = State(folder), {}, {}, []
        with worker_pool(workers) as pool:
            for name in team.order():
                entry = state.type(name)
                if entry.get("status") != DONE:
                    lines[name] = f"skipped: {type_line(folder, name, entry)}"
                    continue
                job = Job(name, folder / name, pool, state, history, team)
                if team.carried(name):
                    try:
                        follow(job)
                    except Exception as exc:  # the other types are finished all the same
                        lines[name] = f"skipped: its mini could not be fitted: {exc}"
                        continue
                    entry = state.type(name)
                fid, by = choose(folder / name, entry)
                if fid is None:
                    lines[name] = "skipped: no finalist could be built"
                    continue
                state.update(name, pick=fid, picked_by=by)
                try:
                    give_parts(job, fid, used)
                except Exception as exc:
                    lines[name] = f"skipped: its parts could not be chosen: {exc}"
                    continue
                picks[name] = fid
            drones, moved = take_apart(folder, picks, pool)
            todo = {n: f for n, f in picks.items() if not _unchanged(folder / n, state.type(n), f)}
            failed = len(lines)
            tasks = {n: pool.submit(build_pick, folder / n, f) for n, f in todo.items()}
            again = [n for n in moved if n not in todo]  # only the joint sizes in their report
            for name in [*tasks, *again]:
                try:
                    wrong = tasks[name].result() if name in tasks else ""
                    pool.submit(report_pick, folder / name, history).result()
                except Exception as exc:  # one type failing does not stop the others
                    wrong = f"{type(exc).__name__}: {exc}"
                if wrong:
                    lines[name], failed = f"problem: {wrong[:300]}", failed + 1
                else:
                    state.update(name, finished=picks[name])
            ready = [n for n in picks if state.type(n).get("finished") == picks[n]]
            docked = _docked_lines(folder, team, ready, todo, pool)
            note, facts = team_report(folder, team, ready, pool, docked, drones)
            page = team_page(folder, team, facts, note, pool) if facts else "no finished type"
        if len(team.types) == 1 and todo:  # a shared pool makes stage times of a team overlap
            append_history(history.parent, folder / next(iter(todo)))
        for name in picks:
            made = f"report, viewer and wind tunnel page in {folder / name}"
            lines.setdefault(name, f"{type_line(folder, name, state.type(name))} {made}")
    finally:
        lock.release()
    order = {n: lines[n] for n in team.order()}
    out = {"cmd": "team-finish", "team": folder.resolve().name, "note": note, "types": order}
    out |= {"report": str(folder / REPORT), "page": page or str(folder / TEAM_PAGE)}
    return out, int(failed > 0)
