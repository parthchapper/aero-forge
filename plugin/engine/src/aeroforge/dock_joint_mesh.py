"""The wingtip joints of a docked aircraft as triangles in its own place, for docked.html (t9)."""

from itertools import pairwise

import numpy as np

from aeroforge.constants import number
from aeroforge.dock_joint import Joint, carrier_joint, mini_joint
from aeroforge.dock_joint_geom import behind, joint_solids, solid_of
from aeroforge.docked import BOTH, FLIP, INNER, LEFT, MINI, RIGHT, main_wing, tip_spar_m
from aeroforge.internals import surface_items
from aeroforge.internals_geom import internal_parts
from aeroforge.joint_shapes import CONE, Shape, rule
from aeroforge.models import Carries, Design

Triangles = tuple[np.ndarray, np.ndarray]


def _triangles(solid: object) -> Triangles:
    v, f = solid.tessellate(rule("joint_mesh_m"), number("tess_angular_rad"))  # type: ignore[attr-defined]
    return np.array([p.toTuple() for p in v]), np.array(f, dtype=np.int64)


def _placed(
    meshes: dict[str, Triangles], at: np.ndarray, turn_rad: float, flip: bool
) -> list[tuple[str, Triangles]]:
    """A joint of a right wingtip at a place: mirrored for a left one, then turned nose up."""
    c, s = np.cos(turn_rad), np.sin(turn_rad)
    turn = np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])
    side = FLIP if flip else np.ones(3)
    return [(n.rstrip("012"), ((v * side) @ turn.T + at, f)) for n, (v, f) in meshes.items()]


def _hooked(mini: Design, air: bool) -> dict[str, Triangles]:
    """The cone in the mini's pocket, and the line from it to the notch in the pin."""
    if not air:
        return {}
    s = mini_joint(mini, air).sizes
    (x, z), r, line = s["pocket"], s["cone"], rule("line_r_m")  # type: ignore[misc]
    long = r * rule("cone_slender")  # type: ignore[operator]
    apex, notch = (x, -0.0005, z), (0.0, s["notch"], 0.0)
    cone = Shape(CONE, (x, -0.0005 - long, z), apex, r, line)  # type: ignore[arg-type]
    root = main_wing(mini).spar.od_m / 2
    way = [apex, (-root - 0.0003, -0.0002, 0.0), (-0.85 * root, 0.6 * s["pin"], 0.0), notch]  # type: ignore[operator]
    ropes = [_triangles(solid_of(Shape(CONE, a, b, line, line))) for a, b in pairwise(way)]
    return {"cone": _triangles(solid_of(cone))} | {f"line{k}": r for k, r in enumerate(ropes)}


def docked_joints(
    whole: Design, carrier: Design, c: Carries, angle_deg: float
) -> list[tuple[str, Triangles]]:
    """Every joint part of the docked aircraft by name, and the spar tubes they sit on."""

    def meshes(j: Joint) -> dict[str, Triangles]:
        return {n.removeprefix("joint_"): _triangles(s) for n, s in joint_solids(j).items()}

    own, wing = tip_spar_m(main_wing(carrier)), main_wing(c.design).name
    big = carrier_joint(carrier, c.design, angle_deg, c.air_docking)
    funnel, pin = meshes(big), meshes(mini_joint(c.design, c.air_docking))
    held = {n: m for n, m in funnel.items() if n not in ("line", "cone")}  # the cone has moved
    here, there = (held if c.side in (BOTH, side) else funnel for side in (RIGHT, LEFT))
    out = _placed(here, own, 0.0, False) + _placed(there, own * FLIP, 0.0, True)
    turn, outer = np.radians(angle_deg), next(s for s in whole.surfaces if s.name == MINI + wing)
    # the mini as it hangs on the right; the left one is its mirror image
    far = np.array(tip_spar_m(outer))
    way = FLIP if c.side == LEFT else np.ones(3)
    docked = _placed(pin | _hooked(c.design, c.air_docking), own, turn, True) + _placed(
        pin, far * way, turn, False
    )
    names = {main_wing(carrier).name, MINI + wing, MINI + wing + INNER}
    items = tuple(it for it in surface_items(whole) if it.item == "spar" and it.owner in names)
    for name, solid in internal_parts(items).items():
        if MINI not in name:
            left = name.endswith("_L")
            for tool in behind(big, own * (FLIP if left else 1.0), left):
                solid = solid.cut(tool)
        out.append(("spar", _triangles(solid)))
    for flip in {BOTH: (1.0, FLIP), LEFT: (FLIP,)}.get(c.side, (1.0,)):
        out += [(n, (v * flip, f)) for n, (v, f) in docked]
    return out
