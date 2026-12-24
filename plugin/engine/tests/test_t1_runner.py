"""Plan 4, T1: the test runner (plugin/scripts/run_tests.py). No test is lost, the shares hold every
test exactly once, and what fails or never ends is named."""

import importlib.util
import json
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
OLD_NAMES = Path(__file__).parent / "fixtures" / "test_names_1.1.txt"
LBM = "T1: the experimental flow left viewer.html"
TAB = "T1: wind_tunnel.html replaced the tab (tests/test_t1_page.py)"
VIEWER = "tests/test_p6_viewer.py::test_"
RETIRED: dict[str, str] = {  # test file or test of 1.1 -> why a later step took it out
    "tests/test_p6_lbm.py": LBM,
    "tests/test_p6_lbm_drag.py": LBM,
    "tests/test_p6_lbm_ml.py": LBM,
    "tests/test_p6_lbm_ml_gpu.py": LBM,
    "tests/test_p6_lbm_numeric.py": LBM,
    "tests/test_p6_lbm_view_gpu.py": LBM,
    "tests/test_p6_lbm_zone.py": LBM,
    f"{VIEWER}a_page_with_a_tunnel_keeps_every_old_section_and_adds_the_tab": TAB,
    f"{VIEWER}there_is_one_frame_per_alpha_plus_the_cruise_point_in_alpha_order": TAB,
    f"{VIEWER}a_file_without_sweep_frames_still_gets_its_cruise_frame": TAB,
    f"{VIEWER}a_ragged_frame_is_refused": TAB,
    "tests/test_p6_tunnel_frames.py::test_the_page_of_the_pick_is_under_the_size_limit": TAB,
    "tests/test_p7_integrate.py::"
    "test_the_report_tunnel_section_gives_the_numbers_gaps_limits_and_the_tab": TAB,
}


def _runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_tests", SCRIPTS / "run_tests.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rt() -> ModuleType:
    return _runner()


def _test(i: str, *marks: str) -> dict:
    return {"id": i, "marks": list(marks)}


TESTS = [
    *(_test(f"tests/test_{f}.py::t{k}") for f in "abcdefgh" for k in range(9)),
    _test("tests/test_a.py::long1"),
    _test("tests/test_b.py::long2"),
    _test("tests/test_c.py::clock", "timing"),
    _test("tests/test_d.py::win", "timing", "windows"),
    _test("tests/test_e.py::home", "laptop"),
]
SECONDS = {"tests/test_a.py::long1": 900.0, "tests/test_b.py::long2": 400.0}


@pytest.mark.parametrize("parts", [2, 3, 5, 18])
def test_the_parts_together_hold_every_test_exactly_once(rt: ModuleType, parts: int) -> None:
    names = [*(f"{k}/{parts}" for k in range(1, parts + 1)), "windows", "laptop"]
    got = [i for p in names for i in rt.pick(TESTS, p, SECONDS)]
    assert sorted(got) == sorted(t["id"] for t in TESTS)
    assert rt.pick(TESTS, f"{parts}/{parts}", SECONDS) == ["tests/test_c.py::clock"]
    assert rt.pick(TESTS, "windows", SECONDS) == ["tests/test_d.py::win"]


def test_a_long_test_gets_a_machine_of_its_own_and_files_stay_together(rt: ModuleType) -> None:
    shares = rt.split([t["id"] for t in TESTS if not t["marks"]], SECONDS, 5)
    assert ["tests/test_a.py::long1"] in shares and ["tests/test_b.py::long2"] in shares
    homes: dict[str, set[int]] = {}
    for k, share in enumerate(shares):
        for i in share:
            if "long" not in i:
                homes.setdefault(i.split("::")[0], set()).add(k)
    assert all(len(h) == 1 for h in homes.values())


def test_a_selection_can_send_everything_to_the_windows_machine(rt: ModuleType) -> None:
    assert len(rt.pick(TESTS, "windows", {}, on="windows")) == len(TESTS)
    assert rt.pick(TESTS, "1/18", {}, on="windows") == []


FAKE = """
import time
import pytest

def test_good():
    assert 1 + 1 == 2

def test_bad():
    assert 1 + 1 == 3, "sums are off"

def test_endless():
    time.sleep(600)

def test_dies():
    import os
    os._exit(3)

@pytest.mark.parametrize("word", ["a b", "c::d"])
def test_after(word):
    assert word
"""


def test_a_failing_test_is_red_and_an_endless_one_is_stopped_and_not_run(
    rt: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite = tmp_path / "engine"
    (suite / "tests").mkdir(parents=True)
    (suite / "tests" / "test_fake.py").write_text(FAKE, encoding="utf-8")
    (suite / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    ids = [t["id"] for t in rt.collect(suite)]
    assert len(ids) == 6
    start = time.time()
    monkeypatch.chdir(tmp_path)  # the workflow gives a relative output folder: `--out out`
    got = rt.run_ids(ids, Path("out"), "p", suite, test_limit_min=0.1, part_limit_min=2.0)
    assert time.time() - start < 90.0
    outcome = {i.split("::", 1)[1]: r["outcome"] for i, r in got.items()}
    assert outcome == {
        "test_good": "passed",
        "test_bad": "failed",
        "test_endless": "not run",
        "test_dies": "failed",
        "test_after[a b]": "passed",
        "test_after[c::d]": "passed",
    }
    assert not rt.write_run(tmp_path / "run", got, ids, 1.0, "fake")
    text = (tmp_path / "run" / "summary.txt").read_text(encoding="utf-8")
    assert text.startswith("RED fake\npassed 3, failed 2, not run 1")
    assert "FAILED tests/test_fake.py::test_bad: AssertionError: sums are off" in text
    assert "NOT RUN tests/test_fake.py::test_endless: stopped after" in text


def test_the_summary_is_short_and_a_missing_result_is_red(rt: ModuleType) -> None:
    ids = [f"tests/test_x.py::t{k}" for k in range(40)]
    fine = {i: {"outcome": "passed", "seconds": 1.0, "message": "", "trace": ""} for i in ids}
    text, green = rt.summarise(fine, ids, 31.4, "abc (cloud)")
    assert green and text.startswith("GREEN abc (cloud)\npassed 40, failed 0, not run 0")
    text, green = rt.summarise({i: fine[i] for i in ids[:10]}, ids, 31.4, "abc")
    assert not green and len(text.splitlines()) == rt.SUMMARY_LINES and "NOT RUN" in text
    assert not rt.summarise({}, [], 1.0, "nothing")[1]


def test_the_machines_results_are_joined(rt: ModuleType, tmp_path: Path) -> None:
    row = {"outcome": "passed", "seconds": 2.0, "message": "", "trace": ""}
    for k in range(3):
        folder = tmp_path / f"result-{k}"
        folder.mkdir()
        (folder / f"part-{k}.json").write_text(json.dumps({f"t{k}": row}), encoding="utf-8")
    plan = {"ids": ["t0", "t1", "t2"], "started": time.time() - 120.0}
    (tmp_path / "expected.json").write_text(json.dumps(plan), encoding="utf-8")
    assert rt.finish(tmp_path, "abc")
    assert "passed 3" in (tmp_path / "out" / "summary.txt").read_text(encoding="utf-8")


def test_the_workflow_starts_on_ci_branches_only_and_pins_its_actions() -> None:
    import re

    import yaml

    text = (SCRIPTS.parents[1] / ".github/workflows/full-run.yml").read_text(encoding="utf-8")
    flow = yaml.safe_load(text)
    assert flow[True] == {"push": {"branches": ["ci/**"]}}  # yaml reads the key `on` as True
    uses = re.findall(r"uses: (\S+)", text)
    assert uses and all(re.fullmatch(r"actions/[\w-]+@[0-9a-f]{40}", u) for u in uses)
    writers = [n for n, j in flow["jobs"].items() if "write" in j.get("permissions", {}).values()]
    assert writers == ["finish"] and flow["permissions"] == {"contents": "read"}


def test_no_test_is_lost(rt: ModuleType) -> None:
    """Every test of 1.1 is in the full run or in the release tier, or is retired by name. A test
    that got sizes in T1 keeps its name before the bracket."""
    engine = Path(__file__).resolve().parents[1]
    now = {t["id"] for t in rt.collect(engine)} | {t["id"] for t in rt.collect(engine, True)}
    bases = {i.split("[")[0] for i in now}
    lost = [
        i
        for i in OLD_NAMES.read_text(encoding="utf-8").splitlines()
        if i not in now
        and ("[" in i or i not in bases)
        and i.split("[")[0] not in RETIRED
        and i.split("::")[0] not in RETIRED
    ]
    assert lost == []
    assert sys.version_info >= (3, 11)
