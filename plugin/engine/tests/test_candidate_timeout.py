"""A candidate that does not finish is dropped with a reason; it never hangs a search worker
(U3 audit: one slow decode kept the slow suite waiting for hours)."""

import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from aeroforge.candidate import WALL_CLOCK, run_limited
from aeroforge.constants import number

pytestmark = pytest.mark.timing


NO_MINI = SimpleNamespace(carries=None)  # all that verify_candidate reads of the requirements


def test_a_finished_task_gives_its_value() -> None:
    assert run_limited(lambda: 7, 5.0, lambda: -1) == 7


def test_an_exception_reaches_the_caller() -> None:
    def boom() -> int:
        raise ValueError("x")

    with pytest.raises(ValueError, match="x"):
        run_limited(boom, 5.0, lambda: -1)


def test_a_task_over_the_limit_gives_the_fallback_and_does_not_block() -> None:
    stop = threading.Event()
    assert run_limited(lambda: 1 if stop.wait(30) else 2, 0.2, lambda: -1) == -1
    stop.set()


def test_a_timed_out_candidate_carries_a_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    from aeroforge import candidate

    monkeypatch.setattr(candidate, "number", lambda *_a: 0.2)
    stop = threading.Event()
    monkeypatch.setattr(candidate, "_checked", lambda *_a: stop.wait(30) or None)
    c = candidate.evaluate_candidate(np.zeros(3), None, None, 1)  # type: ignore[arg-type]
    stop.set()
    assert c.report is None and c.reason is not None and "timed out" in c.reason


def _burn(cpu_s: float) -> float:
    """Busy loop that uses cpu_s seconds of process CPU time."""
    start = time.process_time()
    x = 0.0
    while time.process_time() - start < cpu_s:
        x += 1.0
    return x


def test_a_timed_out_busy_thread_is_stopped_and_stops_burning_cpu() -> None:
    before = threading.active_count()
    assert run_limited(lambda: _burn(30.0) and 1, 0.3, lambda: -1) == -1
    time.sleep(0.3)
    assert threading.active_count() == before  # the candidate thread ended
    cpu = time.process_time()
    time.sleep(0.5)
    assert time.process_time() - cpu < 0.25  # nothing is burning any more


def test_a_cpu_hungry_task_over_the_cpu_limit_is_dropped_before_the_wall_limit() -> None:
    t0 = time.monotonic()
    assert run_limited(lambda: _burn(5.0) and 1, 0.4, lambda: -1) == -1
    assert time.monotonic() - t0 < 1.2  # CPU limit 0.4 s, wall safety limit 3 x 0.4 s


def test_waiting_without_cpu_is_not_a_timeout_until_the_wall_safety_limit() -> None:
    """P1: the limit is CPU time. A task that sleeps 0.6 s (limit 0.5 s) still finishes; one that
    sleeps past 3 x the limit is dropped by the wall-clock safety net."""
    assert run_limited(lambda: (time.sleep(0.6), 7)[1], 0.5, lambda: -1) == 7
    stop = threading.Event()
    assert run_limited(lambda: 1 if stop.wait(30) else 2, 0.2, lambda: -1) == -1
    stop.set()


def test_a_candidate_is_not_dropped_because_the_machine_is_busy() -> None:
    """The old wall-clock limit dropped a task that needs 0.4 CPU s with a 1.0 s limit once the
    machine ran 2 busy processes per core; the CPU-time limit keeps it. The wall safety is refine's
    wider one, and the clock starts only once every busy process is burning: starting them all is a
    burst of its own."""
    hog = "import time\nprint(flush=True)\nt=time.time()\nwhile time.time()-t<60: pass\n"
    procs = [
        subprocess.Popen([sys.executable, "-I", "-c", hog], stdout=subprocess.PIPE)
        for _ in range(2 * (os.cpu_count() or 2))
    ]
    try:
        for proc in procs:
            assert proc.stdout is not None
            proc.stdout.readline()
        t0 = time.monotonic()
        # Flaky before (failed in 3 of the full standard runs, passes alone): with 2 busy processes
        # per core and other work on the machine the 0.4 CPU s task can take over refine's wall
        # safety limit (refine_wall_factor x 1 s), and then the wall net, which this test is not
        # about, drops it. The wall net has its own test above, so here it is set out of reach and
        # only the CPU-time rule is under test.
        factor = max(number("refine_wall_factor"), 100.0)
        cpu0 = time.process_time()
        got = run_limited(lambda: _burn(0.4) and 9, 1.0, lambda: -1, factor)
        slowed = time.monotonic() - t0
        # a failure says which limit dropped the task: the wall one (slowed ~ factor x 1 s, little
        # CPU used) or the CPU one (the pytest process had other threads burning CPU)
        why = f"dropped after {slowed:.1f} s wall, {time.process_time() - cpu0:.2f} s process CPU"
        assert got == 9, why
    finally:
        for proc in procs:
            proc.kill()
            proc.wait()
    assert slowed >= 0.4  # it did run, under load


def test_verify_candidate_takes_its_own_limit_and_names_it_in_the_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """P3: refine tries many points, so it passes a tighter limit than candidate_timeout_s."""
    from aeroforge import candidate

    monkeypatch.setattr(candidate, "number", lambda *_a: 0.2)
    stop = threading.Event()
    monkeypatch.setattr(candidate, "_checked", lambda *_a, **_k: stop.wait(30) or None)
    c, design = candidate.verify_candidate(np.zeros(3), None, NO_MINI, "own", limit_s=0.3)  # type: ignore[arg-type]
    stop.set()
    assert design is None and c.report is None and c.reason is not None
    assert c.reason.startswith(WALL_CLOCK) and "CPU limit 0.3 s" in c.reason  # it slept, no CPU
    stop = threading.Event()
    monkeypatch.setattr(candidate, "_checked", lambda *_a, **_k: stop.wait(30) or None)
    c, _ = candidate.verify_candidate(np.zeros(3), None, NO_MINI)  # type: ignore[arg-type]
    stop.set()
    assert (
        c.reason is not None and "CPU limit 0.2 s" in c.reason
    )  # no limit_s: candidate_timeout_s, as before
