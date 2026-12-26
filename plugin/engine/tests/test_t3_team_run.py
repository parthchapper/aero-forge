"""T3 items 3 to 5: one command designs a whole team, inside a time, and can be stopped, repeated
and changed. Most tests put quick stand-ins in place of the stages; the slow one compares the real
files with those of the normal commands."""

import json
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from conftest import use_small_grid

from aeroforge import team_finish, team_run_cli, team_stages, team_work
from aeroforge.team import load_team
from aeroforge.team_run_cli import team_pick_cmd, team_run_cmd
from aeroforge.team_stages import STAGES, Job
from aeroforge.team_state import RunLock, State, is_running, read_state
from aeroforge.time_split import Numbers, TooShortError, full_evaluations, split

TEAMS = Path(__file__).parent / "fixtures" / "teams"
CALLS = "calls.txt"


def _verified(folder: Path) -> None:
    """The least verified.json that a summary reads."""
    rows = [{"id": f, "refine": "refined", "failed": []} for f in ("f00", "f03")]
    payload = {"finalists": rows, "pick_note": "", "preferred": ["f00", "f03"]}
    (folder / "verified.json").write_text(json.dumps(payload), encoding="utf-8")


def fake_stages(pause_s: float = 0.0, fails: str = "") -> dict[str, Callable[[Job], None]]:
    """Stages that note their name in calls.txt and write one file. `fails`: 'type stage'."""

    def make(stage: str) -> Callable[[Job], None]:
        def run(job: Job) -> None:
            with (job.folder.parent / CALLS).open("a", encoding="utf-8") as f:
                f.write(f"{job.name} {stage}\n")
            if stage == "refine":
                time.sleep(pause_s)
            if f"{job.name} {stage}" == fails:
                raise RuntimeError("stand-in failure")
            (job.folder / f"{stage}.txt").write_text(str(time.time_ns()), encoding="utf-8")
            if stage == "search":
                (job.folder / "finalists.json").write_text(str(time.time_ns()), encoding="utf-8")
            if stage == "verify":
                _verified(job.folder)
                job.state.update(job.name, pick="f00", picked_by="verify")
            if stage == "show":
                job.state.update(job.name, shown=["f00", "f03"])

        return run

    return {s: make(s) for s in STAGES}


def _use(monkeypatch: pytest.MonkeyPatch, stages: dict[str, Callable[[Job], None]]) -> None:
    monkeypatch.setattr(team_work, "STAGES", stages)
    monkeypatch.setattr(team_work, "SETTLE_S", 0.0)


def _team(tmp_path: Path, name: str = "one_mini") -> Path:
    return Path(shutil.copytree(TEAMS / name, tmp_path / name))


def _work(folder: Path, only: str | None = None, asked: float | None = None) -> int:
    asked = time.time() if asked is None else asked
    return team_work.work(folder, only, {}, folder.parent / "history.jsonl", 1, asked)


def _calls(folder: Path) -> list[str]:
    path = folder / CALLS
    return path.read_text(encoding="utf-8").split("\n")[:-1] if path.is_file() else []


def _run(folder: Path, only: str | None = None) -> tuple[dict[str, object], int]:
    return team_run_cmd(folder, None, only, folder.parent / "history.jsonl", 1)


def _no_start(*_: object) -> None:
    raise AssertionError("the work was started a second time")


def test_every_stage_runs_once_and_the_mini_is_verified_before_the_carrier_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    _use(monkeypatch, fake_stages())
    assert _work(folder) == 0
    calls = _calls(folder)
    assert sorted(calls) == sorted(f"{t} {s}" for t in ("mini", "carrier") for s in STAGES)
    assert calls.index("mini verify") < calls.index("carrier derive")
    monkeypatch.setattr(team_run_cli, "_start", _no_start)  # nothing is left to do
    out, code = _run(folder)
    assert (out["status"], code) == ("done", 0)
    assert len(json.dumps(out, indent=1).splitlines()) <= 40


def test_one_type_failing_does_not_stop_the_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    _use(monkeypatch, fake_stages(fails="mini refine"))
    _work(folder)
    types = read_state(folder)["types"]
    assert (types["mini"]["status"], types["carrier"]["status"]) == ("failed", "done")
    assert "stand-in failure" in types["mini"]["message"]
    _use(monkeypatch, fake_stages())
    _work(folder)  # the same command again finishes only what is left
    assert _calls(folder).count("mini search") == 1
    assert read_state(folder)["types"]["mini"]["status"] == "done"


def _other_process(folder: Path, pause_s: float) -> subprocess.Popen:
    """A second program that works on the team with stand-in stages; returns once it refines."""
    proc = subprocess.Popen([sys.executable, __file__, str(folder), str(pause_s)])
    end = time.monotonic() + 60.0
    while "mini refine" not in _calls(folder):
        assert time.monotonic() < end and proc.poll() is None
        time.sleep(0.05)
    return proc


def test_stopped_in_refine_it_carries_on_without_redoing_a_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    proc = _other_process(folder, 60.0)
    assert is_running(folder)
    proc.kill()
    proc.wait()
    assert not is_running(folder)  # the lock went with the process
    _use(monkeypatch, fake_stages())
    assert _work(folder) == 0
    calls = _calls(folder)
    assert calls.count("mini derive") == calls.count("mini search") == 1
    assert calls.count("mini refine") == 2  # the stage that was cut off
    assert {t["status"] for t in read_state(folder)["types"].values()} == {"done"}


def test_started_twice_the_second_only_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    proc = _other_process(folder, 2.0)
    monkeypatch.setattr(team_run_cli, "_start", _no_start)
    assert _run(folder)[0]["status"] == "done"
    proc.wait()
    assert len(_calls(folder)) == 2 * len(STAGES)


def test_a_long_wait_ends_with_still_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    proc = _other_process(folder, 60.0)
    monkeypatch.setattr(team_run_cli, "number", lambda _key: 0.0)
    try:
        out, code = _run(folder)
        assert (out["status"], code) == ("still_running", 0)
        with pytest.raises(team_run_cli.TeamError, match="still going"):
            _run(folder, "mini")  # another request is not dropped in silence
    finally:
        proc.kill()
        proc.wait()


def test_work_that_another_process_has_just_done_is_not_repeated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    _use(monkeypatch, fake_stages())
    asked = time.time() - 1.0
    _work(folder, "mini", asked)
    before = _calls(folder)
    _work(folder, "mini", asked)  # asked before the first one ended
    assert _calls(folder) == before
    monkeypatch.setattr(team_run_cli, "_start", _no_start)
    assert _run(folder, "mini")[0]["status"] == "done"  # the result nobody had waited for


def test_a_held_team_refuses_a_second_worker(tmp_path: Path) -> None:
    folder = _team(tmp_path)
    lock = RunLock(folder)
    assert lock.take()
    try:
        assert _work(folder) == team_work.BUSY
    finally:
        lock.release()


def test_only_the_mini_is_designed_again_and_its_old_run_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    _use(monkeypatch, fake_stages())
    _work(folder)
    names = ("finalists.json", "verified.json", "search.txt")
    carrier = {n: (folder / "carrier" / n).read_bytes() for n in names}
    mini = (folder / "mini" / "finalists.json").read_bytes()
    _work(folder, "mini")
    assert {n: (folder / "carrier" / n).read_bytes() for n in names} == carrier
    assert (folder / "mini" / "finalists.json").read_bytes() != mini
    assert (folder / "mini" / "older" / "1" / "finalists.json").read_bytes() == mini
    assert _calls(folder).count("carrier search") == 1


def test_another_pick_changes_only_that_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _team(tmp_path)
    _use(monkeypatch, fake_stages())
    _work(folder)
    before = read_state(folder)["types"]["carrier"]
    out, _ = team_pick_cmd(folder, ["mini=f03"])
    assert str(out["types"]["mini"]).startswith("f03")  # type: ignore[index]
    state = read_state(folder)["types"]
    assert (state["mini"]["pick"], state["mini"]["picked_by"]) == ("f03", "user")
    assert state["carrier"] == before
    for wrong in ("mini=f77", "mini", "nobody=f00"):
        with pytest.raises(team_run_cli.TeamError):
            team_pick_cmd(folder, [wrong])


def test_the_time_lowers_refine_first_then_the_search(tmp_path: Path) -> None:
    budgets, top = [1500, 1500], full_evaluations()
    with pytest.raises(TooShortError) as short:
        split(1.0, budgets, tmp_path)
    least = split(short.value.shortest, budgets, tmp_path)
    assert all(n.evaluations is not None and n.evaluations >= 20 for n in least)
    assert all(n.budget is not None and 500 <= n.budget < 1500 for n in least)
    with pytest.raises(TooShortError):
        split(short.value.shortest - 1, budgets, tmp_path)
    assert split(10_000.0, budgets, tmp_path) == [Numbers(1500, top)] * 2
    seen = [split(float(m), budgets, tmp_path)[0] for m in range(short.value.shortest, 600, 5)]
    for n in seen:
        assert n.budget == 1500 or n.evaluations == 20  # the search only once refine is at 20
    assert [n.evaluations for n in seen] == sorted(n.evaluations or 0 for n in seen)


def test_fewer_evaluations_keep_the_parts_in_proportion() -> None:
    size, shape, cruise = Numbers(evaluations=20).limits().resolved()
    full = Numbers().limits().resolved()
    assert size + shape == 20 and cruise < full[2]
    assert Numbers(evaluations=full_evaluations()).limits().resolved() == full


def _keep_one(path: Path) -> None:
    payload = json.loads((path / "finalists.json").read_text(encoding="utf-8"))
    payload["finalists"] = payload["finalists"][:1]
    text = json.dumps(payload, indent=1)
    (path / "finalists.json").write_text(text, encoding="utf-8", newline="\n")


@pytest.fixture(scope="module")
def worked(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Two types designed side by side on one pool, with the real stages. One finalist of each is
    kept: two took over the 25 minutes a test may have."""

    def search_short(job: Job) -> None:
        job.state.update(job.name, seed=5)
        team_stages.search_stage(job)
        _keep_one(job.folder)

    base = tmp_path_factory.mktemp("worked")
    folder, history = _team(base), base / "history.jsonl"
    stages = {k: v for k, v in STAGES.items() if k != "show"} | {"search": search_short}
    numbers = dict.fromkeys(("mini", "carrier"), Numbers(40, 3))
    with pytest.MonkeyPatch.context() as patch:
        _use(patch, stages)
        use_small_grid(patch)
        assert team_work.work(folder, None, numbers, history, 2, time.time()) == 0
    yield folder


@pytest.mark.slow
@pytest.mark.parametrize("name", ["mini", "carrier"])
def test_a_team_gives_the_same_bytes_as_the_normal_commands(
    name: str, worked: Path, tmp_path: Path, small_grid: None
) -> None:
    """Each type of the team against its own derive, search, refine and verify, same seed."""
    from aeroforge.physics_cli import derive_cmd
    from aeroforge.refine_cli import refine_cmd
    from aeroforge.search_cli import search_cmd, verify_cmd
    from aeroforge.time_split import with_evaluations

    one, history = tmp_path / "alone" / name, tmp_path / "history.jsonl"
    one.mkdir(parents=True)
    shutil.copyfile(worked / name / "brief.yaml", one / "brief.yaml")
    if name == "carrier":  # T5: its battery, spar and checks follow the mini
        shutil.copyfile(worked / name / "mini.json", one / "mini.json")
    assert derive_cmd(one / "brief.yaml", None)[1] == 0
    search_cmd(one, 5, 40, history, 2, None)
    _keep_one(one)
    refine_cmd(one, 2, with_evaluations(3))
    verify_cmd(one, history, 2)
    for file in ("finalists.json", "refined.json"):
        assert (one / file).read_bytes() == (worked / name / file).read_bytes(), file
    alone, team = (json.loads((x / "verified.json").read_bytes()) for x in (one, worked / name))
    for row in (*alone["finalists"], *team["finalists"]):
        row.pop("misses", None)  # only a team asks for a number of propellers
    assert alone == team


def test_a_pick_whose_cad_fails_gives_its_place_to_the_next(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, built = _team(tmp_path, "one_drone"), []
    _use(monkeypatch, fake_stages())
    assert _work(folder) == 0
    name = next(iter(read_state(folder)["types"]))
    rows = json.loads((folder / name / "verified.json").read_text(encoding="utf-8"))
    order = {"critic_ids": ["f00"], "order": ["f00", "f03"]}
    (folder / name / "verified.json").write_text(json.dumps(rows | order), encoding="utf-8")

    class Now:
        """A pool that works at once."""

        def submit(self, call: Callable[..., object], *args: object) -> "Now":
            self.out = call(*args)
            return self

        def result(self) -> object:
            return self.out

    def build(_: Path, fid: str) -> str:
        built.append(fid)
        return f"{fid} {team_finish.NOT_BUILT}: a spar" if fid in bad else ""

    for part, stand_in in {
        "build_pick": build,
        "report_pick": lambda *_: True,
        "give_parts": lambda *_: None,
        "take_apart": lambda *_: ([], []),
    }.items():
        monkeypatch.setattr(team_finish, part, stand_in)
    bad = {"f00"}
    team, state = load_team(folder / "team.yaml"), State(folder)
    once = team_finish._built(folder, team, state, Now(), tmp_path / "h")  # type: ignore[arg-type]
    assert once.again and "a spar" in once.lines[name]
    done = team_finish._built(folder, team, state, Now(), tmp_path / "h")  # type: ignore[arg-type]
    assert not done.again and done.picks == {name: "f03"} and built == ["f00", "f03"]
    assert read_state(folder)["types"][name]["pick"] == "f03" and done.lines == {}
    bad = {"f00", "f03"}
    state.update(name, finished=None)
    assert team_finish._built(folder, team, state, Now(), tmp_path / "h").again  # type: ignore[arg-type]
    last = team_finish._built(folder, team, state, Now(), tmp_path / "h")  # type: ignore[arg-type]
    assert not last.again and last.lines == {name: "skipped: no finalist could be built"}
    assert read_state(folder)["types"][name]["pick"] is None


@pytest.mark.slow
def test_finishing_a_team_makes_the_pages_of_every_pick_once(worked: Path) -> None:
    from aeroforge.team_finish import team_finish_cmd

    folder, history = worked, worked.parent / "history.jsonl"
    out, _ = team_finish_cmd(folder, history, 2)  # the full build and pages of both picks
    types = dict(out["types"])  # type: ignore[call-overload]
    assert not [x for x in types.values() if x.startswith("skipped")]
    built = [n for n in types if not types[n].startswith("problem")]
    assert built, types
    for name in built:
        for file in ("report.md", "viewer.html", "wind_tunnel.html", "design.yaml"):
            assert (folder / name / file).is_file(), file
    if "carrier" in built:
        for file in ("docked.md", "docked.html"):
            assert (folder / "carrier" / file).is_file(), file
    report = (folder / "team.md").read_text(encoding="utf-8")
    assert "## Modules" in report and "## Parts to buy" in report  # T6: on in a team
    for name in built:
        assert (folder / name / "modules.yaml").is_file()
        assert "## Modules" in (folder / name / "report.md").read_text(encoding="utf-8")
        checks = json.loads((folder / name / "genome.json").read_text(encoding="utf-8"))
        assert checks["requirements"]["stock"]["needs_wh"] > 0
    # T7; a carrier whose joint sticks out of its wing is refused, and has no timeline (t9)
    assert ("## Timeline" in report) == ("carrier" in built) and "## Limits" in report
    assert out["page"] == str(folder / "team.html") and (folder / "team.html").is_file()
    assert (folder / "team_parts.csv").read_text(encoding="utf-8").count("\n") > 5
    assert report.startswith(str(out["note"])) and "The patrol needs only the carrier." in str(
        out["note"]
    )
    before = {n: (folder / n / "report.md").stat().st_mtime_ns for n in built}
    team_finish_cmd(folder, history, 2)
    assert {n: (folder / n / "report.md").stat().st_mtime_ns for n in built} == before


if __name__ == "__main__":  # the second program of the tests above
    team_work.STAGES = fake_stages(float(sys.argv[2]))
    team_work.SETTLE_S = 0.0
    _work(Path(sys.argv[1]))
