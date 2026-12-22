"""Printed pieces of a design (P9): which parts are printed, how each is cut and placed.

Surfaces and bodies whose part class is printed (P8 assignment) are split by `print_split`;
printed internals (motor mounts, the landing skid) keep their bolt holes and go whole. A part is
cut into the fewest pieces (up to print_max_pieces) that each fit the bed."""

from dataclasses import dataclass

import cadquery as cq
import numpy as np

from aeroforge.constants import number
from aeroforge.geom import build_parts
from aeroforge.hardpoints import hardpoints
from aeroforge.internals_geom import internal_parts
from aeroforge.models import Design, Requirements, instance_names
from aeroforge.print_build import assignment, is_printed, printers
from aeroforge.print_orient import Placement, place
from aeroforge.print_split import (
    Axis,
    body_axis,
    bore,
    cut_positions,
    dowel_points,
    spar_channel,
    split,
    stations,
    surface_axis,
    sweep_line,
)


@dataclass
class Printed:
    """One piece ready to export: part, index, material, solid [m], placement, neighbours."""

    name: str
    part: str
    material: str
    solid: cq.Solid
    placement: Placement
    joints: list[str]
    dowels: int


def mesh_mm(solid: cq.Solid, coarse: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Triangle mesh of a solid in millimetres (coarse: the placement search's tolerance)."""
    key = "print_place_tolerance_m" if coarse else "print_mesh_tolerance_m"
    verts, tris = solid.tessellate(number(key))
    v = np.array([p.toTuple() for p in verts]) * 1000.0
    return v, np.array(tris, dtype=int)


def _ups(axis: Axis, is_surface: bool, sweep: np.ndarray | None = None) -> list[np.ndarray]:
    """Up candidates: a surface piece stands with its span vertical, square or along its swept
    quarter-chord line (root or tip down); any other piece may lie on any side."""
    if is_surface:
        lines = [axis.direction] + ([sweep] if sweep is not None else [])
        return [s * u for u in lines for s in (1, -1)]
    return [np.array(v, float) * s for v in np.eye(3) for s in (1, -1)]


def _placements(pieces: list[cq.Solid], ups: list[np.ndarray], bed: np.ndarray) -> list[Placement]:
    out = []
    for p in pieces:
        v, f = mesh_mm(p, coarse=True)
        out.append(place(v, f, ups, bed))
    return out


def _keep_out(d: Design, axis: Axis, is_surface: bool) -> list[tuple[float, float]]:
    """Mount positions a body cut must not pass through, as intervals along its axis [m]."""
    if is_surface:
        return []
    half = number("print_mount_keep_out_m")
    xs = [(np.array(p.attach_m) - axis.origin) @ axis.direction for p in d.propulsors]
    return [(float(x) - half, float(x) + half) for x in xs]


def cut_part(
    solid: cq.Solid,
    axis: Axis,
    ribs: list[float],
    keep: list[tuple[float, float]],
    ups: list[np.ndarray],
    bed: np.ndarray,
    chord_dir: np.ndarray,
) -> tuple[list[cq.Solid], list[Placement], int]:
    """The fewest pieces that all fit, each cut bored with dowels; (pieces, placements, holes)."""
    pieces, places, holes = [solid], _placements([solid], ups, bed), 0
    usable = (bed[2] - 2 * number("print_bed_margin_mm")) / 1000.0
    n = max(1, int(np.ceil((axis.hi - axis.lo) / usable)) - 1)  # the next try is the height bound
    while not all(p.fits for p in places) and n < int(number("print_max_pieces")):
        n += 1
        cuts = cut_positions(axis, n, ribs, keep)
        bored, holes = solid, 0
        for c in cuts:
            centres = dowel_points(bored, axis, c, chord_dir)
            bored, holes = bore(bored, axis, centres), holes + len(centres)
        pieces = split(bored, axis, cuts)
        places = _placements(pieces, ups, bed)
    return pieces, places, holes


def printed_pieces(d: Design, req: Requirements) -> list[Printed]:
    """Every printed piece of a design with a printed or hybrid build."""
    mats = assignment(req.build)
    bed = np.array(printers()[req.build.printer]["bed_m"], float) * 1000.0
    parts = build_parts(d)
    inner = internal_parts(hardpoints(d, req.recovery))
    out: list[Printed] = []
    groups = [(s, True, "skin_wing") for s in d.surfaces] + [
        (b, False, "skin_body") for b in d.bodies
    ]
    for comp, is_surface, cls in groups:
        if not is_printed(mats[cls]):
            continue
        for name in instance_names(comp.name, comp.mirrored):
            out += _part_pieces(d, comp, name, parts[name], inner, is_surface, mats, cls, bed)
    out += _whole_internals(inner, mats, bed)
    return out


def _part_pieces(
    d: Design,
    comp: object,
    name: str,
    solid: cq.Solid,
    inner: dict,
    is_surface: bool,
    mats: dict[str, str],
    cls: str,
    bed: np.ndarray,
) -> list[Printed]:
    """The pieces of one printed part instance (a printed surface gets its spar channel)."""
    left, material = name.endswith("_L"), mats[cls]
    if is_surface:
        channel = spar_channel(comp, left)
        if channel is not None and not is_printed(mats["insert"]):
            cut = channel_cut(solid, channel)
            solid = cut if cut is not None else solid
        axis = surface_axis(comp, solid, left)
        ribs, chord = stations(comp, axis, left), np.array([1.0, 0.0, 0.0])
        ups = _ups(axis, True, sweep_line(comp, left))
    else:
        axis, ribs, chord = body_axis(comp, solid), [], np.array([0.0, 0.0, 1.0])
        ups = _ups(axis, False)
    keep = _keep_out(d, axis, is_surface)
    pieces, places, holes = cut_part(solid, axis, ribs, keep, ups, bed, chord)
    names = [f"{name}_{i + 1}" for i in range(len(pieces))]
    return [
        Printed(
            name=names[i],
            part=name,
            material=material,
            solid=p,
            placement=places[i],
            joints=[names[j] for j in (i - 1, i + 1) if 0 <= j < len(pieces)],
            dowels=holes,
        )
        for i, p in enumerate(pieces)
    ]


WHOLE = {"mount": "motor_mount", "recovery_skid": "bumper"}  # internals printed whole


def channel_cut(solid: cq.Solid, channel: cq.Shape) -> cq.Solid | None:
    """The solid with the spar rod's channel removed (the largest solid left), None if empty."""
    found = solid.cut(channel).Solids()
    return max(found, key=lambda s: s.Volume()) if found else None


def _whole_internals(inner: dict, mats: dict, bed: np.ndarray) -> list[Printed]:
    """Printed internals kept whole: motor mounts (motor_mount) and the skid (bumper)."""
    out = []
    for name, solid in inner.items():
        cls = (
            "motor_mount"
            if name.startswith("mount_")
            else "bumper"
            if name == "recovery_skid"
            else None
        )
        if cls is None or not is_printed(mats[cls]):
            continue
        v, f = mesh_mm(solid)
        ups = [np.array(u, float) * s for u in np.eye(3) for s in (1, -1)]
        out.append(Printed(name, name, mats[cls], solid, place(v, f, ups, bed), [], 0))
    return out
