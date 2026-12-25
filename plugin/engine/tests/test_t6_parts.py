"""T6 part B: every bought part is a real one or marked, the parts are strong enough, sharing them
never costs a check or much weight, and the shopping list adds up."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from aeroforge import parts_files, parts_fit, parts_refit, pockets, team_parts
from aeroforge.acceptance import pick_note
from aeroforge.brief import load_brief
from aeroforge.checks import CheckReport, CheckResult
from aeroforge.constants import number
from aeroforge.hardpoints import hardpoints
from aeroforge.internals import contained, servo_trays
from aeroforge.layout import box_sizes
from aeroforge.mass import battery_kg, drive_masses_kg, installed_power_w, total_mass_kg
from aeroforge.missing_mass import flown_items
from aeroforge.models import Brief, Design, Requirements
from aeroforge.modules import give_sizes, plan
from aeroforge.parts_fit import Fit, Option, choose_parts, options, shared_choice, with_parts
from aeroforge.physics_cli import load_design
from aeroforge.reference import reference_genome
from aeroforge.refine_space import tier1_axes
from aeroforge.stock import KINDS, part, parts, power_plug, volts
from aeroforge.team_brief import type_brief
from aeroforge.team_parts import Drone, drone_parts, module_table, shopping, write_shopping

HOME = Path(__file__).parent / "fixtures" / "docked" / "two"
TEAMS = Path(__file__).parent / "fixtures" / "teams"


@pytest.fixture(scope="module")
def req() -> Requirements:
    text = (HOME / "requirements.json").read_text(encoding="utf-8")
    return Requirements.model_validate_json(text).model_copy(update={"modules": "on"})


@pytest.fixture(scope="module")
def design() -> Design:
    return load_design(HOME / "design.yaml")


def test_every_part_has_a_mass_a_rating_and_a_page() -> None:
    rating = {
        "battery": ("wh", "amps"),
        "motor": ("watts",),
        "esc": ("amps",),
        "servo": ("torque_nm",),
        "magnet": ("pull_n",),
        "contact": ("amps", "poles"),
        "winch_motor": ("torque_nm",),
    }
    seen = []
    for kind in KINDS:
        rows = parts(kind)
        seen += [p.name for p in rows]
        assert len(rows) >= 3, kind
        for p in rows:
            assert p.source.startswith("https://"), p.name
            assert p.mass_kg > 0 and all(getattr(p, r) > 0 for r in rating[kind]), p.name
        for p in rows if kind == "battery" else ():
            assert 100 < p.wh / p.mass_kg < 280, p.name  # what a pack of today can hold
            assert p.size_m is not None
    assert len(seen) == len(set(seen))


def test_the_options_are_strong_enough(design: Design, req: Requirements) -> None:
    rows = options(design, req, req.battery_wh)
    motors = 2
    need_w = installed_power_w(req) / motors / number("motor_efficiency")
    assert all(rows.values())
    for kind, row in rows.items():
        assert [o.kg for o in row] == sorted(o.kg for o in row), kind
    for o in rows["battery"]:
        k = int(str(o.fields["packs"]))
        assert k * part(o.name)[1].wh >= req.battery_wh
        assert k * part(o.name)[1].amps * volts() >= need_w * motors
    assert all(part(o.name)[1].watts >= need_w for o in rows["motor"])
    assert all(part(o.name)[1].amps * volts() >= need_w for o in rows["esc"])


def test_bought_parts_set_the_weight_the_power_and_the_battery_bay(
    design: Design, req: Requirements
) -> None:
    first = {k: row[0] for k, row in options(design, req, req.battery_wh).items()}
    new = with_parts(req, req.battery_wh, first)
    pack = part(first["battery"].name)[1]
    packs = new.stock.packs if new.stock else 0
    assert new.battery_wh == pytest.approx(packs * pack.wh)
    assert battery_kg(new) == pytest.approx(packs * pack.mass_kg)
    motor, esc = part(first["motor"].name)[1], part(first["esc"].name)[1]
    assert drive_masses_kg(design, new) == (motor.mass_kg, esc.mass_kg)
    shaft = 2 * motor.watts * number("motor_efficiency")
    assert installed_power_w(new) == pytest.approx(shaft)
    room = np.prod(box_sizes(new)["battery"]) - packs * np.prod(pack.size_m)
    assert room > 0
    # the servos weigh what theirs weigh, and there are as many linkages as before
    lines = {i.name: i.mass_kg for i in flown_items(design, new, 0.2)}
    before = {i.name: i.mass_kg for i in flown_items(design, req, 0.2)}
    assert lines["linkages"] == before["linkages"]
    only = with_parts(req, req.battery_wh, {})  # nothing bought: the drone of before
    assert total_mass_kg(flown_items(design, only, 0.2)) == pytest.approx(sum(before.values()))


def _rows() -> dict[str, list[Option]]:
    def o(name: str, kg: float) -> Option:
        return Option(name, kg, {})

    return {
        "battery": [o("small", 0.10), o("big", 0.13)],
        "motor": [o("m1", 0.05), o("m2", 0.06)],
        "esc": [],
    }


def test_a_part_the_team_uses_is_taken_while_it_costs_little() -> None:
    def names(used: tuple[str, ...], budget: float) -> list[str]:
        return [o.name for o in shared_choice(_rows(), used, budget).values()]

    assert names((), 1.0) == ["small", "m1"]
    assert names(("big", "m2"), 0.05) == ["big", "m2"]
    assert names(("big", "m2"), 0.03) == ["small", "m2"]  # both together weigh too much
    assert names(("big", "m2"), 0.005) == ["small", "m1"]


def _judged(monkeypatch: pytest.MonkeyPatch, design: Design, bad: set[str]) -> list[set[str]]:
    """Checks that fail with any part of `bad` on the drone; what was tried, in order."""
    tried: list[set[str]] = []

    def judge(self: object, req: Requirements) -> tuple[Design, CheckReport]:
        on = set(parts_fit.names(req.stock)) if req.stock is not None else set()
        tried.append(on)
        ok = not on & bad
        checks = [
            CheckResult(
                id="mass",
                margin=1.0,
                passed=True,
                detail={"component_sum_kg": 2.0},
            ),
            CheckResult(id="stall", margin=0.1 if ok else -0.1, passed=ok, detail={}),
            CheckResult(id="trim", margin=-0.1, passed=False, detail={}),
        ]
        base = json.loads((HOME / "check.json").read_text(encoding="utf-8"))
        report = CheckReport.model_validate(base).model_copy(update={"checks": tuple(checks)})
        return design, report

    monkeypatch.setattr(parts_fit.Fit, "_judge", judge)
    return tried


def test_a_shared_part_that_costs_a_check_is_not_taken(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    b, rows = load_brief(HOME / "brief.yaml"), options(design, req, req.battery_wh)
    own, shared = rows["motor"][0].name, rows["motor"][1].name
    _judged(monkeypatch, design, set())
    new = choose_parts(Fit(np.zeros(3), b, req), (shared,))[0]
    assert new.stock is not None and new.stock.motor == shared
    _judged(monkeypatch, design, {shared})
    new = choose_parts(Fit(np.zeros(3), b, req), (shared,))[0]
    assert new.stock is not None and new.stock.motor == own


def test_a_part_no_real_size_replaces_stays_and_is_marked(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    b = load_brief(HOME / "brief.yaml")
    _judged(monkeypatch, design, {p.name for p in parts("motor")})
    new = choose_parts(Fit(np.zeros(3), b, req), ())[0]
    assert new.stock is not None and new.stock.motor is None
    assert new.stock.battery and new.stock.esc and new.stock.servo
    told = parts_fit.unbought(design, new)
    assert len(told) == 1 and told[0].startswith("motor, ")
    assert drive_masses_kg(design, new)[0] == drive_masses_kg(design, req)[0]


@pytest.fixture(scope="module")
def team(design: Design, req: Requirements) -> list[Drone]:
    """Two types of the same shape, the second with a calculated motor, three copies."""
    first = {k: row[0] for k, row in options(design, req, req.battery_wh).items()}
    full = with_parts(req, req.battery_wh, first)
    less = with_parts(req, req.battery_wh, {k: v for k, v in first.items() if k != "motor"})
    out = [
        Drone("one", design, full, 0.2, plan("one", design, full, 0.2), 1),
        Drone("three", design, less, 0.2, plan("three", design, less, 0.2), 3),
    ]
    give_sizes([x.plan for x in out])
    return out


def test_every_part_on_the_list_is_real_or_marked(team: list[Drone]) -> None:
    for x in team:
        for kind, name, count, kg, status, source in drone_parts(x):
            assert count > 0 and kg > 0, name
            if source:
                assert part(name)[1].source == source
            else:
                assert status.startswith(team_parts.NOT_STOCK), (kind, name)
    marked = [n.part for n in shopping(team) if n.status == team_parts.NOT_STOCK]
    assert len(marked) == 1 and marked[0].startswith("motor: ")


def test_the_shopping_list_counts_copies_and_spares(team: list[Drone], tmp_path: Path) -> None:
    path = tmp_path / team_parts.PARTS_CSV
    told = "\n".join(write_shopping(path, team))
    assert "no real part passes for the motor" in told
    rows = {r["part"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}
    esc = rows[team[0].req.stock.esc]  # type: ignore[union-attr,index]
    assert (esc["used by"], esc["on the drones"]) == ("one three", "8")
    assert int(esc["spares"]) == team_parts.spare(8)
    assert int(esc["buy"]) == 8 + int(esc["spares"])


def test_the_module_table_counts_shared_modules_once(team: list[Drone]) -> None:
    rows = [r.split(" | ") for r in module_table(team) if r.startswith("| ")][1:]
    shared = {r[0].strip("| "): r for r in rows if r[3] == "one, three"}
    assert set(shared) == {"battery", "camera"}
    assert shared["battery"][4] == "4"
    pods = next(r for r in rows if "motor pod" in r[0] and r[3] == "one")
    assert pods[0] == "| motor pod left / motor pod right" and pods[4] == "2"


def test_a_plug_carries_its_current() -> None:
    for amps in (5.0, 20.0, 45.0, 100.0):
        plug, count = power_plug(amps)
        assert plug.amps * count >= amps


@pytest.mark.parametrize("name", ["one_mini", "two_types", "one_drone"])
def test_a_team_turns_modules_and_parts_on_and_one_drone_does_not(name: str) -> None:
    from aeroforge.team import load_team

    folder = TEAMS / name
    team = load_team(folder / "team.yaml")
    for kind in team.types:
        b: Brief = type_brief(team, folder, kind)[0]
        want = "on" if len(team.types) > 1 else None
        assert (b.modules, b.real_parts) == (want, want)


# --- room for the bought parts -----------------------------------------------------------------


def test_every_servo_motor_and_controller_has_a_size() -> None:
    for kind in pockets.FITS:
        assert all(p.size_m is not None for p in parts(kind)), kind
    es = part("Emax ES9051")[1]
    assert es.size_m == (0.0197, 0.0083, 0.0233)


def test_the_tray_and_the_firewall_follow_the_bought_part(
    design: Design, req: Requirements
) -> None:
    first = {k: row[0] for k, row in options(design, req, req.battery_wh).items()}
    stock = with_parts(req, req.battery_wh, first).stock
    assert stock is not None
    sized = pockets.with_pockets(design, stock.servo_tray_m, stock.motor_can_m)
    servo, motor = part(first["servo"].name)[1].size_m, part(first["motor"].name)[1].size_m
    assert servo is not None and motor is not None
    trays = list(servo_trays(sized).values())
    assert trays
    for t in trays:  # the servo itself goes in, whichever way it lies
        assert all(a > b for a, b in zip(sorted(t.size_m), sorted(servo), strict=True)), t.name
        assert contained(sized, t)
    mounts = [i for i in hardpoints(sized, req.recovery) if i.name.startswith("mount_")]
    assert len(mounts) == len(design.propulsors)
    for t in mounts:
        assert 2 * t.size_m[1] >= motor[1]
        assert contained(sized, t)


def test_a_part_with_no_room_is_refused_and_the_list_says_why(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    big = {
        kind: [p.model_copy(update={"size_m": (0.3, 0.3, 0.3)}) for p in parts(kind)]
        for kind in pockets.FITS
    }
    for p, fits in ((big[k][0], f) for k, f in pockets.FITS.items()):
        assert not fits(design, p)
    monkeypatch.setattr(parts_fit, "parts", lambda kind: big.get(kind) or list(parts(kind)))
    rows = options(design, req, req.battery_wh)
    assert rows["battery"] and not (rows["motor"] or rows["esc"] or rows["servo"])
    bare = with_parts(req, req.battery_wh, {"battery": rows["battery"][0]})
    told = parts_fit.unbought(design, bare)
    assert len(told) == 3 and all("that is strong enough fits" in t for t in told)


def test_a_servo_never_shares_its_room_with_a_box(design: Design) -> None:
    servo = parts("servo")[0]
    assert pockets.servo_fits(design, servo)
    sized = pockets.with_pockets(design, pockets.servo_tray(servo), None)
    tray = next(iter(servo_trays(sized).values()))
    box = design.boxes[0].model_copy(update={"centre_m": tray.centre_m})
    moved = design.model_copy(update={"boxes": (box, *design.boxes[1:])})
    assert not pockets.servo_fits(moved, servo)


def test_a_drone_without_bought_parts_keeps_its_file(design: Design) -> None:
    assert not set(design.model_dump()) & {"servo_tray_m", "motor_can_m"}
    sized = pockets.with_pockets(design, (0.03, 0.02, 0.01), (0.03, 0.03))
    assert Design.model_validate(sized.model_dump()) == sized


# --- a calculated motor that is too weak ---------------------------------------------------------


def _weak(monkeypatch: pytest.MonkeyPatch, design: Design, needs_w: float) -> None:
    """The power check passes from needs_w on, as check_power counts it."""
    gives = number("power_available_frac", "checks") * number("prop_efficiency")

    def judge(self: object, req: Requirements) -> tuple[Design, CheckReport]:
        margin = installed_power_w(req) * gives / needs_w - 1.0
        checks = [
            CheckResult(id="mass", margin=1.0, passed=True, detail={"component_sum_kg": 2.0}),
            CheckResult(
                id="power", margin=margin, passed=margin >= 0, detail={"power_required_w": needs_w}
            ),
        ]
        base = json.loads((HOME / "check.json").read_text(encoding="utf-8"))
        report = CheckReport.model_validate(base).model_copy(update={"checks": tuple(checks)})
        return design, report

    monkeypatch.setattr(parts_fit.Fit, "_judge", judge)


def test_a_drone_whose_motor_is_too_weak_gets_a_real_one_that_is_strong_enough(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    b, usual = load_brief(HOME / "brief.yaml"), options(design, req, req.battery_wh)["motor"][0]
    gives = number("power_available_frac", "checks") * number("prop_efficiency")
    shaft = 2 * part(usual.name)[1].watts * number("motor_efficiency")
    _weak(monkeypatch, design, shaft * gives * 1.1)
    new, _, report = choose_parts(Fit(np.zeros(3), b, req), (usual.name,))
    assert new.stock is not None and new.stock.motor not in (None, usual.name)
    assert all(c.passed for c in report.checks)
    _weak(monkeypatch, design, 1e6)  # no motor is that strong: the usual one, and it still fails
    new, _, report = choose_parts(Fit(np.zeros(3), b, req), ())
    assert new.stock is not None and new.stock.motor == usual.name
    assert not all(c.passed for c in report.checks)


def test_the_verdict_follows_the_bought_parts(tmp_path: Path) -> None:
    rows = [
        {"id": "f1", "refine": "PARTIAL", "failed": ["power"], "short": {"power": 0.2}, "style": 1},
        {"id": "f2", "refine": "PARTIAL", "failed": ["power"], "short": {"power": 0.1}, "style": 1},
    ]
    path = tmp_path / "verified.json"
    path.write_text(json.dumps({"finalists": rows, "pick_note": pick_note(rows)}), "utf-8")
    base = CheckReport.model_validate_json((HOME / "check.json").read_text(encoding="utf-8"))
    good = base.model_copy(
        update={
            "checks": tuple(c.model_copy(update={"passed": True}) for c in base.checks),
            "feasible": True,
        }
    )
    parts_files._update_verified(tmp_path, "f2", good)
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["finalists"][1]["failed"] == []
    assert after["pick_note"].startswith("f2 passes every required check with its bought parts")


def test_packs_also_lie_end_to_end() -> None:
    p = next(p for p in parts("battery") if p.name.startswith("Auline 21700"))
    room = 2 * number("part_battery_box_clear_m", "module_rules")
    long, wide, high = p.size_m or (0.0, 0.0, 0.0)
    assert parts_fit.pack_boxes_m(p, 1) == [pytest.approx((long + room, wide + room, high + room))]
    three = parts_fit.pack_boxes_m(p, 3)
    assert three == [
        pytest.approx((long + room, 3 * wide + room, high + room)),
        pytest.approx((3 * long + room, wide + room, high + room)),
    ]
    assert len(parts_fit.pack_boxes_m(p, 4)) == 3


def _narrow(monkeypatch: pytest.MonkeyPatch, design: Design, width_m: float) -> None:
    """Only batteries up to width_m wide pass; a wider one is as far off as it is too wide."""

    def judge(self: object, req: Requirements) -> tuple[Design, CheckReport]:
        box = req.stock.battery_box_m if req.stock is not None else None
        margin = 0.0 if box is None else width_m - box[1]
        checks = (
            CheckResult(id="mass", margin=1.0, passed=True, detail={"component_sum_kg": 2.0}),
            CheckResult(id="stall", margin=margin, passed=margin >= 0, detail={}),
        )
        base = CheckReport.model_validate_json((HOME / "check.json").read_text(encoding="utf-8"))
        return design, base.model_copy(update={"checks": checks})

    monkeypatch.setattr(parts_fit.Fit, "_judge", judge)


def test_a_battery_too_wide_side_by_side_goes_end_to_end(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    b = load_brief(HOME / "brief.yaml")
    row = [o for o in options(design, req, req.battery_wh)["battery"] if o.fields["packs"] != 1]
    name = row[0].name
    boxes = [o.fields["battery_box_m"] for o in row if o.name == name]
    monkeypatch.setattr(parts_fit, "batteries", lambda *_: [o for o in row if o.name == name])
    _narrow(monkeypatch, design, min(x[1] for x in boxes) + 1e-6)  # type: ignore[index]
    new = choose_parts(Fit(np.zeros(3), b, req), ())[0]
    assert new.stock is not None and new.stock.battery == name
    assert new.stock.battery_box_m == min(boxes, key=lambda x: x[1])  # type: ignore[index]


def test_a_part_that_sticks_out_of_the_skin_is_not_taken(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    b = load_brief(HOME / "brief.yaml")
    _narrow(monkeypatch, design, 1.0)
    first = choose_parts(Fit(np.zeros(3), b, req), ())[0].stock
    assert first is not None and first.battery is not None

    def outside(_d: Design, r: Requirements) -> set[str]:
        return {"hatch_battery"} if r.stock and r.stock.battery == first.battery else set()

    monkeypatch.setattr(parts_fit, "sticks_out", outside)
    new = choose_parts(Fit(np.zeros(3), b, req), ())[0].stock
    assert new is not None and new.battery != first.battery


def test_without_a_passing_battery_refine_sizes_the_drone_for_the_closest(
    monkeypatch: pytest.MonkeyPatch, design: Design, req: Requirements
) -> None:
    b, asked = load_brief(HOME / "brief.yaml"), []
    _narrow(monkeypatch, design, 0.001)

    def refine(genome: np.ndarray, _b: Brief, r: Requirements, **_: object) -> dict[str, object]:
        asked.append(r.stock)
        if len(asked) == 1:
            return {"status": "CANNOT REPAIR"}
        _narrow(monkeypatch, design, 1.0)  # the drone it made has room
        body = r.model_dump(mode="json")
        return {"status": "REPAIRED", "genome": list(genome + 1.0), "requirements": body}

    monkeypatch.setattr("aeroforge.refine_cli.refine_finalist", refine)
    kept = parts_refit.buy(np.zeros(3), b, req, ())
    assert kept.row is None and kept.req.stock.battery is None and "closest: " in kept.note
    few = parts_fit._first(options(design, req, req.battery_wh)["battery"])
    closest = min(few, key=lambda o: o.fields["battery_box_m"][1])  # type: ignore[index]
    assert asked[0].battery == closest.name and asked[0].motor is None
    got = parts_refit.buy(np.zeros(3), b, req, ())
    assert got.row is not None and got.genome.tolist() == [1.0] * 3
    assert got.req.stock.battery == closest.name and got.req.stock.motor is not None
    assert got.req.stock.battery_box_m == closest.fields["battery_box_m"]


def test_refine_never_resizes_a_real_battery(req: Requirements) -> None:
    genome = reference_genome("twin_engine")
    pack = options(load_design(HOME / "design.yaml"), req, req.battery_wh)["battery"][0]
    names = {a.name for a in tier1_axes(genome, req, None)}
    fixed = {a.name for a in tier1_axes(genome, with_parts(req, 1.0, {"battery": pack}), None)}
    assert names - fixed == {"battery_wh"}
