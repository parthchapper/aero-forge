import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
import yaml
from decode_cache import cache_root, cached_decode, code_key, set_key
from threadpoolctl import threadpool_limits

from aeroforge.brief import BRIEFS, brief_requirements, load_brief
from aeroforge.checks import CheckReport, evaluate
from aeroforge.constants import load_table, number
from aeroforge.derive import baseline_prepared, derive
from aeroforge.genome import random_genomes
from aeroforge.models import Brief, Design, Requirements
from aeroforge.prepare import Prepared, prepare
from aeroforge.reference import BASELINE, encode, reference_genome
from aeroforge.remember import forget_all

N_PROPERTY_GENOMES = 1000
N_SMOKE_GENOMES = 50  # the fast suite's share of every 1,000-genome property test (U1, user)
SMALL_BOXES_GENOMES = 400  # branch coverage (bodyless, wheels); the stub brief carries the 1,000
PROPERTY_SEED = 20261112
BALANCED_GENOMES = 6
SMALL_CENTROID_SAMPLES = 200  # assumed (T1): random decodes behind the cells of a small test search
SMALL_CELLS = 40  # assumed (T1): its cells, well under the samples or the k-means step fails
POOL_WORKERS = min(8, os.cpu_count() or 8)  # worker processes of a test search
SEARCH_WORKERS = min(16, os.cpu_count() or 16)


@pytest.fixture(scope="session", autouse=True)
def blas_threads() -> Iterator[None]:
    with threadpool_limits(limits=int(number("blas_threads")), user_api="blas"):
        yield


@pytest.fixture(autouse=True)
def nothing_remembered() -> None:
    """Each test starts without the designs an earlier test decoded (it may patch a constant)."""
    forget_all()


@pytest.fixture(scope="session")
def req() -> Requirements:
    return brief_requirements("stub")


@pytest.fixture(
    scope="session",
    params=[
        pytest.param(N_SMOKE_GENOMES, id="smoke"),
        pytest.param(N_PROPERTY_GENOMES, id="full", marks=pytest.mark.slow),
    ],
)
def population(request: pytest.FixtureRequest) -> int:
    """How many seeded random genomes a property test sees: the first 50 (fast suite) or all
    1,000 (slow). Same draw, so the smoke rows are the first rows of the full set."""
    return int(request.param)


# Tiers (U9): `-m smoke` is the real fast tier (limit 90 s, run after every edit: pure and small
# tests of the brief, controls, filters, critic, plain errors and the plugin scripts);
# `-m "not slow"` is the standard tier (smoke included); `-m slow` runs the full 1,000-genome
# populations and the searches; both together are the full run (plugin/scripts/run_tests.py).
# `-m release` runs the long tests at full size, before a version tag. `timing` marks tests that
# measure time or processor share, `windows` tests that need Windows, `laptop` tests that pass only
# on the laptop. A module joins the smoke tier here, by file name.
# The old experimental flow (LBM) left viewer.html in plan 4, T1: its files wait on disk for the
# user's word, and its tests are not collected.
collect_ignore_glob = ["test_p6_lbm*.py"]

SMOKE_MODULES = frozenset(
    {
        "test_alienness",
        "test_brief",
        "test_candidate_timeout",
        "test_p3b_refine_cruise",
        "test_p6_viewer",
        "test_p7_cg_rule",
        "test_p7_timings",
        "test_p7_integrate",
        "test_p7_workers",
        "test_p7_fix",
        "test_conflicts",
        "test_controls",
        "test_controls_gate",
        "test_controls_resolve",
        "test_filters",
        "test_hook",
        "test_mission_checks",
        "test_models",
        "test_release_u9",
        "test_rules",
        "test_smoke",
        "test_style_u7",
        "test_t1_runner",
        "test_vec3",
    }
)


# tests of a smoke module that need an install or a subprocess search: standard tier
NOT_SMOKE = ("installed_archive", "migrates_the_history_it_is_given", "no_test_is_lost")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Add the smoke marker to the modules listed in SMOKE_MODULES; leave the release tier (full
    sizes, hours) out unless `-m` names it."""
    if "release" not in (config.option.markexpr or ""):
        out = [i for i in items if i.get_closest_marker("release")]
        items[:] = [i for i in items if not i.get_closest_marker("release")]
        config.hook.pytest_deselected(items=out)
    for item in items:
        in_smoke = item.module.__name__.rsplit(".", 1)[-1] in SMOKE_MODULES
        if in_smoke and not any(k in item.name for k in NOT_SMOKE):
            item.add_marker(pytest.mark.smoke)
    skip_slow_smoke_variants(items)


def skip_slow_smoke_variants(items: list[pytest.Item]) -> None:
    """A slow test runs on the full population only: its smoke variant would need more genomes
    than 50 (it is skipped, the full variant is not)."""
    skip = pytest.mark.skip(reason="slow tests run on the full population")
    for item in items:
        params = getattr(getattr(item, "callspec", None), "params", {})
        if params.get("population") == N_SMOKE_GENOMES and item.get_closest_marker("slow"):
            item.add_marker(skip)


def sized(small: object, full: object) -> list[object]:
    """Parameters of a long test: the small size of the full run, and the full size it had before
    plan 4, which only the release tier runs."""
    return [
        pytest.param(small, id="small"),
        pytest.param(full, id="full", marks=pytest.mark.release),
    ]


@pytest.fixture(scope="session")
def genomes(population: int) -> np.ndarray:
    return random_genomes(np.random.default_rng(PROPERTY_SEED), population)


LEGACY_GENES = Path(__file__).parent / "fixtures" / "baseline_pre_step10" / "genes_pre_step10.yaml"
GENES_0_3 = Path(__file__).parent / "fixtures" / "baseline_0.3" / "genes_0.3.yaml"
GENES_U2 = Path(__file__).parent / "fixtures" / "baseline_u2" / "genes_u2.yaml"
LEGACY_GENOMES = 200


def legacy_random_genomes(seed: int, n: int, table_path: Path = LEGACY_GENES) -> np.ndarray:
    """The first n random genomes the pre-step-10 table (71 genes) drew for seed, re-encoded into
    today's table (new genes at their defaults): the very designs the calibrated tests were tuned
    on, which the 86-gene table would otherwise silently replace with different ones."""
    table = yaml.safe_load(table_path.read_text(encoding="utf-8"))["genes"]
    u = np.random.default_rng(seed).random((n, len(table)))
    rows = []
    for row in u:
        physical: dict[str, object] = {}
        for gene, x in zip(table, row, strict=True):
            if gene["kind"] == "choice":
                choices = gene["choices"]
                physical[gene["name"]] = choices[min(int(x * len(choices)), len(choices) - 1)]
            else:
                physical[gene["name"]] = gene["lo"] + x * (gene["hi"] - gene["lo"])
        rows.append(encode(physical))
    return np.array(rows)


def u2_random_genomes(seed: int, n: int) -> np.ndarray:
    """The first n random genomes the U2 table (99 genes, smooth wings) drew for seed, re-encoded
    into today's table (the U3 genes at their defaults): the very designs the U1 / U2 tests were
    calibrated and pinned on, which the 101-gene table would otherwise replace."""
    return legacy_random_genomes(seed, n, GENES_U2)


@pytest.fixture(scope="session")
def legacy_genomes() -> np.ndarray:
    return legacy_random_genomes(PROPERTY_SEED, LEGACY_GENOMES)


@pytest.fixture(scope="session")
def genomes_0_3(population: int) -> np.ndarray:
    """The 1,000 random genomes the 0.3 table (86 genes) drew for the property seed, re-encoded
    into today's table (the U1 genes at their defaults): the population calibrated 0.3 tests
    were tuned on, which the wider table would otherwise replace."""
    return legacy_random_genomes(PROPERTY_SEED, population, GENES_0_3)


def property_genomes() -> np.ndarray:
    """The 1,000 seeded random genomes of the property tests."""
    return random_genomes(np.random.default_rng(PROPERTY_SEED), N_PROPERTY_GENOMES)


def shared_sets() -> dict[str, tuple[np.ndarray, Requirements]]:
    """Every decoded population the fixtures share, at full size (decode_cache.py --build)."""
    now, old = property_genomes(), legacy_random_genomes(PROPERTY_SEED, 1000, GENES_0_3)
    stub, small = brief_requirements("stub"), brief_requirements("small_boxes")
    return {
        "designs": (now, stub),
        "designs_small_boxes": (now[:SMALL_BOXES_GENOMES], small),
        "designs_0_3": (old, stub),
        "designs_0_3_small_boxes": (old[:SMALL_BOXES_GENOMES], small),
    }


@pytest.fixture(scope="session")
def sets() -> dict[str, tuple[np.ndarray, Requirements]]:
    return shared_sets()


def shared_rows(full: tuple[np.ndarray, Requirements], n: int) -> list[Design]:
    """The first n designs of a shared set: cut from the cached full set, or, when only the smoke
    rows are wanted and the full set is not there yet, decoded on their own."""
    genomes, brief = full
    have = cache_root() / code_key() / f"{set_key(genomes, brief)}.pkl"
    if n >= len(genomes) or have.is_file():
        return cached_decode(genomes, brief)[:n]
    return cached_decode(genomes[:n], brief)


@pytest.fixture(scope="session")
def designs(sets: dict[str, tuple[np.ndarray, Requirements]], population: int) -> list[Design]:
    return shared_rows(sets["designs"], population)


def use_small_grid(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test search with few cells: 200 random decodes before the first evaluation, not 2,000.
    Only the parent process reads the two values, so the workers need no patch."""
    table = load_table("constants")
    for key, value in (
        ("search_centroid_samples", SMALL_CENTROID_SAMPLES),
        ("search_cells", SMALL_CELLS),
    ):
        monkeypatch.setitem(table, key, {**table[key], "value": value})


@pytest.fixture
def small_grid(monkeypatch: pytest.MonkeyPatch) -> None:
    """The small search for one test."""
    use_small_grid(monkeypatch)


@pytest.fixture(scope="session")
def full_designs(sets: dict[str, tuple[np.ndarray, Requirements]]) -> list[Design]:
    """All 1,000 seeded random designs whatever the population param: for the few tests whose
    claim is statistical or an existence claim over the full draw (never cut to the smoke rows)."""
    return cached_decode(*sets["designs"])


@pytest.fixture(scope="session", params=BRIEFS)
def brief(request: pytest.FixtureRequest) -> Requirements:
    return brief_requirements(request.param)


@pytest.fixture(scope="session")
def decoded(
    brief: Requirements,
    req: Requirements,
    population: int,
    designs: list[Design],
    sets: dict[str, tuple[np.ndarray, Requirements]],
) -> list[Design]:
    if brief == req:
        return designs
    return shared_rows(sets["designs_small_boxes"], population)


@pytest.fixture(scope="session")
def decoded_0_3(
    brief: Requirements, population: int, sets: dict[str, tuple[np.ndarray, Requirements]]
) -> list[Design]:
    """genomes_0_3 decoded for the parametrised brief (the small-boxes brief: first rows only)."""
    stub = brief == brief_requirements("stub")
    return shared_rows(sets["designs_0_3" if stub else "designs_0_3_small_boxes"], population)


SAMPLE_BRIEF = Path(__file__).parent / "fixtures" / "brief_sample.yaml"


@pytest.fixture(scope="session")
def sample_brief() -> Brief:
    return load_brief(SAMPLE_BRIEF)


@pytest.fixture(scope="session")
def sample_req(sample_brief: Brief) -> Requirements:
    return derive(sample_brief)


@pytest.fixture(scope="session")
def conventional(sample_req: Requirements, sample_brief: Brief) -> Design:
    return baseline_prepared(sample_req, sample_brief.payload_mass_kg).design


@pytest.fixture(scope="session")
def conventional_t2(sample_req: Requirements, sample_brief: Brief) -> tuple[Design, CheckReport]:
    return evaluate(reference_genome(BASELINE), sample_brief, sample_req, 2)


@pytest.fixture(scope="session")
def conventional_tier2(conventional_t2: tuple[Design, CheckReport]) -> CheckReport:
    return conventional_t2[1]


@pytest.fixture(scope="session")
def sample_prepared(
    legacy_genomes: np.ndarray, sample_req: Requirements, sample_brief: Brief
) -> list[Prepared]:
    return [
        prepare(g, sample_req, sample_brief.payload_mass_kg)
        for g in legacy_genomes[:BALANCED_GENOMES]
    ]


def pytest_configure(config: pytest.Config) -> None:
    """Log every test result to test_runs/log.md as it finishes (tests/progress_log.py)."""
    config.pluginmanager.import_plugin("progress_log")
