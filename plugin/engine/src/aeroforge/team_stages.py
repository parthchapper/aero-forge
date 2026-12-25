"""The stages of one type in `team-run` (plan 4 T3): the same functions the single-drone commands
call, on a worker pool that the whole team shares, so the files come out the same."""

import json
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aeroforge.paths import TEAM_FILE
from aeroforge.team import Team
from aeroforge.team_state import State
from aeroforge.time_split import Numbers
from aeroforge.timings import record
from aeroforge.workers import WorkerPool

OLDER = "older"  # where the files of a type's earlier runs go
KEPT = ("brief.yaml", "brief.yours.yaml", OLDER)
# what a carrier makes again for another mini
REPEATED = ("mini.json", "verified.json", "tunnel", "report.md", "docked.md", "docked.html")


class NotFeasibleError(RuntimeError):
    """The type's brief cannot be met; the message says why and what to change."""


@dataclass(frozen=True)
class Job:
    """One type of a running team."""

    name: str
    folder: Path
    pool: WorkerPool
    state: State
    history: Path
    team: Team | None = None  # for a carrier, which follows its mini

    @property
    def numbers(self) -> Numbers:
        """What this type's run may spend (kept in the state, so a restart uses the same)."""
        return Numbers(**self.state.type(self.name).get("numbers", {}))


def derive_stage(job: Job) -> None:
    """requirements.json, or NotFeasibleError with derive's own message and fix."""
    from aeroforge.physics_cli import derive_cmd

    summary, code = job.pool.submit(derive_cmd, job.folder / "brief.yaml", None).result()
    if code != 0:
        raise NotFeasibleError(f"{summary['message']} Try: {summary['fix']}")


def search_stage(job: Job) -> None:
    """finalists.json, as `search` writes it for the same seed and budget."""
    from aeroforge.resolve import resolve_controls
    from aeroforge.search_cli import effective_randomness, load_folder, resolve_seed, run_search

    b, _ = load_folder(job.folder)
    seed = resolve_seed(job.state.type(job.name).get("seed"), b)
    job.state.update(job.name, seed=seed)  # a restart searches the same way
    rc = resolve_controls(b, None, job.numbers.budget)
    r = effective_randomness(b, None)
    start = time.perf_counter()
    payload, _ = run_search(job.pool, job.folder, seed, rc.knobs.budget, job.history, r, rc)
    wall = time.perf_counter() - start
    record(job.folder, "search", wall, budget=payload["budget_used"])


def refine_stage(job: Job) -> None:
    """refined.json, as `refine` writes it."""
    from aeroforge.refine_cli import run_refine

    _, wall = run_refine(job.folder, job.pool.workers, job.numbers.limits(), job.pool)
    share = {} if job.numbers.evaluations is None else {"share": round(job.numbers.share, 3)}
    record(job.folder, "refine", wall, **share)


def verify_stage(job: Job) -> None:
    """verified.json, and the first choice as the pick until the critic or the user changes it."""
    from aeroforge.search_cli import run_verify

    start = time.perf_counter()
    asked = job.team.own_propellers(job.name) if job.team is not None else None
    payload, _ = run_verify(job.pool, job.folder, job.history, asked)
    record(job.folder, "verify", time.perf_counter() - start)
    job.state.update(job.name, no_cad=[])  # its finalists may be other ones now
    before = job.state.type(job.name).get("pick")  # of a carrier that gets another mini
    if before is None:
        first = next(iter(payload["critic_ids"] or payload["order"]), None)  # type: ignore[call-overload]
        job.state.update(job.name, pick=first, picked_by="verify")


def show_finalist(folder: Path, fid: str) -> tuple[bool, dict[str, float]]:
    """A pool task: tunnel, build and render one finalist; (built, seconds by stage). A tunnel
    that fails is no reason to stop, as in the single-drone run."""
    from aeroforge.deliver_cli import preview_cmd, render_cmd
    from aeroforge.tunnel_cli import tunnel_or_none

    walls: dict[str, float] = {}

    def timed(stage: str, call: Callable[[], object]) -> object:
        start = time.perf_counter()
        out = call()
        walls[stage] = time.perf_counter() - start
        return out

    timed("tunnel", lambda: tunnel_or_none(folder, fid))
    built = timed("build", lambda: preview_cmd(folder, fid))[1] == 0  # type: ignore[index]
    if built:
        timed("render", lambda: render_cmd(folder, fid))
    return built, walls


def show_stage(job: Job) -> None:
    """The finalists to show the critic, tunnelled, built and rendered side by side. One whose CAD
    fails gives its place to the next of `preferred`, a repaired one while any is left."""
    from aeroforge.refine_search import REPAIRED_STATUSES

    v = json.loads((job.folder / "verified.json").read_text(encoding="utf-8"))
    status = {r["id"]: r["refine"] for r in v["finalists"]}
    want = list(v["critic_ids"])
    spare = [i for i in v["preferred"] if i not in want]
    spare.sort(key=lambda i: status.get(i) not in REPAIRED_STATUSES)
    shown: list[str] = []
    count, trying = len(want), want
    while trying:
        tasks = {f: job.pool.submit(show_finalist, job.folder, f) for f in trying}
        for fid, task in tasks.items():
            built, walls = task.result()
            shown += [fid] if built else []
            for stage, wall in walls.items():
                record(job.folder, stage, wall, finalist=fid)
        short = count - len(shown)
        trying, spare = spare[:short], spare[short:]
    job.state.update(job.name, shown=shown)
    entry = job.state.type(job.name)
    pick = entry.get("pick")
    chosen = (job.folder / "genome.json").is_file() or entry.get("picked_by") == "user"
    if shown and pick not in shown and not chosen:
        job.state.update(job.name, pick=shown[0])


def mini_stage(job: Job) -> None:
    """For a carrier: keep the finished mini it holds in mini.json. When that is another one than
    before, a carrier that was finished repeats only what depends on it (its spar, the docking
    checks, the pages); its search and its finalists stay."""
    load = job.team.carried(job.name) if job.team else None
    if load is None:
        return
    from aeroforge.mini_file import carried, measure, stamp, write_mini

    mini = load[0]
    home, fid = job.folder.parent / mini, job.state.type(mini).get("pick")
    if fid is None:
        raise NotFeasibleError(f"its mini {mini} has no finished design. Try: solve that first")
    now = stamp(job.team, job.name, home / "finalists" / fid)  # type: ignore[arg-type]
    entry = job.state.type(job.name)
    if entry.get("mini") == now:
        return
    c = carried(job.team, job.name, mini, job.pool.submit(measure, home, fid).result())  # type: ignore[arg-type]
    if "verify" in entry["stages"]:
        put_aside(job.folder, REPEATED)
        kept = {k: v for k, v in entry["stages"].items() if k not in ("verify", "show")}
        job.state.update(job.name, stages=kept, finished=None)
    write_mini(job.folder, c)
    job.state.update(job.name, mini=now)


STAGES: dict[str, Callable[[Job], None]] = {
    "mini": mini_stage,  # always looked at again; the others run once
    "derive": derive_stage,
    "search": search_stage,
    "refine": refine_stage,
    "verify": verify_stage,
    "show": show_stage,
}


def put_aside(folder: Path, names: tuple[str, ...] | None = None) -> None:
    """Move the files of a type's earlier run (or only the named ones) to older/<n>/, so nothing
    old mixes with the new run and nothing is lost."""
    old = [p for p in folder.iterdir() if p.name not in KEPT and p.name != TEAM_FILE]
    old = old if names is None else [p for p in old if p.name in names]
    if not old:
        return
    k = 1 + sum(1 for _ in (folder / OLDER).glob("*")) if (folder / OLDER).is_dir() else 1
    target = folder / OLDER / str(k)
    target.mkdir(parents=True)
    for p in old:
        shutil.move(str(p), str(target / p.name))
