"""viewer.html: the page itself, its link to the wind tunnel page, and its size limit."""

from pathlib import Path

import pytest

from aeroforge.errors import SpecError
from aeroforge.viewer import max_page_bytes, viewer_html

SNAPSHOT = Path(__file__).parent / "fixtures" / "viewer_p5_snapshot.html"
TABLE = {"a_L": {"kind": "surface", "instance": "left", "fields": {"x": 1}}}


def test_a_page_without_a_tunnel_is_the_old_page_byte_for_byte() -> None:
    page = viewer_html("snap", b"glTFfake", TABLE, "banner")
    assert page == SNAPSHOT.read_text(encoding="utf-8")


def test_the_page_links_to_the_wind_tunnel_page_and_changes_nothing_else() -> None:
    page = viewer_html("snap", b"glTFfake", TABLE, "banner", "wind_tunnel.html")
    link = '\n<p style="margin:12px"><a href="wind_tunnel.html">Wind tunnel</a></p>'
    assert page.count(link) == 1
    assert page.replace(link, "") == SNAPSHOT.read_text(encoding="utf-8")


def test_a_page_over_the_size_limit_is_refused() -> None:
    big = b"x" * (int(max_page_bytes()) + 1)
    with pytest.raises(SpecError, match="MB"):
        viewer_html("big", big, TABLE)
