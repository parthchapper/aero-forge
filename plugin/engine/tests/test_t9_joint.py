"""T9: the wingtip joint as real parts that fit: the pin goes into the funnel and the second pin
into its hole at the angle the mini is held at, nothing leaves the skin, a joint that would is
refused, and its weight counts. And the rule for the propeller shaft that came with it."""

import json
from pathlib import Path

import cadquery as cq
import numpy as np
import pytest
import test_t1_page

from aeroforge.constants import number
from aeroforge.dock_joint import (
    _heaviest_kg,
    carrier_joint,
    joint_of,
    joints_weigh_kg,
    mini_joint,
    own_margins,
)
from aeroforge.dock_joint_geom import (
    held_angle_deg,
    joint_solids,
    placed,
    solid_of,
    sticking_out,
    with_joints,
)
from aeroforge.docked import FLIP, main_wing, tip_spar_m
from aeroforge.fitcheck import shaft_length_margin
from aeroforge.geom import surface_solid
from aeroforge.internals import surface_items
from aeroforge.internals_geom import internal_parts
from aeroforge.joint_shapes import rule
from aeroforge.mass import mass_items
from aeroforge.mesh import solid_volume_m3, tessellate, write_glb
from aeroforge.mini_file import with_mini
from aeroforge.models import Design, Requirements
from aeroforge.modules import plan
from aeroforge.physics_cli import load_design
from aeroforge.pod_fit import pod_y_bounds, prop_diameter
from aeroforge.split import split
from aeroforge.team_mesh import shapes
from aeroforge.team_page import page_data, page_html, place
from aeroforge.team_report import Fact

HOME = Path(__file__).parent / "fixtures" / "docked" / "two"
MINI_KG = 0.04
ANGLES = (-3.0, 0.0, 3.0)
AIR_CARRIER = {"funnel", "hole", "latch", "bolt", "winch", "line", "cone"}
AIR_MINI = {"pin", "second", "fork", "pocket"}


@pytest.fixture(scope="module")
def req() -> Requirements:
    text = (HOME / "requirements.json").read_text(encoding="utf-8")
    return with_mini(HOME, Requirements.model_validate_json(text))


@pytest.fixture(scope="module")
def carrier() -> Design:
    return load_design(HOME / "design.yaml")


@pytest.fixture(scope="module")
def mini(req: Requirements) -> Design:
    assert req.carries is not None
    return req.carries.design


def _alone(req: Requirements, kg: float = MINI_KG) -> Requirements:
    """What a mini's own requirements say of its joints."""
    return req.model_copy(update={"carries": None, "dock_kg": kg})


def _thinner(d: Design, share: float) -> Design:
    name = main_wing(d).name
    wings = [s.model_copy(update={"tc": s.tc * share}) if s.name == name else s for s in d.surfaces]
    return d.model_copy(update={"surfaces": tuple(wings)})


def _shared_mm3(a: cq.Shape, b: cq.Shape) -> float:
    try:
        return a.intersect(b).Volume() * 1e9
    except ValueError:  # nothing in common
        return 0.0


@pytest.mark.parametrize("angle", ANGLES)
def test_the_pins_go_into_the_funnel_and_the_hole(
    carrier: Design, mini: Design, angle: float
) -> None:
    """Solid against solid, docked: no part of one drone is where a part of the other is, and both
    pins are really inside."""
    theirs = joint_solids(carrier_joint(carrier, mini, angle, True))
    ours = {
        n: placed(s, np.zeros(3), np.radians(angle), flip=True)
        for n, s in joint_solids(mini_joint(mini, True)).items()
    }
    for a, one in ours.items():
        for b, other in theirs.items():
            if b in ("joint_cone", "joint_line"):
                continue  # docked, they are in the mini's pocket
            assert _shared_mm3(one, other) < 0.01, (a, b)
    pin, second = (ours[f"joint_{n}"].BoundingBox() for n in ("pin", "second"))
    funnel, hole = (theirs[f"joint_{n}"].BoundingBox() for n in ("funnel", "hole"))
    assert pin.ymin == pytest.approx(-number("dock_pin_m"), abs=1e-4) and funnel.ymin < pin.ymin
    assert hole.ymin < second.ymin < hole.ymin + 0.003
    assert hole.xmin < second.xmin and second.xmax < hole.xmax
    assert hole.zmin < second.zmin and second.zmax < hole.zmax


def test_the_bolt_locks_the_pin(carrier: Design, mini: Design) -> None:
    """Closed, the bolt is in the groove: the pin can move less than 1 mm out before it stops."""
    j = carrier_joint(carrier, mini, 0.0, True)
    bolt = joint_solids(j)["joint_bolt"]
    pin = placed(joint_solids(mini_joint(mini, True))["joint_pin"], np.zeros(3), flip=True)
    assert _shared_mm3(pin.translate(cq.Vector(0, 0.001, 0)), bolt) > 0.1
    back = cq.Vector(float(j.sizes["bolt_way"]) * float(j.sizes["bolt"]), 0, 0)
    for y in (0.001, 0.01, 0.03):  # open, it is out of the way
        assert _shared_mm3(pin.translate(cq.Vector(0, y, 0)), bolt.translate(back)) < 0.01


def test_no_part_leaves_the_skin(carrier: Design, mini: Design, req: Requirements) -> None:
    """The check's own measure against the real wing solid."""
    for d, r in ((carrier, req), (mini, _alone(req))):
        j, wing = joint_of(d, r), main_wing(d)
        assert j is not None and min(j.margins.values()) >= 0.0
        assert sticking_out(d, r, 0.0) == []
        at, skin = tip_spar_m(wing), surface_solid(wing)
        # inboard of the wingtip's own face, which leans with the wing
        inner = cq.Solid.makeBox(2, 1, 1, cq.Vector(at[0] - 1, at[1] - 1.002, at[2] - 0.5))
        for name, solid in joint_solids(j).items():
            out = placed(solid, at).cut(skin)
            left = _shared_mm3(out, inner) if out.Solids() else 0.0
            assert left < 0.05, name


def test_the_openings_do_not_break_through_the_skin(
    carrier: Design, mini: Design, req: Requirements
) -> None:
    """Cut out of the wing, they leave its top and bottom whole."""
    for d, r in ((carrier, req), (mini, _alone(req))):
        j = joint_of(d, r)
        assert j is not None
        at, skin = tip_spar_m(main_wing(d)), surface_solid(main_wing(d))
        inner = cq.Solid.makeBox(2, 1, 1, cq.Vector(at[0] - 1, at[1] - 1.002, at[2] - 0.5))
        for s in j.open:
            out = placed(solid_of(s), at).cut(skin)
            assert not out.Solids() or _shared_mm3(out, inner) < 0.05
        slot = [s for s in j.open if s.kind == "box"]
        assert all(s.b[2] >= 2 * rule("fork_rod_r_m") for s in slot)  # the folded arms fit


def test_a_wing_too_thin_for_the_joint_is_refused(
    carrier: Design, mini: Design, req: Requirements
) -> None:
    flat = _thinner(carrier, 0.6)
    assert min(carrier_joint(flat, mini, 0.0, True).margins.values()) < 0.0
    assert "joint_funnel" in sticking_out(flat, req, 0.0)
    assert min(own_margins(mini, _alone(req)).values()) >= 0.0
    assert min(own_margins(_thinner(mini, 0.5), _alone(req)).values()) < 0.0
    assert own_margins(carrier, req) == {}  # the docking checks judge it, with its angle
    assert own_margins(carrier, req.model_copy(update={"carries": None})) == {}  # no mini yet


def test_a_swept_spar_keeps_clear_of_the_pocket_and_the_fork(mini: Design) -> None:
    """The pin points straight sideways, the spar does not: its tube may not run through them."""
    wing = main_wing(mini)
    for back in (-0.25, 0.25):
        secs = list(wing.sections)
        x, y, z = secs[-1].le_m
        secs[-1] = secs[-1].model_copy(update={"le_m": (x + back, y, z)})
        s = wing.model_copy(update={"sections": tuple(secs)})
        rest = tuple(x for x in mini.surfaces if x.name != wing.name)
        d = mini.model_copy(update={"surfaces": (s, *rest)})
        parts = joint_solids(mini_joint(d, True))
        spar = [it for it in surface_items(d) if it.name == f"spar_{wing.name}"]
        tube = internal_parts(tuple(spar))[f"spar_{wing.name}_R"]
        for name in ("joint_pocket", "joint_fork"):
            assert _shared_mm3(placed(parts[name], tip_spar_m(s)), tube) < 0.01, (name, back)


def test_the_fork_keeps_its_length_and_fits_when_folded(mini: Design) -> None:
    fork = mini_joint(mini, True).sizes["fork"]
    tall = abs(fork["arms"][0]["open"][2][2] - fork["arms"][1]["open"][2][2])  # type: ignore[index]
    assert tall == pytest.approx(number("dock_fork_m"))
    for arm in fork["arms"]:  # type: ignore[index]
        for k in (0, 1):
            folded, out = (
                np.linalg.norm(np.subtract(arm[s][k + 1], arm[s][k])) for s in ("folded", "open")
            )
            assert out <= rule("fork_tubes_max") * folded * 1.02
        assert np.allclose(arm["folded"][0], arm["open"][0])


def test_the_real_weight_counts_when_it_is_more(
    carrier: Design, mini: Design, req: Requirements
) -> None:
    def joints(d: Design, r: Requirements) -> float:
        return next(it.mass_kg for it in mass_items(d, r, 0.1) if it.name == "wingtip_joints")

    boards = 2 * number("dock_charge_board_kg")
    for d, r, extra in ((carrier, req, boards), (mini, _alone(req), 0.0)):
        j = joint_of(d, r)
        assert j is not None
        assert joints(d, r) == r.dock_kg  # these are lighter than planned
        real = 2 * j.kg + extra
        assert j.kg <= _heaviest_kg(d, r)
        if r.carries is not None:
            light = r.model_copy(update={"dock_kg": real - 0.01})
            assert joints_weigh_kg(d, light) == pytest.approx(real)
    wing = main_wing(mini)
    spar = wing.spar.model_copy(update={"od_m": 0.016, "id_m": 0.014})
    thick = wing.model_copy(update={"spar": spar})
    rest = tuple(s for s in mini.surfaces if s.name != wing.name)
    big = mini.model_copy(update={"surfaces": (thick, *rest)})
    j = joint_of(big, _alone(req))
    assert j is not None and joints(big, _alone(req)) == pytest.approx(2 * j.kg) and j.kg > 0.02


def test_the_weight_is_that_of_the_solids(carrier: Design, mini: Design) -> None:
    for j in (carrier_joint(carrier, mini, 0.0, True), mini_joint(mini, True)):
        solids = joint_solids(j)
        for p in j.parts:
            shapes_m3 = sum(-s.volume_m3() if s.cut else s.volume_m3() for s in p.shapes)
            assert 0.8 * shapes_m3 < solids[p.name].Volume() < 1.02 * shapes_m3, p.name


def test_a_plain_joint_has_no_winch_and_no_fork(
    carrier: Design, mini: Design, req: Requirements
) -> None:
    plain = _alone(req, 2 * number("dock_plain_joint_mini_kg"))
    j, big = joint_of(mini, plain), carrier_joint(carrier, mini, 0.0, False)
    assert j is not None
    assert {p.name for p in j.parts} == {"joint_pin", "joint_second"}
    names = {p.name.removeprefix("joint_") for p in big.parts}
    assert names == AIR_CARRIER - {"winch", "line", "cone"}


@pytest.fixture(scope="module")
def built(
    carrier: Design, mini: Design, req: Requirements, tmp_path_factory: pytest.TempPathFactory
) -> dict[str, dict]:
    """Main wing, spar and joints of both drones as the team page draws them."""
    out, base = {}, tmp_path_factory.mktemp("joint")
    for name, d, r in (("carrier", carrier, req), ("mini", mini, _alone(req))):
        wing = main_wing(d)
        spar = tuple(it for it in surface_items(d) if it.name == f"spar_{wing.name}")
        skin = surface_solid(wing)
        parts = {f"{wing.name}_R": skin, f"{wing.name}_L": skin.mirror("XZ")}
        whole = with_joints(d, r, 0.0, parts | internal_parts(spar))
        assert solid_volume_m3(whole[f"{wing.name}_R"]) < solid_volume_m3(
            skin
        )  # it has its openings
        write_glb(base / f"{name}.glb", tessellate(whole))
        out[name] = shapes(base / f"{name}.glb", d, True, {})
    return out


def test_the_joint_belongs_to_the_wing_modules(
    built: dict[str, dict], carrier: Design, mini: Design, req: Requirements
) -> None:
    for name, d, r, want in (
        ("carrier", carrier, req, AIR_CARRIER),
        ("mini", mini, _alone(req), AIR_MINI),
    ):
        table = plan(name, d, r, 0.1).parts
        for side in ("_L", "_R"):
            holder = split(d).holder(f"{main_wing(d).name}{side}", 1.0).name
            assert {f"joint_{n}{side}" for n in want} <= set(table[holder])
            drawn = next(m for m in built[name]["modules"] if m["name"] == holder)["parts"]
            labels = {p[2] for p in drawn if len(p) > 2}
            assert labels == want | {"spar"}
            assert {p[1] for p in drawn} == {int(side == "_L")}


def test_the_page_plays_the_docking_with_the_real_sizes(
    carrier: Design, mini: Design, req: Requirements
) -> None:
    from aeroforge.team_page_html import PAGE

    assert req.carries is not None
    at = place(carrier, req.carries, 2.0)["sizes"]
    pin = number("dock_pin_m")
    assert (at["pin"], at["gap"]) == (pin, pin + number("dock_pin_clear_m"))  # type: ignore[index]
    assert at["root"] == main_wing(mini).spar.od_m / 2  # type: ignore[index]
    json.dumps(at)
    for word in ("Catch the line", "joint close up", "see inside the wings", "Reel in", ">Play<"):
        assert word in PAGE
    assert "__DOCK__" not in PAGE


# presses Play and draws every frame until the story ends; the first frame comes "before" the page
PLAY = """<script type="module">
const steps = [], play = document.getElementById("play");
let at = performance.now() - 50, n = 0;
if (window.team) {
  team.show({kind: "docking", type: "carrier"}); play.click();
  for (; play.textContent === "Pause" && n < 3000; n++) {
    team.frame(at += 33);
    const s = document.getElementById("steptitle").textContent;
    if (steps.at(-1) !== s) steps.push(s);
  }
  for (const kind of ["docked", "away"]) team.show({kind, type: "carrier"});
}
const p = document.createElement("pre"); p.id = "result";
p.textContent = JSON.stringify({buttons: {n, steps}, seen: window.seen}); document.body.append(p);
</script>"""


@pytest.mark.skipif(test_t1_page.BROWSER is None, reason="no Chrome or Edge")
def test_play_shows_the_six_steps_without_an_error(
    built: dict[str, dict], carrier: Design, req: Requirements, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert req.carries is not None
    rows = []
    for name in ("mini", "carrier"):
        fact = Fact(name, "f00", "a job", 1, 1.0, 40.0, 50.0, 45.0, (), "")
        docks = {"docks": place(carrier, req.carries, 2.0)} if name == "carrier" else {}
        rows.append((fact, built[name] | docks))
    monkeypatch.setattr(test_t1_page, "DRIVE", PLAY)
    got = test_t1_page._open(page_html(page_data(HOME, "Team", "", rows)))
    assert got["seen"] == []
    names = ["Fly together", "Line out", "Catch the line", "Hook on", "Reel in", "Lock"]
    assert got["buttons"]["steps"] == [f"{k}. {s}" for k, s in enumerate(names, 1)]


def test_docked_html_has_the_joint_in_its_place(
    carrier: Design, mini: Design, req: Requirements
) -> None:
    from aeroforge.dock_joint_mesh import docked_joints
    from aeroforge.docked import BOTH, docked_design

    assert req.carries is not None
    whole = docked_design(carrier, mini, BOTH, 2.0)
    parts = docked_joints(whole, carrier, req.carries, 2.0)
    joint = tip_spar_m(main_wing(carrier))
    for side in (np.ones(3), FLIP):
        near = [n for n, (v, _) in parts if np.linalg.norm(v - joint * side, axis=1).min() < 0.06]
        assert near.count("pin") == near.count("funnel") == near.count("cone") == 1
        assert near.count("spar") == 2
    assert [n for n, _ in parts].count("pin") == 4  # both wingtips of both minis


def test_the_hole_follows_the_angle_of_the_finished_design(tmp_path: Path) -> None:
    path = tmp_path / "check.json"
    assert held_angle_deg(path) == 0.0
    path.write_text(json.dumps({"checks": [{"id": "dock_joint", "detail": {"angle_deg": 2.5}}]}))
    assert held_angle_deg(path) == 2.5


# --- the propeller shaft ---------------------------------------------------------------------


def test_a_shaft_longer_than_half_the_propeller_is_refused(carrier: Design) -> None:
    assert shaft_length_margin(carrier) >= 0.0
    p = carrier.propulsors[0]
    host = next(b for b in carrier.bodies if b.name == p.host)
    way = 1.0 if p.pusher else -1.0
    end = host.nose_m[0] + (host.length_m if p.pusher else 0.0)
    for share, good in ((0.49, True), (0.51, False)):
        hub = (end + way * share * p.diameter_m, *p.hub_m[1:])
        moved = p.model_copy(update={"hub_m": hub})
        d = carrier.model_copy(update={"propulsors": (moved, *carrier.propulsors[1:])})
        assert (shaft_length_margin(d) >= 0.0) == good


def test_a_propeller_on_a_pod_clears_the_body(carrier: Design, req: Requirements) -> None:
    """So its hub need not slide ahead of the body on a long shaft."""
    half = 0.09
    low, _ = pod_y_bounds({"pod_length_frac": 0.2}, carrier.family, req, half, "twin_pods")
    assert low - prop_diameter(req, 2) / 2 >= half + number("prop_clearance_m")


def test_a_left_spar_whose_mirror_image_is_refused_is_made_on_its_own_side(
    mini: Design, monkeypatch: pytest.MonkeyPatch
) -> None:
    """4 of 57 finalists could not be built in full: OCC called the mirrored tube invalid."""
    spar = tuple(it for it in surface_items(mini) if it.name == f"spar_{main_wing(mini).name}")
    good = internal_parts(spar)
    broken = cq.Solid.makeBox(1, 1, 1).Faces()[0]  # no solid at all
    monkeypatch.setattr(cq.Solid, "mirror", lambda *_: broken)
    left = internal_parts(spar)[f"{spar[0].name}_L"]
    assert left.Volume() == pytest.approx(good[f"{spar[0].name}_L"].Volume(), rel=1e-6)
    assert left.BoundingBox().ymax <= 1e-3
