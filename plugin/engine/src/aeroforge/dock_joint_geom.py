"""The wingtip joint (dock_joint.py) as CAD: one named solid per part and wingtip, the openings in
the end of the wing, and the spar tube cut back behind the funnel."""

import json
import logging
from pathlib import Path

import cadquery as cq
import numpy as np

from aeroforge.dock_joint import Joint, joint_of
from aeroforge.docked import FLIP, main_wing, tip_spar_m
from aeroforge.geom import build_parts, checked_solid, exact_volumes_m3
from aeroforge.hardpoints import containment_failures
from aeroforge.internals import Internal
from aeroforge.internals_geom import internal_parts
from aeroforge.joint_shapes import BALL, BOX, Shape, Skin, rule
from aeroforge.mesh import PartMesh, tessellate
from aeroforge.models import Design, Requirements

log = logging.getLogger(__name__)
PREFIX = "joint_"
Solids = dict[str, cq.Solid]


def solid_of(s: Shape) -> cq.Solid:
    """One shape in the frame of the wingtip."""
    a, b = np.asarray(s.a, float), np.asarray(s.b, float)
    if s.kind == BOX:
        box = cq.Solid.makeBox(*map(float, b), pnt=cq.Vector(*(a - b / 2)))
        up = cq.Vector(a[0], a[1] + 1, a[2])
        return box.rotate(cq.Vector(*a), up, -float(np.degrees(s.r1))) if s.r1 else box
    if s.kind == BALL:
        return cq.Solid.makeSphere(s.r1, cq.Vector(*a), cq.Vector(0, 0, 1), -90, 90, 360)
    long, way = float(np.linalg.norm(b - a)), cq.Vector(*(b - a))
    if abs(s.r1 - s.r2) < 1e-9:
        return cq.Solid.makeCylinder(s.r1, long, cq.Vector(*a), way)
    return cq.Solid.makeCone(s.r1, s.r2, long, cq.Vector(*a), way)


def joint_solids(j: Joint) -> Solids:
    """Every part of a joint in the frame of the wingtip."""
    out = {}
    for p in j.parts:
        made, *more = [solid_of(s) for s in p.shapes if not s.cut]
        shape = made.fuse(*more) if more else made
        cuts = [solid_of(s) for s in p.shapes if s.cut]
        out[p.name] = checked_solid(p.name, shape.cut(*cuts) if cuts else shape)
    return out


def placed(
    solid: cq.Solid, at_m: np.ndarray, turn_rad: float = 0.0, flip: bool = False
) -> cq.Solid:
    """The solid of a right wingtip at a place: turned nose up, and mirrored for a left one."""
    out = solid.mirror("XZ") if flip else solid
    if turn_rad:
        out = out.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), float(np.degrees(turn_rad)))
    return out.translate(cq.Vector(*map(float, at_m)))


def with_joints(d: Design, req: Requirements, angle_deg: float, parts: Solids) -> Solids:
    """The CAD parts of a drone that docks with the joint on both wingtips; any other's as they
    are."""
    j = joint_of(d, req, angle_deg)
    if j is None:
        return parts
    wing, out = main_wing(d), dict(parts)
    at = tip_spar_m(wing)
    for name, solid in joint_solids(j).items():
        out[f"{name}_R"] = checked_solid(name, placed(solid, at))
        out[f"{name}_L"] = checked_solid(name, placed(solid, at * FLIP, flip=True))
    for side, there, flip in (("R", at, False), ("L", at * FLIP, True)):
        opened = [placed(solid_of(s), there, flip=flip) for s in j.open]
        skin, spar = f"{wing.name}_{side}", f"spar_{wing.name}_{side}"
        for name, cuts in ((skin, opened), (spar, behind(j, there, flip))):
            if name not in out or not cuts:
                continue
            out[name] = _opened(name, out[name], cuts)
    return dict(sorted(out.items()))


def _opened(name: str, whole: cq.Solid, cuts: list[cq.Solid]) -> cq.Solid:
    """The part with its openings; whole, with a warning, when OCC cannot cut it."""
    try:
        return checked_solid(name, whole.cut(*cuts))
    except Exception as exc:  # OCC raises untyped errors too
        log.warning("%s: no opening for the joint: %s", name, exc)
        return whole


def behind(j: Joint, at_m: np.ndarray, flip: bool = False) -> list[cq.Solid]:
    """What is taken off the end of a spar tube to make room for the funnel, for the wingtip whose
    spar ends at at_m."""
    cut = j.sizes.get("cut")
    if not isinstance(cut, float):
        return []
    return [placed(solid_of(Shape(BOX, (0.0, 0.5 - cut, 0.0), (0.4, 1.0, 0.2))), at_m, flip=flip)]


def held_angle_deg(check: Path) -> float:
    """The angle a carrier holds its minis at, from the check.json of its finalist; 0 without
    docking checks."""
    if not check.is_file():
        return 0.0
    rows = json.loads(check.read_text(encoding="utf-8"))["checks"]
    found = [r["detail"].get("angle_deg", 0.0) for r in rows if r["id"] == "dock_joint"]
    return float(found[0]) if found else 0.0


def cad_of(
    d: Design, req: Requirements | None, items: tuple[Internal, ...], check: Path
) -> tuple[Solids, list[PartMesh], list[str]]:
    """(every CAD part of a drone, their meshes, the inner parts that do not stay inside the skin).
    A drone that docks gets its wingtip joints, unless req is None."""
    parts = dict(sorted({**build_parts(d), **internal_parts(items)}.items()))
    exact, outside = exact_volumes_m3(d), containment_failures(d, items)
    if req is not None and joint_of(d, req) is not None:
        angle = held_angle_deg(check)
        parts = with_joints(d, req, angle, parts)
        exact.pop(f"{main_wing(d).name}_R", None)  # it has openings now
        outside += sticking_out(d, req, angle)
    return parts, tessellate(parts, exact), outside


def sticking_out(d: Design, req: Requirements, angle_deg: float) -> list[str]:
    """The parts of the joint that come nearer to the skin than they may, or leave it."""
    j = joint_of(d, req, angle_deg)
    if j is None:
        return []
    k = Skin(main_wing(d))
    return [p.name for p in j.parts if k.room_m(*p.shapes) < rule("joint_skin_m")]
