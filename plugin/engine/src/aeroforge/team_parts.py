"""The modules and the shopping list of a whole team (plan 4 T6): which module fits which drones,
how many of each to build with spares, and team_parts.csv with every part to buy."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from aeroforge.constants import number
from aeroforge.mass import battery_kg
from aeroforge.models import Design, Requirements
from aeroforge.modules import MODULES_FILE, Plan, give_sizes, plan, size_name, write_modules
from aeroforge.parts_fit import unbought
from aeroforge.split import BATTERY, CAMERA, Module, rule
from aeroforge.stock import part, parts

PARTS_CSV = "team_parts.csv"
NOT_STOCK = "not a stock part"
INCH_M = 0.0254


@dataclass
class Drone:
    """One finished type of the team, as built."""

    name: str
    design: Design
    req: Requirements
    payload_kg: float
    plan: Plan
    copies: int = 1


def read_drone(folder: Path) -> Drone:
    """A pool task: the finished design of a type folder with its modules."""
    from aeroforge.brief import load_brief
    from aeroforge.deliver_cli import adopted_requirements
    from aeroforge.physics_cli import DESIGN_FILE, load_design

    d, req = load_design(folder / DESIGN_FILE), adopted_requirements(folder)
    kg = load_brief(folder / "brief.yaml").payload_mass_kg
    return Drone(folder.name, d, req, kg, plan(folder.name, d, req, kg))


def size_joints(folder: Path, drones: list[Drone]) -> list[str]:
    """One set of joint sizes for the team: modules.yaml of the team and of every type. The types
    whose own file changed."""
    sizes = give_sizes([x.plan for x in drones])
    changed = []
    for x in drones:
        path = folder / x.name / MODULES_FILE
        before = path.read_bytes() if path.is_file() else b""
        write_modules(path, [x.plan], sizes)
        changed += [x.name] if path.read_bytes() != before else []
    write_modules(folder / MODULES_FILE, [x.plan for x in drones], sizes)
    return changed


# --- which modules are the same ----------------------------------------------------------------


def _same(x: Drone, m: Module) -> tuple[str, ...]:
    """What makes two modules exchangeable. A battery is its packs and its bay, a camera its
    payload, a motor pod its shell and its motor (left and right are the same when nothing else
    sits on it); everything else belongs to one type of drone."""
    s, joint = x.req.stock, tuple(size_name(j.od_m) for j in x.plan.joints if j.module == m.name)
    if m.kind == BATTERY and s is not None and s.battery is not None:
        return ("battery", s.battery, str(s.packs), *joint)
    if m.kind == CAMERA:
        box = [f"{v:.3f}" for v in x.req.payload_box_m]
        return ("camera", f"{x.payload_kg:.3f}", *box, *joint)
    if m.kind == "motor pod" and len(m.pieces) == 2 and s is not None and s.motor and s.esc:
        pod = next(b for b in x.design.bodies if m.pieces[0].part.startswith(b.name))
        shape = [f"{v:.3f}" for v in (pod.length_m, pod.half_width_m, pod.half_height_m)]
        prop = next(p for p in x.design.propulsors if m.pieces[1].part.startswith(p.name))
        return ("motor pod", s.motor, s.esc, f"{prop.diameter_m:.3f}", *shape, *joint)
    return (x.name, m.name)


def spare(count: int) -> int:
    """How many spares go with a number of equal modules or parts."""
    from aeroforge.team_size import spares

    return spares(count)


def module_table(drones: list[Drone]) -> list[str]:
    """The team's one table: module, weight, joint size, which drones use it, how many to build."""
    rows: dict[tuple[str, ...], list[tuple[Drone, Module]]] = {}
    for x in drones:
        for m in x.plan.split.modules:
            rows.setdefault(_same(x, m), []).append((x, m))
    lines = [
        "| module | weight g | joint | used by | build | spares |",
        "|---|---|---|---|---|---|",
    ]
    for group in rows.values():
        x, m = group[0]
        users = list(dict.fromkeys(d.name for d, _ in group))
        sides = list(dict.fromkeys(k.name for d, k in group if d is x))
        what = " / ".join(sides) if len(users) == 1 else m.kind
        joints = [size_name(j.od_m) for j in x.plan.joints if j.module == m.name]
        need = sum(d.copies for d, _ in group)
        weight = f"{x.plan.kg[m.name] * 1000:.0f}"
        size = ", ".join(joints) or "-"
        row = f"| {what} | {weight} | {size} | {', '.join(users)} | {need} | {spare(need)} |"
        lines.append(row)
    weak = [f"{d.name}: {j.module}" for d in drones for j in d.plan.joints if j.margin < 0.0]
    if weak:
        lines += ["", f"No tube holds these joints, so do not cut there: {'; '.join(weak)}."]
    for d in drones:
        lines += [""] if d is drones[0] and any(y.plan.split.notes for y in drones) else []
        lines += [f"- {d.name}: {n}" for n in d.plan.split.notes]
    return lines


# --- the shopping list -------------------------------------------------------------------------


@dataclass
class Line:
    """One line of team_parts.csv."""

    kind: str
    part: str
    users: dict[str, int]  # type: how many on one drone
    mass_kg: float
    status: str
    source: str


def _bought(kind: str, name: str, count: int) -> tuple[str, str, int, float, str, str]:
    _, p = part(name)
    return kind, name, count, p.mass_kg, "stock part", p.source


def winches(x: Drone) -> int:
    """Winch motors on one drone: one in each wingtip of a carrier that takes its minis back."""
    c = x.req.carries
    return 2 if c is not None and c.air_docking else 0


def winch_motor() -> str:
    """The lightest winch motor that pulls the mini in, on a drum of 1 cm across."""
    need = number("dock_winch_n") * 0.005 * rule("part_servo_reserve")
    return next(p.name for p in parts("winch_motor") if p.torque_nm >= need)


def drone_parts(x: Drone) -> list[tuple[str, str, int, float, str, str]]:
    """(kind, part, number on one drone, mass of one, status, where to find it) of a type."""
    d, s, out = x.design, x.req.stock, []
    motors = sum(2 if p.mirrored else 1 for p in d.propulsors)
    servos = sum(2 if y.mirrored else 1 for y in d.surfaces if y.control is not None)
    if s is not None:
        for kind, name, n in (
            ("battery", s.battery, s.packs),
            ("motor", s.motor, motors),
            ("speed controller", s.esc, motors),
            ("servo", s.servo, servos),
        ):
            out += [_bought(kind, name, n)] if name and n else []
        counts = {"battery": 1, "servo": servos}
        for text in unbought(d, x.req):
            kind, _, spec = text.partition(", ")
            grams = float(spec.rsplit(", ", 1)[1].removesuffix(" g"))
            kg = battery_kg(x.req) if kind == "battery" else grams / 1000
            out.append((kind, f"{kind}: {spec}", counts.get(kind, motors), kg, NOT_STOCK, ""))
    totals: dict[str, tuple[str, int]] = {}
    for j in x.plan.joints:
        for kind, name, n in (
            *(("contacts", a, n) for a, n, _ in j.contacts),
            ("magnet", *j.magnets),
        ):
            totals[name] = (kind, totals.get(name, (kind, 0))[1] + n)
    out += [_bought(kind, name, n) for name, (kind, n) in totals.items()]
    if winches(x):
        out.append(_bought("winch motor", winch_motor(), winches(x)))
    boards = len(x.plan.split.modules)
    board = "ESP32 board, any small one"
    out.append(("board", board, boards, rule("module_board_kg"), f"{NOT_STOCK}: assumed", ""))
    for p in d.propulsors:
        name = f"propeller {p.diameter_m / INCH_M:.1f} in ({p.diameter_m * 1000:.0f} mm)"
        kg = number("prop_mass_per_diameter_sq_kg_m2") * p.diameter_m**2
        status = f"{NOT_STOCK}: take the next size"
        out.append(("propeller", name, 2 if p.mirrored else 1, kg, status, ""))
    return out


def shopping(drones: list[Drone]) -> list[Line]:
    """Every part of the team once, with the types that use it."""
    lines: dict[tuple[str, str], Line] = {}
    for x in drones:
        for kind, name, n, kg, status, source in drone_parts(x):
            line = lines.setdefault((kind, name), Line(kind, name, {}, kg, status, source))
            line.users[x.name] = line.users.get(x.name, 0) + n
    return list(lines.values())


def write_shopping(path: Path, drones: list[Drone]) -> list[str]:
    """team_parts.csv; the lines of the report about it."""
    copies = {x.name: x.copies for x in drones}
    head = ["part", "kind", "used by", "on the drones", "spares", "buy", "gram each"]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow([*head, "status", "source"])
    table = ["| part | used by | buy (spares) |", "|---|---|---|"]
    marked = []
    for line in shopping(drones):
        need = sum(n * copies[t] for t, n in line.users.items())
        extra, users = spare(need), " ".join(line.users)
        grams = round(line.mass_kg * 1000, 1)
        row = [line.part, line.kind, users, need, extra, need + extra, grams]
        w.writerow([*row, line.status, line.source])
        if line.source:
            table.append(f"| {line.part} | {users} | {need + extra} ({extra}) |")
        elif line.status == NOT_STOCK:
            marked.append(f"- {users}: no real part passes for the {line.part} ({NOT_STOCK}).")
    path.write_text(out.getvalue(), encoding="utf-8", newline="\n")
    told = "With masses, propellers, boards and links:"
    return [*table, "", *marked, *([""] if marked else []), f"{told} {path.name}."]
