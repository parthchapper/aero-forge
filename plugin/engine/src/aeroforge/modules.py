"""modules.yaml and the module table (plan 4 T6): what each module of a finished drone weighs, the
joints that hold it, and which module of the team it can be swapped with."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

from aeroforge.internals import Internal
from aeroforge.joints import Sized, joints_of, team_sizes, with_size
from aeroforge.mass import BATTERY as BATTERY_ITEM
from aeroforge.mass import MODULES, PAYLOAD, MassItem, cg_range, total_mass_kg
from aeroforge.missing_mass import GEAR, GLUE, LINKAGES, WIRING, flown_items
from aeroforge.models import Brief, Design, Requirements, Surface, instance_names
from aeroforge.shapes import body_radius_frac
from aeroforge.split import (
    BATTERY,
    BODY,
    CAMERA,
    Piece,
    Split,
    rule,
    spar_at,
    split,
    station_of_y,
)

MODULES_FILE = "modules.yaml"
SPREAD = (GLUE, WIRING, LINKAGES, GEAR)


@dataclass
class Plan:
    """The modules of one finished drone."""

    drone: str
    split: Split
    kg: dict[str, float]
    joints: list[Sized]
    parts: dict[str, list[str]]  # module: its CAD parts, a cut one with its share

    @property
    def passes(self) -> bool:
        """Whether every joint holds with its size."""
        return all(j.margin >= 0.0 for j in self.joints)


def _body_share(d: Design, p: Piece) -> float:
    """The share of a body's skin in a piece of its length."""
    b = next(x for x in d.bodies if instance_names(x.name, x.mirrored)[0][: len(x.name)] in p.part)
    t = np.linspace(0.0, 1.0, 201)
    r = body_radius_frac(b, t)
    inside = (t >= p.start) & (t <= p.end)
    return float(r[inside].sum() / r.sum())


def _surface_share(s: Surface, p: Piece) -> float:
    """The share of one half's area in a piece of its span."""
    t = np.linspace(0.0, 1.0, 201)
    f = np.linspace(0.0, 1.0, s.n_structural)
    c = np.interp(t, f, [x.chord_m for x in s.sections[: s.n_structural]])
    inside = (t >= p.start) & (t <= p.end)
    return float(c[inside].sum() / c.sum())


def _middle(d: Design, p: Piece) -> np.ndarray:
    """About the centre of a piece."""
    base = p.part.removesuffix("_L").removesuffix("_R")
    flip = np.array([1.0, -1.0 if p.part.endswith("_L") else 1.0, 1.0])
    s = next((x for x in d.surfaces if x.name == base), None)
    if s is not None:
        return np.array(spar_at(s, (p.start + p.end) / 2)) * flip
    b = next((x for x in d.bodies if x.name == base), None)
    if b is not None:
        along = np.array([(p.start + p.end) / 2 * b.length_m, 0.0, 0.0])
        return (np.array(b.nose_m) + along) * flip
    return np.array(next(x for x in d.propulsors if x.name == base).attach_m) * flip


def _item_shares(d: Design, sp: Split, it: MassItem) -> dict[str, float]:
    """How one mass item is shared out over the modules (the shares add up to 1)."""
    surfaces = {s.name: s for s in d.surfaces}
    box = {BATTERY_ITEM: BATTERY, PAYLOAD: CAMERA, "avionics": BODY}.get(it.name)
    if box is not None:
        return {box: 1.0}
    if it.name == MODULES:
        joint, board = rule("module_joint_kg"), rule("module_board_kg")
        raw = {m.name: board + joint * len(m.joints) for m in sp.modules}
        return {n: v / sum(raw.values()) for n, v in raw.items()}
    if it.name == "wingtip_joints":
        from aeroforge.docked import main_wing

        ends = [sp.holder(p, 1.0).name for p in instance_names(main_wing(d).name, True)]
        return {n: ends.count(n) / 2 for n in ends}
    base = it.name.removesuffix("_spar").removesuffix("_servo")
    base = base.removesuffix("_drive").removesuffix("_prop")
    if it.name.endswith("_servo") and base in sp.in_body:
        host = next(s.host for s in d.surfaces if s.name == base)
        ends = [m.name for m in sp.modules for p in m.pieces if p.part.startswith(host)]
        return {ends[-1]: 1.0} if len(set(ends)) == 1 else {n: 1 / len(ends) for n in ends}
    out: dict[str, float] = {}
    for m in sp.modules:
        for p in (x for x in m.pieces if x.part.removesuffix("_L").removesuffix("_R") == base):
            halves = 1.0 if p.part == base else 0.5
            if base not in surfaces:
                share = _body_share(d, p) if any(b.name == base for b in d.bodies) else 1.0
            elif it.name.endswith("_servo"):
                s = surfaces[base]
                mid = (s.control.span_start_frac + s.control.span_end_frac) / 2 if s.control else 0
                share = float(p.start <= mid < p.end or p.end == mid == 1.0)
            else:
                share = _surface_share(surfaces[base], p)
            out[m.name] = out.get(m.name, 0.0) + halves * share
    whole = sum(out.values())
    return {n: v / whole for n, v in out.items()}


def module_masses(d: Design, sp: Split, items: tuple[MassItem, ...]) -> dict[str, float]:
    """What every module weighs [kg]; together the weight of the drone. Glue, wires and linkages
    are shared out by the weight of what is not bought ready made."""
    kg = {m.name: 0.0 for m in sp.modules}
    for it in (x for x in items if x.name not in SPREAD):
        for name, share in _item_shares(d, sp, it).items():
            kg[name] += share * it.mass_kg
    made = {n: v for n, v in kg.items() if n not in (BATTERY, CAMERA)}
    extra, whole = sum(it.mass_kg for it in items if it.name in SPREAD), sum(made.values())
    return {n: v + (extra * v / whole if n in made else 0.0) for n, v in kg.items()}


def _hanging(d: Design, sp: Split, kg: dict[str, float]) -> dict[str, tuple[float, np.ndarray]]:
    """(weight, centre) at each module's joints, with the modules that sit on it."""
    held: dict[str, set[str]] = {m.name: {m.name} for m in sp.modules}
    for m, j in reversed(sp.joints):
        if j.onto != BODY:
            held[j.onto] |= held[m.name]
    box = {b.name: np.array(b.centre_m) for b in d.boxes}
    centre = {BATTERY: box["battery"], CAMERA: box["payload"]}
    for m in sp.modules:
        if m.pieces:
            centre[m.name] = np.mean([_middle(d, p) for p in m.pieces], axis=0)
    out = {}
    for name, group in held.items():
        weight = sum(kg[n] for n in group)
        at = sum((kg[n] * centre[n] for n in group), np.zeros(3)) / weight
        out[name] = (weight, at)
    return out


def _internal_piece(d: Design, sp: Split, it: Internal, part: str) -> str:
    """The module that holds an internal part."""
    side = part[len(it.name) :]
    s = next((x for x in d.surfaces if x.name == it.owner), None)
    if s is not None and (it.item in ("joiner", "hinge") or not it.within):
        at = it.centre_m if it.shape != "tube" else np.mean(it.path_m, axis=0)
        fin = not s.mirrored
        where = 0.0 if fin else min(max(station_of_y(s, float(at[1])), 0.0), 1.0)
        return sp.holder(f"{s.name}{side if s.mirrored else ''}", where).name
    host = it.within[0] if it.within else ""
    b = next((x for x in d.bodies if x.name == host), None)
    if b is None:  # boxes in the wing's middle
        return BODY
    where = min(max((it.centre_m[0] - b.nose_m[0]) / b.length_m, 0.0), 1.0)
    return sp.holder(f"{b.name}{side if b.mirrored else ''}", where).name


def cad_parts(d: Design, sp: Split, items: tuple[Internal, ...]) -> dict[str, list[str]]:
    """Every CAD part under its module. One that a cut goes through is named once in each, with its
    share; the spar and the hinge line are cut with their wing."""
    out: dict[str, list[str]] = {m.name: [] for m in sp.modules}
    spars = {it.owner: it for it in items if it.item == "spar"}
    for m in sp.modules:
        for p in m.pieces:
            whole = (p.start, p.end) == (0.0, 1.0)
            share = "" if whole else f" [{p.start:.3f}-{p.end:.3f}]"
            out[m.name].append(f"{p.part}{share}")
            base = p.part.removesuffix("_L").removesuffix("_R")
            if base in spars:
                out[m.name].append(f"spar_{p.part}{share}")
    for it in items:
        if it.item != "spar":
            for part in instance_names(it.name, it.mirrored):
                out[_internal_piece(d, sp, it, part)].append(part)
    return {n: sorted(v) for n, v in out.items()}


def plan(drone: str, d: Design, req: Requirements, payload_kg: float) -> Plan:
    """The modules of a finished drone with the forces on every joint; sizes come later, from the
    whole team."""
    from aeroforge.dock_joint import joint_of
    from aeroforge.docked import main_wing
    from aeroforge.hardpoints import hardpoints
    from aeroforge.tier2 import tier2

    items = flown_items(d, req, payload_kg)
    aero = tier2(d, req, cg_range(items), total_mass_kg(items))
    sp = split(d)
    kg = module_masses(d, sp, items)
    joints = joints_of(sp, _hanging(d, sp, kg), d, req, aero)
    parts = cad_parts(d, sp, hardpoints(d, req.recovery))
    side = joint_of(d, req)
    for name in (p.name for p in side.parts) if side is not None else ():  # t9: on the wingtips
        for end in ("_L", "_R"):
            held = sp.holder(f"{main_wing(d).name}{end}", 1.0).name
            parts[held] = sorted([*parts[held], f"{name}{end}"])
    return Plan(drone, sp, kg, joints, parts)


def give_sizes(plans: list[Plan]) -> tuple[float, ...]:
    """Give every joint its size out of the few the team uses; the sizes, the smallest first."""
    sizes = team_sizes([j for p in plans for j in p.joints])
    for p in plans:
        p.joints = [with_size(j, sizes) for j in p.joints]
    return sizes


def size_name(od_m: float) -> str:
    """How the table calls a joint size."""
    return f"{od_m * 1000:.0f} mm"


def rows_of(p: Plan) -> list[dict[str, object]]:
    """The modules of one drone as modules.yaml holds them: everything plan 3 needs to draw the
    joints."""
    rows = []
    for m in p.split.modules:
        joints = [
            {
                "onto": j.onto,
                "cut": j.cut,
                "position_m": [round(float(v), 4) for v in j.at_m],
                "shear_n": round(j.load.shear_n, 1),
                "bending_nm": round(j.load.bend_nm, 2),
                "case": j.load.case,
                "tube_od_mm": round(j.od_m * 1000, 1),
                "margin": round(j.margin, 3),
                "contacts": [{"part": a, "number": n, "for": w} for a, n, w in j.contacts],
                "magnets": {"part": j.magnets[0], "number": j.magnets[1]},
            }
            for j in p.joints
            if j.module == m.name
        ]
        weight = round(p.kg[m.name] * 1000, 1)
        row = {"module": m.name, "mass_g": weight, "parts": p.parts[m.name], "joints": joints}
        rows.append(row)
    return rows


def kg_by_module(folder: Path) -> dict[str, float]:
    """What each module of a finished drone weighs, from its modules.yaml; {} without one."""
    path = folder / MODULES_FILE
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    rows = next(iter(data["drones"].values()))["modules"]
    return {r["module"]: r["mass_g"] / 1000 for r in rows}


def write_modules(path: Path, plans: list[Plan], sizes: tuple[float, ...]) -> None:
    """modules.yaml of a drone (one plan) or of a team."""
    data = {
        "about": "Modules and joints; forces with the safety factor still to be applied. The"
        " joints are not drawn yet (plan 3).",
        "joint_tubes_mm": [round(s * 1000, 1) for s in sizes],
        "drones": {p.drone: {"modules": rows_of(p), "notes": p.split.notes} for p in plans},
    }
    text = yaml.safe_dump(json.loads(json.dumps(data)), sort_keys=False, width=100)
    path.write_text(text, encoding="utf-8", newline="\n")


def section(folder: Path, d: Design, req: Requirements, b: Brief) -> str:
    """The report section of a drone that comes apart, '' for any other. Alone, a drone gets its
    joint sizes here; in a team they are in modules.yaml already, chosen for all types together."""
    if req.modules is None:
        return ""
    p = plan(folder.name, d, req, b.payload_mass_kg)
    path = folder / MODULES_FILE
    kept = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    sizes = tuple(round(v / 1000, 4) for v in kept.get("joint_tubes_mm", ()))
    if sizes:
        p.joints = [with_size(j, sizes) for j in p.joints]
    rows = kept.get("drones", {}).get(p.drone, {}).get("modules")
    if rows != json.loads(json.dumps(rows_of(p))):
        write_modules(path, [p], give_sizes([p]))
    return "\n".join(["", "## Modules", "", *table(p), ""])


def table(p: Plan) -> list[str]:
    """The module table of a single drone's report."""
    lines = ["| module | weight g | joint | worst load |", "|---|---|---|---|"]
    for m in p.split.modules:
        js = [j for j in p.joints if j.module == m.name]
        size = ", ".join(size_name(j.od_m) for j in js) or "holds the others"
        load = ", ".join(f"{j.load.bend_nm:.1f} N m, {j.load.shear_n:.0f} N" for j in js)
        lines.append(f"| {m.name} | {p.kg[m.name] * 1000:.0f} | {size} | {load} |")
    bad = [j.module for j in p.joints if j.margin < 0.0]
    lines += ["", f"No tube holds the joint of: {', '.join(bad)}."] if bad else []
    lines += ["", *(f"- {n}" for n in p.split.notes)] if p.split.notes else []
    return lines
