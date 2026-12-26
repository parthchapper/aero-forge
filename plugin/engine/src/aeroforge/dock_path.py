"""The parts of the docking checks that look at places and paths (plan 4 T5): sliding off, coming in
from the side to the trailing line, the room around the propellers, and a bump of the wingtips."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from aeroforge.constants import number
from aeroforge.docked import RIGHT, dock_offset_m, main_wing, mini_parts, tip_spar_m
from aeroforge.lateral import Group, hold_angles, loads, panelled, roll_per_deg, turned
from aeroforge.mass import spar_length_m
from aeroforge.models import Carries, Design
from aeroforge.shapes import component_points

FAR = 1.0  # the margin of a clearance with nothing near


@dataclass(frozen=True)
class Points:
    """Sampled points of both aircraft with the mini docked on the right [m]."""

    carrier: np.ndarray
    carrier_props: np.ndarray
    mini: np.ndarray
    mini_props: np.ndarray


def sampled(d: Design, c: Carries) -> Points:
    """Points on every part, and on the propeller discs."""
    alone = d.model_copy(update=mini_parts(c.design, RIGHT, dock_offset_m(d, c.design), 0.0))

    def both(x: Design) -> tuple[np.ndarray, np.ndarray]:
        props = {p.name for p in x.propulsors}
        points = component_points(x, include_props=True)
        spin = [v for k, v in points.items() if k.removesuffix("_L").removesuffix("_R") in props]
        rest = component_points(x, include_props=False)
        return np.vstack(list(rest.values())), np.vstack(spin)

    return Points(*both(d), *both(alone))


def _gap_m(a: np.ndarray, b: np.ndarray) -> float:
    return float(cKDTree(a).query(b)[0].min())


def way_out_m(p: Points) -> float:
    """The smallest room above, below, ahead or behind the mini as it slides outward from its
    joint: only what lies farther out than a point of the mini is in that point's way. inf when
    nothing is."""
    still = np.vstack([p.carrier, p.carrier_props])
    moving = np.vstack([p.mini, p.mini_props])
    reach = 5 * number("dock_way_out_clear_m")
    inner = float(p.mini[:, 1].min())
    still = still[still[:, 1] > inner]
    if not len(still):
        return float("inf")
    near = cKDTree(still[:, [0, 2]]).query_ball_point(moving[:, [0, 2]], reach)
    best = float("inf")
    for at, hits in zip(moving, near, strict=True):
        way = still[hits]
        way = way[way[:, 1] > at[1] + reach / 5]  # the two wingtips touch: that is the joint
        if len(way):
            best = min(best, float(np.hypot(way[:, 0] - at[0], way[:, 2] - at[2]).min()))
    return best


def path_end_m() -> float:
    """The wingtip gap at the end of the path: the pin is still clear of the funnel."""
    return number("dock_pin_m") + number("dock_pin_clear_m")


def path_places() -> list[tuple[float, float]]:
    """(behind, outward) of the mini from its docked place [m]: in from the side, then forward."""
    start, end = number("dock_path_start_m"), path_end_m()
    behind = number("dock_path_behind_m")
    return [(behind, start), (behind, 3 * behind / 5), (behind, end), (0.0, end)]


def line_points(d: Design) -> np.ndarray:
    """The trailing line, from the funnel straight back."""
    x = np.linspace(0.0, number("dock_line_m"), 41)
    return tip_spar_m(main_wing(d)) + np.outer(x, [1.0, 0.0, 0.0])


def propeller_room_m(d: Design, p: Points) -> dict[str, float]:
    """The least distance from any propeller to the line and to the other aircraft on the path."""
    line = line_points(d)
    room = {"carrier_propeller_to_line": _gap_m(line, p.carrier_props)}
    to_line, to_other = [], []
    for behind, out in path_places():
        move = np.array([behind, out, 0.0])
        if out <= path_end_m():  # before that, the mini has not reached the line
            to_line.append(_gap_m(line, p.mini_props + move))
        to_other.append(_gap_m(p.carrier, p.mini_props + move))
        to_other.append(_gap_m(p.mini + move, p.carrier_props))
    return room | {
        "mini_propeller_to_line": min(to_line),
        "propeller_to_other_aircraft": min(to_other),
    }


@dataclass(frozen=True)
class Drone:
    """One drone for the solver: its wings, the wing with the ailerons, weight and balance."""

    main: object  # an asb.Wing, mirrored
    others: Group
    weight_n: float
    cg_m: np.ndarray

    def wings(self, flap_deg: float = 0.0) -> Group:
        """All wings; flap_deg raises the outer part of the main one."""
        inner, outer = panelled(self.main)
        share = number("aileron_effect")
        return [inner, *turned([outer], -flap_deg * share), *self.others]


def path_ailerons(
    big: Drone, mini: Drone, by_m: np.ndarray, speed_ms: float, rho_kg_m3: float, flap_deg: float
) -> list[float]:
    """Aileron [deg] the mini (docked, it is moved by by_m) needs at each place of the path, each
    drone at the angle where it carries its own weight alone."""
    wide, small = big.wings(flap_deg), mini.wings()
    a = hold_angles([wide], [big.weight_n], speed_ms, rho_kg_m3)[0]
    b = hold_angles([small], [mini.weight_n], speed_ms, rho_kg_m3)[0]
    held = turned(wide, a)
    each = roll_per_deg(mini.main, speed_ms, rho_kg_m3)
    out = []
    for behind, side in path_places():
        move = by_m + np.array([behind, side, 0.0])
        beside = turned(small, b, (float(move[0]), float(move[1]), float(move[2])))
        load = loads([held, beside], speed_ms, rho_kg_m3)[1]
        out.append(abs(load.roll_nm(mini.cg_m + move)) / each)
    return out


def bump(d: Design, kg: float, c: Carries) -> tuple[float, float, float]:
    """(contact force [N], stress over the allowed one in the carrier's and in the mini's spar)
    when the wingtips meet at dock_bump_ms: the two spars bend like springs until the tips, each
    with its share of the drone's mass, move together."""
    e_mod, share = number("spar_modulus_pa"), number("dock_bump_mass_frac")
    spars = []
    for x in (d, c.design):
        s = main_wing(x)
        inertia = np.pi * (s.spar.od_m**4 - s.spar.id_m**4) / 64
        spars.append((spar_length_m(s), inertia, s.spar.od_m / 2))
    soft = sum(length**3 / (3 * e_mod * inertia) for length, inertia, _ in spars)
    both_kg = share * kg * c.mass_kg / (kg + c.mass_kg)
    force = number("dock_bump_ms") * float(np.sqrt(both_kg / soft))
    limit = number("spar_allowable_pa") / number("structure_safety_factor", "checks")
    used = [force * length * r / inertia / limit for length, inertia, r in spars]
    return force, float(used[0]), float(used[1])
