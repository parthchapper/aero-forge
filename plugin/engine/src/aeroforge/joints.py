"""The forces on every joint of a finished drone and the tube that holds it (plan 4 T6).

A joint is a carbon tube that slides into a sleeve, closed by magnets, with contacts beside it.
Plan 3 draws it; here it gets its place, its forces, its tube and its contacts. The tube is judged
with the stress rule of the spars. A team uses at most three tube sizes.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations
from math import asin, pi, sqrt

import numpy as np

from aeroforge.airplane import quarter_mac_x_m
from aeroforge.constants import constant, number
from aeroforge.docked import TipLoad, tip_loads
from aeroforge.mass import installed_power_w, spar_length_m
from aeroforge.models import Design, Requirements, Surface
from aeroforge.spar_sizing import side_loads_n
from aeroforge.split import BATTERY, CAMERA, Joint, Module, Split, rule
from aeroforge.stock import parts, power_plug, volts
from aeroforge.trim import AeroResult
from aeroforge.wing_points import mid_half, outline

DATA_LINES = "5 V, ground, two data lines"


@dataclass(frozen=True)
class Load:
    """The worst case of one joint."""

    shear_n: float
    bend_nm: float
    case: str


@dataclass(frozen=True)
class Sized:
    """One joint with its forces and what it is made of."""

    module: str
    onto: str
    at_m: tuple[float, float, float]
    cut: str  # "surface0 at 28 % of its span", or "mount"
    load: Load
    need_od_m: float  # the smallest tube that holds it
    most_od_m: float  # the widest the wing has room for here
    contacts: tuple[tuple[str, int, str], ...]  # (part, how many, what for)
    magnets: tuple[str, int]
    od_m: float = 0.0
    margin: float = -1.0


def tubes() -> list[tuple[float, float]]:
    """(OD, ID) [m] of every stock tube, the smallest first."""
    stock = constant("constants", "spar_tubes_m")
    if not isinstance(stock, list):
        raise TypeError("spar_tubes_m must be a list")
    return sorted((float(a), float(b)) for a, b in stock)


def tube_margin(load: Load, od_m: float, id_m: float) -> float:
    """How far a tube is from its limit under a load, with the safety factor of the structure
    check: the smaller of the bending and the shear margin. >= 0 passes."""
    sf = number("structure_safety_factor", "checks")
    inertia, area = pi * (od_m**4 - id_m**4) / 64, pi * (od_m**2 - id_m**2) / 4
    bend = sf * load.bend_nm * od_m / 2 / inertia / number("spar_allowable_pa")
    shear = sf * 2 * load.shear_n / area / rule("module_shear_pa")
    return 1.0 - max(bend, shear)


def smallest_tube(load: Load) -> float:
    """OD [m] of the smallest stock tube that holds a load; more than any tube when none does."""
    fits = (od for od, i_d in tubes() if tube_margin(load, od, i_d) >= 0.0)
    return next(fits, float("inf"))


def wing_load(side_n: float, span_m: float, at: float, tip: TipLoad | None) -> Load:
    """Shear and bending of a half wing at a share `at` of its spar: lift spread as an ellipse,
    and what a mini on the tip adds."""
    own = side_n * (tip.wing_share if tip else 1.0)
    left = sqrt(max(1.0 - at * at, 0.0))
    shear = own * (1.0 - 2.0 / pi * (at * left + asin(min(at, 1.0))))
    beyond = pi / 2 - asin(min(at, 1.0)) - at * left
    bend = 4.0 * own * span_m / pi * (left**3 / 3.0 - at * beyond / 2.0)
    if tip is None:
        return Load(shear, bend, "pull-up or gust")
    arm = (1.0 - at) * span_m + tip.beyond_m
    case = "pull-up, minis docked" if tip.wing_share == 1.0 else "docked, no lift from the mini"
    return Load(shear + tip.force_n, bend + tip.force_n * arm, case)


def _room_od_m(s: Surface, at: float) -> float:
    """The widest tube the wing section holds at a cut."""
    f = np.linspace(0.0, 1.0, s.n_structural)
    chord = float(np.interp(at, f, [c.chord_m for c in s.sections[: s.n_structural]]))
    half = mid_half(outline(s), s.spar.chord_frac)[1] * chord
    return 2.0 * (half - number("spar_skin_thickness_m"))


class Forces:
    """The loads on the joints of one finished drone."""

    def __init__(self, d: Design, req: Requirements, aero: AeroResult) -> None:
        self.d, self.req, self.aero = d, req, aero
        self.side_n = side_loads_n(d, aero)
        self.tips = tip_loads(d, req)
        fast = max(p.speed_ms for p in req.points)
        self.q_pa = 0.5 * aero.flight.rho_kg_m3 * fast**2
        self.g_n = number("gravity_m_s2") * max(
            rule("module_landing_g"), *(p.load_factor for p in req.points)
        )

    def _tail(self, m: Module, joint: Joint) -> Load:
        """Air loads of the tail surfaces of a module, all at their worst together."""
        inside = {p.part.removesuffix("_L").removesuffix("_R") for p in m.pieces}
        halves = {p.part for p in m.pieces}
        shear = bend = 0.0
        for s in self.d.surfaces:
            if s.name not in inside:
                continue
            both = {f"{s.name}_L", f"{s.name}_R"} <= halves or not s.mirrored
            force = rule("module_tail_cl") * self.q_pa * s.area_m2 * (1.0 if both else 0.5)
            back = abs(quarter_mac_x_m(s) - joint.at_m[0])
            out = 4.0 / (3.0 * pi) * spar_length_m(s) * (0.5 if s.mirrored and both else 1.0)
            shear, bend = shear + force, bend + force * max(back, out)
        return Load(shear, bend, "tail at full deflection, top speed")

    def on(self, m: Module, joint: Joint, kg: float, cg_m: np.ndarray) -> Load:
        """The worst case of one joint."""
        if joint.surface is not None and m.kind == "wing":
            s = next(x for x in self.d.surfaces if x.name == joint.surface)
            tips = self.tips.get(s.name, ()) or (None,)
            span = spar_length_m(s)
            cases = [wing_load(self.side_n[s.name], span, joint.station, t) for t in tips]
            return max(cases, key=lambda c: c.bend_nm)
        weight = kg * self.g_n
        arm = 0.0 if m.kind in (BATTERY, CAMERA) else float(abs(cg_m[0] - joint.at_m[0]))
        landing = Load(weight, weight * arm, "hard landing")
        return max(landing, self._tail(m, joint), key=lambda c: (c.bend_nm, c.shear_n))


def contacts_of(d: Design, req: Requirements, m: Module) -> tuple[tuple[str, int, str], ...]:
    """The plugs of a joint: data for every module, power for the battery and for a motor."""
    data = next(p for p in parts("contact") if p.poles == 4)
    out = [(data.name, 1, DATA_LINES)]
    number_of = sum(2 if p.mirrored else 1 for p in d.propulsors)
    amps = installed_power_w(req) / number("motor_efficiency") / number("esc_efficiency") / volts()
    motors = sum(p.part.startswith("prop") for p in m.pieces)
    share = 1.0 if m.kind == BATTERY else motors / number_of
    if share > 0.0:
        plug, count = power_plug(amps * share)
        out.append((plug.name, count, f"battery power, {amps * share:.0f} A"))
    return tuple(out)


def magnets_of(kg: float) -> tuple[str, int]:
    """(magnet, how many) that keep a module from sliding off its joint."""
    pairs = int(rule("module_magnet_pairs"))
    need = kg * number("gravity_m_s2") * rule("module_hold_g")
    pull = pairs * rule("module_magnet_pair_frac")
    row = parts("magnet")
    best = next((p for p in row if p.pull_n * pull >= need), max(row, key=lambda p: p.pull_n))
    return best.name, 2 * pairs


def joints_of(
    split: Split,
    masses: dict[str, tuple[float, np.ndarray]],
    d: Design,
    req: Requirements,
    aero: AeroResult,
) -> list[Sized]:
    """Every joint with its forces and the smallest tube that holds it. masses: what each module
    weighs and its centre, with everything that hangs on it."""
    f, out = Forces(d, req, aero), []
    for m, j in split.joints:
        kg, cg = masses[m.name]
        load = f.on(m, j, kg, cg)
        s = next((x for x in d.surfaces if x.name == j.surface), None)
        out.append(
            Sized(
                m.name,
                j.onto,
                j.at_m,
                f"{s.name} at {j.station:.0%} of its span" if s else "mount",
                load,
                smallest_tube(load),
                _room_od_m(s, j.station) if s else float("inf"),
                contacts_of(d, req, m),
                magnets_of(kg / len(m.joints)),
            )
        )
    return out


def team_sizes(joints: list[Sized]) -> tuple[float, ...]:
    """The tube sizes [m] of a whole team: as few joints as possible without a tube that holds and
    fits, then the least extra tube, then the fewest sizes."""
    ods = [od for od, _ in tubes()]
    most = min(int(rule("module_joint_sizes")), len(ods))

    def cost(sizes: tuple[float, ...]) -> tuple[int, float, int]:
        got = [_pick(j, sizes) for j in joints]
        extra = sum(od - j.need_od_m for od, j in zip(got, joints, strict=True) if od is not None)
        return got.count(None), round(extra, 6), len(sizes)

    sets = [c for n in range(1, most + 1) for c in combinations(ods, n)]
    best = min(sets, key=cost)
    used = {_pick(j, best) for j in joints}
    return tuple(od for od in best if od in used)


def _pick(j: Sized, sizes: tuple[float, ...]) -> float | None:
    """The smallest of the team's sizes that holds and fits a joint."""
    return next((od for od in sorted(sizes) if j.need_od_m <= od <= j.most_od_m), None)


def with_size(j: Sized, sizes: tuple[float, ...]) -> Sized:
    """A joint with its size of the team; without one that fits, the largest and its margin."""
    od = _pick(j, sizes)
    if od is None:
        od = max((s for s in sizes if s <= j.most_od_m), default=min(sizes, default=0.0))
    margin = tube_margin(j.load, od, dict(tubes())[od]) if od else -1.0
    return replace(j, od_m=od, margin=min(margin, (j.most_od_m - od) / od if od else -1.0))
