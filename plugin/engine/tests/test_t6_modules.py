"""T6 part A: a finished drone comes apart into modules. Cuts stay clear of flaps, servos, pods and
hatches, every CAD part is in one module, every joint holds, and nothing changes when it is off."""

from pathlib import Path

import numpy as np
import pytest
import yaml

from aeroforge.docked import TipLoad
from aeroforge.genome import decode
from aeroforge.hardpoints import hardpoints
from aeroforge.internals import servo_trays
from aeroforge.joints import Load, Sized, team_sizes, tube_margin, tubes, wing_load, with_size
from aeroforge.mass import mass_items, total_mass_kg
from aeroforge.mass_report import part_masses_kg
from aeroforge.mini_file import read_mini, with_mini
from aeroforge.models import Adjust, Brief, Design, Requirements, instance_names
from aeroforge.modules import Plan, cad_parts, give_sizes, plan, rows_of, section, write_modules
from aeroforge.physics_cli import load_design
from aeroforge.prepare import build
from aeroforge.reference import reference_genome, reference_names
from aeroforge.split import blocked, centre_body, module_kg, rule, split
from aeroforge.wishes import misses, propeller_count, told, wish_rank

HOME = Path(__file__).parent / "fixtures" / "docked" / "two"


def _req() -> Requirements:
    text = (HOME / "requirements.json").read_text(encoding="utf-8")
    return Requirements.model_validate_json(text)


@pytest.fixture(scope="module")
def drones() -> dict[str, Design]:
    """Every reference layout, and two real designs."""
    req, mini = _req(), read_mini(HOME)
    assert mini is not None
    out = {n: decode(reference_genome(n), req) for n in reference_names()}
    return out | {"carrier": load_design(HOME / "design.yaml"), "mini": mini.design}


@pytest.fixture(scope="module")
def team() -> list[Plan]:
    """The real carrier with its two minis, and the mini, with one set of joint sizes."""
    req = with_mini(HOME, _req()).model_copy(update={"modules": "on"})
    mini = req.carries
    assert mini is not None
    small = req.model_copy(
        update={"carries": None, "finished_kg": mini.mass_kg, "battery_wh": mini.battery_wh}
    )
    plans = [
        plan("carrier", load_design(HOME / "design.yaml"), req, 0.2),
        plan("mini", mini.design, small, 0.1),
    ]
    give_sizes(plans)
    return plans


def test_the_pieces_of_every_part_add_up_and_belong_to_one_module(
    drones: dict[str, Design],
) -> None:
    for name, d in drones.items():
        sp, pieces = split(d), {}
        for m in sp.modules:
            for p in m.pieces:
                pieces.setdefault(p.part, []).append((p.start, p.end))
        whole = [n for x in (*d.surfaces, *d.bodies, *d.propulsors) for n in _names(x)]
        assert sorted(pieces) == sorted(whole), name
        for part, shares in pieces.items():
            ends = [e for s in sorted(shares) for e in s]
            assert (ends[0], ends[-1]) == (0.0, 1.0), (name, part)
            assert ends[1:-1:2] == ends[2:-1:2], (name, part)  # no gap and no overlap
        inside = cad_parts(d, sp, hardpoints(d, "belly"))
        items = [n for i in hardpoints(d, "belly") for n in instance_names(i.name, i.mirrored)]
        held = [p.split(" [")[0] for ps in inside.values() for p in ps]
        for item in items:
            times = held.count(item)
            assert times == 1 or (item.startswith("spar_") and times >= 1), (name, item, times)


def _names(x: object) -> tuple[str, ...]:
    return instance_names(x.name, x.mirrored)  # type: ignore[attr-defined]


def test_no_cut_crosses_a_flap_a_servo_a_pod_or_a_hatch(drones: dict[str, Design]) -> None:
    for name, d in drones.items():
        trays, by_name = servo_trays(d), {s.name: s for s in d.surfaces}
        body = d.bodies[0]
        for m, j in split(d).joints:
            if j.surface is not None:
                for lo, hi in blocked(d, by_name[j.surface], trays):
                    assert not lo < j.station < hi, (name, m.name)
            elif m.name == "tail" and any(p.part == body.name for p in m.pieces):
                x = j.at_m[0]
                spans = [(b.centre_m[0], b.size_m[0]) for b in d.boxes]
                spans += [
                    (t.centre_m[0], t.size_m[0]) for t in trays.values() if body.name in t.within
                ]
                assert all(abs(x - c) > size / 2 for c, size in spans), name


def test_a_long_wing_is_two_modules_or_says_why(drones: dict[str, Design]) -> None:
    from aeroforge.split import span_m

    for name, d in drones.items():
        sp = split(d)
        for m in sp.modules:
            for p in m.pieces if m.kind == "wing" else ():
                s = next(s for s in d.surfaces if p.part.startswith(s.name))
                if "inner" in m.name or "outer" in m.name:
                    assert (p.end - p.start) * span_m(s) >= rule("module_piece_min_m") - 1e-9
                elif (p.end - p.start) * span_m(s) > rule("module_wing_max_m"):
                    assert any("one module a side" in n for n in sp.notes), (name, m.name)
    assert {"wing left, inner", "wing left, outer"} <= {
        m.name for m in split(drones["conventional"]).modules
    }


def test_the_joints_and_boards_are_in_the_weight_from_the_start() -> None:
    d, req = decode(reference_genome("conventional"), _req()), _req()
    on = req.model_copy(update={"modules": "on"})
    sp, kg = split(d), module_kg(d)[0]
    assert kg == pytest.approx(0.025 * len(sp.joints) + 0.010 * len(sp.modules))
    more = total_mass_kg(mass_items(d, on, 0.2)) - total_mass_kg(mass_items(d, req, 0.2))
    assert more == pytest.approx(kg)
    assert part_masses_kg(d, on, 0.2)["module_joints"] == pytest.approx(kg)


def test_off_is_off(tmp_path: Path) -> None:
    b = Brief(
        payload_mass_kg=0.2,
        payload_box_m=(0.05, 0.05, 0.04),
        span_max_m=1.6,
        cruise_speed_ms=15,
        endurance_min=40,
        launch="hand",
    )
    assert not {"modules", "real_parts"} & set(b.model_dump())
    assert not {"modules", "stock"} & set(_req().model_dump())
    assert section(tmp_path, load_design(HOME / "design.yaml"), _req(), b) == ""
    assert list(tmp_path.iterdir()) == []


def test_the_load_at_a_cut_is_that_of_an_elliptic_wing() -> None:
    """At the root the closed form of the spar check, along the wing the integral."""
    side, span = 40.0, 0.9
    assert wing_load(side, span, 0.0, None).bend_nm == pytest.approx(side * 4 * span / 3 / np.pi)
    y = np.linspace(0.0, span, 200_001)
    lift = 4 * side / np.pi / span * np.sqrt(1 - (y / span) ** 2)
    for at in (0.1, 0.5, 0.8):
        out = y >= at * span
        got = wing_load(side, span, at, None)
        assert got.shear_n == pytest.approx(np.trapezoid(lift[out], y[out]), rel=1e-3)
        arm = y[out] - at * span
        assert got.bend_nm == pytest.approx(np.trapezoid(lift[out] * arm, y[out]), rel=1e-3)
    tip = wing_load(side, span, 0.5, TipLoad(10.0, 0.1, 1.0))
    plain = wing_load(side, span, 0.5, None)
    assert tip.bend_nm - plain.bend_nm == pytest.approx(10.0 * (0.45 + 0.1))
    assert wing_load(side, span, 1.0, None).bend_nm == pytest.approx(0.0, abs=1e-9)


def test_every_joint_of_a_team_holds_with_three_sizes(team: list[Plan]) -> None:
    joints = [j for p in team for j in p.joints]
    assert len({j.od_m for j in joints}) <= rule("module_joint_sizes")
    for j in joints:
        tube = dict(tubes())[j.od_m]
        assert tube_margin(j.load, j.od_m, tube) >= 0.0, j.module
        assert j.od_m <= j.most_od_m, j.module
        assert j.margin >= 0.0
    wing = next(j for j in team[0].joints if j.module == "wing left")
    assert "docked" in wing.load.case


def test_a_team_never_uses_a_fourth_size() -> None:
    def joint(bend: float, most: float = 1.0) -> Sized:
        load = Load(1.0, bend, "")
        need = next(od for od, i in tubes() if tube_margin(load, od, i) >= 0.0)
        return Sized("m", "body", (0.0, 0.0, 0.0), "mount", load, need, most, (), ("", 0))

    row = [joint(b) for b in (0.1, 1.0, 3.0, 9.0, 30.0)]
    assert len({j.need_od_m for j in row}) > 3
    sizes = team_sizes(row)
    assert len(sizes) == 3
    assert all(with_size(j, sizes).margin >= 0.0 for j in row)
    tight = joint(0.1, most=0.0031)  # only the smallest tube fits in this wing
    sizes = team_sizes([*row, tight])
    assert with_size(tight, sizes).margin >= 0.0


def test_the_modules_weigh_what_the_drone_weighs(team: list[Plan]) -> None:
    from aeroforge.missing_mass import flown_items

    req = with_mini(HOME, _req()).model_copy(update={"modules": "on"})
    whole = total_mass_kg(flown_items(load_design(HOME / "design.yaml"), req, 0.2))
    assert sum(team[0].kg.values()) == pytest.approx(whole)
    assert min(team[0].kg.values()) > 0.0
    assert team[0].kg["wing left"] == pytest.approx(team[0].kg["wing right"])


def test_modules_yaml_holds_what_the_joints_need(team: list[Plan], tmp_path: Path) -> None:
    path = tmp_path / "modules.yaml"
    write_modules(path, team, (0.004, 0.012))
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data["drones"]) == {"carrier", "mini"}
    rows = data["drones"]["carrier"]["modules"]
    assert [r["module"] for r in rows] == [r["module"] for r in rows_of(team[0])]
    for row in rows:
        assert row["module"] == "body" or row["joints"]
        for j in row["joints"]:
            assert len(j["position_m"]) == 3
            assert j["shear_n"] > 0 and j["bending_nm"] >= 0 and j["tube_od_mm"] > 0
            assert j["contacts"] and j["magnets"]["number"] > 0
    power = {r["module"] for r in rows for j in r["joints"] if len(j["contacts"]) > 1}
    assert power == {"battery", "motor pod left", "motor pod right"}


def test_a_pod_may_hang_on_a_wing_that_is_small_enough_to_come_off_whole(
    drones: dict[str, Design],
) -> None:
    """A front wing much smaller than the rear one is no `wing` of the split; one random design in
    600 is like this, and it stopped a whole search."""
    tried = 0
    for name, d in drones.items():
        behind = [s for s in d.surfaces[1:] if s.mirrored and s.host == d.bodies[0].name]
        if not any(b.mirrored for b in d.bodies) or not behind:
            continue
        small = d.surfaces[0].model_copy(update={"area_m2": 0.1 * behind[0].area_m2})
        odd = d.model_copy(update={"surfaces": (small, *d.surfaces[1:])})
        parts = [p.part for m in split(odd).modules for p in m.pieces]
        pods = [n for b in d.bodies if b.mirrored for n in instance_names(b.name, True)]
        assert set(pods) <= set(parts), name
        tried += 1
    assert tried


@pytest.mark.parametrize("name", ["wing_only", "pods_only"])
def test_a_drone_without_a_body_comes_apart_too(name: str) -> None:
    home = Path(__file__).parent / "fixtures" / "no_body"
    d = load_design(home / f"{name}.yaml")
    text = (home / "requirements.json").read_text(encoding="utf-8")
    assert centre_body(d) is None
    s = split(d)
    share: dict[str, float] = {}
    for m in s.modules:
        for p in m.pieces:
            share[p.part] = share.get(p.part, 0.0) + p.end - p.start
    assert all(v == pytest.approx(1.0) for v in share.values())
    parts = [x for g in (d.surfaces, d.bodies, d.propulsors) for x in g]
    assert set(share) == {n for x in parts for n in instance_names(x.name, x.mirrored)}
    assert sum(m.kind == "wing" for m in s.modules) >= 2  # the pods are not taken for the body
    kg = plan("x", d, Requirements.model_validate_json(text), 0.2).kg
    assert set(kg) == {m.name for m in s.modules} and min(kg.values()) > 0


def test_a_flap_starts_outside_the_cut_so_the_wing_comes_off() -> None:
    """Only on a drone made in modules: the others keep the flap over the full span."""
    req, stays = _req(), []
    on = req.model_copy(update={"modules": "on"})
    for name in reference_names():
        whole = build(reference_genome(name), req, Adjust(), 0.2)
        free = build(reference_genome(name), on, Adjust(), 0.2)
        stays += split(whole).fixed
        assert split(free).fixed == (), name
        for a, b in zip(whole.surfaces, free.surfaces, strict=True):
            if a.control is None or b.control is None:
                assert a == b
                continue
            assert a.control.span_start_frac <= b.control.span_start_frac < 0.5, name
            assert a.control.span_end_frac == b.control.span_end_frac
    assert stays  # what the user saw: "no free place to cut it"


def test_a_design_whose_wing_stays_on_ranks_lower_and_says_so() -> None:
    designs = (build(reference_genome(n), _req(), Adjust(), 0.2) for n in reference_names())
    whole = next(d for d in designs if split(d).fixed == ("wing",))  # flap from inside the body
    has = propeller_count(whole)
    assert misses(whole, None) == {}  # nobody asked for modules
    lacks = misses(whole, has, modules=True)
    assert list(lacks) == ["wings"]
    fixed, free = {"id": "f0", "failed": [], "misses": lacks}, {"id": "f1", "failed": []}
    one_prop = {"id": "f2", "failed": [], "misses": misses(whole, has + 1)}
    assert sorted([one_prop, fixed, free], key=wish_rank) == [free, fixed, one_prop]
    said = told(fixed, [fixed, free])
    assert said == "It keeps the wing on the body: no free place to cut."
