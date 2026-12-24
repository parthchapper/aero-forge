"""Plan 4, T1 part B: wind_tunnel.html. Five shapes (one smooth, one with a flat-panel body, one
with joined tips, one without a body, one whose two sides differ) are solved and opened in a
headless Chrome or Edge. The odd ones use coarse panels and three angles: they test the shape, the
smooth one tests the whole page."""

import base64
import functools
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pytest
import yaml

from aeroforge import tunnel_page
from aeroforge.models import Design
from aeroforge.tunnel_page import hits, page_data, page_html
from aeroforge.tunnel_shape import MIRROR, Shape

pytestmark = pytest.mark.slow

FIXTURES = Path(__file__).parent / "fixtures" / "t1_page"
TUNNEL = json.loads((FIXTURES / "smooth_tunnel.json").read_text("utf-8"))
SHAPES = ("smooth", "flat_body", "joined_tips", "no_body", "uneven")
COARSE = 3500  # panels of the odd shapes
MAX_BYTES = 5e6
BROWSERS = (
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
)
BROWSER = next((b for b in BROWSERS if Path(b).is_file()), None)
LISTEN = """<script>window.seen = [];
addEventListener("error", e => seen.push("error: " + (e.message || e.target.src)), true);
addEventListener("unhandledrejection", e => seen.push("rejected: " + e.reason));
const plain = console.error; console.error = (...a) => { seen.push("console: " + a.join(" ")); };
</script>"""
# presses every button and moves the slider; each must change its state and the picture
DRIVE = """<script type="module">
const out = {}, c = document.getElementById("c"), t = window.tunnel;
let clock = 0;
const shot = () => { t.view; t.set({}); t.draw(clock += 40); return c.toDataURL(); };
if (t) {
  let was = shot();
  for (const b of document.querySelectorAll("[data-show], [data-view]")) {
    const key = b.dataset.show || b.dataset.view, on = b.getAttribute("aria-pressed");
    b.click(); shot(); const now = shot();
    out[key] = {picture: now !== was, state: on + ">" + b.getAttribute("aria-pressed")};
    was = now;
  }
  const r = document.getElementById("angle"), n = document.getElementById("nL").textContent;
  r.value = 0; r.dispatchEvent(new Event("input"));
  out.angle = {picture: shot() !== was, state: n !== document.getElementById("nL").textContent};
}
const p = document.createElement("pre"); p.id = "result";
p.textContent = JSON.stringify({buttons: out, seen: window.seen}); document.body.append(p);
</script>"""


def _design(name: str) -> Design:
    return Design.model_validate(yaml.safe_load((FIXTURES / f"{name}.yaml").read_text("utf-8")))


@pytest.fixture(scope="module", params=SHAPES)
def page(request: pytest.FixtureRequest) -> tuple[str, Design, dict]:
    name = request.param
    with pytest.MonkeyPatch.context() as patch:
        if name != "smooth":
            cruise = TUNNEL["design_point"]["alpha_deg"]
            patch.setattr(tunnel_page, "Shape", functools.partial(Shape, max_panels=COARSE))
            patch.setattr(tunnel_page, "_angles", lambda _t: [0.0, round(cruise, 2), 10.0])
        design = _design(name)
        return name, design, page_data(design, TUNNEL, Path("none.glb"), name, "f05", "")


def _open(html: str) -> dict:
    """Open the page in a headless browser and return what DRIVE found."""
    html = html.replace("<head>", "<head>" + LISTEN, 1).replace("</body>", DRIVE + "</body>", 1)
    assert LISTEN in html and DRIVE in html
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        path = Path(tmp) / "page.html"
        path.write_text(html, encoding="utf-8")
        cmd = [BROWSER, "--headless=new", "--no-sandbox", "--use-angle=swiftshader"]
        cmd += ["--enable-unsafe-swiftshader", "--window-size=900,600", "--dump-dom"]
        cmd += ["--virtual-time-budget=20000", f"--user-data-dir={tmp}/profile"]
        proc = subprocess.run(
            [*cmd, path.as_uri() + "?still"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            check=False,
        )
    assert '<pre id="result">' in proc.stdout, proc.stderr[-800:]
    return json.loads(
        proc.stdout.split('<pre id="result">', 1)[1].split("</pre>", 1)[0].replace("&gt;", ">")
    )


@pytest.mark.skipif(BROWSER is None, reason="no Chrome or Edge")
def test_the_page_opens_without_errors_and_every_button_works(
    page: tuple[str, Design, dict],
) -> None:
    html = page_html(page[2])
    assert len(html.encode("utf-8")) < MAX_BYTES
    got = _open(html)
    assert got["seen"] == []
    buttons = got["buttons"]
    assert set(buttons) == {
        *("lines", "move", "press"),
        *("quarter", "rear", "side", "top"),
        "angle",
    }
    assert buttons["lines"]["state"] == "true>false" and buttons["press"]["state"] == "false>true"
    still = {"quarter"}  # the view the page opens with: pressing it changes nothing
    assert [k for k, b in buttons.items() if not b["picture"] and k not in still] == []


def _lines(frame: dict) -> list[np.ndarray]:
    pts = np.frombuffer(base64.b64decode(frame["p"]), "<i2").reshape(-1, 3) / 8000
    return np.split(pts, np.cumsum(frame["n"])[:-1])


def test_every_angle_has_air_lines_outside_the_aircraft_and_the_lift_is_the_engines(
    page: tuple[str, Design, dict],
) -> None:
    name, design, data = page
    assert data["air"] is True and "note" not in data
    assert data["mirror"] is (name != "uneven")
    shape = Shape(design, max_panels=COARSE)
    for frame in data["frames"]:
        lines = _lines(frame)
        assert len(lines) >= 30
        both = lines + [g * MIRROR for g in lines] if data["mirror"] else lines
        assert not any(hits(shape, g, data["box"]) for g in both)
    if name == "smooth":  # the engine's numbers are this design's
        assert len(data["frames"]) == 6  # every 2 deg inside the engine's sweep, with cruise
        assert data["cruise"] in [f["alpha"] for f in data["frames"]]
        assert data["own_cl"] == pytest.approx(data["engine_cl"], rel=0.2)
