"""A candidate that does not finish is dropped with a reason; it never hangs a search worker
(U3 audit: one slow decode kept the slow suite waiting for hours)."""

import os
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

from aeroforge.candidate import run_limited
from aeroforge.constants import number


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


def test_a_task_that_waits_past_the_cpu_limit_still_finishes() -> None:
    # a candidate slowed by host load waits without using this process's CPU: it must not drop
    assert run_limited(lambda: threading.Event().wait(0.4) or 3, 0.2, lambda: -1) == 3


def test_a_task_that_burns_cpu_past_the_limit_times_out() -> None:
    stop = threading.Event()

    def spin() -> int:
        while not stop.is_set():
            sum(range(1000))
        return 1

    before = threading.active_count()
    started = time.monotonic()
    try:
        assert run_limited(spin, 0.2, lambda: -1) == -1
        assert time.monotonic() - started < 0.2 * number("candidate_wall_factor")
        # A2: the timed-out thread is stopped, so it no longer uses this worker's CPU
        deadline = time.monotonic() + 2.0
        while threading.active_count() > before and time.monotonic() < deadline:
            time.sleep(0.01)
        assert threading.active_count() == before
    finally:
        stop.set()


def test_a_task_slowed_by_host_load_past_the_limit_still_finishes() -> None:
    # A1: 3 busy processes per core stretch a 0.3 s CPU task past 0.5 s of wall time; the old
    # wall-clock limit dropped it, the CPU-time limit must not
    def work() -> int:
        t0 = time.thread_time()
        while time.thread_time() - t0 < 0.3:
            sum(range(1000))
        return 1

    burners = [
        subprocess.Popen([sys.executable, "-c", "while True: pass"])
        for _ in range(3 * (os.cpu_count() or 1))
    ]
    try:
        time.sleep(0.3)  # let the burners start
        started = time.monotonic()
        assert run_limited(work, 0.5, lambda: -1) == 1
        assert time.monotonic() - started > 0.5  # the load really slowed the task
    finally:
        for b in burners:
            b.kill()
        for b in burners:
            b.wait()


def test_a_blocked_task_times_out_at_the_wall_safety_limit() -> None:
    stop = threading.Event()
    started = time.monotonic()
    assert run_limited(lambda: 1 if stop.wait(30) else 2, 0.1, lambda: -1) == -1
    stop.set()
    assert time.monotonic() - started >= 0.1 * number("candidate_wall_factor")
