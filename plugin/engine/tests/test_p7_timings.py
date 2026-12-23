"""P7: stage timings of a run and the time estimate shown before "go"."""

import json
from pathlib import Path

import pytest

from aeroforge.constants import number
from aeroforge.timings import (
    CRITIC,
    HISTORY_TIMINGS,
    PIPELINE,
    TIMINGS_FILE,
    append_history,
    estimate,
    read_timings,
    record,
    record_critic,
    stage_of,
    totals,
)


def test_stage_names_split_the_picks_build_and_render_from_the_previews() -> None:
    assert stage_of("build", full=True) == "build_full"
    assert stage_of("build", finalist="f00") == "build"
    assert stage_of("render", finalist="f00") == "render"
    assert stage_of("render") == "render_full"
    assert stage_of("search") == "search"


def test_records_append_and_totals_sum_repeats_in_pipeline_order(tmp_path: Path) -> None:
    record(tmp_path, "render", 2.0, finalist="f01")
    record(tmp_path, "search", 10.0, budget=700)
    record(tmp_path, "render", 3.0, finalist="f02")
    rows = read_timings(tmp_path)
    assert [r["stage"] for r in rows] == ["render", "search", "render"]
    assert totals(rows) == {"search": 10.0, "render": 5.0}
    assert list(totals(rows)) == ["search", "render"]


def test_a_missing_folder_records_nothing(tmp_path: Path) -> None:
    record(tmp_path / "nope", "search", 1.0)
    assert not (tmp_path / "nope").exists()


def test_the_critic_is_timed_from_the_last_render_and_a_rerun_replaces_it(tmp_path: Path) -> None:
    assert record_critic(tmp_path) is None  # no render yet: nothing to time from
    record(tmp_path, "render", 1.0, finalist="f00")
    first = record_critic(tmp_path)
    second = record_critic(tmp_path)
    assert first is not None and second is not None and second >= first
    assert [r["stage"] for r in read_timings(tmp_path)].count(CRITIC) == 1


def test_estimate_without_history_uses_the_assumed_stage_times(tmp_path: Path) -> None:
    est = estimate(1000, tmp_path)
    assert est["source"].startswith("assumed")
    assert est["stages_min"]["search"] == pytest.approx(
        round(1000 * number("time_search_s_per_eval") / 60, 1)
    )
    assert set(est["stages_min"]) == {s for s, _ in PIPELINE}
    assert est["total_min"] == pytest.approx(sum(est["stages_min"].values()), abs=0.2)


def test_estimate_scales_search_from_the_newest_recorded_run(tmp_path: Path) -> None:
    run = tmp_path / "designs" / "a"
    run.mkdir(parents=True)
    record(run, "search", 600.0, budget=1000)
    record(run, "refine", 300.0)
    append_history(tmp_path, run)
    line = json.loads((tmp_path / HISTORY_TIMINGS).read_text("utf-8").splitlines()[-1])
    assert line == {"design": "a", "budget": 1000, "stages": {"search": 600.0, "refine": 300.0}}
    est = estimate(2000, tmp_path)
    assert est["source"].startswith("measured")
    assert est["stages_min"]["search"] == pytest.approx(20.0)  # 0.6 s per evaluation
    assert est["stages_min"]["refine"] == pytest.approx(5.0)


def test_budget_for_target_fills_the_target_time(tmp_path: Path) -> None:
    est = estimate(1000, tmp_path)
    at = estimate(est["budget_for_target"], tmp_path)
    assert at["total_min"] == pytest.approx(number("run_target_min"), abs=0.1)


def test_a_broken_timings_file_reads_as_empty(tmp_path: Path) -> None:
    (tmp_path / TIMINGS_FILE).write_text("{not json", encoding="utf-8")
    assert read_timings(tmp_path) == []
