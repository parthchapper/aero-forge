"""pytest plugin of run_tests.py: lists the collected tests, and records each test as it starts and
ends, so that the runner knows what ran even when the test process is stopped.

AEROFORGE_COLLECT=<file>  write the collected tests (id and markers) as JSON
AEROFORGE_EVENTS=<file>   append one JSON line per test start and per test end"""

import json
import os
import platform
import time

import pytest

MARKS = ("release", "timing", "windows", "laptop")
MESSAGE_CHARS = 160
TRACE_LINES = 60
_NOW: dict = {}


def pytest_collection_finish(session: pytest.Session) -> None:
    """Write the tests that are left after every deselection."""
    path = os.environ.get("AEROFORGE_COLLECT")
    if path:
        rows = [
            {"id": i.nodeid, "marks": [m for m in MARKS if i.get_closest_marker(m)]}
            for i in session.items
        ]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f)


def _event(row: dict) -> None:
    path = os.environ.get("AEROFORGE_EVENTS")
    if path:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row) + "\n")


def pytest_runtest_logstart(nodeid: str) -> None:
    _NOW.clear()
    _NOW.update(outcome="passed", seconds=0.0, message="", trace="")
    _event({"start": nodeid, "t": time.time()})


def _processor() -> str:
    """The machine's processor: the last digits of a result can depend on it."""
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            return next(ln.split(":", 1)[1].strip() for ln in f if ln.startswith("model name"))
    except (OSError, StopIteration):
        return platform.processor()


def _message(report: pytest.TestReport) -> str:
    crash = getattr(report.longrepr, "reprcrash", None)
    text = crash.message if crash is not None else report.longreprtext
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return (lines[0] if lines else "no message")[:MESSAGE_CHARS]


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Setup, call and teardown of one test: the worst outcome counts, their times add up."""
    _NOW["seconds"] = _NOW.get("seconds", 0.0) + report.duration
    if report.failed and _NOW.get("outcome") != "failed":
        trace = report.longreprtext.splitlines()[-TRACE_LINES:]
        _NOW.update(outcome="failed", message=_message(report), trace="\n".join([*trace, f"processor: {_processor()}"]))
    elif report.skipped and _NOW.get("outcome") == "passed":
        _NOW["outcome"] = "skipped"


def pytest_runtest_logfinish(nodeid: str) -> None:
    _event({"end": nodeid, **_NOW})
