"""A carrier with its minis on (plan 4 T5): weights, motors, and the angles, aileron and thrust that
hold it level and straight."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aeroforge.airplane import wing
from aeroforge.constants import number
from aeroforge.dock_path import Drone
from aeroforge.docked import BOTH, LEFT, RIGHT, dock_offset_m, main_wing, mini_item
from aeroforge.lateral import (
    Motor,
    added,
    halves,
    lifting,
    loads,
    motor_split,
    roll_per_deg,
    turned,
)
from aeroforge.mass import MassItem, cg_range, installed_power_w, total_mass_kg
from aeroforge.mini_file import polar
from aeroforge.models import Brief, Carries, Design, Requirements
from aeroforge.trim import AeroResult


@dataclass(frozen=True)
class State:
    """One row of the autopilot's table."""

    name: str
    speed_ms: float
    mass_kg: float
    cg_m: tuple[float, float, float]
    aileron_deg: float
    thrust_n: dict[str, float]


@dataclass(frozen=True)
class Case:
    """The finished carrier alone, and its mini."""

    design: Design
    brief: Brief
    req: Requirements
    mini: Carries
    items: tuple[MassItem, ...]
    aero: AeroResult

    @property
    def kg(self) -> float:
        """Weight of the carrier alone."""
        return total_mass_kg(self.items)

    @property
    def cruise_ms(self) -> float:
        """The cruise speed of its finished design."""
        return next(p.speed_ms for p in self.req.points if p.id == "P3")

    def drag_n(self, v: float) -> float:
        """Drag of the carrier alone in level flight."""
        weight, rho = self.kg * number("gravity_m_s2"), self.aero.flight.rho_kg_m3
        return power_w(*polar(self.aero), self.design.lifting_area_m2, weight, v, rho) / v

    def held(self, side: str) -> int:
        """How many minis are on."""
        return 2 if side == BOTH else 1

    def docked_items(self, side: str, angle_deg: float = 0.0) -> tuple[MassItem, ...]:
        """The masses with the mini(s) of `side` on, held at an angle."""
        by = dock_offset_m(self.design, self.mini.design, angle_deg=angle_deg)
        return (*self.items, mini_item(self.mini, side, by))

    def drone(self) -> Drone:
        """The carrier for the solver."""
        return as_drone(self.design, self.kg, cg(self.items))

    def mini_drone(self) -> Drone:
        """The mini for the solver, in its own frame."""
        return as_drone(self.mini.design, self.mini.mass_kg, np.asarray(self.mini.cg_m))


def cg(items: tuple[MassItem, ...]) -> np.ndarray:
    fore, aft = cg_range(items)
    return (fore + aft) / 2


def as_drone(d: Design, kg: float, cg_m: np.ndarray) -> Drone:
    main = main_wing(d)
    rest = [wing(s, 0.0, True) for s in d.surfaces if s.name != main.name]
    return Drone(wing(main, 0.0, True), rest, kg * number("gravity_m_s2"), cg_m)


def power_w(cd0: float, k: float, area_m2: float, weight_n: float, v: float, rho: float) -> float:
    """Drag power [W] of a drone in level flight."""
    q_s = 0.5 * rho * v**2 * area_m2
    return (cd0 + k * (weight_n / q_s) ** 2) * q_s * v


def motors_of(d: Design, most_n: float, name: str, move_m: float = 0.0) -> list[Motor]:
    """The motors of one drone, moved sideways, sharing most_n of thrust."""
    at = [
        (f"{name}{p.name}{mark}", s * p.hub_m[1] + move_m)
        for p in d.propulsors
        for mark, s in ((("_L", -1.0), ("_R", 1.0)) if p.mirrored else (("", 1.0),))
    ]
    return [Motor(n, float(y), most_n / len(at)) for n, y in at]


def motors(x: Case, side: str, v: float) -> list[Motor]:
    """Every motor of the docked aircraft and the most it pulls at a speed."""
    usable = number("power_available_frac", "checks") * number("prop_efficiency") / v
    out = motors_of(x.design, installed_power_w(x.req) * usable, "")
    by = float(dock_offset_m(x.design, x.mini.design)[1])
    for s, mark in ((-1.0, LEFT), (1.0, RIGHT)):
        if side in (BOTH, mark):
            out += motors_of(x.mini.design, x.mini.installed_w * usable, f"mini {mark} ", s * by)
    return out


def alone(x: Case) -> State:
    """The carrier without its minis in level flight at cruise. Boxes side by side put its balance
    point off the middle, and a little aileron holds that."""
    v, at, weight = x.cruise_ms, cg(x.items), x.kg * number("gravity_m_s2")
    slope = roll_per_deg(x.drone().main, v, x.aero.flight.rho_kg_m3)
    own = motors_of(x.design, x.drag_n(v), "")
    return State(
        name="alone",
        speed_ms=v,
        mass_kg=x.kg,
        cg_m=(float(at[0]), float(at[1]), float(at[2])),
        aileron_deg=float(-at[1] * weight / slope),
        thrust_n={m.name: m.most_n for m in own},
    )


class Held:
    """The carrier with the mini(s) of `side` on, each held at the angle where it lifts its own
    weight. One lift model and one aileron slope serve every speed."""

    def __init__(self, x: Case, side: str, speed_ms: float) -> None:
        self.x, self.side, self.rho = x, side, x.aero.flight.rho_kg_m3
        self.big, self.small = x.drone(), x.mini_drone()
        self.by = dock_offset_m(x.design, x.mini.design)
        self.groups = [self.big.wings()]
        for s in (RIGHT, LEFT):
            if side in (BOTH, s):
                by = (float(self.by[0]), float(self.by[1]), float(self.by[2]))
                right = turned(self.small.wings(), 0.0, by)
                self.groups.append(right if s == RIGHT else [halves(w)[1] for w in right])
        self.model = lifting(self.groups, speed_ms, self.rho)
        self.aileron = roll_per_deg(self.big.main, speed_ms, self.rho) / speed_ms**2
        self.items = x.docked_items(side)

    def at(self, v: float) -> tuple[float, State, float]:
        """(the mini's angle to the carrier [deg], the state, the busiest motor's share of its
        limit) in level flight at v."""
        x, c, rho, at = self.x, self.x.mini, self.rho, cg(self.items)
        minis = len(self.groups) - 1
        want = [self.big.weight_n, *[self.small.weight_n] * minis]
        angles = self.model.angles(want, v, rho)
        held = [turned(g, a) for g, a in zip(self.groups, angles, strict=True)]
        out = loads(held, v, rho)
        roll = added([o.lifting(w) for o, w in zip(out, want, strict=True)]).roll_nm(at)
        area = c.design.lifting_area_m2
        each = power_w(c.cd0, c.k, area, self.small.weight_n, v, rho) / v
        y = float(self.by[1]) * {BOTH: 0.0, LEFT: -1.0, RIGHT: 1.0}[self.side]
        split = motor_split(motors(x, self.side, v), x.drag_n(v) + minis * each, each * y)
        state = State(
            name="docked" if minis == c.count else "one mini left",
            speed_ms=v,
            mass_kg=total_mass_kg(self.items),
            cg_m=(float(at[0]), float(at[1]), float(at[2])),
            aileron_deg=float(roll / (self.aileron * v**2)),
            thrust_n=split.thrust_n,
        )
        return float(angles[1] - angles[0]), state, split.share
