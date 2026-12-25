"""Roll and yaw balance (plan 4 T5), which the engine's trim does not have: how much aileron and
which motor split keep a lopsided aircraft level and straight, with the vortex-lattice method.

Wings are asb wings. A group is the wings of one drone; its angle turns them all, so two drones that
fly side by side can each be held at the angle where they carry their own weight."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from aeroforge.constants import number
from aeroforge.lazy import LazyModule

asb = LazyModule("aerosandbox")  # imported on first use (about 3 s)

Group = list  # of asb.Wing


@dataclass(frozen=True)
class Load:
    """Force [N] of one group and its moment about the origin [N m]."""

    force_n: np.ndarray
    moment_nm: np.ndarray

    @property
    def lift_n(self) -> float:
        """Upward force."""
        return float(self.force_n[2])

    def roll_nm(self, at_m: np.ndarray) -> float:
        """Rolling moment about a point: positive lowers the left wing."""
        return float((self.moment_nm - np.cross(at_m, self.force_n))[0])

    def lifting(self, lift_n: float) -> Load:
        """The same load made to lift exactly lift_n. A metre from the middle, a tenth of a newton
        too much is a third of a degree of aileron."""
        k = lift_n / self.lift_n
        return Load(self.force_n * k, self.moment_nm * k)


def added(loads: list[Load]) -> Load:
    """Several groups as one."""
    return Load(sum(x.force_n for x in loads), sum(x.moment_nm for x in loads))  # type: ignore[arg-type]


def _moved(w: asb.Wing, xsecs: list, symmetric: bool) -> asb.Wing:
    return asb.Wing(name=w.name, xsecs=xsecs, symmetric=symmetric)


def _section(x: asb.WingXSec, le: np.ndarray, twist_deg: float, chord: float) -> asb.WingXSec:
    return asb.WingXSec(xyz_le=le, chord=chord, twist=twist_deg, airfoil=x.airfoil)


def halves(w: asb.Wing) -> tuple[asb.Wing, asb.Wing]:
    """(right, left) of a mirrored wing as two wings, both listed from left to right."""
    flip = np.array([1.0, -1.0, 1.0])
    left = [_section(x, np.asarray(x.xyz_le) * flip, x.twist, x.chord) for x in reversed(w.xsecs)]
    return _moved(w, list(w.xsecs), False), _moved(w, left, False)


def _level(w: asb.Wing) -> list[float]:
    """How level each section of a wing is: 1 flat, 0 for a fin."""
    le = np.array([x.xyz_le for x in w.xsecs], float)
    step = np.diff(le, axis=0)
    flat = np.abs(step[:, 1]) / np.hypot(step[:, 1], step[:, 2])
    return [float(v) for v in [flat[0], *(flat[:-1] + flat[1:]) / 2, flat[-1]]]


def turned(group: Group, deg: float, offset_m: tuple[float, float, float] = (0, 0, 0)) -> Group:
    """The group turned nose-up by deg, moved by offset_m: a level section twists by all of it and a
    fin by nothing. A mirrored wing that moves sideways becomes its two halves: the solver mirrors
    about the centre line."""
    move = np.asarray(offset_m, float)
    wings = [h for w in group for h in (halves(w) if w.symmetric and move[1] else (w,))]
    return [
        _moved(
            w,
            [
                _section(x, np.asarray(x.xyz_le) + move, x.twist + deg * share, x.chord)
                for x, share in zip(w.xsecs, _level(w), strict=True)
            ],
            w.symmetric,
        )
        for w in wings
    ]


def split(w: asb.Wing, frac: float) -> tuple[asb.Wing, asb.Wing]:
    """(inner, outer) piece of a right half, cut at a share of its span."""
    le = np.array([x.xyz_le for x in w.xsecs], float)
    run = np.concatenate([[0.0], np.cumsum([np.hypot(*(b - a)[1:]) for a, b in pairwise(le)])])
    run = run / run[-1]
    at = np.array([np.interp(frac, run, le[:, k]) for k in range(3)])
    chord = float(np.interp(frac, run, [x.chord for x in w.xsecs]))
    twist = float(np.interp(frac, run, [x.twist for x in w.xsecs]))
    cut = _section(w.xsecs[0], at, twist, chord)
    inner = [x for x, r in zip(w.xsecs, run, strict=True) if r < frac - 1e-9]
    outer = [x for x, r in zip(w.xsecs, run, strict=True) if r > frac + 1e-9]
    return _moved(w, [*inner, cut], False), _moved(w, [cut, *outer], False)


def panelled(main_wing: asb.Wing) -> Group:
    """A mirrored wing as its inner part and its aileron part. The leftover roll and the aileron
    that cancels it are then worked out on the same panels."""
    right, _ = halves(main_wing)
    inner, outer = split(right, 1.0 - number("aileron_span_frac"))
    return [_moved(w, list(w.xsecs), True) for w in (inner, outer)]


def _span_panels(sections: int) -> int:
    """Spanwise panels per section: fine for a plain wing, fewer when a whole aircraft has many
    sections already."""
    fewest, most = int(number("lateral_span_panels_min")), int(number("lateral_span_panels"))
    return int(np.clip(np.ceil(number("lateral_panel_strips") / sections), fewest, most))


def loads(groups: list[Group], speed_ms: float, rho_kg_m3: float) -> list[Load]:
    """Load of every group, all solved together in air of rho flowing along x."""
    wings = [w for g in groups for w in g]
    sections = sum((len(w.xsecs) - 1) * (2 if w.symmetric else 1) for w in wings)
    spans, chords = _span_panels(sections), int(number("lateral_chord_panels"))
    v = asb.VortexLatticeMethod(
        asb.Airplane(wings=wings, xyz_ref=[0, 0, 0], s_ref=1.0, c_ref=1.0, b_ref=1.0),
        asb.OperatingPoint(velocity=speed_ms, alpha=0.0),
        xyz_ref=[0, 0, 0],
        spanwise_resolution=spans,
        chordwise_resolution=chords,
    )
    v.run()
    scale = rho_kg_m3 / float(v.op_point.atmosphere.density())
    force = np.asarray(v.forces_geometry) * scale
    arm = np.asarray(v.vortex_centers)
    out, k = [], 0
    for g in groups:
        n = sum((len(w.xsecs) - 1) * spans * chords * (2 if w.symmetric else 1) for w in g)
        f, a = force[k : k + n], arm[k : k + n]
        out.append(Load(f.sum(axis=0), np.cross(a, f).sum(axis=0)))
        k += n
    return out


@dataclass(frozen=True)
class Lifting:
    """How the lift of each group follows the angles of all of them, per unit of rho v^2. It is
    nearly straight and scales with v^2, so one model serves every speed."""

    base: np.ndarray
    slope: np.ndarray

    def angles(self, lifts_n: list[float], speed_ms: float, rho_kg_m3: float) -> np.ndarray:
        """The angle of each group [deg] at which every one of them lifts what it should, side by
        side."""
        want = np.asarray(lifts_n, float) / (rho_kg_m3 * speed_ms**2)
        return np.linalg.solve(self.slope, want - self.base)


def lifting(groups: list[Group], speed_ms: float, rho_kg_m3: float) -> Lifting:
    """The lift model of groups that fly side by side."""
    step = number("lateral_angle_step_deg")

    def lift(at: np.ndarray) -> np.ndarray:
        turned_groups = [turned(g, a) for g, a in zip(groups, at, strict=True)]
        return np.array([x.lift_n for x in loads(turned_groups, speed_ms, rho_kg_m3)])

    unit = rho_kg_m3 * speed_ms**2
    base = lift(np.zeros(len(groups))) / unit
    steps = step * np.eye(len(groups))
    return Lifting(base, np.column_stack([(lift(s) / unit - base) / step for s in steps]))


def hold_angles(
    groups: list[Group], lifts_n: list[float], speed_ms: float, rho_kg_m3: float
) -> np.ndarray:
    """`Lifting.angles` for a single speed."""
    return lifting(groups, speed_ms, rho_kg_m3).angles(lifts_n, speed_ms, rho_kg_m3)


def roll_per_deg(main_wing: asb.Wing, speed_ms: float, rho_kg_m3: float) -> float:
    """Rolling moment per degree of aileron [N m] of a mirrored wing flying alone. The outer part
    turns by the effective share of the aileron's angle, one side up and the other down."""
    share = number("aileron_effect")
    whole, outer = panelled(main_wing)
    right, left = halves(outer)

    def pieces(deg: float) -> Group:
        return [whole, *turned([right], -deg * share), *turned([left], deg * share)]

    here = np.zeros(3)
    plus = added(loads([pieces(1.0)], speed_ms, rho_kg_m3)).roll_nm(here)
    return abs(plus - added(loads([pieces(0.0)], speed_ms, rho_kg_m3)).roll_nm(here))


@dataclass(frozen=True)
class Motor:
    """One propeller: where it pulls [m from the centre line] and its most thrust [N]."""

    name: str
    y_m: float
    most_n: float


@dataclass(frozen=True)
class SplitResult:
    """Thrust of each motor [N] and the largest share of its limit that any of them needs. A share
    over 1 means the aircraft cannot be kept straight at this speed."""

    thrust_n: dict[str, float]
    share: float


def motor_split(motors: list[Motor], drag_n: float, yaw_nm: float) -> SplitResult:
    """The thrusts that carry the drag and cancel the yaw (sum of drag x its y), with the busiest
    motor as little loaded as possible. No motor brakes.

    Exact, without a solver: with every motor at most at share t, the (drag, yaw) pairs they can
    make fill a polygon that grows with t, and each of its sides belongs to one motor position y:
    the motors on one side of y pull at t, those on the other side not at all. The side that needs
    the largest t decides. (scipy's linprog did this until 2026-12-25: its HiGHS library hangs or
    crashes when called from short-lived threads, as every timed evaluation is.)"""
    pull = np.array([m.most_n for m in motors])
    arm = np.array([m.y_m for m in motors])
    tol = 1e-9 * max(1.0, abs(drag_n), abs(yaw_nm))
    share, best = max(0.0, drag_n / float(pull.sum())), None
    for y in np.unique(arm):
        for side in (1.0, -1.0):
            reach = side * (arm - y)
            need = side * (yaw_nm - y * drag_n)
            most = float(np.sum(pull * np.maximum(reach, 0.0)))
            if need > tol and most <= 0.0:
                return SplitResult({m.name: float("nan") for m in motors}, float("inf"))
            if need > tol and need / most >= share:
                share, best = need / most, (y, reach)
    if best is None:  # no yaw to speak of: every motor pulls the same share
        part = np.full(len(motors), share)
    else:
        y, reach = best
        part = np.where(reach > 0.0, share, 0.0)
        at = arm == y  # the motors at y carry what is left
        part[at] = max(0.0, drag_n - float(np.sum(pull * part))) / float(pull[at].sum())
    thrust = part * pull
    return SplitResult({m.name: float(t) for m, t in zip(motors, thrust, strict=True)}, share)


def most_extra_push(own_arm_m: float, mini_arm_m: float) -> float:
    """The largest share of the carrier's drag that one mini can push on top of its own drag before
    the carrier's motors, own_arm_m out, can no longer keep the aircraft straight."""
    return own_arm_m / (own_arm_m + mini_arm_m)
