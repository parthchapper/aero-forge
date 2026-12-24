"""Run the tests: the full run in the cloud (GitHub Actions), one share of it, or all of it here.

    python plugin/scripts/run_tests.py --cloud          full run of HEAD on GitHub's machines
    python plugin/scripts/run_tests.py --here           full run on this machine (no internet)
    python plugin/scripts/run_tests.py --cloud --failed NAME   only what NAME left red
    python plugin/scripts/run_tests.py --cloud --release       the full-size release tier
    python plugin/scripts/run_tests.py --part 3/18      one share, on this machine (the workflow)
    python plugin/scripts/run_tests.py --save-durations NAME   balance the next run by run NAME

The result is test_runs/<name>/summary.txt (15 lines at most). Exit 0 green, 1 red, 2 bad input,
3 environment. Runs on any Python 3.9+ using only the standard library."""

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from importlib.util import find_spec
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parents[1]
ENGINE = SCRIPTS.parent / "engine"
RUNS = REPO / "test_runs"
DURATIONS = ENGINE / "tests" / "durations.json"
SELECT = ENGINE / "tests" / "ci_select.json"
SELECT_IN_REPO = "plugin/engine/tests/ci_select.json"
LONG_S = 300.0  # a test longer than this gets a machine of its own
UNKNOWN_S = 2.0  # assumed duration of a test that was never timed
TEST_LIMIT_MIN = 25.0  # a test that runs longer is stopped and shown as NOT RUN
PART_LIMIT_MIN = 36.0  # of one machine, under the workflow's own 40 min
RELEASE_LIMIT_MIN = 340.0  # one job may take 6 h
WAIT_MIN = 68.0  # --cloud gives up waiting just before the 70 min of a background command
POLL_S = 60.0
FREE_THREADS = 6  # --here leaves these to the user
THREADS_PER_PROCESS = 4  # like one cloud machine
SUMMARY_LINES = 15
SLOWEST = 5
DESIGN_RUNS = ("search", "refine", "team-run")
SPECIAL = ("laptop", "windows", "timing")  # the groups that do not go to the shared machines


class RunError(Exception):
    """The run cannot start or go on; the text says why."""


# --- which test runs where -------------------------------------------------------------------


def group_of(test: dict) -> str:
    """The group of a collected test: laptop, windows, timing or shared."""
    return next((g for g in SPECIAL if g in test["marks"]), "shared")


def _chunks(ids: list, cost: dict, limit: float) -> list:
    """The ids in order, cut into runs of at most `limit` seconds."""
    out: list = [[]]
    used = 0.0
    for i in ids:
        if out[-1] and used + cost[i] > limit:
            out.append([])
            used = 0.0
        out[-1].append(i)
        used += cost[i]
    return out


def split(ids: list, seconds: dict, parts: int) -> list:
    """Share the tests out over `parts` machines. A test over LONG_S gets its own machine; the
    others stay together by file (they share fixtures), the longest file first, each to the
    machine with the least work. The same input always gives the same shares."""
    cost = {i: float(seconds.get(i, UNKNOWN_S)) for i in ids}
    long = sorted((i for i in ids if cost[i] > LONG_S), key=lambda i: (-cost[i], i))
    alone = long[: max(0, parts - 1)]
    files: dict = {}
    for i in ids:
        if i not in alone:
            files.setdefault(i.split("::")[0], []).append(i)
    units = [u for f in files.values() for u in _chunks(f, cost, LONG_S)]
    units.sort(key=lambda u: (-sum(cost[i] for i in u), u[0]))
    shares: list = [[i] for i in alone] + [[] for _ in range(parts - len(alone))]
    load = [0.0] * (parts - len(alone))
    for unit in units:
        k = load.index(min(load))
        shares[len(alone) + k] += unit
        load[k] += sum(cost[i] for i in unit)
    return shares


def pick(tests: list, part: str, seconds: dict, on: "str | None" = None) -> list:
    """The ids `part` runs. "3/18" is the third share; the last share runs only the timing tests;
    "windows" and "laptop" are the groups of that name. `on` sends every test to one group."""
    groups: dict = {}
    for t in tests:
        groups.setdefault(on or group_of(t), []).append(t["id"])
    if "/" not in part:
        return groups.get(part, [])
    k, n = (int(x) for x in part.split("/"))
    if not 1 <= k <= n or n < 2:
        raise RunError(f"--part {part}: want K/N with 1 <= K <= N and N >= 2")
    if k == n:
        return groups.get("timing", [])
    return split(groups.get("shared", []), seconds, n - 1)[k - 1]


# --- running pytest --------------------------------------------------------------------------


def test_python() -> str:
    """A Python that has pytest: this one, else the engine's own."""
    if find_spec("pytest") and find_spec("numpy"):
        return sys.executable
    exe = Path.home() / ".aero-forge" / "venv"
    exe = exe / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not exe.is_file():
        raise RunError("no Python with pytest: run plugin/scripts/setup_env.py --dev")
    return str(exe)


def _env(engine: Path, **more: str) -> dict:
    paths = [str(SCRIPTS), str(engine / "src"), os.environ.get("PYTHONPATH", "")]
    return {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in paths if p), **more}


def collect(engine: Path, release: bool = False) -> list:
    """Every test of the full run (or of the release tier) with its markers."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "tests.json"
        cmd = [test_python(), "-m", "pytest", "--collect-only", "-q", "-p", "pytest_parts"]
        proc = subprocess.run(
            [*cmd, *(["-m", "release"] if release else [])],
            cwd=engine,
            env=_env(engine, AEROFORGE_COLLECT=str(out)),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0 or not out.is_file():
            tail = " | ".join((proc.stdout + proc.stderr).strip().splitlines()[-4:])
            raise RunError(f"the tests cannot be collected: {tail}")
        return json.loads(out.read_text(encoding="utf-8"))


def stop_tree(proc: subprocess.Popen) -> None:
    """Stop a process we started and its children."""
    if sys.platform == "win32":
        cmd = ["taskkill", "/T", "/F", "/PID", str(proc.pid)]
        subprocess.run(cmd, capture_output=True)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()


def read_events(path: Path) -> "tuple[dict, tuple | None]":
    """(finished tests, the (id, start time) of the test that is running now or None)."""
    done: dict = {}
    running = None
    if path.is_file():
        for line in path.read_text(encoding="utf-8").split("\n")[:-1]:
            row = json.loads(line)
            if "start" in row:
                running = (row["start"], row["t"])
            else:
                done[row.pop("end")] = row
                running = None
    return done, running


def _lost(outcome: str, message: str, seconds: float = 0.0) -> dict:
    return {"outcome": outcome, "seconds": seconds, "message": message, "trace": ""}


def _watch(proc: subprocess.Popen, events: Path, limit_s: float, deadline: float) -> str:
    """Wait for a pytest process; stop it when one test or the whole part takes too long.
    Returns why it ended: "", "test limit" or "part limit"."""
    while True:
        try:
            proc.wait(timeout=1.0)
            return ""
        except subprocess.TimeoutExpired:
            pass
        now = time.time()
        running = read_events(events)[1]
        why = "test limit" if running and now - running[1] > limit_s else ""
        why = "part limit" if now > deadline else why
        if why:
            stop_tree(proc)
            return why


def run_ids(
    ids: list,
    out: Path,
    name: str,
    engine: Path = ENGINE,
    test_limit_min: float = TEST_LIMIT_MIN,
    part_limit_min: float = PART_LIMIT_MIN,
) -> dict:
    """Run the tests one after another in a pytest process; returns {id: result}. After a test
    that never ends, or that kills the process, the rest goes on in a new process."""
    out = out.resolve()  # pytest runs in the engine folder, not in this one
    out.mkdir(parents=True, exist_ok=True)
    results: dict = {}
    deadline = time.time() + part_limit_min * 60.0
    left, turn = list(ids), 0
    while left:
        events, args = out / f"{name}.{turn}.jsonl", out / f"{name}.{turn}.args"
        events.unlink(missing_ok=True)
        args.write_text("\n".join(left) + "\n", encoding="utf-8")
        cmd = [test_python(), "-m", "pytest", "-q", "--tb=short", "-p", "pytest_parts", f"@{args}"]
        if _RELEASE:
            cmd[3:3] = ["-m", "release"]
        with (out / f"{name}.{turn}.log").open("w", encoding="utf-8") as log:
            proc = subprocess.Popen(
                cmd,
                cwd=engine,
                env=_env(engine, AEROFORGE_EVENTS=str(events)),
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=sys.platform != "win32",
            )
            why = _watch(proc, events, test_limit_min * 60.0, deadline)
        done, running = read_events(events)
        results.update({i: r for i, r in done.items() if i in left})
        if running and running[0] in left:
            spent = time.time() - running[1]
            text = f"stopped after {spent / 60.0:.1f} min ({why})"
            results[running[0]] = (
                _lost("not run", text, spent)
                if why
                else _lost("failed", f"the test process died (exit code {proc.returncode})")
            )
        before, left = len(left), [i for i in left if i not in results]
        if why == "part limit" or len(left) == before:
            break  # out of time, or pytest could not run any of them
        turn += 1
    return {**results, **{i: _lost("not run", "never started") for i in left}}


_RELEASE: list = []  # ["release"] while the release tier runs: pytest needs `-m release`


# --- the summary -----------------------------------------------------------------------------


def summarise(results: dict, expected: list, minutes: float, title: str) -> "tuple[str, bool]":
    """(summary text of at most 15 lines, green). An expected test without a result is NOT RUN,
    and that makes the run red."""
    full = {i: results.get(i, _lost("not run", "no result came back")) for i in expected}
    by: dict = {}
    for i, r in full.items():
        by.setdefault(r["outcome"], []).append(i)
    failed, missing = sorted(by.get("failed", [])), sorted(by.get("not run", []))
    green = bool(expected) and not failed and not missing
    slow = sorted(full, key=lambda i: -full[i]["seconds"])[:SLOWEST]
    counts = f"passed {len(by.get('passed', []))}, failed {len(failed)}, not run {len(missing)}"
    lines = [
        f"{'GREEN' if green else 'RED'} {title}",
        f"{counts}, skipped {len(by.get('skipped', []))}, {minutes:.0f} min",
        *(f"slow {full[i]['seconds'] / 60.0:.1f} min {i}" for i in slow),
    ]
    bad = [f"FAILED {i}: {full[i]['message']}" for i in failed]
    bad += [f"NOT RUN {i}: {full[i]['message']}" for i in missing]
    room = SUMMARY_LINES - len(lines)
    if len(bad) > room:
        bad = [*bad[: room - 1], f"... and {len(bad) - room + 1} more (failures.txt)"]
    return "\n".join([*lines, *bad]) + "\n", green


def write_run(folder: Path, results: dict, expected: list, minutes: float, title: str) -> bool:
    """summary.txt, results.json and failures.txt of a run; returns True when it is green."""
    folder.mkdir(parents=True, exist_ok=True)
    text, green = summarise(results, expected, minutes, title)
    (folder / "summary.txt").write_text(text, encoding="utf-8", newline="\n")
    data = {"expected": expected, "minutes": minutes, "title": title, "results": results}
    (folder / "results.json").write_text(json.dumps(data, indent=0), encoding="utf-8")
    bad = [f"=== {i}\n{r['message']}\n{r['trace']}\n" for i, r in results.items() if r["trace"]]
    (folder / "failures.txt").write_text("\n".join(bad), encoding="utf-8")
    return green


def finish(folder: Path, name: str) -> bool:
    """Join the part files the machines left under `folder` into one summary there."""
    plan = json.loads(next(folder.rglob("expected.json")).read_text(encoding="utf-8"))
    results: dict = {}
    for path in sorted(folder.rglob("part-*.json")):
        results.update(json.loads(path.read_text(encoding="utf-8")))
    minutes = (time.time() - plan["started"]) / 60.0
    return write_run(folder / "out", results, plan["ids"], minutes, f"{name} (cloud)")


# --- git and the cloud -----------------------------------------------------------------------


def git(*args: str, env: "dict | None" = None, stdin: "str | None" = None) -> str:
    """Output of a git command in the repo; RunError with git's own words when it fails."""
    more = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}
    proc = subprocess.run(
        ["git", *args],
        cwd=REPO,
        env=more,
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RunError(f"git {args[0]} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def selection_commit(head: str, select: dict) -> str:
    """A commit on top of `head`, on no branch, that also holds ci_select.json: the workflow then
    runs only those tests. The working folder and its index are not touched."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", head, env=env)
        blob = git("hash-object", "-w", "--stdin", stdin=json.dumps(select))
        info = f"100644,{blob},{SELECT_IN_REPO}"
        git("update-index", "--add", "--cacheinfo", info, env=env)
        tree = git("write-tree", env=env)
        return git("commit-tree", tree, "-p", head, "-m", "tests to run (not for any branch)")


def remote_refs(name: str) -> set:
    """Which of ci/<name> and ci-result/<name> GitHub has."""
    refs = {f"refs/heads/{kind}/{name}": kind for kind in ("ci", "ci-result")}
    lines = git("ls-remote", "origin", *refs).splitlines()
    return {refs[ln.split("\t")[1]] for ln in lines if ln.split("\t")[1] in refs}


def fetch_result(name: str, folder: Path) -> None:
    """Copy the result files of ci-result/<name> to `folder`, then delete that branch."""
    ref = f"refs/ci-result/{name}"
    git("fetch", "-q", "origin", f"+refs/heads/ci-result/{name}:{ref}")
    folder.mkdir(parents=True, exist_ok=True)
    for file in ("summary.txt", "results.json", "failures.txt"):
        text = git("show", f"{ref}:{file}")
        (folder / file).write_text(text + "\n", encoding="utf-8", newline="\n")
    git("update-ref", "-d", ref)
    git("push", "-q", "origin", "--delete", f"ci-result/{name}")


def wait_for_cloud(name: str, folder: Path) -> None:
    """Ask GitHub once a minute until the result branch is there."""
    end = time.time() + WAIT_MIN * 60.0
    errors = 0
    while time.time() < end:
        try:
            refs = remote_refs(name)
            errors = 0
        except RunError:  # the network may drop for a while
            errors += 1
            refs = {"ci"}
            if errors >= 10:
                raise
        if "ci-result" in refs:
            fetch_result(name, folder)
            return
        if "ci" not in refs:
            raise RunError(f"ci/{name} is gone and left no result")
        time.sleep(POLL_S)
    raise RunError(f"no result after {WAIT_MIN:.0f} min: start the same command again to go on")


def design_run_going() -> bool:
    """True while a search, refine or team-run of the engine is running on this machine."""
    if sys.platform == "win32":
        ask = "(Get-CimInstance Win32_Process -Filter \"Name like 'python%'\").CommandLine"
        cmd = ["powershell", "-NoProfile", "-Command", ask]
    else:
        cmd = ["ps", "-eo", "args"]
    lines = subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()
    words = [ln.split() for ln in lines if "aeroforge" in ln]
    return any(set(DESIGN_RUNS) & set(w) for w in words)


class Tree:
    """A checkout of one commit in its own folder, so that work can go on in the repo."""

    def __init__(self, commit: str) -> None:
        self.commit, self.path = commit, Path.home() / ".aero-forge" / "test_tree" / commit[:12]

    def __enter__(self) -> Path:
        if not self.path.is_dir():
            git("worktree", "add", "--detach", str(self.path), self.commit)
        return self.path / "plugin" / "engine"

    def __exit__(self, *_exc: object) -> None:
        git("worktree", "remove", "--force", str(self.path))


def laptop_part(folder: Path, commit: str) -> bool:
    """Run the `laptop` tests of a finished cloud run here and join them to its result."""
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    ids = [i for i in data.get("expected", []) if data["results"].get(i, {}).get("laptop")]
    if not ids:
        return (folder / "summary.txt").read_text(encoding="utf-8").startswith("GREEN")
    start = time.time()
    while design_run_going() and time.time() - start < WAIT_MIN * 60.0:
        time.sleep(POLL_S)
    with Tree(commit) as engine:
        data["results"].update(run_ids(ids, folder, "laptop", engine))
    minutes = data["minutes"] + (time.time() - start) / 60.0
    return write_run(folder, data["results"], data["expected"], minutes, data["title"] + " + here")


def red_ids(name: str) -> list:
    """The tests run `name` left failed or not run."""
    path = RUNS / name / "results.json"
    if not path.is_file():
        raise RunError(f"no results of {name} in {RUNS}")
    data = json.loads(path.read_text(encoding="utf-8"))
    fine = {i for i, r in data["results"].items() if r["outcome"] in ("passed", "skipped")}
    return [i for i in data["expected"] if i not in fine]


def cloud(args: argparse.Namespace) -> bool:
    """Push HEAD to ci/<name>, wait for the result, run the laptop's own tests, print."""
    head = git("rev-parse", "HEAD")
    commit, name = head, head[:12]
    select = {}
    if args.failed:
        select["ids"] = red_ids(args.failed)
        name += f"-failed-{len(select['ids'])}"
    if args.on:
        select["on"], name = args.on, f"{name}-{args.on}"
    if args.release:
        select["release"], name = True, f"{name}-release"
    folder = RUNS / name
    if (folder / "summary.txt").is_file() and not args.again:
        print((folder / "summary.txt").read_text(encoding="utf-8"), end="")
        return (folder / "summary.txt").read_text(encoding="utf-8").startswith("GREEN")
    if not remote_refs(name):
        commit = selection_commit(head, select) if select else head
        git("push", "-q", "origin", f"{commit}:refs/heads/ci/{name}")
    wait_for_cloud(name, folder)
    green = laptop_part(folder, commit)
    print((folder / "summary.txt").read_text(encoding="utf-8"), end="")
    return green


# --- the parts -------------------------------------------------------------------------------


def planned() -> "tuple[list, str | None]":
    """(the tests of this checkout's run, the one group they all go to or None), after
    ci_select.json when the commit has one."""
    select = json.loads(SELECT.read_text(encoding="utf-8")) if SELECT.is_file() else {}
    if select.get("release"):
        _RELEASE[:] = ["release"]
    tests = collect(ENGINE, bool(select.get("release")))
    if "ids" in select:
        wanted = set(select["ids"])
        tests = [t for t in tests if t["id"] in wanted]
    return tests, select.get("on")


def durations() -> dict:
    return json.loads(DURATIONS.read_text(encoding="utf-8")) if DURATIONS.is_file() else {}


def plan_file(path: Path) -> None:
    """expected.json of a cloud run: every test it must bring back, and when it started."""
    tests, _ = planned()
    data = {"ids": [t["id"] for t in tests], "started": float(os.environ.get("RUN_STARTED", 0))}
    data["started"] = data["started"] or time.time()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def part(which: str, out: Path) -> bool:
    """Run one share on this machine and write part-<share>.json. The laptop's own tests are not
    run in the cloud: the last share only notes them."""
    tests, on = planned()
    ids = pick(tests, which, durations(), on)
    limits = {"part_limit_min": RELEASE_LIMIT_MIN, "test_limit_min": RELEASE_LIMIT_MIN}
    label = which.replace("/", "of")
    results = run_ids(ids, out / "logs", label, **(limits if _RELEASE else {}))
    if "/" in which and len(set(which.split("/"))) == 1 and on is None:
        for i in pick(tests, "laptop", {}):
            results[i] = {**_lost("not run", "waits for the laptop"), "laptop": True}
    out.mkdir(parents=True, exist_ok=True)
    (out / f"part-{label}.json").write_text(json.dumps(results), encoding="utf-8")
    bad = [i for i, r in results.items() if r["outcome"] in ("failed", "not run")]
    print(f"{which}: {len(results)} tests, {len(bad)} not green")
    return not [i for i in bad if not results[i].get("laptop")]


def here(args: argparse.Namespace) -> bool:
    """The full run on this machine, FREE_THREADS left free: the shares side by side, then the
    tests that must run alone."""
    head = git("rev-parse", "HEAD")
    name = head[:12] + "-here" + (f"-failed-{args.failed}" if args.failed else "")
    folder, start = RUNS / name, time.time()
    if args.release:
        _RELEASE[:] = ["release"]
    with Tree(head) as engine:
        tests = collect(engine, args.release)
        if args.failed:
            wanted = set(red_ids(args.failed))
            tests = [t for t in tests if t["id"] in wanted]
        n = max(1, ((os.cpu_count() or 8) - FREE_THREADS) // THREADS_PER_PROCESS)
        results: dict = {}
        limits = {"part_limit_min": RELEASE_LIMIT_MIN}

        def one(k: int) -> None:
            ids = pick(tests, f"{k}/{n + 1}", durations())
            results.update(run_ids(ids, folder, f"part{k}", engine, **limits))

        threads = [threading.Thread(target=one, args=(k,)) for k in range(1, n + 1)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        for group in ("timing", "windows", "laptop"):
            ids = [t["id"] for t in tests if group_of(t) == group]
            results.update(run_ids(ids, folder, group, engine, **limits))
    expected = [t["id"] for t in tests]
    green = write_run(folder, results, expected, (time.time() - start) / 60.0, f"{name} (here)")
    print((folder / "summary.txt").read_text(encoding="utf-8"), end="")
    return green


def save_durations(name: str) -> None:
    """tests/durations.json from run `name` (tests it did not run keep their old value)."""
    data = json.loads((RUNS / name / "results.json").read_text(encoding="utf-8"))
    new = {i: round(r["seconds"], 1) for i, r in data["results"].items() if r["seconds"]}
    known = set(data["expected"])
    old = {i: s for i, s in durations().items() if i in known}
    text = json.dumps(dict(sorted({**old, **new}.items())), indent=0)
    DURATIONS.write_text(text + "\n", encoding="utf-8", newline="\n")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument("--cloud", action="store_true", help="full run of HEAD on GitHub's machines")
    what.add_argument("--here", action="store_true", help="full run of HEAD on this machine")
    what.add_argument("--part", metavar="K/N", help="one share here; also: windows, laptop")
    what.add_argument("--plan", metavar="FILE", help="write expected.json (the workflow)")
    what.add_argument("--finish", metavar="DIR", help="join the shares under DIR (the workflow)")
    what.add_argument("--save-durations", metavar="NAME", help="balance the next run by run NAME")
    p.add_argument("--failed", metavar="NAME", help="only the tests run NAME left red")
    p.add_argument("--on", choices=["windows"], help="with --cloud: all on the Windows machine")
    p.add_argument("--release", action="store_true", help="the release tier instead (hours)")
    p.add_argument("--again", action="store_true", help="with --cloud: do not reuse a result")
    p.add_argument("--out", default=str(RUNS / "part"), help="with --part: the output folder")
    p.add_argument("--name", default="run", help="with --finish: the name in the summary")
    return p


def main(argv: "list[str] | None" = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.plan:
            plan_file(Path(args.plan))
            return 0
        if args.save_durations:
            save_durations(args.save_durations)
            return 0
        if args.part:
            return 0 if part(args.part, Path(args.out)) else 1
        if args.finish:
            return 0 if finish(Path(args.finish), args.name) else 1
        return 0 if (cloud(args) if args.cloud else here(args)) else 1
    except RunError as err:
        print(json.dumps({"ok": False, "message": str(err)}))
        return 3


if __name__ == "__main__":
    sys.exit(main())
