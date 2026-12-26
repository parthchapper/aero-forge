"""The docked aircraft of a finished carrier (plan 4 T5): its own wind tunnel page (docked.html) and
docked.md with the docking checks and what an autopilot needs to know. aero-forge does not write
the docking software."""

import json
import logging
from pathlib import Path

from aeroforge.brief import load_brief
from aeroforge.constants import number
from aeroforge.dock_checks import Docking, State, docked_inputs, judged
from aeroforge.docked import main_wing, tip_spar_m
from aeroforge.models import Carries, Design, Requirements

log = logging.getLogger(__name__)
PAGE, WORDS, MODEL, AIR = "docked.html", "docked.md", "docked.glb", "docked.json"
PLACE = "docked_place.json"  # the angle a mini is held at, for the team page
MEANS = {
    "dock_shape": "the wingtips suit the joint",
    "dock_joint": "the joint fits inside the wingtip, and its funnel catches the pin",
    "dock_docked": "the whole aircraft passes the normal checks, and the battery lasts",
    "dock_lopsided": "one mini on: little aileron, no motor at its limit",
    "dock_way_out": "the mini slides off sideways without touching anything",
    "dock_stuck": "a stuck joint: it flies the whole flight and lands with the minis on",
    "dock_speed": "one speed suits both for docking",
    "dock_path": "coming in to dock: aileron to spare, propellers clear",
    "dock_bump": "both wingtips stand a bump",
    "dock_failed": "docking fails: the mini still gets home or to a landing place",
}


def _state_row(s: State) -> str:
    pull = ", ".join(f"{k} {v:.2f} N" for k, v in s.thrust_n.items())
    x, y, z = (1000 * v for v in s.cg_m)
    return (
        f"| {s.name} | {s.speed_ms:.1f} m/s | {s.mass_kg:.2f} kg | {x:.0f}, {y:.0f}, {z:.0f} mm |"
        f" {s.aileron_deg:+.1f} deg | {pull} |"
    )


def words(name: str, c: Carries, results: list, info: Docking) -> list[str]:
    """docked.md, without its title."""
    where = "one on each wingtip" if c.count == 2 else f"on the {c.side} wingtip"
    lines = [
        f"{name} holds {c.count} x {c.name} ({c.finalist}), {where}. Docked it is"
        f" {info.span_m:.2f} m wide and weighs {info.states[0].mass_kg:.2f} kg. Each mini sits"
        f" {info.angle_deg:+.1f} deg to the carrier, so that it carries its own weight.",
        *info.notes,
        "",
        "| check | result | margin | means |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {r.id} | {'PASS' if r.passed else 'FAIL'} | {r.margin:+.2f} | {MEANS[r.id]} |"
        for r in results
    ]
    lines += [
        "",
        "**For the autopilot.** Balance point from the carrier's nose line, y to the right;"
        " + aileron lowers the left wing. Level flight:",
        "",
        "| state | speed | weight | balance point (x, y, z) | aileron | thrust |",
        "|---|---|---|---|---|---|",
        *[_state_row(s) for s in info.states],
    ]
    if info.speed_ms is not None:
        fork = 100 * number("dock_fork_m") / 2
        flaps = f"outer flaps up {info.flap_deg:g} deg" if info.flap_deg else "flaps level"
        lines += [
            "",
            f"**Docking in the air** at {info.speed_ms:.1f} m/s, the carrier's {flaps}. The mini"
            f" comes in from the side, {100 * number('dock_path_behind_m'):.0f} cm behind its"
            f" place, from {100 * number('dock_path_start_m'):.0f} cm out, until its fork hooks the"
            f" line. It has to hold its height to {fork:.0f} cm. The winch then pulls with"
            f" {number('dock_winch_n'):g} N at most and guides the pin into the funnel.",
        ]
    return [*lines, "", "Sizes and weights of the joint, and the limits above, are assumed."]


def angle_of(folder: Path) -> float:
    """The angle a finished carrier holds its minis at [deg]; 0 when its docked page failed."""
    path = folder / PLACE
    return (
        float(json.loads(path.read_text(encoding="utf-8"))["angle_deg"]) if path.is_file() else 0.0
    )


def dock_pages(folder: Path) -> list[str]:
    """A pool task: docked.md and docked.html of a carrier's adopted design; the lines of
    docked.md, for the team report."""
    from aeroforge.checks import CheckReport
    from aeroforge.deliver_cli import CHECK_FILE, adopted_requirements
    from aeroforge.physics_cli import BRIEF_FILE, DESIGN_FILE, load_design

    d, req = load_design(folder / DESIGN_FILE), adopted_requirements(folder)
    b = load_brief(folder / BRIEF_FILE)
    report = CheckReport.model_validate_json((folder / CHECK_FILE).read_text(encoding="utf-8"))
    results, info = judged(d, report, b, req)
    assert req.carries is not None  # judged refuses a drone that carries nothing
    lines = words(folder.name, req.carries, results, info)
    (folder / PLACE).write_text(json.dumps({"angle_deg": info.angle_deg}), encoding="utf-8")
    whole = docked_inputs(d, b, req, info.angle_deg)
    note = _page(folder, whole, b.payload_mass_kg, _joint(whole.design, d, req, info.angle_deg))
    lines += [note] if note else []
    text = "\n".join([f"# {folder.name} with its minis", "", *lines]) + "\n"
    (folder / WORDS).write_text(text, encoding="utf-8", newline="\n")
    return lines


def _joint(whole: Design, d: Design, req: Requirements, angle_deg: float) -> list[dict]:
    """The wingtip joints as docked.html draws them; the page goes on without them."""
    from aeroforge.dock_joint_mesh import docked_joints
    from aeroforge.tunnel_page import b64

    assert req.carries is not None
    try:
        parts = docked_joints(whole, d, req.carries, angle_deg)
    except Exception as exc:
        log.warning("the joint is not drawn: %s: %s", type(exc).__name__, exc)
        return []
    return [{"name": n, "pos": b64(v, "<f4"), "tri": b64(f, "<u4")} for n, (v, f) in parts]


def _page(folder: Path, whole: object, payload_kg: float, joint: list[dict]) -> str:
    """docked.html; what is missing from it, or ''."""
    from aeroforge.geom import build_parts, exact_volumes_m3
    from aeroforge.mesh import tessellate, write_glb
    from aeroforge.search_cli import write_json
    from aeroforge.tunnel import analyse
    from aeroforge.tunnel_page import page_data, page_html

    d, name = whole.design, f"{folder.name} docked"  # type: ignore[attr-defined]
    write_glb(folder / MODEL, tessellate(build_parts(d), exact_volumes_m3(d)))
    tun = None
    try:
        result = analyse(d, whole.req, payload_kg, folder.name, "docked", whole.items)  # type: ignore[attr-defined]
        tun = result.model_dump(mode="json")
        write_json(folder / AIR, tun)
    except Exception as exc:  # the page still shows the model
        log.warning("no tunnel for %s: %s: %s", name, type(exc).__name__, exc)
    data = page_data(d, tun, folder / MODEL, name, "docked")
    if joint:
        data["joint"] = joint
        data["joint_at"] = [float(v) for v in tip_spar_m(main_wing(d))]
    (folder / PAGE).write_text(page_html(data), encoding="utf-8", newline="\n")
    return str(data.get("note", ""))
