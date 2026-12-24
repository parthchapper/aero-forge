"""Bought parts for a finished drone (plan 4 T6): each calculated part moves up to the next real
size and the whole drone is checked again with it. A part no real size can take the place of stays
as calculated and is marked. In a team a part that another type already uses is taken when the
drone gains little weight by it and still passes."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from aeroforge.checks import CheckReport
from aeroforge.constants import number
from aeroforge.mass import battery_kg, drive_masses_kg, installed_power_w, servo_mass_kg
from aeroforge.models import Brief, Design, Requirements, Stock
from aeroforge.pockets import FITS, misfits, motor_can, servo_tray
from aeroforge.split import rule
from aeroforge.stock import Part, parts, volts

log = logging.getLogger(__name__)
PARTS_FILE = "parts.json"  # beside the finalist's design.yaml
ORDER = ("battery", "motor", "esc", "servo")


@dataclass(frozen=True)
class Option:
    """A real part, or equal packs side by side, that can do the work of a calculated one."""

    name: str
    kg: float  # all of them on the drone
    fields: dict[str, object]  # what it sets in Stock


def _instances(d: Design) -> int:
    return sum(2 if p.mirrored else 1 for p in d.propulsors)


def electric_w(req: Requirements, least_w: float = 0.0) -> float:
    """What the motors of a drone take from the battery at full power, as calculated, or for
    least_w on the shafts when that is more."""
    shaft = max(installed_power_w(req.model_copy(update={"stock": None})), least_w)
    return shaft / number("motor_efficiency") / number("esc_efficiency")


def pack_box_m(p: Part, count: int) -> tuple[float, float, float]:
    """Length, width and height of equal packs together, with some room around them."""
    length, width, height = p.size_m or (0.0, 0.0, 0.0)
    across, high = (2, 2) if count == 4 else (count, 1)
    room = 2 * rule("part_battery_box_clear_m")
    return length + room, across * width + room, high * height + room


def batteries(req: Requirements, need_wh: float, least_w: float = 0.0) -> list[Option]:
    """Packs, one or a few side by side, with the energy and the current the drone needs."""
    amps = electric_w(req, least_w) / volts()
    out = []
    for p in parts("battery"):
        for k in range(1, int(rule("part_max_packs")) + 1):
            if k * p.wh >= need_wh and k * p.amps >= amps:
                box = pack_box_m(p, k)
                has = {"battery": p.name, "packs": k, "battery_kg": k * p.mass_kg}
                out.append(Option(p.name, k * p.mass_kg, {**has, "battery_box_m": box}))
                break
    return sorted(out, key=lambda o: o.kg)


def hinge_nm(d: Design, req: Requirements) -> float:
    """The most any servo has to hold [N m]: the air on its flap at top speed."""
    from aeroforge.aero import flight_state

    fast = max((p.speed_ms for p in req.points), default=0.0)
    q = 0.5 * flight_state(d, req).rho_kg_m3 * fast**2
    most = 0.0
    for s in d.surfaces:
        if s.control is None:
            continue
        half = s.area_m2 / (2 if s.mirrored else 1)
        chord = s.control.chord_frac * float(np.mean([c.chord_m for c in s.sections]))
        share = s.control.span_end_frac - s.control.span_start_frac
        flap = half * share * s.control.chord_frac
        most = max(most, rule("part_hinge_coeff") * q * flap * chord)
    return most


def strong(
    d: Design, req: Requirements, need_wh: float, least_w: float = 0.0
) -> dict[str, list[Option]]:
    """The real parts that are strong enough for each calculated one, the lightest first.
    least_w: what all motors together must give on the shafts at least."""
    n = _instances(d)
    each_w = electric_w(req, least_w) * number("esc_efficiency") / n  # into one motor
    torque = hinge_nm(d, req) * rule("part_servo_reserve")
    servos = sum((2 if s.mirrored else 1) for s in d.surfaces if s.control is not None)
    shaft = n * number("motor_efficiency")
    return {
        "battery": batteries(req, need_wh, least_w),
        "motor": [
            Option(
                p.name,
                n * p.mass_kg,
                {
                    "motor": p.name,
                    "motor_kg": p.mass_kg,
                    "motors_w": shaft * p.watts,
                    "motor_can_m": motor_can(p),
                },
            )
            for p in parts("motor")
            if p.watts >= each_w
        ],
        "esc": [
            Option(p.name, n * p.mass_kg, {"esc": p.name, "esc_kg": p.mass_kg})
            for p in parts("esc")
            if p.amps >= each_w / number("esc_efficiency") / volts()
        ],
        "servo": [
            Option(
                p.name,
                servos * p.mass_kg,
                {"servo": p.name, "servo_kg": p.mass_kg, "servo_tray_m": servo_tray(p)},
            )
            for p in parts("servo")
            if servos and p.torque_nm >= torque
        ],
    }


def options(
    d: Design, req: Requirements, need_wh: float, least_w: float = 0.0
) -> dict[str, list[Option]]:
    """The strong parts the drone also has room for. (A battery sizes its own bay.)"""
    size = {p.name: p for kind in FITS for p in parts(kind)}
    return {
        kind: [o for o in row if kind not in FITS or FITS[kind](d, size[o.name])]
        for kind, row in strong(d, req, need_wh, least_w).items()
    }


def with_parts(req: Requirements, need_wh: float, chosen: dict[str, Option]) -> Requirements:
    """The requirements of the drone with some bought parts; the others stay as calculated."""
    fields: dict[str, object] = {"needs_wh": need_wh}
    for o in chosen.values():
        fields |= o.fields
    stock = Stock.model_validate(fields)
    pack = next((p for p in parts("battery") if p.name == stock.battery), None)
    wh = stock.packs * pack.wh if pack else need_wh
    return req.model_copy(update={"stock": stock, "battery_wh": wh})


def shared_choice(
    options_of: dict[str, list[Option]], used: tuple[str, ...], budget_kg: float
) -> dict[str, Option]:
    """The lightest option of each kind, or one the team already uses while the weight that costs
    stays inside the budget, the cheapest swaps first."""
    first = {k: row[0] for k, row in options_of.items() if row}
    swaps = []
    for k, own in first.items():
        same = next((o for o in options_of[k] if o.name in used), None)
        if same is not None and same.name != own.name:
            swaps.append((same.kg - own.kg, k, same))
    for extra, k, o in sorted(swaps, key=lambda s: (s[0], s[1])):
        if extra <= budget_kg:
            first[k], budget_kg = o, budget_kg - extra
    return first


class _Fit:
    """The checks of one drone with different parts."""

    def __init__(self, genome: np.ndarray, brief: Brief, req: Requirements) -> None:
        self.genome, self.brief = genome, brief
        has = req.stock
        self.need_wh = has.needs_wh if has is not None else req.battery_wh
        self.req = req.model_copy(update={"stock": None, "battery_wh": self.need_wh})
        self.design, self.report = self._judge(self.req)
        self.failed = {c.id for c in self.report.checks if not c.passed}

    def _judge(self, req: Requirements) -> tuple[Design, CheckReport]:
        from aeroforge.cg_rule import evaluate_placed

        return evaluate_placed(self.genome, self.brief, req, "own")

    def least_w(self) -> float:
        """Shaft power the power check asks for, when the calculated motor is too weak; else 0."""
        if "power" not in self.failed:
            return 0.0
        needs = next(c.detail["power_required_w"] for c in self.report.checks if c.id == "power")
        gives = number("power_available_frac", "checks") * number("prop_efficiency")
        return float(needs) / gives * rule("part_power_reserve")

    def tried(self, chosen: dict[str, Option]) -> tuple[Requirements, Design, CheckReport] | None:
        """The drone with these parts; None when a check fails that passed before, or when a part
        has no room."""
        from aeroforge.candidate import CANDIDATE_ERRORS

        req = with_parts(self.req, self.need_wh, chosen)
        try:
            d, report = self._judge(req)
        except CANDIDATE_ERRORS as exc:
            log.info("%s: %s", sorted(o.name for o in chosen.values()), exc)
            return None
        new = {c.id for c in report.checks if not c.passed} - self.failed
        if req.stock is not None and misfits(d, req.stock):
            return None
        return None if new else (req, d, report)


def choose_parts(
    genome: np.ndarray, brief: Brief, req: Requirements, used: tuple[str, ...]
) -> tuple[Requirements, Design, CheckReport]:
    """The drone with as many bought parts as pass, and with the team's own parts where it can.
    When only its calculated motor is too weak, it gets a real one that is strong enough."""
    fit = _Fit(genome, brief, req)
    if least_w := fit.least_w():
        done = _chosen(fit, used, least_w)
        if all(c.passed for c in done[2].checks if c.id == "power"):
            return done
    return _chosen(fit, used, 0.0)


def _chosen(
    fit: _Fit, used: tuple[str, ...], least_w: float
) -> tuple[Requirements, Design, CheckReport]:
    """`choose_parts` among the motors, controllers and batteries for least_w or more."""
    rows = options(fit.design, fit.req, fit.need_wh, least_w)
    kg = next(float(c.detail["component_sum_kg"]) for c in fit.report.checks if c.id == "mass")
    budget = rule("part_mass_gain_max") * kg
    lightest = {k: row[0] for k, row in rows.items() if row}
    for chosen in (shared_choice(rows, used, budget), lightest):
        done = fit.tried(chosen)
        if done is not None:
            return done
        if chosen == lightest:
            break
    kept: dict[str, Option] = {}
    best = (with_parts(fit.req, fit.need_wh, {}), fit.design, fit.report)
    for kind in ORDER:
        for o in rows[kind][: int(rule("part_tries"))]:
            done = fit.tried(kept | {kind: o})
            if done is not None:
                kept[kind], best = o, done
                break
    return best


def names(stock: Stock) -> tuple[str, ...]:
    """The bought parts of a drone."""
    return tuple(n for n in (stock.battery, stock.motor, stock.esc, stock.servo) if n)


def unbought(d: Design, req: Requirements) -> list[str]:
    """The parts of a finished drone that stay as calculated, with what to look for."""
    s = req.stock
    if s is None:
        return []
    motor, esc = drive_masses_kg(d, req)
    each = installed_power_w(req) / _instances(d)
    room, out = options(d, req, s.needs_wh), []

    def why(kind: str) -> str:
        """Said when the list has parts that are strong enough, but none of them fits."""
        enough = strong(d, req, s.needs_wh)[kind]
        return f"no {kind} that is strong enough fits, " if enough and not room[kind] else ""

    if s.battery is None:
        out.append(f"battery, {req.battery_wh:.0f} Wh, {battery_kg(req) * 1000:.0f} g")
    if s.motor is None:
        out.append(f"motor, {each:.0f} W on the shaft, {why('motor')}{motor * 1000:.0f} g")
    if s.esc is None:
        amps = electric_w(req) / _instances(d) / volts()
        out.append(f"speed controller, {amps:.0f} A, {why('esc')}{esc * 1000:.0f} g")
    if s.servo is None and any(x.control for x in d.surfaces):
        torque = hinge_nm(d, req) * rule("part_servo_reserve")
        kg_cm = f"{torque * 10.2:.1f} kg cm"
        out.append(f"servo, {kg_cm}, {why('servo')}{servo_mass_kg(req) * 1000:.0f} g")
    return out


def _key(genome: np.ndarray, brief: Brief, req: Requirements) -> str:
    """What a choice of parts belongs to: the design before it, its brief and the mini it holds."""
    need = req.stock.needs_wh if req.stock is not None else req.battery_wh
    bare = req.model_copy(update={"stock": None, "battery_wh": need})
    mini = "" if req.carries is None else req.carries.model_dump_json()
    text = [np.asarray(genome).tobytes().hex(), brief.model_dump_json(), bare.model_dump_json()]
    return hashlib.sha256("|".join([*text, mini]).encode()).hexdigest()[:16]


def fit_finalist(folder: Path, fid: str, used: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """A pool task: give a refined finalist bought parts, in refined.json, design.yaml, check.json
    and its verified.json row; the names of the parts. Done once for the same design and the same
    parts of the team (used=None: any earlier choice stands)."""
    from aeroforge.physics_cli import CHECK_FILE, DESIGN_FILE, write_design
    from aeroforge.refined import REFINED_FILE, finalist_inputs, read_refined
    from aeroforge.search_cli import FINALISTS_FILE, load_folder, write_json

    brief, base = load_folder(folder)
    found = json.loads((folder / FINALISTS_FILE).read_text(encoding="utf-8"))["finalists"]
    entry = next(f for f in found if f["id"] == fid)
    genome, req, status = finalist_inputs(read_refined(folder), entry, base)
    if status is None:
        log.warning("%s was not refined: its parts stay as calculated", fid)
        return ()
    home, key = folder / "finalists" / fid, _key(genome, brief, req)
    note = home / PARTS_FILE
    if note.is_file() and req.stock is not None:
        old = json.loads(note.read_text(encoding="utf-8"))
        if old["key"] == key and (used is None or old["used"] == sorted(used)):
            return names(req.stock)
    new, d, report = choose_parts(genome, brief, req, used or ())
    payload = json.loads((folder / REFINED_FILE).read_text(encoding="utf-8"))
    row = next(r for r in payload["finalists"] if r["id"] == fid)
    row["requirements"] = new.model_dump(mode="json")
    write_json(folder / REFINED_FILE, payload)
    write_design(home / DESIGN_FILE, d)
    write_json(home / CHECK_FILE, report.model_dump())
    _update_verified(folder, fid, report)
    write_json(note, {"key": key, "used": sorted(used or ()), "not_stock": unbought(d, new)})
    show_again(folder, fid)
    return names(new.stock) if new.stock is not None else ()


def buy_parts(folder: Path) -> None:
    """The delivered finalist of a single drone gets bought parts before it is built in full. One
    that has them (team-finish chose them for the whole team) stays as it is."""
    from aeroforge.deliver_cli import GENOME_FILE, adopt, finalist_order
    from aeroforge.search_cli import FINALISTS_FILE

    if not (folder / FINALISTS_FILE).is_file():
        return
    own = folder / GENOME_FILE
    fid = json.loads(own.read_text(encoding="utf-8")).get("finalist") if own.is_file() else None
    fid = fid or finalist_order(folder)[0]
    fit_finalist(folder, fid)
    adopt(folder, fid)


def _update_verified(folder: Path, fid: str, report: CheckReport) -> None:
    """The finalist's row in verified.json, as its new check.json has it."""
    from aeroforge.acceptance import pick_note, required_shortfalls
    from aeroforge.search_cli import VERIFIED_FILE, write_json

    path = folder / VERIFIED_FILE
    payload = json.loads(path.read_text(encoding="utf-8"))
    row = next(r for r in payload["finalists"] if r["id"] == fid)
    row["failed"] = [c.id for c in report.checks if not c.passed]
    row["feasible"] = report.feasible
    row["short"] = required_shortfalls(report)
    if payload.get("pick_note"):
        payload["pick_note"] = pick_note(payload["finalists"]) or (
            f"{fid} passes every required check with its bought parts; with the calculated ones"
            " no finalist did."
        )
    write_json(path, payload)


def show_again(folder: Path, fid: str) -> None:
    """The tunnel, preview and pictures of a finalist whose body changed with its battery."""
    from aeroforge.deliver_cli import preview_cmd, render_cmd
    from aeroforge.timings import record
    from aeroforge.tunnel_cli import run_tunnel

    start = time.perf_counter()
    try:
        run_tunnel(folder, fid)
    except Exception as exc:  # as in the single run: the report goes on without a tunnel
        log.warning("no tunnel for %s: %s", fid, exc)
    if preview_cmd(folder, fid)[1] == 0:
        render_cmd(folder, fid)
    record(folder, "parts", time.perf_counter() - start, finalist=fid)
