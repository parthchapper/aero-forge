"""U6: control conflicts are caught before any search, one plain line each (validate exits 2)."""

from pathlib import Path

import pytest
import yaml

from aeroforge.brief import BriefError
from aeroforge.controls import ControlError
from aeroforge.models import Brief
from aeroforge.physics_cli import validate_cmd
from aeroforge.resolve import resolve_controls

SAMPLE = Path(__file__).parent / "fixtures" / "brief_sample.yaml"


def _brief(controls: dict) -> Brief:
    raw = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    return Brief.model_validate({**raw, "controls": controls})


def _lines(controls: dict) -> list[str]:
    with pytest.raises(ControlError) as caught:
        resolve_controls(_brief(controls))
    return str(caught.value).splitlines()


def test_stowage_smaller_than_the_payload_is_a_conflict() -> None:
    (line,) = _lines({"stowage_box_m": [0.05, 0.05, 0.05]})
    assert "stowage_box_m" in line and "smaller than the payload box" in line


def test_surfaces_allowed_max_one_with_a_multi_surface_layout_is_a_conflict() -> None:
    (line,) = _lines({"surfaces_allowed": 1, "layout": ["conventional", "canard"]})
    assert "surfaces_allowed max 1" in line


def test_surfaces_allowed_min_above_what_the_layout_has_is_a_conflict() -> None:
    (line,) = _lines({"surfaces_allowed": [4, 4], "layout": "flying_wing"})
    assert "surfaces_allowed min 4" in line


def test_fin_policy_none_with_the_conventional_layout_is_a_conflict() -> None:
    (line,) = _lines({"fin_policy": "none", "layout": "conventional"})
    assert "fin_policy none" in line and "conventional" in line


def test_an_exact_panel_count_nothing_can_reach_is_a_conflict() -> None:
    (line,) = _lines({"body_panel_count": 4, "panel_count_exact": True, "edge_alignment": "strict"})
    assert "body_panel_count 4" in line


def test_body_off_with_a_box_layout_other_than_wing_root_is_a_conflict() -> None:
    (line,) = _lines({"body_on": "off", "box_layout": "inline"})
    assert "body_on off" in line and "wing_root" in line


def test_payload_view_without_a_body_is_a_conflict() -> None:
    (line,) = _lines({"body_on": "off", "box_layout": "wing_root", "payload_view": "down"})
    assert "payload_view down" in line


def test_tip_joins_banned_with_only_the_joined_layout_is_a_conflict() -> None:
    (line,) = _lines({"tip_joins_allowed": False, "layout": "joined"})
    assert "tip_joins_allowed false" in line


def test_excluding_every_layout_you_asked_for_is_a_conflict() -> None:
    (line,) = _lines({"exclude_layouts": ["canard"], "layout": "canard"})
    assert "exclude_layouts" in line


def test_two_conflicts_give_two_lines() -> None:
    lines = _lines(
        {"fin_policy": "none", "layout": "conventional", "body_on": "off", "box_layout": "inline"}
    )
    assert len(lines) == 2


def test_compatible_controls_are_not_a_conflict() -> None:
    resolve_controls(_brief({"fin_policy": "none", "layout": ["flying_wing", "canard"]}))
    resolve_controls(_brief({"surfaces_allowed": [1, 3], "layout": "conventional"}))


def test_validate_exits_with_the_plain_lines(tmp_path: Path) -> None:
    raw = yaml.safe_load(SAMPLE.read_text(encoding="utf-8"))
    raw["controls"] = {"fin_policy": "none", "layout": "conventional"}
    path = tmp_path / "brief.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(BriefError, match="fin_policy none"):
        validate_cmd(path)
