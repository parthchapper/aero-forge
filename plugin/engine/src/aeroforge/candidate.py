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
from aeroforge.cg_rule import evaluate_placed
from aeroforge.checks import CheckError, CheckReport, evaluate
from aeroforge.constants import constant, number
from aeroforge.descriptor import DescriptorError, body_top_share, desc
from aeroforge.finish import LayoutError
from aeroforge.genome import DecodeError, decode
from aeroforge.mass import BASIS_BASELINE
from aeroforge.mission_fit import fit_unit
from aeroforge.models import Adjust, Brief, Design, Requirements
from aeroforge.resolve import bomb_cap_of, bounds_of
from aeroforge.style import features, packaged_model, score
from aeroforge.workers import note_load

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
    genome: np.ndarray,
    brief: Brief,
    req: Requirements,
    tier: int,
    mass_basis: str = BASIS_BASELINE,
    placed: bool = False,
) -> tuple[Candidate, Design | None]:
    """Candidate and the delivered (prepared) design at the tier, judged at the baseline MTOW (the
    search) or at its own component mass (P1: refine and `check --mass-basis own`). placed: tier 2
    with sized spars and the CG rule (verify and refine, never the search)."""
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
        x_in = np.asarray(genome, float)
        design, report = (
            evaluate_placed(x_in, brief, req, mass_basis)
            if placed
            else evaluate(x_in, brief, req, tier, mass_basis)
        )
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


WALL_CLOCK = "timed out on the wall clock"  # reason of a candidate the wall-clock limit dropped
WALL_CUT: tuple[float, ...] = ()  # pool_desc of a genome the wall-clock limit dropped
_WALL_CUTS = [0]  # wall-clock cut-offs in this process so far


def wall_cuts() -> int:
    """How many tasks the wall-clock safety limit has dropped in this process."""
    return _WALL_CUTS[0]


class Abandoned(BaseException):
    """Raised inside a candidate thread that run_limited gave up on (it ends the thread)."""


def _abort(thread: threading.Thread) -> None:
    """Raise Abandoned in a stuck thread the next time it runs Python code (CPython; a long C call
    ends first). Not killing it would leave it burning the CPU time the next candidate is
    measured by."""
    if thread.ident is not None:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(
            ctypes.c_ulong(thread.ident), ctypes.py_object(Abandoned)
        )


POLL_S = 0.25  # how often a waiting worker looks at the CPU clock (a finished task returns at once)


def run_limited(
    work: Callable[[], _T],
    limit_s: float,
    on_timeout: Callable[[], _T],
    wall_factor: float | None = None,
    on_wall: Callable[[], _T] | None = None,
) -> _T:
    """work() in a daemon thread; on_timeout() when it has used more than limit_s seconds of
    process CPU time (P1: CPU time, not wall-clock, so a machine under load drops the same
    candidates as an idle one) or, as a safety net, wall_factor x limit_s of wall time
    (default candidate_wall_factor): on_wall() then, when given, since the task was not at fault.
    A spawned worker runs one candidate at a time, so its process CPU time is the candidate's.
    The stuck thread cannot be killed, but it is asked to stop (`_abort`): left burning CPU it
    would count against the worker's next candidates; its stack goes to stderr."""
    box: list[tuple[bool, _T | BaseException]] = []

    def target() -> None:
        try:
            box.append((True, work()))
        except BaseException as exc:  # handed to the caller's thread
            box.append((False, exc))

    wall_limit_s = limit_s * (wall_factor or number("candidate_wall_factor"))
    cpu0, wall0 = time.process_time(), time.monotonic()
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    while thread.is_alive():
        thread.join(min(POLL_S, limit_s / 4))
        if time.process_time() - cpu0 > limit_s or time.monotonic() - wall0 > wall_limit_s:
            break
    thread.join(0)
    cpu_s = time.process_time() - cpu0
    note_load(cpu_s, time.monotonic() - wall0)
    if not box:
        faulthandler.dump_traceback(file=sys.stderr, all_threads=True)
        _abort(thread)
        if cpu_s > limit_s:
            return on_timeout()
        _WALL_CUTS[0] += 1
        return (on_wall or on_timeout)()
    ok, value = box[0]
    if not ok:
        assert isinstance(value, BaseException)
        raise value
    return value  # type: ignore[return-value]


def _timed_out(genome: np.ndarray, limit_s: float, wall_factor: float | None = None) -> Candidate:
    """The candidate of a genome that took over limit_s CPU seconds or, with wall_factor, over
    wall_factor x limit_s of wall time (dropped, with a reason that says which)."""
    reason = f"timed out after {limit_s:g} s"
    if wall_factor is not None:
        reason = f"{WALL_CLOCK} after {wall_factor * limit_s:g} s (CPU limit {limit_s:g} s)"
    g = tuple(float(v) for v in genome)
    sys.stderr.write(f"candidate {reason}, genome {list(g)}\n")
    return Candidate(g, None, 0.0, None, None, reason)


def evaluate_candidate(genome: np.ndarray, brief: Brief, req: Requirements, tier: int) -> Candidate:
    """Descriptor of the decoded genome, then the prepared design's checks and style score
    (a candidate over candidate_timeout_s CPU seconds is dropped with a reason)."""
    limit, factor = number("candidate_timeout_s"), number("candidate_wall_factor")
    return run_limited(
        lambda: _checked(genome, brief, req, tier)[0],
        limit,
        lambda: _timed_out(genome, limit),
        factor,
        lambda: _timed_out(genome, limit, factor),
    )


def pool_desc(
    genome: np.ndarray, req: Requirements, bounds: Bounds | None = None
) -> tuple[float, ...] | None:
    """decoded_desc under candidate_timeout_s (None when it does not decode or takes too long,
    WALL_CUT when the wall-clock limit dropped it)."""
    return run_limited(
        lambda: decoded_desc(genome, req, bounds),
        number("candidate_timeout_s"),
        lambda: None,
        on_wall=lambda: WALL_CUT,
    )


def verify_candidate(
    genome: np.ndarray,
    brief: Brief,
    req: Requirements,
    mass_basis: str = BASIS_BASELINE,
    limit_s: float | None = None,
) -> tuple[Candidate, Design | None]:
    """Tier-2 candidate and its delivered design, spars sized to their trimmed load (P2) and the
    CG placed by the CG rule (cg_rule.py); None
    when evaluation failed or timed out. limit_s: CPU-time limit (default candidate_timeout_s;
    refine, which tries many points, passes a tighter one)."""
    limit = number("candidate_timeout_s") if limit_s is None else limit_s
    limit *= number("dock_timeout_factor") if req.carries is not None else 1.0
    factor = number("candidate_wall_factor" if limit_s is None else "refine_wall_factor")
    return run_limited(
        lambda: _checked(genome, brief, req, 2, mass_basis, placed=True),
        limit,
        lambda: (_timed_out(genome, limit), None),
        factor,
        lambda: (_timed_out(genome, limit, factor), None),
    )
