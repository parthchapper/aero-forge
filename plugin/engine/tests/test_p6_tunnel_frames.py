"""P6 on the real engine: the tunnel file of f00 (P1 reference) carries one frame per sweep alpha,
each as long as the panel list, and the viewer page built from it is under 15 MB. Slow: the f00
tunnel takes a minute or two."""

import itertools
import json
from pathlib import Path

import numpy as np
import pytest

import aeroforge.tunnel as tunnel
from aeroforge.brief import load_brief
from aeroforge.checks import evaluate
from aeroforge.mass import BASIS_OWN
from aeroforge.models import Requirements
from aeroforge.tunnel_model import TunnelResult
from aeroforge.tunnel_solver import sweep_alphas
from aeroforge.viewer import viewer_html
from aeroforge.viewer_tunnel import check_payload, max_page_bytes, tunnel_payload

pytestmark = pytest.mark.slow

FIXTURES = Path(__file__).parent / "fixtures"
P1_REF = FIXTURES / "p1_ref"


@pytest.fixture(scope="module")
def result() -> TunnelResult:
    brief = load_brief(FIXTURES / "missions" / "p1_coastline.yaml")
    req = Requirements.model_validate_json((P1_REF / "requirements.json").read_text("utf-8"))
    rows = {
        f["id"]: f for f in json.loads((P1_REF / "finalists.json").read_text("utf-8"))["finalists"]
    }
    genome = np.array(rows["f00"]["genome"], float)
    design = evaluate(genome, brief, req, 2, BASIS_OWN, size_spars=True)[0]
    return tunnel.analyse(design, req, brief.payload_mass_kg, "p1_ref", "f00")


def test_every_alpha_of_the_sweep_has_its_arrays_as_long_as_the_panel_list(
    result: TunnelResult,
) -> None:
    n = len(result.panels.corners_m)
    cells = len(result.field.x_m) * len(result.field.y_m) * len(result.field.z_m)
    assert [f.alpha_deg for f in result.frames] == [float(a) for a in sweep_alphas()]
    for f in result.frames:
        assert len(f.delta_cp) == n
        assert sum(len(row) for plane in f.velocity_ms for row in plane) == cells


def test_lift_grows_with_alpha_in_the_panel_loads(result: TunnelResult) -> None:
    total = [float(np.dot(f.delta_cp, result.panels.area_m2)) for f in result.frames]
    assert all(b > a for a, b in itertools.pairwise(total))  # net suction rises


def test_the_frame_at_the_cruise_alpha_agrees_with_the_design_point_panels(
    result: TunnelResult,
) -> None:
    here = result.design_point.alpha_deg
    lo, hi = (
        max((f for f in result.frames if f.alpha_deg <= here), key=lambda f: f.alpha_deg),
        min((f for f in result.frames if f.alpha_deg >= here), key=lambda f: f.alpha_deg),
    )
    mid = np.array(result.panels.delta_cp)
    lo_cp, hi_cp = np.array(lo.delta_cp), np.array(hi.delta_cp)
    assert np.all(mid >= np.minimum(lo_cp, hi_cp) - 1e-3) and np.all(
        mid <= np.maximum(lo_cp, hi_cp) + 1e-3
    )  # the VLM is linear: the cruise point lies between its neighbours


def test_the_page_of_the_pick_is_under_the_size_limit(result: TunnelResult) -> None:
    data = result.model_dump(mode="json")
    check_payload(tunnel_payload(data))
    page = viewer_html("f00", b"glTF" + bytes(1_000_000), {}, "", data)
    assert len(page.encode("utf-8")) < max_page_bytes()
