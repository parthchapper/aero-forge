"""The search's worker processes: start-up, Windows power throttling, and how much CPU they got.

Windows slows processes whose window is not in front (power throttling, "EcoQoS"): with another
program in front of the terminal, 16 busy workers were held to about 1 core in total. Each worker
opts itself out at start-up; nothing outside the worker is changed."""

import ctypes
import logging
import multiprocessing
import os
import sys
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ProcessPoolExecutor
from contextlib import contextmanager
from multiprocessing.sharedctypes import SynchronizedArray

from threadpoolctl import threadpool_limits

from aeroforge.constants import number

log = logging.getLogger(__name__)
_LIMITS: list[threadpool_limits] = []
_LOAD: list["SynchronizedArray[float]"] = []  # in a worker: the pool's shared [CPU s, wall s]
_LAST: list["Load"] = []  # in the parent: the load of the newest pool that ended

# Windows API: PROCESS_POWER_THROTTLING_STATE of SetProcessInformation(ProcessPowerThrottling)
_POWER_THROTTLING, _VERSION, _EXECUTION_SPEED = 4, 1, 1


class _ThrottlingState(ctypes.Structure):
    _fields_ = (
        ("version", ctypes.c_uint32),
        ("control_mask", ctypes.c_uint32),
        ("state_mask", ctypes.c_uint32),
    )


class Load:
    """CPU and wall seconds the workers of one pool spent on their tasks."""

    def __init__(self, cpu_s: float, wall_s: float, workers: int) -> None:
        self.cpu_s, self.wall_s, self.workers = cpu_s, wall_s, workers

    @property
    def share(self) -> float | None:
        """CPU seconds per wall second of a busy worker (None before any task ran)."""
        return self.cpu_s / self.wall_s if self.wall_s > 0.0 else None

    @property
    def expected(self) -> float:
        """The share to expect: 1, or less when there are more workers than processors."""
        return min(1.0, (os.cpu_count() or 1) / self.workers)

    @property
    def warning(self) -> str | None:
        """One sentence when the workers got far less CPU than expected, else None."""
        share = self.share
        if share is None or share >= number("worker_cpu_share_min") * self.expected:
            return None
        return (
            f"The {self.workers} workers got {share:.0%} of a processor each while busy"
            f" (expected about {self.expected:.0%}): the PC is overloaded or is slowing this"
            " program. The run is slower, and slow designs can be cut off by the wall-clock"
            " limit. Close other heavy programs and keep the terminal in front."
        )

    def summary(self) -> dict[str, object]:
        """The keys a command adds to its JSON: the share, and the warning when there is one."""
        if self.share is None:
            return {}
        out: dict[str, object] = {"cpu_share": round(self.share, 2)}
        return {**out, "warning": self.warning} if self.warning else out


def set_throttling_off() -> bool:
    """Tell Windows not to slow this process (execution-speed throttling off, this process only,
    normal user rights). False, with no effect, on another system or when Windows refuses."""
    if sys.platform != "win32":
        return False
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessInformation.argtypes = (
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_uint32,
        )
        state = _ThrottlingState(_VERSION, _EXECUTION_SPEED, 0)
        done = kernel.SetProcessInformation(
            kernel.GetCurrentProcess(), _POWER_THROTTLING, ctypes.byref(state), ctypes.sizeof(state)
        )
    except (AttributeError, OSError):  # a Windows older than the call
        return False
    return bool(done)


def init_worker(load: "SynchronizedArray[float] | None" = None) -> None:
    """Worker start: one BLAS thread (numpy is loaded first, else the limit does nothing), no
    power throttling (worker_throttling_off), and the pool's shared load counter."""
    import numpy  # noqa: F401  (load the BLAS libraries the limit applies to)

    _LIMITS.append(threadpool_limits(limits=int(number("blas_threads")), user_api="blas"))
    if number("worker_throttling_off"):
        set_throttling_off()
    if load is not None:
        _LOAD[:] = [load]


def note_load(cpu_s: float, wall_s: float) -> None:
    """Add one task's CPU and wall seconds to the pool's counter (nothing outside a worker)."""
    if not _LOAD or threading.current_thread() is not threading.main_thread():
        return
    with _LOAD[0].get_lock():
        _LOAD[0][0] += cpu_s
        _LOAD[0][1] += wall_s


class WorkerPool(ProcessPoolExecutor):
    """A process pool that knows how many tasks wait or run, so a team's next type can start its
    search when workers have nothing to do (plan 4 T3)."""

    def __init__(self, workers: int, **kwargs: object) -> None:
        super().__init__(workers, **kwargs)  # type: ignore[arg-type]
        self.workers, self._open, self._changed = workers, 0, threading.Condition()

    def submit(self, fn: Callable, /, *args: object, **kwargs: object) -> Future:
        """submit(), counted until the task ends."""
        with self._changed:
            self._open += 1
            self._changed.notify_all()
        try:
            future = super().submit(fn, *args, **kwargs)
        except BaseException:
            self._ended()
            raise
        future.add_done_callback(self._ended)
        return future

    def _ended(self, _future: Future | None = None) -> None:
        with self._changed:
            self._open -= 1
            self._changed.notify_all()

    def wait_for_idle_worker(self, settle_s: float = 0.0) -> None:
        """Return once fewer tasks are open than there are workers. settle_s: first give another
        thread that long to hand in the tasks of the stage it just began."""
        with self._changed:
            self._changed.wait_for(lambda: self._open > 0, settle_s)
            self._changed.wait_for(lambda: self._open < self.workers)


@contextmanager
def worker_pool(workers: int) -> Iterator[WorkerPool]:
    """Spawned worker processes, each limited to one BLAS thread; warns at the end when they got
    far less CPU than expected (last_load has the numbers)."""
    ctx = multiprocessing.get_context("spawn")
    counter = ctx.Array("d", 2)
    _LAST.clear()
    try:
        with WorkerPool(
            workers, mp_context=ctx, initializer=init_worker, initargs=(counter,)
        ) as pool:
            yield pool
    finally:
        load = Load(counter[0], counter[1], workers)
        _LAST[:] = [load]
        if load.warning:
            log.warning(load.warning)


def last_load() -> dict[str, object]:
    """Load.summary() of the newest pool that ended ({} when there is none)."""
    return _LAST[0].summary() if _LAST else {}
