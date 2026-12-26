"""team.html (plan 4 T7): every type of a team side by side at one scale, the carrier with its
minis docked, one away and docking, and each drone taken apart into its modules."""

import html
import json
from pathlib import Path

import numpy as np

from aeroforge.constants import constant, number
from aeroforge.errors import SpecError
from aeroforge.models import Carries, Design
from aeroforge.team_mesh import rule, shapes
from aeroforge.team_page_html import PAGE
from aeroforge.team_report import Fact

TEAM_PAGE = "team.html"
LINKS = (
    ("viewer.html", "3D viewer"),
    ("wind_tunnel.html", "wind tunnel"),
    ("docked.html", "docked, in the wind tunnel"),
    ("report.md", "report"),
)


def place(d: Design, c: Carries, angle_deg: float) -> dict[str, object]:
    """How a mini sits on the right wingtip (the left one is its mirror image), and its way in."""
    from aeroforge.dock_joint import carrier_joint, mini_joint
    from aeroforge.dock_path import path_end_m, path_places
    from aeroforge.docked import dock_offset_m, main_wing, tip_spar_m

    joint, by = tip_spar_m(main_wing(d)), dock_offset_m(d, c.design)
    small = mini_joint(c.design, c.air_docking).sizes
    big = carrier_joint(d, c.design, angle_deg, c.air_docking).sizes
    line = number("dock_line_m")
    way = [*path_places(), (0.0, 0.0)] if c.air_docking else []
    return {
        "mini": c.name,
        "sides": {"both": [1, -1], "right": [1], "left": [-1]}[c.side],
        "joint": [float(x) for x in joint],
        "by": [float(x) for x in by],
        "angle": float(np.radians(angle_deg)),
        "sizes": {**small, **big, "gap": path_end_m(), "line": line},
        "way": [[float(a), float(b)] for a, b in way],
    }


def type_shapes(folder: Path) -> dict[str, object]:
    """A pool task: the light shapes of a finished type, cut into its modules when it has them."""
    from aeroforge.deliver_cli import ASSEMBLY_GLB, adopted_requirements
    from aeroforge.dock_page import angle_of
    from aeroforge.modules import kg_by_module
    from aeroforge.physics_cli import DESIGN_FILE, load_design

    d, req = load_design(folder / DESIGN_FILE), adopted_requirements(folder)
    apart = req.modules is not None
    out = shapes(folder / ASSEMBLY_GLB, d, apart, kg_by_module(folder) if apart else {})
    if req.carries is not None:
        out["docks"] = place(d, req.carries, angle_of(folder))
    return out


def page_data(folder: Path, title: str, note: str, rows: list[tuple[Fact, dict]]) -> dict:
    """Everything the page needs."""
    names = {f.name for f, _ in rows}
    types = []
    for f, shape in rows:
        t = {
            "name": f.name,
            "facts": [
                ["job", f.job],
                ["weight", f"{f.kg:.2f} kg"],
                ["battery", f"{f.battery_wh:.0f} Wh"],
                ["flies", f"{f.flight_min:.0f} min ({f.asked_min:.0f} asked)"],
                ["failed checks", ", ".join(f.failed) or "none"],
            ],
            "copies": f.copies,
            "banner": f.banner,
            "links": [[f"{f.name}/{p}", w] for p, w in LINKS if (folder / f.name / p).is_file()],
            **shape,
        }
        if "docks" in t and t["docks"]["mini"] not in names:
            del t["docks"]  # its mini has no pages: there is nothing to draw
        types.append(t)
    return {
        "title": title,
        "note": note,
        "drawn": int(rule("team_page_copies_drawn")),
        "types": types,
    }


def page_html(data: dict) -> str:
    """The page, or SpecError when it is larger than it may be."""
    for t in data["types"]:
        if len(json.dumps(t)) > rule("team_type_max_mb") * 1e6:
            raise SpecError(f"the shapes of {t['name']} are over {rule('team_type_max_mb'):g} MB")
    text = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    out = (
        PAGE.replace("__V__", str(constant("constants", "viewer_three_version")))
        .replace("__TITLE__", html.escape(data["title"]))
        .replace("__DATA__", text)
    )
    if len(out) > rule("team_page_max_mb") * 1e6:
        raise SpecError(f"{TEAM_PAGE} is over {rule('team_page_max_mb'):g} MB")
    return out


def write_team_page(folder: Path, data: dict) -> Path:
    """Write team.html."""
    path = folder / TEAM_PAGE
    path.write_text(page_html(data), encoding="utf-8", newline="\n")
    return path
