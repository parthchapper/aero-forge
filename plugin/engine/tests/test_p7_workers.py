"""P7: workers opt out of Windows power throttling, nothing is dropped on the wall clock without
being counted, and a run whose workers get too little CPU says so."""

import ctypes
import json
import logging
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from aeroforge import candidate, workers
from aeroforge.candidate import WALL_CLOCK, WALL_CUT, Candidate
from aeroforge.funnel import search_funnel
from aeroforge.report import funnel_rows
from aeroforge.report_extra import cutoffs_section
from aeroforge.resolve import default_knobs
from aeroforge.search import Scored, SearchResult
from aeroforge.timings import record
from aeroforge.workers import Load, last_load, worker_pool

pytestmark = [pytest.mark.timing, pytest.mark.windows]


def _throttling() -> tuple[int, int]:
    """(control mask, state mask) of this process' power throttling."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.GetProcessInformation.argtypes = (
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
    )
    state = workers._ThrottlingState(1, 0, 0)
    assert kernel.GetProcessInformation(
        kernel.GetCurrentProcess(), 4, ctypes.byref(state), ctypes.sizeof(state)
    )
    return state.control_mask, state.state_mask


@pytest.mark.skipif(sys.platform != "win32", reason="Windows power throttling")
def test_a_worker_opts_itself_out_and_leaves_this_process_alone() -> None:
    before = _throttling()
    with worker_pool(1) as pool:
        assert pool.submit(_throttling).result(timeout=60) == (1, 0)  # controlled, and off
    assert _throttling() == before


def test_the_yaml_switch_and_other_systems_leave_throttling_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(workers, "set_throttling_off", lambda: calls.append(1) or True)
    monkeypatch.setattr(workers, "threadpool_limits", lambda **_k: None)
    for switch, want in ((1, 1), (0, 0)):
        calls.clear()
        monkeypatch.setattr(workers, "number", lambda _n, v=switch: v)
        workers.init_worker()
        assert len(calls) == want
    monkeypatch.undo()
    monkeypatch.setattr(workers.sys, "platform", "linux")
    assert workers.set_throttling_off() is False


def test_starved_workers_give_a_warning_and_healthy_ones_do_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(workers.os, "cpu_count", lambda: 16)
    assert Load(95.0, 100.0, 16).warning is None
    assert "overloaded" in str(Load(6.0, 100.0, 16).summary()["warning"])
    assert Load(30.0, 100.0, 64).warning is None  # 64 workers on 16 processors: 25 % expected
    assert Load(0.0, 0.0, 16).summary() == {}


def _nap(wall_s: float) -> int:
    return candidate.run_limited(lambda: (time.sleep(wall_s), 1)[1], 30.0, lambda: 0)


def test_the_pool_measures_its_workers_and_warns(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING), worker_pool(1) as pool:
        assert pool.submit(_nap, 1.0).result(timeout=60) == 1  # sleeps: hardly any CPU
    assert float(last_load()["cpu_share"]) < 0.5  # type: ignore[arg-type]
    assert "warning" in last_load() and "overloaded" in caplog.text


def test_a_wall_clock_cut_off_is_told_apart_and_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {"candidate_timeout_s": 0.2, "candidate_wall_factor": 1.5}
    monkeypatch.setattr(candidate, "number", lambda n: values[n])
    stop = threading.Event()
    monkeypatch.setattr(candidate, "_checked", lambda *_a, **_k: stop.wait(30))
    monkeypatch.setattr(candidate, "decoded_desc", lambda *_a: stop.wait(30))
    before = candidate.wall_cuts()
    c = candidate.evaluate_candidate(np.zeros(3), None, None, 1)  # type: ignore[arg-type]
    assert c.reason == f"{WALL_CLOCK} after 0.3 s (CPU limit 0.2 s)"
    assert candidate.pool_desc(np.zeros(3), None) == WALL_CUT  # type: ignore[arg-type]
    assert candidate.wall_cuts() - before == 2
    stop.set()

    def burn(*_a: object, **_k: object) -> None:
        while not done.is_set():
            pass

    done = threading.Event()
    values["candidate_wall_factor"] = 100.0
    monkeypatch.setattr(candidate, "_checked", burn)
    c = candidate.evaluate_candidate(np.zeros(3), None, None, 1)  # type: ignore[arg-type]
    done.set()
    assert c.reason == "timed out after 0.2 s" and candidate.wall_cuts() - before == 2


def _funnel(samples: int) -> dict[str, object]:
    reasons = (f"{WALL_CLOCK} after 360 s (CPU limit 120 s)", "timed out after 120 s")
    ev = tuple(
        Scored(k, Candidate((float(k),), None, 0.0, None, None, r), 0.0, "random")
        for k, r in enumerate(reasons)
    )
    k = default_knobs(0.5)
    return search_funnel(
        SearchResult(ev, (), 2, False, True, 1.0, 0.6, 0.5, k, sample_cutoffs=samples)
    )


def test_finalists_json_and_the_report_count_them(tmp_path: Path) -> None:
    funnel = _funnel(3)
    assert funnel["wall_clock_cutoffs"] == {"candidates": 1, "grid_samples": 3}
    assert {"evaluation:wall_clock", "evaluation:timeout"} <= set(funnel["stages"])  # type: ignore[arg-type]
    assert "**4 dropped by the wall-clock limit" in "\n".join(funnel_rows(funnel))
    assert cutoffs_section(tmp_path) == ""  # an older run: nothing recorded
    (tmp_path / "finalists.json").write_text(json.dumps({"funnel": funnel}), encoding="utf-8")
    (tmp_path / "refined.json").write_text('{"wall_clock_cutoffs": 0}', encoding="utf-8")
    record(tmp_path, "search", 60.0, cpu_share=0.06)
    text = cutoffs_section(tmp_path)
    assert "| search | 1 designs, 3 grid samples | 6% |" in text
    assert "| refine | 0 | not recorded |" in text and "far less processor time" in text
