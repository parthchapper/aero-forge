"""P6 (LBM scope change): the live flow view's page parts, constants and code limits. No GPU, no
Node: the numerics are in test_p6_lbm_numeric.py."""

import ast
import re
from pathlib import Path

import pytest
from test_p6_viewer import TABLE, tunnel_file

from aeroforge.errors import SpecError
from aeroforge.lbm_lattice import OPP, E, Q, W
from aeroforge.lbm_wgsl_ml import ml_wgsl
from aeroforge.lbm_wgsl_ml_view import ADVECT, SPRITES, VOLUME
from aeroforge.viewer import viewer_html
from aeroforge.viewer_lbm import LEGEND, NOTE, lbm_config, lbm_js
from aeroforge.viewer_tunnel import guard_size, max_page_bytes, tunnel_payload

SRC = Path(__file__).parent.parent / "src" / "aeroforge"
CONSTANTS = SRC / "data" / "constants.yaml"
LBM_MODULES = [*sorted(SRC.glob("lbm_*.py")), SRC / "viewer_lbm.py", SRC / "viewer_tunnel.py"]


def page() -> str:
    return viewer_html("t", b"glb", TABLE, tunnel=tunnel_file())


def test_the_lattice_is_d3q19() -> None:
    assert Q == 19 and len(set(E)) == 19
    assert sum(W) == pytest.approx(1.0)
    assert all(E[OPP[i]] == tuple(-c for c in E[i]) for i in range(Q))
    for a in range(3):
        for b in range(3):  # second moment is cs^2 = 1/3 on the diagonal
            m = sum(W[i] * E[i][a] * E[i][b] for i in range(Q))
            assert m == pytest.approx(1 / 3 if a == b else 0.0)


def test_the_page_carries_the_flow_view() -> None:
    p = page()
    for needle in (
        NOTE,
        LEGEND,
        "navigator.gpu",
        "stream_collide",
        'id="lbm-sim"',
        'id="lbm-run"',
        'id="lbm-pause"',
        'id="lbm-save"',
        'id="lbm-load"',
        "fine steps/s",
        "settling",
        "tracer colour: speed |V| / V&infin;",
    ):
        assert needle in p
    assert "pressure volume" in p and "vorticity isosurface" in p and "tracer particles" in p
    assert "cells per level" in p and "coarsened to fit the budget" in p and "indexedDB" in p


def test_the_fallback_keeps_the_old_view() -> None:
    js = lbm_js()
    assert "lbmFallback" in js and "lines.visible = true" in js and "window.lbmActive" in js
    assert "navigator.gpu" in js and "requestAdapter" in js
    assert "adapter.limits" in js and "maxStorageBufferBindingSize" in js  # budget: GPU limits
    assert "lbmResolve" in js and "min_cells" in js  # coarsened to fit, never below 3 cells


def test_the_payload_has_the_inlet_directions_and_the_tuning() -> None:
    p = tunnel_payload(tunnel_file())
    assert set(p["lbm"]) == set(lbm_config())  # type: ignore[arg-type]
    for f in p["frames"]:  # type: ignore[attr-defined]
        assert sum(c * c for c in f["fs"]) == pytest.approx(1.0, abs=1e-4)
    assert p["lbm"]["u_in"] == pytest.approx(0.06) and p["lbm"]["levels"] == 4  # type: ignore[index]
    assert p["lbm"]["min_cells"] == 3 and p["lbm"]["max_minutes"] == 60  # type: ignore[index]


def test_shaders_are_balanced_and_complete() -> None:
    src = ml_wgsl()
    for entry in ("init", "stream_collide", "fill_ring", "restrict_children", "moments", "fields"):
        assert f"fn {entry}(" in src
    assert "fn vs(" in VOLUME and "fn fs(" in VOLUME and "fn vs(" in SPRITES
    assert "fn advect(" in ADVECT
    for text in (src, VOLUME, SPRITES, ADVECT):
        assert text.count("{") == text.count("}") and text.count("(") == text.count(")")
    # reserved or built-in names must not be redefined
    assert not re.search(r"\bfn (macro|step|filter|mod|restrict)\(", src)


def test_every_lbm_constant_is_marked_assumed() -> None:
    rows = [r for r in CONSTANTS.read_text("utf-8").splitlines() if r.startswith("viewer_lbm_")]
    assert len(rows) == len(lbm_config()) and rows
    assert all("assumed" in r for r in rows), [r[:60] for r in rows if "assumed" not in r]


def test_the_page_size_limit_still_holds() -> None:
    p = page()
    guard_size(p)
    assert len(p.encode()) < max_page_bytes()
    with pytest.raises(SpecError, match="MB"):
        guard_size(p + "x" * int(max_page_bytes()))


@pytest.mark.parametrize("path", LBM_MODULES, ids=lambda p: p.name)
def test_python_files_and_functions_stay_small(path: Path) -> None:
    text = path.read_text("utf-8")
    assert len(text.splitlines()) <= 400
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef):
            assert (node.end_lineno or 0) - node.lineno + 1 <= 50, f"{path.name}:{node.name}"
