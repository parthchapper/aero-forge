"""T7: the report and the 3D page of a whole team. Every type at one scale with the right number of
copies, light enough, cut where the modules come apart, and honest at the top."""

import base64
import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from aeroforge.docked import BOTH, docked_design, main_wing
from aeroforge.errors import SpecError
from aeroforge.geom import build_parts, exact_volumes_m3
from aeroforge.mesh import read_glb, tessellate, write_glb
from aeroforge.mini_file import with_mini
from aeroforge.models import Design, Requirements
from aeroforge.physics_cli import load_design
from aeroforge.shapes import component_points
from aeroforge.split import split
from aeroforge.team import load_team
from aeroforge.team_mesh import coarser, light, rule, shapes
from aeroforge.team_page import page_data, page_html, place, write_team_page
from aeroforge.team_report import Fact, banner_lines, timeline, write_report
from aeroforge.team_size import Flyer, Size

HOME = Path(__file__).parent / "fixtures" / "docked" / "two"
TEAMS = Path(__file__).parent / "fixtures" / "teams"
ANGLE = 3.0


def _fact(name: str, copies: int = 1, banner: str = "") -> Fact:
    return Fact(name, "f01", "a job", copies, 1.2, 40.0, 50.0, 45.0, (), banner)


@pytest.fixture(scope="module")
def req() -> Requirements:
    text = (HOME / "requirements.json").read_text(encoding="utf-8")
    return with_mini(HOME, Requirements.model_validate_json(text))


@pytest.fixture(scope="module")
def designs(req: Requirements) -> dict[str, Design]:
    assert req.carries is not None
    return {"mini": req.carries.design, "carrier": load_design(HOME / "design.yaml")}


@pytest.fixture(scope="module")
def glbs(designs: dict[str, Design], tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """The full 3D file of both real designs."""
    base, out = tmp_path_factory.mktemp("glb"), {}
    for name, d in designs.items():
        out[name] = base / f"{name}.glb"
        write_glb(out[name], tessellate(build_parts(d), exact_volumes_m3(d)))
    return out


@pytest.fixture(scope="module")
def drawn(designs: dict[str, Design], glbs: dict[str, Path], req: Requirements) -> dict[str, dict]:
    out = {n: shapes(glbs[n], d, True, {}) for n, d in designs.items()}
    assert req.carries is not None
    out["carrier"]["docks"] = place(designs["carrier"], req.carries, ANGLE)
    return out


def _points(shape: dict, module: dict) -> np.ndarray:
    """The points of a module as the page draws them [m]."""
    out = []
    for k, mirrored in module["parts"]:
        raw = np.frombuffer(base64.b64decode(shape["meshes"][k]["p"]), "<i2").reshape(-1, 3)
        v = raw * shape["step"] + shape["centre"]
        out.append(v * [1.0, -1.0 if mirrored else 1.0, 1.0])
    return np.vstack(out) if out else np.empty((0, 3))


def _whole(shape: dict) -> np.ndarray:
    return np.vstack([_points(shape, m) for m in shape["modules"]])


def test_every_type_is_drawn_in_metres(designs: dict[str, Design], drawn: dict[str, dict]) -> None:
    """One scale: what the page draws is as large as the design file says, for both types."""
    for name, d in designs.items():
        wings = {s.name for s in d.surfaces}
        want = np.vstack(
            [
                v
                for k, v in component_points(d, include_props=False).items()
                if k.removesuffix("_L").removesuffix("_R") in wings
            ]
        )
        got = _whole(drawn[name])
        assert np.ptp(got[:, 1]) == pytest.approx(np.ptp(want[:, 1]), rel=0.02), name
        assert np.ptp(got[:, 1]) == pytest.approx(
            drawn[name]["high"][1] - drawn[name]["low"][1], rel=0.01
        )


def test_the_modules_meet_at_their_cuts_and_nothing_is_lost(
    designs: dict[str, Design], glbs: dict[str, Path], drawn: dict[str, dict]
) -> None:
    for name, d in designs.items():
        shape = drawn[name]
        full = np.vstack([m.vertices for m in read_glb(glbs[name])])
        got = _whole(shape)
        assert np.allclose(got.min(axis=0), full.min(axis=0), atol=0.004), name
        assert np.allclose(got.max(axis=0), full.max(axis=0), atol=0.004), name
        by = {m["name"]: _points(shape, m) for m in shape["modules"]}
        assert list(by) == [m.name for m in split(d).modules]
        cut = next(j for m, j in split(d).joints if m.name == "wing right").at_m[1]
        assert by["wing right"][:, 1].min() == pytest.approx(cut, abs=0.003)
        assert by["wing left"][:, 1].max() == pytest.approx(-cut, abs=0.003)
        away = {m["name"]: m["away"] for m in shape["modules"]}
        assert away["body"] == [0.0, 0.0, 0.0]
        assert away["wing right"][1] > 0.1 and away["wing left"][1] < -0.1
        assert away["tail"][0] > 0.1


def test_a_drone_that_does_not_come_apart_is_one_piece(
    designs: dict[str, Design], glbs: dict[str, Path]
) -> None:
    shape = shapes(glbs["mini"], designs["mini"], False, {})
    assert [m["name"] for m in shape["modules"]] == ["body"]
    assert np.ptp(_whole(shape)[:, 1]) == pytest.approx(
        shape["high"][1] - shape["low"][1], rel=0.01
    )


def test_coarser_keeps_to_the_number_of_triangles() -> None:
    n = 60
    x, y = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n))
    v = np.stack([x.ravel(), y.ravel(), np.zeros(n * n)], axis=1)
    a = np.arange(n * n).reshape(n, n)
    q = [a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]]
    f = np.vstack([np.stack([q[0], q[1], q[2]], -1), np.stack([q[0], q[2], q[3]], -1)])
    f = f.reshape(-1, 3)
    points, faces = light({"sheet": (v, f)}, 1500)["sheet"]
    assert 200 < len(faces) <= 1500
    assert faces.max() == len(points) - 1
    corners = points[faces]
    area = np.linalg.norm(
        np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1
    )
    assert area.sum() / 2 == pytest.approx(1.0, abs=0.08)
    same, kept = coarser(v, f, 1e-6)
    assert len(kept) == len(f) and len(same) == len(v)


def test_a_docked_mini_stands_where_the_docked_aircraft_has_it(
    designs: dict[str, Design], drawn: dict[str, dict], req: Requirements
) -> None:
    """The page's turn and shift of the mini against the docked aircraft of the checks."""
    at, c = drawn["carrier"]["docks"], req.carries
    assert c is not None and at["sides"] == [1, -1] and at["mini"] == c.name
    v = _whole(drawn["mini"]) + at["by"] - np.array(at["joint"])
    cos, sin = np.cos(at["angle"]), np.sin(at["angle"])
    x, z = v[:, 0] * cos + v[:, 2] * sin, -v[:, 0] * sin + v[:, 2] * cos
    got = np.stack([x, v[:, 1], z], axis=1) + at["joint"]
    whole = docked_design(designs["carrier"], c.design, BOTH, ANGLE)
    points = component_points(whole, include_props=False)
    want = np.vstack([p for k, p in points.items() if k.startswith("mini_") and p[:, 1].min() > 0])
    assert np.allclose(got.max(axis=0)[1], want.max(axis=0)[1], atol=0.005)
    assert got.min(axis=0)[1] == pytest.approx(want.min(axis=0)[1], abs=0.005)
    tip = main_wing(designs["carrier"]).sections[main_wing(designs["carrier"]).n_structural - 1]
    assert got[:, 1].min() == pytest.approx(tip.le_m[1], abs=0.03)
    front = got[got[:, 0] < got[:, 0].min() + 0.02][:, 2].mean()
    level = v[v[:, 0] < v[:, 0].min() + 0.02][:, 2].mean() + at["joint"][2]
    assert front > level  # held nose up
    assert at["way"][-1] == [0.0, 0.0] and at["way"][0][1] > 0.2


def test_the_page_has_every_type_and_copy_and_stays_light(
    drawn: dict[str, dict], tmp_path: Path
) -> None:
    rows = [(_fact("mini", 2), drawn["mini"]), (_fact("carrier"), drawn["carrier"])]
    rows += [(_fact(f"more{k}", 10), drawn["mini"]) for k in range(4)]
    (tmp_path / "mini").mkdir()
    (tmp_path / "mini" / "viewer.html").write_text("page", encoding="utf-8")
    path = write_team_page(tmp_path, page_data(tmp_path, "Six </script> types", "note", rows))
    text = path.read_text(encoding="utf-8")
    assert len(text) < rule("team_page_max_mb") * 1e6
    held = re.search(r'<script id="data" type="application/json">(.*?)</script>', text, re.S)
    assert held is not None
    data = json.loads(held.group(1))
    assert data["title"] == "Six </script> types"
    copies = {t["name"]: t["copies"] for t in data["types"]}
    assert copies == {"mini": 2, "carrier": 1} | {f"more{k}": 10 for k in range(4)}
    assert all(len(json.dumps(t)) < rule("team_type_max_mb") * 1e6 for t in data["types"])
    assert data["types"][0]["links"] == [["mini/viewer.html", "3D viewer"]]
    assert data["types"][1]["links"] == []  # no page, no link
    assert not re.search(r"__[A-Z]+__", text)
    assert (tmp_path / "mini" / "viewer.html").read_text(encoding="utf-8") == "page"


def test_a_carrier_without_its_mini_has_no_docking_view(drawn: dict[str, dict]) -> None:
    data = page_data(Path(), "t", "n", [(_fact("carrier"), drawn["carrier"])])
    assert "docks" not in data["types"][0] and "docks" in drawn["carrier"]


def test_a_page_that_is_too_large_is_refused(
    drawn: dict[str, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    from aeroforge import team_page

    data = page_data(Path(), "t", "n", [(_fact("mini"), drawn["mini"])])
    monkeypatch.setattr(team_page, "rule", lambda key: 0.1)
    with pytest.raises(SpecError, match="mini"):
        page_html(data)


def test_a_looks_only_type_is_at_the_top_of_the_report(tmp_path: Path) -> None:
    team = load_team(TEAMS / "two_types" / "team.yaml")
    names = list(team.types)
    sizes = {n: Size(2, 2, 1, "because", "all of it") for n in names}
    facts = [_fact(names[0], 2, "LOOKS-ONLY: stall"), _fact(names[1], 2)]
    text = write_report(tmp_path, team, sizes, {}, facts).read_text(encoding="utf-8")
    assert banner_lines(facts) == [f"**{names[0]}: LOOKS-ONLY: stall**"]
    order = [text.index(x) for x in ("LOOKS-ONLY", "| type | job", "## How many", "## Limits")]
    assert order == sorted(order)
    assert "flight-tested" in text and "no permission to fly" in text
    for gone in ("## Modules", "## Timeline", "with its minis", "Docking in the air"):
        assert gone not in text  # a section appears only when its results exist


def test_the_page_starts_with_what_the_minis_are_for(
    drawn: dict[str, dict], tmp_path: Path
) -> None:
    note = "The patrol needs only the carrier. The minis take the close photos."
    page = page_html(page_data(tmp_path, "a patrol", note, [(_fact("carrier"), drawn["carrier"])]))
    assert note in page


def test_the_timeline_of_a_carrier_with_minis(req: Requirements) -> None:
    team = load_team(TEAMS / "two_minis" / "team.yaml")
    assert req.carries is not None
    size = Size(1, 1, 1, "", "")
    alone = req.model_copy(update={"carries": None})
    reqs = {"carrier": req, "mini": alone}
    flyers = {"carrier": Flyer(18.0, 60.0), "mini": Flyer(18.0, 20.0)}
    rows = timeline(team, {"carrier": size, "mini": replace(size, copies=2)}, flyers, reqs)
    minutes = [int(r.split("|")[1]) for r in rows[2:] if r.startswith("|")]
    assert minutes == sorted(minutes) and minutes[0] == 0
    text = "\n".join(rows)
    for told in ("takes off with its minis on", "can leave for a job", "battery is changed"):
        assert told in text
    three = timeline(team, {"carrier": replace(size, copies=3), "mini": size}, flyers, reqs)
    assert sum("takes off with" in r for r in three) == 3


@pytest.mark.parametrize("name", ["wing_only", "pods_only"])
def test_a_drone_without_a_body_is_drawn_and_taken_apart(name: str, tmp_path: Path) -> None:
    d = load_design(HOME.parents[1] / "no_body" / f"{name}.yaml")
    write_glb(tmp_path / "a.glb", tessellate(build_parts(d), exact_volumes_m3(d)))
    shape = shapes(tmp_path / "a.glb", d, True, {})
    away = {m["name"]: m["away"] for m in shape["modules"]}
    assert list(away) == [m.name for m in split(d).modules]
    assert away["body"] == [0.0, 0.0, 0.0]
    assert away["wing right, inner"][1] > 0.1 > -0.1 > away["wing left, inner"][1]
