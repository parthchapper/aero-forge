"""P6: the Wind tunnel tab of viewer.html, on a small synthetic tunnel file (no engine)."""

from pathlib import Path

import pytest

from aeroforge.errors import SpecError
from aeroforge.viewer import viewer_html
from aeroforge.viewer_tunnel import check_payload, max_page_bytes, tunnel_payload

SNAPSHOT = Path(__file__).parent / "fixtures" / "viewer_p5_snapshot.html"
TABLE = {"a_L": {"kind": "surface", "instance": "left", "fields": {"x": 1}}}
GRID = ([0.0, 1.0, 2.0], [-1.0, 0.0, 1.0], [-0.5, 0.5])
ALPHAS = (-4.0, 0.0, 4.0)


def _vel() -> list:
    return [[[[10.0, 0.0, 0.1 * k] for k in range(2)] for _ in range(3)] for _ in range(3)]


def tunnel_file(n_panels: int = 2, frames: bool = True) -> dict:
    """The tunnel file's dict, reduced to what the page reads."""
    corners = [[[0, -1, 0], [0, 1, 0], [0.2, 1, 0], [0.2, -1, 0]] for _ in range(n_panels)]
    return {
        "finalist": "f00",
        "limitations": ["inviscid", "no body"],
        "panels": {"alpha_deg": 1.5, "corners_m": corners, "delta_cp": [0.2] * n_panels},
        "field": {
            "x_m": GRID[0],
            "y_m": GRID[1],
            "z_m": GRID[2],
            "core_radius_m": 0.01,
            "freestream_ms": [10.0, 0.0, 0.0],
            "velocity_ms": _vel(),
        },
        "frames": [
            {
                "alpha_deg": a,
                "freestream_ms": [10.0, 0.0, 0.0],
                "delta_cp": [0.1 * a] * n_panels,
                "velocity_ms": _vel(),
            }
            for a in ALPHAS
        ]
        if frames
        else [],
        "flow": {"c_ref_m": 0.2, "speed_ms": 10.0},
        "sweep": [
            {
                "alpha_deg": a,
                "cl": 0.1 * a,
                "cd": 0.02,
                "cd_induced": 0.01,
                "cm": 0.0,
                "l_over_d": 5,
            }
            for a in ALPHAS
        ],
        "design_point": {"alpha_deg": 1.5, "cl": 0.3, "cd": 0.02, "cm": 0.0, "l_over_d": 15.0},
        "derived": {"cl_alpha_per_rad": 5.0},
    }


def test_a_page_without_a_tunnel_is_the_old_page_byte_for_byte() -> None:
    page = viewer_html("snap", b"glTFfake", TABLE, "banner")
    assert page == SNAPSHOT.read_text(encoding="utf-8")


def test_a_page_with_a_tunnel_keeps_every_old_section_and_adds_the_tab() -> None:
    page = viewer_html("snap", b"glTFfake", TABLE, "banner", tunnel_file())
    old = SNAPSHOT.read_text(encoding="utf-8")
    for section in (
        '<div id="banner">banner</div>',
        '<h2>Parts</h2><table id="table">',
        '<script id="glb"',
        '<script id="parts"',
        "function select(name)",
    ):
        assert section in old and section in page
    assert 'id="tab-tunnel"' in page and 'id="tunnel"' in page and "limits" in page


def test_there_is_one_frame_per_alpha_plus_the_cruise_point_in_alpha_order() -> None:
    p = tunnel_payload(tunnel_file())
    assert [f["alpha"] for f in p["frames"]] == [-4.0, 0.0, 1.5, 4.0]
    assert [f["cruise"] for f in p["frames"]] == [False, False, True, False]
    check_payload(p)  # every frame: one delta_cp per panel, one velocity per grid point


def test_a_file_without_sweep_frames_still_gets_its_cruise_frame() -> None:
    p = tunnel_payload(tunnel_file(frames=False))
    assert p["swept"] is False and len(p["frames"]) == 1
    check_payload(p)


def test_a_ragged_frame_is_refused() -> None:
    res = tunnel_file()
    res["frames"][1]["delta_cp"] = [0.0]  # one panel short
    with pytest.raises(SpecError, match="delta_cp"):
        check_payload(tunnel_payload(res))
    res = tunnel_file()
    res["frames"][2]["velocity_ms"] = res["frames"][2]["velocity_ms"][:2]  # a grid plane short
    with pytest.raises(SpecError, match="velocity grid"):
        check_payload(tunnel_payload(res))


def test_a_page_over_the_size_limit_is_refused() -> None:
    big = b"x" * (int(max_page_bytes()) + 1)
    with pytest.raises(SpecError, match="MB"):
        viewer_html("big", big, TABLE)
