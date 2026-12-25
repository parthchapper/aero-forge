"""T5: the roll and yaw balance, on the planner's case: a straight 1.46 x 0.16 m wing at 1.305 kg
and a 0.8 x 0.1 m mini at 0.705 kg, both NACA 4412."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from aeroforge import lateral
from aeroforge.lateral import (
    Motor,
    added,
    hold_angles,
    loads,
    most_extra_push,
    motor_split,
    panelled,
    roll_per_deg,
    turned,
)

RHO, G = 1.225, 9.80665
CARRIER_N, MINI_N = 1.305 * G, 0.705 * G
CRUISE_MS, SLOW_MS = 14.4, 11.0
MINI_ARM_M = 0.73 + 0.4


def _wing(span_m: float, chord_m: float) -> Any:  # noqa: ANN401 (an asb.Wing)
    """A straight wing with its quarter chord on x = 0."""
    import aerosandbox as asb

    foil = asb.Airfoil("naca4412")
    xsecs = [
        asb.WingXSec(xyz_le=[-chord_m / 4, y, 0], chord=chord_m, twist=0.0, airfoil=foil)
        for y in (0.0, span_m / 2)
    ]
    return asb.Wing(name="w", xsecs=xsecs, symmetric=True)


def _leftover_nm(speed_ms: float, sides: tuple[int, ...]) -> float:
    """Roll about the common centre of gravity with a mini on each of `sides`, everyone lifting
    their own weight."""
    minis = [turned([_wing(0.8, 0.1)], 0.0, (0, s * MINI_ARM_M, 0)) for s in sides]
    groups = [panelled(_wing(1.46, 0.16)), *minis]
    lifts = [CARRIER_N, *[MINI_N] * len(sides)]
    angles = hold_angles(groups, lifts, speed_ms, RHO)
    out = loads([turned(g, a) for g, a in zip(groups, angles, strict=True)], speed_ms, RHO)
    assert [x.lift_n for x in out] == pytest.approx(lifts, rel=0.03)
    out = [x.lifting(n) for x, n in zip(out, lifts, strict=True)]
    y = MINI_N * MINI_ARM_M * sum(sides) / sum(lifts)
    return added(out).roll_nm(np.array([0.0, y, 0.0]))


def test_one_mini_leaves_a_roll_that_a_little_aileron_holds() -> None:
    left = _leftover_nm(CRUISE_MS, (1,))
    assert abs(left) == pytest.approx(0.36, rel=0.10)
    aileron = abs(left) / roll_per_deg(_wing(1.46, 0.16), CRUISE_MS, RHO)
    assert aileron == pytest.approx(1.7, rel=0.10)
    slow = abs(_leftover_nm(SLOW_MS, (1,))) / roll_per_deg(_wing(1.46, 0.16), SLOW_MS, RHO)
    assert slow == pytest.approx(2.9, rel=0.10)


def test_two_minis_leave_no_roll_and_no_yaw() -> None:
    assert _leftover_nm(CRUISE_MS, (1, -1)) == pytest.approx(0.0, abs=1e-6)
    motors = [Motor("L", -0.45, 5.0), Motor("R", 0.45, 5.0), Motor("mL", -1.13, 3.0)]
    motors.append(Motor("mR", 1.13, 3.0))
    even = motor_split(motors, 1.64, 0.0)
    assert even.thrust_n["L"] == pytest.approx(even.thrust_n["R"], abs=1e-6)
    assert even.share == pytest.approx(1.64 / 16.0)


def test_coming_in_to_dock_the_mini_needs_about_4_degrees() -> None:
    """The plan gives no speed for its 4.1 degrees. It is the slow one: at 14.4 m/s the same case
    needs 2.4, and the roll of the carrier's wake does not change with the speed."""
    big, mini = panelled(_wing(1.46, 0.16)), panelled(_wing(0.8, 0.1))
    alone = [hold_angles([g], [n], SLOW_MS, RHO)[0] for g, n in ((big, CARRIER_N), (mini, MINI_N))]
    y = 0.73 + 0.02 + 0.4
    out = loads([turned(big, alone[0]), turned(mini, alone[1], (0.25, y, 0))], SLOW_MS, RHO)
    aileron = abs(out[1].roll_nm(np.array([0.25, y, 0]))) / roll_per_deg(
        _wing(0.8, 0.1), SLOW_MS, RHO
    )
    assert aileron == pytest.approx(4.1, rel=0.10)


def test_a_mini_can_push_28_percent_of_the_carriers_drag() -> None:
    assert most_extra_push(0.45, MINI_ARM_M) == pytest.approx(0.28, abs=0.01)
    drag, mini_drag = 1.0, 0.4
    big = [Motor("L", -0.45, 9.0), Motor("R", 0.45, 9.0)]
    # everything the mini adds beyond its own drag turns the nose away from it
    ok = motor_split([*big, Motor("m", MINI_ARM_M, 9.0)], drag + mini_drag, mini_drag * MINI_ARM_M)
    assert ok.share < 0.1
    pushes = ok.thrust_n["m"] - mini_drag
    assert -mini_drag <= pushes <= 0.28 * drag + 1e-6
    assert ok.thrust_n["L"] >= ok.thrust_n["R"] - 1e-9 or pushes <= 0.0
    lost = motor_split([Motor("m", MINI_ARM_M, 9.0)], drag, 0.0)
    assert lost.share == float("inf")  # one motor out on a wing cannot fly straight


def test_the_motor_split_is_exact() -> None:
    """The busiest motor's share, worked out by hand, and thrusts that add up."""
    four = [
        Motor("a", -1.0, 4.0),
        Motor("b", -0.5, 8.0),
        Motor("c", 0.5, 8.0),
        Motor("d", 1.0, 4.0),
    ]
    turn = motor_split(four, 6.0, 4.0)
    pulls = np.array(list(turn.thrust_n.values()))
    assert pulls.sum() == pytest.approx(6.0)
    assert pulls @ [-1.0, -0.5, 0.5, 1.0] == pytest.approx(4.0)
    assert turn.share == pytest.approx(max(pulls / [4.0, 8.0, 8.0, 4.0]))
    assert motor_split(four, 1.0, 2.0).share == float("inf")  # more yaw than drag x arm


def test_no_solver_that_hangs_in_short_threads() -> None:
    """scipy's linprog (HiGHS) hung a carrier's refine for hours: every evaluation runs in a new
    thread, and HiGHS does not survive the end of the thread that called it."""
    source = Path(lateral.__file__).parent
    users = [f.name for f in source.glob("*.py") if "import linprog" in f.read_text("utf-8")]
    assert users == []
