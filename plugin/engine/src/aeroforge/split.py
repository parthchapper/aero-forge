"""Where a drone comes apart (plan 4 T6): its modules and the joints between them, from the Design
alone. A cut never goes through a flap, a servo, a pod or a hatch; what cannot be cut stays in one
piece, and a note says so.

A piece is a share of a CAD part from 0 to 1: along the span of a surface, along the length of a
body. The pieces of a part add up to the whole part, each in one module.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from aeroforge.constants import number, numbers
from aeroforge.internals import Internal, servo_trays
from aeroforge.models import Body, Design, Surface, Vec3, instance_names
from aeroforge.style import wing_surfaces

RULES = "module_rules"
BODY, BATTERY, CAMERA, TAIL = "body", "battery", "camera", "tail"
CENTRE = "centre"  # what a wing sits on when there is no body (genome.py)
SIDES = {"_L": "left", "_R": "right"}
WHOLE = (0.0, 1.0)


def rule(key: str) -> float:
    """One number of data/module_rules.yaml."""
    return number(key, RULES)


@dataclass(frozen=True)
class Piece:
    """A share of one CAD part."""

    part: str
    start: float = 0.0
    end: float = 1.0


@dataclass(frozen=True)
class Joint:
    """Where a module comes off. surface and station: the cut through a wing; None = a mount."""

    at_m: Vec3
    onto: str  # the module it sits on
    surface: str | None = None
    station: float = 0.0


@dataclass
class Module:
    """One part the crew can swap."""

    name: str
    kind: str
    pieces: list[Piece] = field(default_factory=list)
    joints: list[Joint] = field(default_factory=list)


@dataclass
class Split:
    """A drone taken apart."""

    modules: list[Module]
    notes: list[str]
    in_body: frozenset[str] = frozenset()  # surfaces whose servo sits in a body
    fixed: tuple[str, ...] = ()  # wings that stay on the body

    @property
    def joints(self) -> list[tuple[Module, Joint]]:
        """Every joint with the module that comes off there."""
        return [(m, j) for m in self.modules for j in m.joints]

    def holder(self, part: str, at: float) -> Module:
        """The module that holds the place `at` (0 to 1) of a part."""
        return next(
            m
            for m in self.modules
            for p in m.pieces
            if p.part == part and p.start - 1e-9 <= at <= p.end + 1e-9
        )


def station_line(s: Surface) -> tuple[np.ndarray, np.ndarray]:
    """(share of the span at each structural section, the spar's point there)."""
    secs = s.sections[: s.n_structural]
    le = np.array([c.le_m for c in secs])
    way = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(le, axis=0), axis=1))])
    return way / way[-1], le + np.array([[s.spar.chord_frac * c.chord_m, 0.0, 0.0] for c in secs])


def spar_at(s: Surface, station: float) -> Vec3:
    """The spar's point at a share of the span (right half)."""
    f, pts = station_line(s)
    x, y, z = (float(np.interp(station, f, pts[:, k])) for k in range(3))
    return x, y, z


def station_of_y(s: Surface, y_m: float) -> float:
    """The share of the span at a distance from the middle."""
    f, pts = station_line(s)
    return float(np.interp(y_m, pts[:, 1], f))


def span_m(s: Surface) -> float:
    """Length of one half along the leading edge."""
    le = np.array([c.le_m for c in s.sections[: s.n_structural]])
    return float(np.linalg.norm(np.diff(le, axis=0), axis=1).sum())


def _mirror(at: Vec3, part: str) -> Vec3:
    """The place on the left half for a left part."""
    return (at[0], -at[1], at[2]) if part.endswith("_L") else at


def _half_width_m(d: Design, s: Surface) -> float:
    """Half the width of what the wing passes through: the body at the wing's root, and the boxes
    when the wing holds them."""
    from aeroforge.hardpoints import body_width_m  # it needs the whole internals module

    root, out = s.sections[0], 0.0
    for b in d.bodies:
        if b.mirrored:
            continue
        x = np.linspace(root.le_m[0], root.le_m[0] + root.chord_m, 7)
        x = x[(x > b.nose_m[0]) & (x < b.nose_m[0] + b.length_m)]
        out = max([out, *(body_width_m(b, float(v)) / 2 for v in x)])
    held = [abs(b.centre_m[1]) + b.size_m[1] / 2 for b in d.boxes if b.host == s.name]
    return max([out, *held])


def centre_body(d: Design) -> Body | None:
    """The body in the middle; None for a flying wing that holds everything itself."""
    return next((b for b in d.bodies if not b.mirrored), None)


def pods(d: Design) -> list[Body]:
    """The mirrored bodies: motor pods and tail booms."""
    return [b for b in d.bodies if b.mirrored]


def blocked(d: Design, s: Surface, trays: dict[str, Internal]) -> list[tuple[float, float]]:
    """Shares of the span no cut may touch: the flap, the servo and the pods, with some room."""
    room = rule("module_cut_clear_m") / span_m(s)
    out = []
    if s.control is not None:
        out.append((s.control.span_start_frac - room, s.control.span_end_frac + room))
    tray = trays.get(s.name)
    if tray is not None and tray.within in ((), (s.name,)):
        half = tray.size_m[1] / 2
        y = tray.centre_m[1]
        out.append((station_of_y(s, y - half) - room, station_of_y(s, y + half) + room))
    if s.name == d.surfaces[0].name:
        for b in pods(d):
            y, half = b.nose_m[1], b.half_width_m
            out.append((station_of_y(s, y - half) - room, station_of_y(s, y + half) + room))
    return out


def _root_cut(d: Design, s: Surface, trays: dict[str, Internal]) -> float | None:
    """Where the wing leaves the body, moved out past anything that is in the way."""
    at = station_of_y(s, _half_width_m(d, s) + rule("module_cut_clear_m"))
    for lo, hi in sorted(blocked(d, s, trays)):
        if lo < at < hi:
            at = hi
    longest = 1.0 - rule("module_piece_min_m") / span_m(s)
    return at if at <= longest else None


def with_free_roots(d: Design) -> Design:
    """d with the flaps of its wings starting just outside the cut at the root, so that the wings
    come off. A flap that starts farther out, or would keep no span at all, stays as it is."""
    first = {}
    for s in (s for g in _groups(d)[0] for s in g if s.control is not None):
        cut = _root_cut(d, s.model_copy(update={"control": None}), {})
        start = None if cut is None else cut + rule("module_cut_clear_m") / span_m(s) + 1e-6
        if start is not None and s.control.span_start_frac < start < s.control.span_end_frac:
            first[s.name] = s.control.model_copy(update={"span_start_frac": start})
    if not first:
        return d
    moved = [
        s.model_copy(update={"control": first[s.name]}) if s.name in first else s
        for s in d.surfaces
    ]
    return d.model_copy(update={"surfaces": tuple(moved)})


def _second_cut(d: Design, s: Surface, root: float, trays: dict[str, Internal]) -> float | None:
    """The cut of a long wing: both pieces short enough when that is possible, else the longest
    one as short as it gets; of those the one farthest out, where the bending is lowest."""
    long = span_m(s)
    shortest = rule("module_piece_min_m") / long
    taken = blocked(d, s, trays)
    spots = [
        float(f)
        for f in np.linspace(root + shortest, 1.0 - shortest, int(rule("module_cut_steps")))
        if not any(lo < f < hi for lo, hi in taken)
    ]
    if root + shortest > 1.0 - shortest or not spots:
        return None
    limit = rule("module_wing_max_m")
    return min(spots, key=lambda f: (max((f - root) * long, (1.0 - f) * long, limit), -f))


def _groups(d: Design) -> tuple[list[list[Surface]], list[Surface]]:
    """(the wings, joined ones together; the other surfaces that sit on the body)."""
    lifting = [s for s in wing_surfaces(d) if s.mirrored]
    biggest = max((s.area_m2 for s in lifting), default=0.0)
    big = {s.name for s in lifting if s.area_m2 >= rule("module_wing_area_frac") * biggest}
    by_name = {s.name: s for s in d.surfaces}
    main = centre_body(d)
    middle = main.name if main is not None else CENTRE
    groups: list[list[Surface]] = []
    for s in d.surfaces:
        mate = next((g for g in groups if s.joined_to in {x.name for x in g}), None)
        if mate is not None:
            mate.append(s)
        elif s.name in big and s.host == middle:
            groups.append([s])
    inside = {s.name for g in groups for s in g}
    on_pods = {b.name for b in pods(d)}
    rest = [s for n, s in by_name.items() if n not in inside and s.host not in on_pods]
    return groups, rest


class _Cutter:
    """Takes one drone apart; `modules[0]` is the body, which keeps whatever is not cut off."""

    def __init__(self, d: Design) -> None:
        self.d = d
        self.trays = servo_trays(d)
        self.body = Module(BODY, BODY)
        self.modules, self.notes, self.fixed = [self.body], [], []
        self.body_end = 1.0

    def wing(self, group: list[Surface], label: str) -> None:
        """A wing, or wings joined at their tips, as one or two modules a side."""
        cuts = [_root_cut(self.d, s, self.trays) for s in group]
        if any(c is None for c in cuts):
            self.notes.append(f"the {label} stays on the body: no free place to cut it")
            self.fixed.append(label)
            for s in group:
                self.body.pieces += [Piece(p) for p in instance_names(s.name, True)]
            return
        second = None
        s, root = group[0], float(cuts[0] or 0.0)
        if (1.0 - root) * span_m(s) > rule("module_wing_max_m"):
            if len(group) > 1:
                self.notes.append(f"the {label} is one module a side: its wings join at the tips")
            else:
                second = _second_cut(self.d, s, root, self.trays)
                if second is None:
                    self.notes.append(
                        f"the {label} is over {rule('module_wing_max_m') * 100:.0f} cm but stays"
                        " one module a side: the flap leaves no place for a cut"
                    )
        for tail, side in SIDES.items():
            name = f"{label} {side}"
            inner = Module(name if second is None else f"{name}, inner", "wing")
            for t, cut in zip(group, cuts, strict=True):
                part, at = f"{t.name}{tail}", float(cut or 0.0)
                self.body.pieces.append(Piece(part, 0.0, at))
                inner.pieces.append(Piece(part, at, second if second is not None else 1.0))
                inner.joints.append(Joint(_mirror(spar_at(t, at), part), BODY, t.name, at))
            self.modules.append(inner)
            if second is not None:
                part = f"{s.name}{tail}"
                at_m = _mirror(spar_at(s, second), part)
                outer = Module(f"{name}, outer", "wing", [Piece(part, second, 1.0)])
                outer.joints.append(Joint(at_m, inner.name, s.name, second))
                self.modules.append(outer)

    def pod(self, b: Body) -> None:
        """A motor pod or a tail boom, with the tail surfaces it carries."""
        wing = self.d.surfaces[0]
        carried = [s for s in self.d.surfaces if s.host == b.name]
        motor = any(p.host == b.name for p in self.d.propulsors)
        fused = next((s for s in carried if s.joined_to is not None), None)
        at = station_of_y(wing, b.nose_m[1])
        for tail, side in SIDES.items():
            holder = Split(self.modules, []).holder(f"{wing.name}{tail}", at)
            pieces = [Piece(f"{b.name}{tail}")]
            pieces += [Piece(f"{s.name}{tail}") for s in carried if s is not fused]
            if fused is not None:
                holder.pieces += pieces
                continue
            what = "motor pod" if motor else "tail boom"
            m = Module(f"{what} {side}", "motor pod" if motor else TAIL, pieces)
            m.joints.append(Joint(_mirror(spar_at(wing, at), tail), holder.name))
            self.modules.append(m)
        if fused is not None:
            self.notes.append(f"the {b.name} stays on the wing: {fused.name} joins the two")

    def tail(self, rest: list[Surface]) -> None:
        """The surfaces behind the wing come off with the end of the body; when there is no free
        place for that cut, and for a canard, each surface comes off by itself."""
        d, body, room = self.d, centre_body(self.d), rule("module_cut_clear_m")
        middle_name = body.name if body is not None else CENTRE
        length = numbers("recovery_plate_m")[0]
        middle = float(np.mean([b.centre_m[0] for b in d.boxes]))
        inner = {s.name for s in rest}
        roots = [s.sections[0] for s in d.surfaces if s.name not in inner and s.host == middle_name]
        ends = [b.centre_m[0] + b.size_m[0] / 2 for b in d.boxes]
        ends += [r.le_m[0] + r.chord_m for r in roots] + [middle + length / 2]
        behind = [s for s in rest if s.sections[0].le_m[0] > max(ends) + 2 * room]
        fronts = [s.sections[0].le_m[0] for s in behind]
        for s in rest:
            tray = self.trays.get(s.name)
            if s in behind and tray is not None and middle_name in tray.within:
                fronts.append(tray.centre_m[0] - tray.size_m[0] / 2)
        cut = min(fronts, default=0.0) - room
        end = body.nose_m[0] + body.length_m if body is not None else -np.inf
        if body is not None and behind and max(ends) + room <= cut < end - room:
            self.body_end = (cut - body.nose_m[0]) / body.length_m
            m = Module(TAIL, TAIL, [Piece(body.name, self.body_end, 1.0)])
            m.pieces += [Piece(p) for s in behind for p in instance_names(s.name, s.mirrored)]
            m.joints.append(Joint((cut, 0.0, body.nose_m[2]), BODY))
            self.modules.append(m)
            rest = [s for s in rest if s not in behind]
        for k, s in enumerate(rest):
            root = s.sections[0].le_m[0]
            ahead = root < min((r.le_m[0] for r in roots), default=root)
            what = ("canard" if ahead else TAIL) if s.mirrored else "fin"
            name = what if [x for x in self.modules if x.name == what] == [] else f"{what} {k + 1}"
            m = Module(name, TAIL, [Piece(p) for p in instance_names(s.name, s.mirrored)])
            m.joints.append(Joint(spar_at(s, 0.0), BODY))
            self.modules.append(m)


def split(d: Design) -> Split:
    """The modules of a design, the body first."""
    c = _Cutter(d)
    groups, rest = _groups(d)
    for k, g in enumerate(groups):
        c.wing(g, "wing" if k == 0 else f"wing {k + 1}")
    c.tail(rest)
    for b in pods(d):  # last: a pod may hang on a wing that is small enough to come off whole
        c.pod(b)
    main = centre_body(d)
    if main is not None:
        c.body.pieces.append(Piece(main.name, 0.0, c.body_end))
    for box in d.boxes:
        kind = {"battery": BATTERY, "payload": CAMERA}.get(box.name)
        if kind is not None:  # both lift out through their hatch
            c.modules.append(Module(kind, kind, [], [Joint(box.centre_m, BODY)]))
    for p in d.propulsors:
        host = next((b for b in d.bodies if b.name == p.host), None)
        at = (p.attach_m[0] - host.nose_m[0]) / host.length_m if host is not None else 0.0
        whole = Split(c.modules, [])
        for part in instance_names(p.name, p.mirrored):
            tail = part[len(p.name) :]
            if host is None and not tail:  # on the middle of a flying wing
                c.body.pieces.append(Piece(part))
                continue
            where = f"{p.host}{tail if host is None or host.mirrored else ''}"
            whole.holder(where, min(max(at, 0.0), 1.0)).pieces.append(Piece(part))
    in_body = {n for n, t in c.trays.items() if t.within and n not in t.within}
    for g in groups:
        if any(s.name in in_body for s in g):
            c.notes.append(
                f"the servos of {' and '.join(s.name for s in g if s.name in in_body)} sit in the"
                " body: unhook their pushrods before the wing comes off"
            )
    return Split(c.modules, c.notes, frozenset(in_body), tuple(c.fixed))


def module_kg(d: Design) -> tuple[float, Vec3]:
    """(what the joints and the boards of every module weigh, where), for the weight."""
    s = split(d)
    joint, board = rule("module_joint_kg"), rule("module_board_kg")
    places = [np.asarray(j.at_m) for _, j in s.joints]
    box = {b.name: np.asarray(b.centre_m) for b in d.boxes}
    kg = [joint] * len(places) + [board] * len(s.modules)
    places += [np.asarray(m.joints[0].at_m) if m.joints else box["avionics"] for m in s.modules]
    x, _, z = (float(v) for v in np.average(np.array(places), axis=0, weights=kg))
    return sum(kg), (x, 0.0, z)
