"""Mass of a printed or hybrid airframe (P8), on the own-mass basis only.

A printed skin weighs its shell (wetted area x the printer's wall x the material's density) plus
its internal structure (enclosed volume x print_infill_frac x density, assumed until P10's
lattice). Printed builds add the parts the foam build has no separate mass for: root joints,
motor mounts, servo mounts and bumpers, each a solid volume (assumed) of its class's material.
The spar stays a rod of the `insert` material. A foam build is never passed here."""

from itertools import pairwise

import numpy as np

from aeroforge.constants import number, numbers
from aeroforge.mass import (
    MassItem,
    body_wetted_m2,
    installed_power_w,
    instances,
    surface_centroid_m,
    surface_wetted_m2,
)
from aeroforge.models import Body, Build, Design, Polyhedron, Requirements, Surface, Vec3
from aeroforge.print_build import assignment, is_printed, materials, printers
from aeroforge.shapes import body_rings, body_stations

PRINTED_PARTS = "printed parts"


def polyhedron_volume_m3(poly: Polyhedron) -> float:
    """Enclosed volume of a closed polyhedron with outward faces (divergence theorem)."""
    v = np.asarray(poly.vertices_m, dtype=float)
    total = 0.0
    for face in poly.faces:
        a = v[face[0]]
        for i, j in pairwise(face[1:]):
            total += float(np.dot(a, np.cross(v[i], v[j])))
    return abs(total) / 6.0


def _polygon_area(ring: np.ndarray) -> float:
    """Area of a closed planar ring of points in the y-z plane [m^2] (shoelace)."""
    y, z = ring[:, 1], ring[:, 2]
    return 0.5 * abs(float(np.dot(y, np.roll(z, -1)) - np.dot(z, np.roll(y, -1))))


def body_volume_m3(b: Body) -> float:
    """Enclosed volume of one instance of a body: exact for flat panels, ring sections integrated
    along x for a smooth body."""
    if b.facets is not None:
        return polyhedron_volume_m3(b.facets)
    t = body_stations(int(number("body_loft_stations")))
    rings = body_rings(b, t, int(number("body_ring_points")))
    areas = np.array([_polygon_area(r) for r in rings])
    return float(np.trapezoid(areas, t * b.length_m))


def surface_volume_m3(s: Surface) -> float:
    """Enclosed volume of one instance of a surface: section area (airfoil_area_frac x t x c)
    integrated along the span."""
    k, total = number("airfoil_area_frac"), 0.0
    for a, b in pairwise(s.sections):
        span = float(np.hypot(b.le_m[1] - a.le_m[1], b.le_m[2] - a.le_m[2]))
        total += span * k * s.tc * (a.chord_m**2 + a.chord_m * b.chord_m + b.chord_m**2) / 3
    return total


def _density(material: str) -> float:
    return float(materials()[material]["density_kg_m3"])


def shell_kg(wetted_m2: float, volume_m3: float, material: str, build: Build) -> float:
    """One printed shell: wall plus internal structure."""
    wall = float(printers()[build.printer]["wall_m"])
    return _density(material) * (wetted_m2 * wall + volume_m3 * number("print_infill_frac"))


def _skin(item: MassItem, kg: float) -> MassItem:
    return item.model_copy(update={"mass_kg": kg})


def _reskinned(d: Design, items: tuple[MassItem, ...], mats: dict, build: Build) -> list:
    """Skin items of printed classes re-weighed; spars in the insert material."""
    surfs, bodies = {s.name: s for s in d.surfaces}, {b.name: b for b in d.bodies}
    rod = _density(mats["insert"]) / number("spar_density_kg_m3")
    out = []
    for it in items:
        if it.name in surfs and is_printed(mats["skin_wing"]):
            s = surfs[it.name]
            kg = shell_kg(surface_wetted_m2(s), surface_volume_m3(s), mats["skin_wing"], build)
            it = _skin(it, instances(s.mirrored) * kg)
        elif it.name in bodies and is_printed(mats["skin_body"]):
            b = bodies[it.name]
            kg = shell_kg(body_wetted_m2(b), body_volume_m3(b), mats["skin_body"], build)
            it = _skin(it, instances(b.mirrored) * kg)
        elif it.name.endswith("_spar"):
            it = _skin(it, it.mass_kg * rod)
        out.append(it)
    return out


def _part(name: str, volume_m3: float, material: str, xyz: Vec3) -> MassItem:
    return MassItem(name=name, mass_kg=volume_m3 * _density(material), xyz_m=xyz)


def _root(s: Surface) -> Vec3:
    a = s.sections[0]
    return (float(a.le_m[0] + a.chord_m / 2), 0.0, float(a.le_m[2]))


def added_parts(d: Design, req: Requirements, mats: dict) -> list[MassItem]:
    """The printed parts the foam build does not list: root joints, mounts and bumpers."""
    out = []
    for s in d.surfaces:
        n = instances(s.mirrored)
        if is_printed(mats["wing_root"]):
            length, wall = numbers("print_root_joint_m")
            perimeter = number("airfoil_perimeter_per_chord") * s.sections[0].chord_m
            v = n * perimeter * wall * length
            out.append(_part(f"{s.name}_root", v, mats["wing_root"], _root(s)))
        if s.control is not None and is_printed(mats["servo_mount"]):
            v = n * number("print_servo_mount_m3")
            out.append(
                _part(f"{s.name}_servo_mount", v, mats["servo_mount"], surface_centroid_m(s))
            )
    motors = sum(instances(p.mirrored) for p in d.propulsors)
    per_motor_w = installed_power_w(req) / max(motors, 1)
    for p in d.propulsors:
        if is_printed(mats["motor_mount"]):
            v = instances(p.mirrored) * per_motor_w * number("print_motor_mount_m3_per_w")
            at = (float(p.attach_m[0]), 0.0, float(p.attach_m[2]))
            out.append(_part(f"{p.name}_mount", v, mats["motor_mount"], at))
    if is_printed(mats["bumper"]) and d.bodies:
        count = 2 if req.recovery == "skid" else 1
        nose = d.bodies[0].nose_m
        out.append(_part("bumper", count * number("print_bumper_m3"), mats["bumper"], nose))
    return out


def printed_items(
    d: Design, items: tuple[MassItem, ...], req: Requirements
) -> tuple[MassItem, ...]:
    """The SPEC mass list of d re-weighed for the requirements' (non-foam) build."""
    build = req.build
    if build is None:
        return items
    mats = assignment(build)
    return tuple(_reskinned(d, items, mats, build) + added_parts(d, req, mats))


def material_of(name: str, d: Design, mats: dict[str, str]) -> str:
    """The part class material of a mass line (for the report's table), "-" when none."""
    surfs, bodies = {s.name for s in d.surfaces}, {b.name for b in d.bodies}
    props = {p.name for p in d.propulsors}
    if name in surfs:
        return mats["skin_wing"]
    if name in bodies:
        return mats["skin_body"]
    for suffix, cls in (
        ("_spar", "insert"),
        ("_root", "wing_root"),
        ("_servo_mount", "servo_mount"),
    ):
        if name.endswith(suffix):
            return mats[cls]
    if name.endswith("_mount") and name[: -len("_mount")] in props:
        return mats["motor_mount"]
    return mats["bumper"] if name == "bumper" else "-"


def printed_names(d: Design, items: tuple[MassItem, ...], req: Requirements) -> frozenset[str]:
    """Names of the mass lines made of a printed material (their glue share is print_glue_frac)."""
    if req.build is None:
        return frozenset()
    mats = assignment(req.build)
    found = ((i.name, material_of(i.name, d, mats)) for i in items)
    return frozenset(name for name, mat in found if mat != "-" and is_printed(mat))


def printed_parts(d: Design) -> frozenset[str]:
    """Names of the lines `added_parts` can add for d."""
    names = {f"{s.name}_root" for s in d.surfaces} | {f"{s.name}_servo_mount" for s in d.surfaces}
    return frozenset(names | {f"{p.name}_mount" for p in d.propulsors} | {"bumper"})


def skin_basis(build: Build | None) -> str | None:
    """The report's basis text for skins of a printed or hybrid build (None for foam)."""
    if build is None:
        return None
    mats, wall = assignment(build), float(printers()[build.printer]["wall_m"])
    names = sorted({materials()[mats[k]]["name"] for k in ("skin_wing", "skin_body")})
    return (
        f"{' / '.join(names)}: printed shells of a {wall * 1000:.1f} mm wall plus "
        f"{number('print_infill_frac'):.0%} internal structure (foam parts as sheets)"
    )
