"""P7: which finalists the critic sees, the report's Refine / Wind tunnel / Timings sections."""

from pathlib import Path

from aeroforge.acceptance import critic_ids
from aeroforge.report_extra import timings_section, tunnel_section
from aeroforge.timings import record


def _row(fid: str, refine: str | None) -> dict:
    return {"id": fid, "refine": refine, "feasible": refine is not None}


def test_the_critic_sees_only_repaired_finalists_when_any_exist() -> None:
    rows = [
        _row("f00", "PARTIAL"),
        _row("f01", "REPAIRED"),
        _row("f02", "CANNOT REPAIR"),
        _row("f03", "REPAIRED (LOOK ADJUSTED)"),
    ]
    assert critic_ids(["f00", "f01", "f02", "f03"], rows, 3) == ["f01", "f03"]


def test_without_a_repaired_finalist_the_critic_sees_the_first_preferred() -> None:
    rows = [_row("f00", "PARTIAL"), _row("f01", None), _row("f02", "CANNOT REPAIR")]
    assert critic_ids(["f02", "f00", "f01"], rows, 2) == ["f02", "f00"]


def test_at_most_n_repaired_are_given() -> None:
    rows = [_row(f"f0{i}", "REPAIRED") for i in range(5)]
    assert critic_ids([r["id"] for r in rows], rows, 3) == ["f00", "f01", "f02"]


def _tunnel() -> dict:
    gap = {
        "quantity": "CL alpha",
        "gap_tier1_pct": 25.0,
        "reason_tier1": "body lift",
        "flagged_tier1": True,
        "gap_tier2_pct": 3.0,
        "reason_tier2": None,
        "flagged_tier2": False,
    }
    return {
        "flow": {"speed_ms": 18.0},
        "derived": {
            "cl_alpha_per_rad": 4.5,
            "static_margin": 0.12,
            "neutral_point_x_m": 0.3,
            "best_l_over_d": 12.0,
            "best_l_over_d_alpha_deg": 4.0,
        },
        "design_point": {
            "cl_required": 0.3,
            "alpha_deg": 2.0,
            "cd": 0.03,
            "cd_induced": 0.01,
            "cd_parasite": 0.02,
            "l_over_d": 10.0,
        },
        "comparison": [gap],
        "limitations": ["body thickness not modelled"],
    }


def test_the_report_tunnel_section_gives_the_numbers_gaps_limits_and_the_page() -> None:
    text = tunnel_section(_tunnel(), "f03")
    assert "## Wind tunnel" in text and "](wind_tunnel.html)" in text
    assert "| static margin | 0.120 MAC |" in text and "| cruise L/D | 10.00 |" in text
    assert "CL alpha, tier 1: 25 % (body lift)" in text and "tier 2" not in text
    assert "- body thickness not modelled" in text


def test_without_a_tunnel_file_the_section_says_how_to_get_one() -> None:
    text = tunnel_section(None, "f03")
    assert "## Wind tunnel" in text and "tunnel D --finalist f03" in text


def test_the_timings_section_lists_each_stage_and_the_total(tmp_path: Path) -> None:
    assert timings_section(tmp_path) == ""
    record(tmp_path, "search", 600.0, budget=1000)
    record(tmp_path, "tunnel", 30.0)
    record(tmp_path, "tunnel", 30.0)
    text = timings_section(tmp_path)
    assert "| search | 10.0 min |" in text and "| tunnel | 1.0 min |" in text
    assert "| total (before report) | 11.0 min |" in text
