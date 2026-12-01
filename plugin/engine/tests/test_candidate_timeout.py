"""A candidate that does not finish is dropped with a reason; it never hangs a search worker
(U3 audit: one slow decode kept the slow suite waiting for hours)."""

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

    started = time.monotonic()
    assert run_limited(spin, 0.2, lambda: -1) == -1
    stop.set()
    assert time.monotonic() - started < 0.2 * number("candidate_wall_factor")


def test_a_blocked_task_times_out_at_the_wall_safety_limit() -> None:
    stop = threading.Event()
    started = time.monotonic()
    assert run_limited(lambda: 1 if stop.wait(30) else 2, 0.1, lambda: -1) == -1
    stop.set()
    assert time.monotonic() - started >= 0.1 * number("candidate_wall_factor")
