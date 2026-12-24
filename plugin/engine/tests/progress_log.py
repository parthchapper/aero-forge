"""pytest plugin: append every test result to <repo>/test_runs/log.md as it happens (crash-safe;
the folder is not in git, the log of 1.1 is testUpdate_1.1.md).

One line per test, written and fsynced when its call phase ends, so an interrupted run leaves a
record of how far it got."""

import os
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
LOG = REPO / "test_runs" / "log.md"
HEADER = (
    "# Running log of test results\n\n"
    "Crash-safe, append-only log written by plugin/engine/tests/progress_log.py: one line per "
    "test as it finishes. Read it first when a suite run is interrupted.\n\n## Live log\n"
)


def _append(text: str) -> None:
    if not LOG.exists():
        LOG.parent.mkdir(exist_ok=True)
        LOG.write_text(HEADER, encoding="utf-8")
    with LOG.open("a", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def relative_arg(arg: str) -> str:
    """A command-line argument with any absolute path shortened: relative to the repo when inside
    it, else only its last part (no user or temp folders in a log that may be shared)."""
    head, eq, value = arg.partition("=") if arg.startswith("-") else ("", "", arg)
    slashed = value.replace("\\", "/")
    if not (slashed.startswith("/") or slashed[1:3] == ":/"):
        return arg
    repo = REPO.as_posix() + "/"
    inside = slashed.lower().startswith(repo.lower())
    short = slashed[len(repo) :] if inside else f"<outside>/{slashed.rstrip('/').split('/')[-1]}"
    return f"{head}{eq}{short}"


def pytest_sessionstart(session: pytest.Session) -> None:
    if getattr(session.config, "workerinput", None) is None:  # not an xdist worker
        args = " ".join(relative_arg(str(a)) for a in session.config.invocation_params.args)
        _append(f"\n## run {time.strftime('%Y-%m-%d %H:%M:%S')}: pytest {args}\n")


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    done_call = report.when == "call"
    broken = report.when in ("setup", "teardown") and report.outcome == "failed"
    skipped = report.when == "setup" and report.outcome == "skipped"
    if done_call or broken or skipped:
        name = report.outcome.upper() if not broken else "ERROR"
        stamp = time.strftime("%H:%M:%S")
        _append(f"- {stamp} {name} {report.nodeid} ({report.duration:.1f} s)\n")
