"""One search candidate: decode → descriptor → tier-1 prepare and checks → style (SPEC §9).

A failure becomes a result with a reason; it never raises into the search loop (RULES)."""

import ctypes
import faulthandler
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

import numpy as np

from aeroforge.aero import AeroError
from aeroforge.bounds import Bounds
from aeroforge.checks import CheckError, CheckReport, evaluate
from aeroforge.constants import constant, number
from aeroforge.descriptor import DescriptorError, body_top_share, desc
from aeroforge.finish import LayoutError
from aeroforge.genome import DecodeError, decode
from aeroforge.mission_fit import fit_unit
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.resolve import bomb_cap_of, bounds_of
from aeroforge.style import features, packaged_model, score

_T = TypeVar("_T")

OVER_CAP = "body_top_share over bomb_cap"
REASON_CHARS = 120
CANDIDATE_ERRORS = (
    AeroError,
    CheckError,
    DecodeError,
    DescriptorError,
    LayoutError,
    np.linalg.LinAlgError,
    ValueError,
    ZeroDivisionError,
)


def passable_bar() -> frozenset[str]:
    """Check ids of the step-4 bar (checks.yaml passable_checks)."""
    bar = constant("checks", "passable_checks")
    if not isinstance(bar, list):
        raise CheckError("checks.yaml passable_checks must be a list")
    return frozenset(str(b) for b in bar)


@dataclass(frozen=True)
class Candidate:
    """Search result of one genome; report and adjust are None when evaluation failed."""

    genome: tuple[float, ...]
    desc: tuple[float, ...] | None
    style: float
    report: CheckReport | None
    adjust: Adjust | None
    reason: str | None
    over_cap: float = 0.0  # body_top_share above the bomb cap, when rejected for it
    fit: float = 0.5  # rule-based mission fit on 0-1 (U7); neutral until a design is evaluated

    @property
    def looks(self) -> float:
        """Combined looks score for ranking finalists: weighted style and mission fit (U7). It
        only orders qualifiers; the style floor, the bomb cap and the checks do not see it."""
        ws, wf = number("looks_weight_style"), number("looks_weight_fit")
        return (ws * self.style + wf * self.fit) / (ws + wf)

    @property
    def passable(self) -> bool:
        """Every check of the step-4 bar passes (user Deviation §14.3)."""
        return self.report is not None and self.report.passable

    @property
    def bar_violation(self) -> float:
        """Sum of negative margins over the passable-bar checks (inf when evaluation failed)."""
        if self.report is None:
            return float("inf")
        bar = frozenset(self.report.bar) or passable_bar()
        return float(sum(max(0.0, -c.margin) for c in self.report.checks if c.id in bar))


def decoded_desc(
    genome: np.ndarray, req: Requirements, bounds: Bounds | None = None
) -> tuple[float, ...] | None:
    """Descriptor of the genome decoded inside the control bounds (None: the full ranges, as
    references use), None when it does not decode."""
    try:
        return tuple(float(v) for v in desc(decode(genome, req, Adjust(bounds=bounds))))
    except CANDIDATE_ERRORS:
        return None


def _checked(
    genome: np.ndarray, brief: Brief, req: Requirements, tier: int
) -> tuple[Candidate, Design | None]:
    """Candidate and the delivered (prepared) design at the tier."""
    g = tuple(float(v) for v in genome)
    bounds = bounds_of(brief)
    try:
        x = tuple(float(v) for v in desc(decode(genome, req, Adjust(bounds=bounds))))
    except CANDIDATE_ERRORS as exc:
        why = f"genome does not decode: {type(exc).__name__}: {str(exc)[:REASON_CHARS]}"
        return Candidate(g, None, 0.0, None, None, why), None
    cap = bomb_cap_of(brief)
    share = body_top_share(np.array(x))
    if share > cap:  # early reject: no checks are spent on a bomb
        return Candidate(g, x, 0.0, None, None, f"{OVER_CAP} {cap:.2f}", share - cap), None
    try:
        design, report = evaluate(np.asarray(genome, float), brief, req, tier)
    except CANDIDATE_ERRORS as exc:
        return Candidate(g, x, 0.0, None, None, f"{type(exc).__name__}: {exc}"), None
    adjust = Adjust(
        body_shift_m=report.body_shift_m,
        fin_scale=report.fin_scale,
        add_fin=report.added_fin,
        incidence_deg=report.incidence_deg,
        bounds=bounds,
    )
    style = score(features(design), packaged_model())
    return Candidate(g, x, style, report, adjust, None, fit=fit_unit(brief, design)), design


def _stop(thread: threading.Thread) -> None:
    """Raise SystemExit in a timed-out thread (its target catches it and ends).
    shortcut: it fires at the thread's next Python bytecode, so a thread inside one long C call
    (OCC, BLAS) runs on until that call returns; respawn the worker if that shows in searches."""
    if thread.ident is None:
        return
    tid = ctypes.c_ulong(thread.ident)
    if ctypes.pythonapi.PyThreadState_SetAsyncExc(tid, ctypes.py_object(SystemExit)) > 1:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(tid, None)  # CPython: undo if >1 matched


def run_limited(work: Callable[[], _T], limit_s: float, on_timeout: Callable[[], _T]) -> _T:
    """work() in a daemon thread; on_timeout() when it has used limit_s seconds of process CPU
    time (P1: CPU time does not vary with host load, so a seed gives the same finalists) or
    candidate_wall_factor x limit_s of wall-clock time (safety limit for a blocked task).
    A timed-out thread's stack goes to stderr and it is stopped (`_stop`), so its CPU does not
    count against the worker's later candidates (P1 audit A2)."""
    box: list[tuple[bool, _T | BaseException]] = []

    def target() -> None:
        try:
            box.append((True, work()))
        except BaseException as exc:  # handed to the caller's thread
            box.append((False, exc))

    thread = threading.Thread(target=target, daemon=True)
    cpu0, wall0 = time.process_time(), time.monotonic()
    wall_s, poll_s = number("candidate_wall_factor") * limit_s, number("candidate_poll_s")
    thread.start()
    while thread.is_alive():
        if time.process_time() - cpu0 >= limit_s or time.monotonic() - wall0 >= wall_s:
            break
        thread.join(poll_s)
    if not box:
        faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        _stop(thread)
        return on_timeout()
    ok, value = box[0]
    if not ok:
        assert isinstance(value, BaseException)
        raise value
    return value  # type: ignore[return-value]


def _timed_out(genome: np.ndarray) -> Candidate:
    """The candidate of a genome that took over candidate_timeout_s (dropped, reason says so)."""
    limit = number("candidate_timeout_s")
    g = tuple(float(v) for v in genome)
    sys.stderr.write(f"candidate timed out after {limit:g} s, genome {list(g)}\n")
    return Candidate(g, None, 0.0, None, None, f"timed out after {limit:g} s")


def evaluate_candidate(genome: np.ndarray, brief: Brief, req: Requirements, tier: int) -> Candidate:
    """Descriptor of the decoded genome, then the prepared design's checks and style score
    (a candidate over candidate_timeout_s is dropped with a reason)."""
    return run_limited(
        lambda: _checked(genome, brief, req, tier)[0],
        number("candidate_timeout_s"),
        lambda: _timed_out(genome),
    )


def pool_desc(
    genome: np.ndarray, req: Requirements, bounds: Bounds | None = None
) -> tuple[float, ...] | None:
    """decoded_desc under candidate_timeout_s (None when it does not decode or takes too long)."""
    return run_limited(
        lambda: decoded_desc(genome, req, bounds), number("candidate_timeout_s"), lambda: None
    )


def verify_candidate(
    genome: np.ndarray, brief: Brief, req: Requirements
) -> tuple[Candidate, Design | None]:
    """Tier-2 candidate and its delivered design (None when evaluation failed or timed out)."""
    return run_limited(
        lambda: _checked(genome, brief, req, 2),
        number("candidate_timeout_s"),
        lambda: (_timed_out(genome), None),
    )
