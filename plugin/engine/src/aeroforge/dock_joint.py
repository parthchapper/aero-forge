"""The wingtip joint of a carrier and a mini (t9): its sizes from the two spar tubes and the wing
round them, its parts as simple shapes, the room they leave to the skin, and what they weigh.

Every shape is in the frame of one right wingtip: the origin where the spar ends, x back, y outward,
z up. The pin points straight outward, because that is how a mini slides on; a spar that is swept or
sloped meets it with a kink at the origin. dock_joint_geom.py makes the CAD of it."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil

import numpy as np

from aeroforge.constants import number, numbers
from aeroforge.docked import main_wing
from aeroforge.joint_shapes import BALL, BOX, CONE, FAR, RULES, Shape, Skin, rule
from aeroforge.models import Design, Requirements, Vec3


@dataclass(frozen=True)
class Part:
    """One part of the joint; kg is what one of it weighs."""

    name: str
    shapes: tuple[Shape, ...]
    kg: float


@dataclass(frozen=True)
class Joint:
    """The joint of one wingtip. open: what is cut out of the wing's end. sizes: for the page."""

    parts: tuple[Part, ...]
    open: tuple[Shape, ...]
    margins: dict[str, float]
    sizes: dict[str, object]
    extra_kg: float = 0.0  # what is counted but not drawn

    @property
    def kg(self) -> float:
        """What the joint of one wingtip weighs."""
        return self.extra_kg + sum(p.kg for p in self.parts)


def _v(*p: float) -> Vec3:
    return (float(p[0]), float(p[1]), float(p[2]))


def _rod(a: Vec3, b: Vec3, r1: float, r2: float | None = None, cut: bool = False) -> Shape:
    return Shape(CONE, a, b, r1, r1 if r2 is None else r2, cut)


def _out(y0: float, y1: float, r0: float, r1: float, cut: bool = False) -> Shape:
    """A cone along the pin's own line."""
    return _rod((0.0, y0, 0.0), (0.0, y1, 0.0), r0, r1, cut)


def _made(name: str, material: str, *shapes: Shape) -> Part:
    volume = sum(-s.volume_m3() if s.cut else s.volume_m3() for s in shapes)
    return Part(name, tuple(shapes), rule(f"{material}_kg_m3") * volume)


@dataclass(frozen=True)
class Pin:
    """What a carrier has to know of the mini's side."""

    root: float  # radius at the wingtip
    length: float
    second: tuple[float, float]  # behind and above the pin
    cone_r: float

    def r(self, y: float) -> float:
        """Its radius at y outside the wingtip."""
        return self.root * (1.0 - (1.0 - rule("pin_taper")) * y / self.length)


def _rod_in(k: Skin, x: float, y0: float, y1: float, r: float) -> Shape:
    """A rod straight along y at x, as near to the middle of the wing as it can be all along."""
    z = (k.middle(x, y0)[0] + k.middle(x, y1)[0]) / 2
    return _rod(_v(x, y0, z), _v(x, y1, z), r)


def pin_of(k: Skin) -> Pin:
    """The mini's pins: the first as thick as its spar, the second as far back as the wing is
    thick enough and the flap leaves room. The cone is as large as its pocket can be."""
    r2, skin = rule("second_pin_r_m"), rule("joint_skin_m")
    near, far = rule("second_pin_near_m"), rule("second_pin_m")
    far = min(far, (k.back - k.xs) * k.chord[-1] - r2 - skin)
    for x in np.arange(max(far, near), near - 1e-9, -0.0005):
        second = _rod_in(k, float(x), 0.0, -rule("second_pin_in_m"), r2)
        if k.room_m(second) >= skin:
            break
    root, cone = k.od / 2, rule("cone_r_m")
    while cone > 0.001 and k.room_m(_cup(k, cone)) < skin:
        cone = round(cone - 0.0001, 6)
    return Pin(root, number("dock_pin_m"), (second.a[0], second.a[2]), cone)


def _cup(k: Skin, cone_r: float) -> Shape:
    """The outside of the pocket for the cone, ahead of the pin."""
    wall, play = rule("joint_wall_m"), rule("joint_play_m")
    deep = cone_r * rule("cone_slender") + 0.001
    x = k.beside(-1.0, deep) - cone_r - 2 * wall - play
    return _rod_in(k, x, 0.0, -deep - wall, cone_r + play + wall)


def _open_room(k: Skin, *cuts: Shape) -> float:
    """The least skin left round what is cut out of the wingtip."""
    return k.room_m(*(replace(s, cut=False) for s in cuts))


def _skin_margin(k: Skin, parts: tuple[Part, ...], opened: tuple[Shape, ...]) -> float:
    """Room to the skin beyond the least one, over half the wing's thickness at the joint: of the
    parts, and of the openings for them, which may come twice as near."""
    skin = rule("joint_skin_m")
    room = k.room_m(*(s for p in parts for s in p.shapes))
    if opened:
        room = min(room, _open_room(k, *opened) + skin / 2)
    return min(FAR, (room - skin) / k.middle(0.0, 0.0)[1])


def _fork(k: Skin, p: Pin) -> tuple[Part, Shape, float, dict[str, object]]:
    """The fork with the longest arms whose slot leaves the skin whole: the wing gets thin towards
    its trailing edge, and shorter arms only need more tubes."""
    r, gap = rule("fork_rod_r_m"), 0.001
    x0 = k.beside(1.0, 4 * (2 * r + 0.0004)) + r + gap
    long = max(p.second[0] - rule("second_pin_r_m") - gap - r - x0, 0.001)
    first = made = _fork_of(k, p, x0, long)
    while _open_room(k, made[1]) < rule("joint_skin_m") / 2:
        long -= 0.0005
        if long <= 0.001 or (made := _fork_of(k, p, x0, long))[2] < 0.0:
            return first
    return made


def _fork_of(
    k: Skin, p: Pin, x0: float, long: float
) -> tuple[Part, Shape, float, dict[str, object]]:
    """The fork, folded behind the pin: two arms of two telescopic legs, the first along the pin,
    the second spread to catch the line. (part, its slot, margin, places for the page)."""
    r, gap = rule("fork_rod_r_m"), 0.001
    spread = number("dock_fork_m") / 2
    side = p.r(p.length) + 0.0011
    rods, arms, tubes, depth = [], [], [], 0.0
    for way in (1.0, -1.0):
        legs = []
        for _ in range(2):
            y = -(r + 0.0005 + depth)
            z = [k.middle(x, y)[0] for x in (x0, x0 + long)]
            legs.append((_v(x0, y, z[0]), _v(x0 + long, y, z[1])))
            depth += 2 * r + 0.0004
        knee = _v(side, p.length - 0.0005, way * 0.0042)
        end = _v(side, p.length + rule("fork_reach_m"), way * spread)
        first = float(np.linalg.norm(np.subtract(knee, legs[0][0])))
        second = float(np.linalg.norm(np.subtract(end, knee)))
        tubes.append(max(first, second) / long)
        rods += [_rod(*leg, r) for leg in legs]
        rods.append(_rod(legs[0][1], legs[1][1], 0.8 * r))  # the knee, folded
        arms.append({"folded": [*legs[0], legs[1][0]], "open": [legs[0][0], knee, end]})
    rods.append(_rod(rods[0].a, rods[-2].a, 0.8 * r))  # the hinge both arms turn on
    most = rule("fork_tubes_max")
    part = _made("joint_fork", "carbon", *rods)
    ends = np.array([q for s in rods for q in (s.a, s.b)])
    slope, _ = np.polyfit(ends[:, 0], ends[:, 2], 1)  # the slot leans with the arms
    off = ends[:, 2] - slope * (ends[:, 0] - x0 - long / 2)
    least = float(np.ptp(off)) + 2 * r + 0.0002
    for high in np.linspace(least + 0.0026, least, 14):  # as high as the skin allows: room to open
        slot = Shape(
            BOX,
            _v(x0 + long / 2, -depth / 2 + 0.0005, (off.max() + off.min()) / 2),
            _v(long + 2 * r + gap, depth + 0.001, high),
            r1=float(np.arctan(slope)),
            cut=True,
        )
        if _open_room(k, slot) >= rule("joint_skin_m") / 2:
            break
    needs = ceil(max(tubes) - 1e-9)
    return part, slot, min(FAR, most / max(tubes) - 1.0), {"arms": arms, "r": r, "tubes": needs}


def mini_joint(d: Design, air: bool) -> Joint:
    """The mini's side: the pin on its spar, the second pin and, for docking in the air, the fork
    and the pocket for the cone."""
    k = Skin(main_wing(d))
    p, wall, play = pin_of(k), rule("joint_wall_m"), rule("joint_play_m")
    way = k.tube(-1e-6)[1]
    glued = way * min(rule("pin_glued_m"), k.tube(-1e-6)[2])
    end, groove = p.length, p.length - rule("pin_groove_m")
    half, bolt = rule("latch_bolt_r_m") + 0.0002, 0.001
    pin = [
        Shape(BALL, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), p.root),
        _rod((0.0, 0.0, 0.0), _v(*glued), k.id / 2),
        _out(0.0, groove - half, p.r(0.0), p.r(groove - half)),
        _out(groove - half, groove + half, p.r(groove) - bolt, p.r(groove) - bolt),
        _out(groove + half, end - 0.003, p.r(groove + half), p.r(end - 0.003)),
        _out(end - 0.003, end - 0.0018, p.r(end) - 0.0007, p.r(end) - 0.0007),  # the line's notch
        _out(end - 0.0018, end, p.r(end - 0.0018), p.r(end)),
    ]
    x, z = p.second
    r2 = rule("second_pin_r_m")
    out, into = (_v(x, y, z) for y in (rule("second_pin_out_m"), -rule("second_pin_in_m")))
    second = [_rod(_v(x, 0, z), out, r2, rule("second_pin_end_r_m")), _rod(into, _v(x, 0, z), r2)]
    parts = [_made("joint_pin", "metal", *pin), _made("joint_second", "metal", *second)]
    opened: list[Shape] = []
    margins: dict[str, float] = {}
    sizes: dict[str, object] = {
        "pin": p.length,
        "root": p.root,
        "notch": end - 0.0024,
        "second": [x, z],
    }
    if air:
        fork, slot, fits, places = _fork(k, p)
        cup = _cup(k, p.cone_r)
        x, y, z = cup.b
        bore = _rod(_v(x, y + wall, z), _v(x, 0, z), p.cone_r + play, cut=True)
        parts += [fork, _made("joint_pocket", "plastic", cup, bore)]
        opened = [slot, _rod(bore.a, _v(x, 0.001, z), p.cone_r + play + wall / 2, cut=True)]
        least = rule("cone_min_r_m")
        margins = {"fork": fits, "cone": min(FAR, (p.cone_r - least) / least)}
        sizes |= {"fork": places, "pocket": [x, z], "cone": p.cone_r}
    margins["skin"] = _skin_margin(k, tuple(parts), tuple(opened))
    return Joint(tuple(parts), tuple(opened), margins, sizes, rule("fork_drive_kg") if air else 0.0)


def _winch(k: Skin, start: float) -> tuple[Part, np.ndarray]:
    """The winch behind the funnel, beside the spar and along it, on the side with more room; and
    the place where the line comes off its drum."""
    (radius, long), (drum_r, width) = (numbers(f"winch_{n}_m", RULES) for n in ("motor", "drum"))
    a, b = (k.tube(-y)[0] for y in (start, start + 0.01))
    way = (b - a) / np.linalg.norm(b - a)
    off = np.array([-way[1], way[0], 0.0]) / np.hypot(way[0], way[1])
    found = []
    for side in (1.0, -1.0):
        at = a + side * off * (k.od / 2 + 0.001 + radius)
        ends = [at + way * t for t in (0.0, width, width + long)]
        for e in ends:
            e[2] = k.middle(e[0], e[1])[0]
        ends[1] = ends[0] + (ends[2] - ends[0]) * width / (width + long)
        shapes = (
            _rod(_v(*ends[0]), _v(*(ends[1] + way * 0.0005)), drum_r),
            _rod(_v(*ends[1]), _v(*ends[2]), radius),
        )
        line = (ends[0] + ends[1]) / 2 - side * off * drum_r * 0.9
        found.append((k.room_m(*shapes), shapes, line))
    _, shapes, line = max(found, key=lambda f: f[0])
    return Part("joint_winch", shapes, rule("winch_kg")), line


def _latch(k: Skin, p: Pin, out_r: float, y: float) -> tuple[float, Shape, Shape]:
    """The latch ahead of the funnel or behind it, where there is more room: (way, body, bolt)."""
    size, r = numbers("latch_m", RULES), rule("latch_bolt_r_m")
    far, near = out_r + 0.001 + size[0] / 2, p.r(y) - 0.0009
    found = []
    for way in (-1.0, 1.0):
        body = Shape(BOX, _v(way * far, -y, 0), _v(*size))
        found.append((way, body, _rod(_v(way * near, -y, 0), _v(way * far, -y, 0), r)))
    return max(found, key=lambda f: k.room_m(f[1]))


def carrier_joint(d: Design, mini: Design, angle_deg: float, air: bool) -> Joint:
    """The carrier's side: the funnel, plugged into the spar tube that is cut back behind it, the
    second hole where the mini's second pin is at the angle the mini is held at, the latch and, for
    docking in the air, the winch and the line with its cone."""
    k, p = Skin(main_wing(d)), pin_of(Skin(main_wing(mini)))
    wall, play, skin = rule("joint_wall_m"), rule("joint_play_m"), rule("joint_skin_m")
    flare, deep = rule("flare_m"), p.length + 0.002
    half = min(k.middle(0.0, -y)[1] - abs(k.middle(0.0, -y)[0]) for y in (0.0, 0.002))
    needs = p.r(p.length) + rule("catch_m")
    needs = max(needs, p.cone_r + play) if air else needs
    neck, inner = p.r(flare) + play, p.r(p.length) + play
    mouth = min(rule("mouth_max_m"), half - wall - skin)
    wide = max(mouth, neck)  # too thin a wing: drawn without a mouth, and refused
    cut_at = deep + 0.004
    at, way, left = k.tube(-cut_at)
    bolt_y, bolt_r = p.length - rule("pin_groove_m"), rule("latch_bolt_r_m")
    out_r = inner + (neck - inner) * (deep - bolt_y) / (deep - flare) + wall
    plug = min(k.id / 2, inner + wall)
    side, body, bolt = _latch(k, p, out_r, bolt_y)
    funnel = [
        _out(0.0, -flare, wide + wall, neck + wall),
        _out(-flare, -deep, neck + wall, inner + wall),
        _out(-deep, -deep - 0.002, inner + wall, inner + wall),
        _rod((0.0, -deep - 0.001, 0.0), _v(*at), plug),
        Shape(BALL, _v(*at), _v(*at), plug),
        _rod(_v(*at), _v(*(at + way * min(rule("pin_glued_m"), max(left, 0.008)))), k.id / 2),
        _out(0.0, -flare, wide, neck, True),
        _out(-flare, -deep, neck, inner, True),
        _rod(
            (0.0, -bolt_y, 0.0), _v(side * (out_r + 0.001), -bolt_y, 0.0), bolt_r + 0.0002, cut=True
        ),
    ]
    turn = np.radians(angle_deg)
    x = p.second[0] * np.cos(turn) + p.second[1] * np.sin(turn)
    z = -p.second[0] * np.sin(turn) + p.second[1] * np.cos(turn)
    r2, far = rule("second_pin_r_m") + play, rule("second_pin_out_m") + 0.001
    bore = _rod(_v(x, 0, z), _v(x, -far, z), r2, cut=True)
    bush = _rod(_v(x, 0, z), _v(x, -far - wall, z), r2 + wall)
    parts = [
        _made("joint_funnel", "metal", *funnel),
        _made("joint_hole", "metal", bush, bore),
        Part("joint_latch", (body,), rule("latch_kg")),
        _made("joint_bolt", "metal", bolt),
    ]
    sizes: dict[str, object] = {
        "mouth": wide,
        "bolt_way": side,
        "bolt": out_r - wall - (p.r(bolt_y) - 0.001) + 0.0003,
        "cut": cut_at,
    }
    if air:
        winch, off = _winch(k, cut_at + 0.004)
        long = p.cone_r * rule("cone_slender")
        r = rule("line_r_m")
        turn_at = (0.0, -deep, 0.0)
        line = [_rod(_v(*off), turn_at, r), Shape(BALL, turn_at, turn_at, r)]
        line.append(_rod(turn_at, (0.0, -long, 0.0), r))
        cone = _made("joint_cone", "plastic", _out(-long - 0.0002, -0.0002, r, p.cone_r))
        parts += [winch, Part("joint_line", tuple(line), rule("line_kg")), cone]
        sizes |= {"cone": p.cone_r, "drum": [float(v) for v in off], "deep": deep}
    opened = (
        _out(0.001, -0.0005, wide + wall / 2, wide + wall / 2, True),  # inside the parts' walls
        _out(0.0, -flare, wide + wall / 2, neck + wall / 2, True),
        _rod(_v(x, 0.001, z), _v(x, -far, z), r2 + wall / 2, cut=True),
    )
    margins = {
        "catch": min(FAR, (mouth - needs) / needs),
        "skin": _skin_margin(k, tuple(parts), opened),
    }
    return Joint(tuple(parts), opened, margins, sizes)


def joint_of(d: Design, req: Requirements, angle_deg: float = 0.0) -> Joint | None:
    """The joint on each wingtip of a drone that docks; None for any other, and for a
    carrier whose mini is not known yet. angle_deg: what a
    carrier holds its minis at."""
    if req.dock_kg is None:
        return None
    if req.carries is not None:
        return carrier_joint(d, req.carries.design, angle_deg, req.carries.air_docking)
    if req.dock_kg > 2 * number("dock_joint_mini_kg") + 1e-9:
        return None  # a carrier whose mini is not known yet
    return mini_joint(d, req.dock_kg > 2 * number("dock_plain_joint_mini_kg") + 1e-9)


def own_margins(d: Design, req: Requirements) -> dict[str, float]:
    """The joint of a mini against its own wing, for the fit check; {} for any other drone (a
    carrier's is judged with the angle it holds its minis at: dock_checks.py)."""
    if req.carries is not None:
        return {}
    j = joint_of(d, req)
    return {f"joint_{n}": m for n, m in j.margins.items()} if j is not None else {}


def _heaviest_kg(d: Design, req: Requirements) -> float:
    """More than one joint can weigh, from its tubes alone: quick, for the search."""
    k, metal = main_wing(d).spar, rule("metal_kg_m3") * np.pi
    glued, pin = rule("pin_glued_m"), number("dock_pin_m")
    if req.carries is None:
        solid = (k.od_m / 2) ** 2 * (pin + k.od_m) + (k.id_m / 2) ** 2 * glued
        return metal * solid + 0.010
    root, wall = main_wing(req.carries.design).spar.od_m / 2, rule("joint_wall_m")
    ring = 2 * wall * (rule("mouth_max_m") * rule("flare_m") + (root + 2 * wall) * pin)
    solid = ring + (root + wall) ** 2 * 0.055 + (k.id_m / 2) ** 2 * glued
    return metal * solid + 0.021


def joints_weigh_kg(d: Design, req: Requirements) -> float:
    """What both joints and the charge boards weigh: the planned weight, or the real one when that
    is more (user, t9)."""
    planned, c = float(req.dock_kg or 0.0), req.carries
    boards = c.count * number("dock_charge_board_kg") if c is not None and c.air_docking else 0.0
    if 2 * _heaviest_kg(d, req) + boards <= planned:
        return planned
    j = joint_of(d, req)
    return planned if j is None else max(planned, 2 * j.kg + boards)
