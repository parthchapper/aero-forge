"""Room for the bought parts (plan 4 T6): the pocket each real part needs, and whether the finished
drone has it. A servo lies on its side, so its thin way is the tray's height; in a body it may stand
too. A motor is bolted to its firewall, which sits as far inside the pod as the motor is wide. A
speed controller lies in the pod or body its motor hangs on, clear of the boxes and trays there."""

from __future__ import annotations

from itertools import product

import numpy as np

from aeroforge.constants import number
from aeroforge.hardpoints import motor_inset_m
from aeroforge.internals import Internal, contained, inside_part, probe_points, servo_trays
from aeroforge.models import Box, Design, Propulsor, Stock, Vec3
from aeroforge.shapes import MIRROR_Y
from aeroforge.split import rule
from aeroforge.stock import Part, parts


def servo_tray(p: Part) -> Vec3:
    """Outer size of the tray of a servo on its side: along the chord, along the span, high. The
    tray is open at the top."""
    long, thin, high = _size(p)
    room = number("servo_tray_wall_m") + rule("part_servo_clear_m")
    return (long + 2 * room, high + 2 * room, thin + room)


def motor_can(p: Part) -> tuple[float, float]:
    """Length and diameter a motor needs, with some room round it."""
    long, wide, _ = _size(p)
    return (long, wide + 2 * rule("part_motor_clear_m"))


def _size(p: Part) -> Vec3:
    if p.size_m is None:
        raise ValueError(f"parts.yaml: {p.name} has no size_m")
    return p.size_m


def with_pockets(d: Design, tray: Vec3 | None, can: tuple[float, float] | None) -> Design:
    """The design with its servo trays and firewalls sized for these parts."""
    return d.model_copy(update={"servo_tray_m": tray, "motor_can_m": can})


def servo_fits(d: Design, p: Part) -> bool:
    """Every servo tray sized for this servo stays inside its wing or body, clear of the boxes."""
    sized = with_pockets(d, servo_tray(p), d.motor_can_m)
    trays = servo_trays(sized).values()
    return all(contained(sized, t) and not _on_a_box(sized, t) for t in trays)


def motor_fits(d: Design, p: Part) -> bool:
    """The motor finds a place wide enough for it at the end of every pod or body with one."""
    return all(motor_inset_m(d, x, motor_can(p)) is not None for x in d.propulsors)


def _box_ends(b: Box) -> tuple[np.ndarray, np.ndarray]:
    """Low and high corner of a box."""
    c, half = np.asarray(b.centre_m), np.asarray(b.size_m) / 2
    return c - half, c + half


def _tray_ends(t: Internal) -> list[tuple[np.ndarray, np.ndarray]]:
    """Low and high corner of a tray, and of its mirror image."""
    pts = probe_points(t)
    both = [pts, pts * MIRROR_Y] if t.mirrored else [pts]
    return [(x.min(axis=0), x.max(axis=0)) for x in both]


def _on_a_box(d: Design, t: Internal) -> bool:
    """True when a servo tray and a box take the same room."""
    return any(
        bool(((lo < b_hi) & (hi > b_lo)).all())
        for lo, hi in _tray_ends(t)
        for b_lo, b_hi in map(_box_ends, d.boxes)
    )


def _blocks(d: Design, host: str) -> list[tuple[np.ndarray, np.ndarray]]:
    """(low corner, high corner) of the boxes and the servo trays inside `host`."""
    out = [_box_ends(b) for b in d.boxes if b.host == host]
    for t in servo_trays(d).values():
        out += _tray_ends(t) if host in t.within else []
    return out


def _esc_place(d: Design, p: Propulsor, size: Vec3) -> bool:
    """A free place for a box of `size` behind the firewall of p, inside its host."""
    inset = motor_inset_m(d, p, d.motor_can_m) if d.motor_can_m else None
    back = (inset or number("mount_plate_inset_m")) + number("mount_plate_thickness_m")
    host = next((b for b in d.bodies if b.name == p.host), None)
    if host is not None:
        reach, wide, high = host.length_m, host.half_width_m, host.half_height_m
    else:
        s = next(x for x in d.surfaces if x.name == p.host)
        reach = max(c.chord_m for c in s.sections)
        wide, high = max(size[1], reach / 2), s.tc * reach
    half, n = np.asarray(size) / 2, int(rule("part_esc_steps"))
    inward = -1.0 if p.pusher else 1.0
    x = p.attach_m[0] + inward * (back + half[0] + np.linspace(0.0, reach, 2 * n))
    y = p.attach_m[1] + np.linspace(-wide, wide, n)
    z = p.attach_m[2] + np.linspace(-high, high, n)
    centres = np.array(list(product(x, y, z)))
    free = np.ones(len(centres), dtype=bool)
    for lo, hi in _blocks(d, p.host):
        free &= ((centres + half <= lo) | (centres - half >= hi)).any(axis=1)
    centres = centres[free]
    if not len(centres):
        return False
    corners = np.array(list(product((-1.0, 1.0), repeat=3))) * half
    pts = (centres[:, None, :] + corners[None, :, :]).reshape(-1, 3)
    return bool(inside_part(d, p.host, pts).reshape(-1, 8).all(axis=1).any())


def esc_fits(d: Design, p: Part) -> bool:
    """Every motor has room for this speed controller beside it."""
    clear = 2 * rule("part_esc_clear_m")
    long, wide, high = _size(p)
    size = (long + clear, wide + clear, high + clear)
    return all(_esc_place(d, x, size) for x in d.propulsors)


FITS = {"servo": servo_fits, "motor": motor_fits, "esc": esc_fits}


def misfits(d: Design, stock: Stock) -> list[str]:
    """The bought parts of `stock` the drone has no room for."""
    out = []
    for kind, fits in FITS.items():
        name = getattr(stock, kind)
        if name is None:
            continue
        p = next(x for x in parts(kind) if x.name == name)
        if not fits(with_pockets(d, stock.servo_tray_m, stock.motor_can_m), p):
            out.append(name)
    return out
