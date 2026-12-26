"""The docked aircraft (plan 4 T5): a carrier's Design with the parts of its minis added, the inner
wingtip of each mini against a wingtip of the carrier. Two minis are mirrored parts; one mini is
unmirrored parts on one side. Nothing here changes either drone's own design."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aeroforge.constants import number
from aeroforge.mass import MassItem
from aeroforge.models import (
    Body,
    Carries,
    Design,
    Polyhedron,
    Propulsor,
    Requirements,
    Section,
    Surface,
    Vec3,
)
from aeroforge.style import wing_surfaces
from aeroforge.wing_points import spar_path_m

MINI = "mini_"  # every part of a docked mini starts with it
INNER = "_in"  # the half of a mirrored mini part that is nearer to the carrier
BOTH, LEFT, RIGHT = "both", "left", "right"

Part = Surface | Body | Propulsor


def main_wing(d: Design) -> Surface:
    """The wing whose tip is the farthest out: the one a mini can dock on."""
    return max(wing_surfaces(d), key=lambda s: tip(s).le_m[1])


def tip(s: Surface) -> Section:
    """The last section that carries the spar."""
    return s.sections[s.n_structural - 1]


def tip_spar_m(s: Surface) -> np.ndarray:
    """Where the spar ends at the (right) wingtip: the pin and the funnel are in line with it."""
    return spar_path_m(s)[-1]


def tip_angle_deg(s: Surface) -> float:
    """How far the last wing panel is from level [deg]."""
    a, b = (np.asarray(c.le_m) for c in s.sections[s.n_structural - 2 : s.n_structural])
    return float(np.degrees(np.arctan2(b[2] - a[2], b[1] - a[1])))


def _vec(v: np.ndarray) -> Vec3:
    return (float(v[0]), float(v[1]), float(v[2]))


FLIP = np.array([1.0, -1.0, 1.0])


def _flipped_solid(p: Polyhedron | None) -> Polyhedron | None:
    """Flat faces mirrored left to right; the loops turn round so they still face outward."""
    if p is None:
        return None
    return Polyhedron(
        vertices_m=tuple(_vec(np.asarray(v) * FLIP) for v in p.vertices_m),
        faces=tuple(tuple(reversed(f)) for f in p.faces),
    )


def flipped(part: Part) -> Part:
    """The part mirrored left to right, as an unmirrored part."""
    if isinstance(part, Surface):
        secs = tuple(
            c.model_copy(update={"le_m": _vec(np.asarray(c.le_m) * FLIP), "cant_deg": -c.cant_deg})
            for c in part.sections
        )
        new = {"sections": secs, "cant_deg": -part.cant_deg}
    elif isinstance(part, Body):
        new = {
            "nose_m": _vec(np.asarray(part.nose_m) * FLIP),
            "facets": _flipped_solid(part.facets),
        }
    else:
        new = {k: _vec(np.asarray(getattr(part, k)) * FLIP) for k in ("hub_m", "attach_m")}
    return part.model_copy(update={**new, "mirrored": False})


def _turned(s: Surface, angle_deg: float) -> Surface:
    """A surface of a mini held at an angle. A fin does not turn with the wing."""
    level = float(np.cos(np.radians(s.cant_deg)))
    return s.model_copy(update={"incidence_deg": s.incidence_deg + level * angle_deg})


def _moved(part: Part, by_m: np.ndarray, angle_deg: float) -> Part:
    """The part moved, a surface also held at the mini's angle. Bodies keep level: the angle is a
    few degrees, and only wings feel it."""
    if isinstance(part, Surface):
        secs = tuple(
            c.model_copy(update={"le_m": _vec(np.asarray(c.le_m) + by_m)}) for c in part.sections
        )
        return _turned(part, angle_deg).model_copy(update={"sections": secs})
    keys = ("nose_m",) if isinstance(part, Body) else ("hub_m", "attach_m")
    return part.model_copy(update={k: _vec(np.asarray(getattr(part, k)) + by_m) for k in keys})


def _halves(part: Part, pairs: frozenset[str]) -> list[Part]:
    """The part of a mini as unmirrored parts with their docked names: the outer and the inner half
    when it is mirrored. pairs: the mini's mirrored bodies (their halves have two names)."""

    def named(p: Part, suffix: str) -> Part:
        new: dict[str, object] = {"name": f"{MINI}{p.name}{suffix}"}
        if not isinstance(p, Body):
            new["host"] = f"{MINI}{p.host}{suffix if p.host in pairs else ''}"
        if isinstance(p, Surface):  # a docked mini holds its flaps still
            new |= {"control": None, "joined_to": None}
        return p.model_copy(update=new)

    if not part.mirrored:
        return [named(part, "")]
    return [
        named(part.model_copy(update={"mirrored": False}), ""),
        named(flipped(part), INNER),
    ]


def dock_offset_m(
    carrier: Design, mini: Design, gap_m: float = 0.0, angle_deg: float = 0.0
) -> np.ndarray:
    """How far a mini moves from its own centre line to sit on the right wingtip: spar end against
    spar end, gap_m apart, with its wings held at angle_deg (they turn about their leading edge,
    so the spar end moves with the angle)."""
    joint = tip_spar_m(main_wing(carrier))
    own = tip_spar_m(_turned(main_wing(mini), angle_deg)) * FLIP
    return joint - own + np.array([0.0, gap_m, 0.0])


def mini_parts(
    mini: Design, side: str, by_m: np.ndarray, angle_deg: float
) -> dict[str, tuple[Part, ...]]:
    """Every part of the docked mini(s) by kind, ready to join a Design. The boxes inside a mini
    are left out: its own checks have judged them."""
    pairs = frozenset(b.name for b in mini.bodies if b.mirrored)

    def place(parts: tuple[Part, ...]) -> tuple[Part, ...]:
        out = [_moved(h, by_m, angle_deg) for p in parts for h in _halves(p, pairs)]
        if side == LEFT:
            out = [flipped(p) for p in out]
        if side == BOTH:
            out = [p.model_copy(update={"mirrored": True}) for p in out]
        return tuple(out)

    kinds = ("surfaces", "bodies", "propulsors")
    return {kind: place(getattr(mini, kind)) for kind in kinds}


def docked_design(
    carrier: Design, mini: Design, side: str, angle_deg: float = 0.0, gap_m: float = 0.0
) -> Design:
    """The whole aircraft with its mini(s) on. side: both, left or right."""
    parts = mini_parts(mini, side, dock_offset_m(carrier, mini, gap_m, angle_deg), angle_deg)
    count = 2 if side == BOTH else 1
    note = f"docked: {count} mini(s), {side}, held at {angle_deg:+.1f} deg"
    return carrier.model_copy(
        update={
            **{k: (*getattr(carrier, k), *v) for k, v in parts.items()},
            "lifting_area_m2": carrier.lifting_area_m2 + count * mini.lifting_area_m2,
            "notes": (*carrier.notes, note),
        }
    )


def mini_item(c: Carries, side: str, by_m: np.ndarray) -> MassItem:
    """The docked mini(s) as one mass item. A pair sits on the centre line, as everywhere in the
    engine."""
    x, y, z = np.asarray(c.cg_m) + by_m
    y = {BOTH: 0.0, LEFT: -y, RIGHT: y}[side]
    count = 2 if side == BOTH else 1
    return MassItem(name=f"{MINI}{c.name}", mass_kg=count * c.mass_kg, xyz_m=(x, y, z))


@dataclass(frozen=True)
class TipLoad:
    """One load case of a mini on a wingtip: its pull [N], how far beyond the tip it acts, and the
    share of the wing's own checked load that goes with it."""

    force_n: float
    beyond_m: float
    wing_share: float


def tip_loads(d: Design, req: Requirements) -> dict[str, tuple[TipLoad, ...]]:
    """The two cases the spar of a drone that docks is sized for, by wing name; {} for any other:
    the pull-up with the mini's lift 30 % off, and 1.5 g with no lift from the mini. A mini feels
    the same two forces at the tip it hangs on (plan 4 T6)."""
    c = req.carries
    if c is None:
        return _own_tip_loads(d, req) if req.dock_kg is not None else {}
    wing = main_wing(d)
    pull_g = max(p.load_factor for p in req.points)
    weight = c.mass_kg * number("gravity_m_s2")
    beyond = abs(float(c.cg_m[1] - (tip_spar_m(main_wing(c.design)) * FLIP)[1]))
    off, dead = number("dock_lift_off_frac"), number("dock_no_lift_g")
    return {
        wing.name: (
            TipLoad(off * pull_g * weight, beyond, 1.0),
            TipLoad(dead * weight, beyond, dead / pull_g),
        )
    }


def _own_tip_loads(d: Design, req: Requirements) -> dict[str, tuple[TipLoad, ...]]:
    """The forces of `tip_loads` on the wing of the mini itself, held by its tip."""
    weight = (req.finished_kg or req.mtow_kg) * number("gravity_m_s2")
    pull_g = max(p.load_factor for p in req.points)
    return {
        main_wing(d).name: (
            TipLoad(number("dock_lift_off_frac") * pull_g * weight, 0.0, 1.0),
            TipLoad(number("dock_no_lift_g") * weight, 0.0, 0.0),
        )
    }


def joint_xyz_m(d: Design) -> Vec3:
    """The centre of the two wingtip joints of a drone (on its centre line)."""
    at = tip_spar_m(main_wing(d))
    return (float(at[0]), 0.0, float(at[2]))
