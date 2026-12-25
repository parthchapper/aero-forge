"""The process that designs a team (`team-run` starts it and waits; plan 4 T3).

Every type runs in its own thread, all on one worker pool: a type starts its search when the ones
before it have searched and workers have nothing to do. A carrier waits for the minis it carries.
Finished stages are kept in team_state.json, so the same command carries on after a crash."""

import hashlib
import logging
import threading
import time
from dataclasses import asdict
from pathlib import Path

import yaml

from aeroforge.models import Brief
from aeroforge.team import Team, load_team, type_brief
from aeroforge.team_stages import STAGES, Job, NotFeasibleError, put_aside
from aeroforge.team_state import RunLock, State
from aeroforge.time_split import Numbers
from aeroforge.workers import WorkerPool, set_throttling_off, worker_pool

log = logging.getLogger(__name__)
SETTLE_S = 5.0  # for a type to hand in its refine tasks before the next one looks for room
BUSY = 4  # exit code: another process works on this team
DONE, RUNNING, FAILED, NOT_FEASIBLE = "done", "running", "failed", "not feasible"


def brief_key(b: Brief) -> str:
    """What a type's finished stages belong to: the brief it is designed to."""
    return hashlib.sha256(b.model_dump_json().encode()).hexdigest()


def write_brief(folder: Path, b: Brief) -> None:
    """The brief of a type as the team needs it, for every later command. The user's own file stays
    beside it as brief.yours.yaml, and is untouched when the team changes nothing."""
    from aeroforge.brief import load_brief

    path = folder / "brief.yaml"
    if load_brief(path) == b:
        return
    yours = folder / "brief.yours.yaml"
    if not yours.is_file():
        yours.write_bytes(path.read_bytes())
    head = "# written by team-run: your brief (brief.yours.yaml) with the choices of team.yaml\n"
    raw = b.model_dump(mode="json", exclude_unset=True)
    path.write_text(head + yaml.safe_dump(raw, sort_keys=False), encoding="utf-8", newline="\n")


def set_up(
    team: Team, folder: Path, state: State, only: str | None, numbers: dict[str, Numbers]
) -> None:
    """Bring the state in line with the team file: a type whose brief changed, or that `only`
    names, starts again (its old files are put aside); the others keep what they finished."""
    for name in team.order():
        b, _ = type_brief(team, folder, name)
        entry, key = state.type(name), brief_key(b)
        if entry.get("key") != key or name == only:
            if entry.get("key") or (folder / name / "finalists.json").is_file():
                put_aside(folder / name)
            fresh = {"key": key, "stages": {}, "numbers": asdict(numbers.get(name, Numbers()))}
            state.change(lambda d, n=name, f=fresh: d["types"].update({n: f}))
        elif name in numbers and "search" not in entry["stages"] and not entry["numbers"]["budget"]:
            state.update(name, numbers=asdict(numbers[name]))
        write_brief(folder / name, b)


def _run_type(job: Job, needs: list[threading.Event], flags: dict[str, threading.Event]) -> None:
    """Every unfinished stage of one type; a failure is noted and ends this type only."""
    try:
        for event in needs:
            event.wait()
        job.state.update(job.name, status=RUNNING, message="")
        for stage, run in STAGES.items():
            if stage not in job.state.type(job.name)["stages"]:
                start = time.perf_counter()
                run(job)
                job.state.finish(job.name, stage, time.perf_counter() - start)
            if stage in flags:
                flags[stage].set()
        job.state.update(job.name, status=DONE)
    except NotFeasibleError as exc:
        job.state.update(job.name, status=NOT_FEASIBLE, message=str(exc))
    except Exception as exc:  # one type failing does not stop the others
        from aeroforge.plain import explain

        log.exception("%s failed", job.name)
        plain = explain(exc)
        job.state.update(job.name, status=FAILED, message=f"{plain.message} Try: {plain.fix}")
    finally:
        for event in flags.values():
            event.set()


def design(team: Team, folder: Path, state: State, pool: WorkerPool, history: Path) -> None:
    """Design every type. Returns when each is done or has said why not."""
    flags = {n: {s: threading.Event() for s in ("search", "verify")} for n in team.types}
    threads = []
    before: threading.Event | None = None
    for name in team.order():
        if before is not None:
            before.wait()
            pool.wait_for_idle_worker(SETTLE_S)
        load = team.carried(name)
        needs = [flags[load[0]]["verify"]] if load else []
        job = Job(name, folder / name, pool, state, history)
        thread = threading.Thread(target=_run_type, args=(job, needs, flags[name]), name=name)
        thread.start()
        threads.append(thread)
        before = flags[name]["search"]
    for thread in threads:
        thread.join()


def work(
    folder: Path,
    only: str | None,
    numbers: dict[str, Numbers],
    history: Path,
    workers: int,
    asked_at: float,
) -> int:
    """Do the work of one `team-run`; BUSY when another process already does it."""
    lock = RunLock(folder)
    if not lock.take(3.0):
        return BUSY
    try:
        set_throttling_off()
        state = State(folder)
        run = state.data["run"]
        if run.get("ended") and run["ended"] >= asked_at and run.get("only") == only:
            return 0  # the process that held the lock when we were asked has done it
        resumes = bool(run) and not run.get("ended") and run.get("only") == only
        team = load_team(folder / "team.yaml")
        set_up(team, folder, state, None if resumes else only, numbers)
        state.change(
            lambda d: d.update(
                run={"only": only, "started": time.time(), "ended": None, "told": False}
            )
        )
        with worker_pool(workers) as pool:
            design(team, folder, state, pool, history)
        state.change(lambda d: d["run"].update(ended=time.time()))
    finally:
        lock.release()
    return 0
