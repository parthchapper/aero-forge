"""P1 determinism item: the candidate time limit is CPU time, so the same seed and worker count
give the same finalists on an idle machine and beside CPU-heavy processes."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import SAMPLE_BRIEF, sized

from aeroforge.models import Requirements
from aeroforge.paths import HISTORY_FILE
from aeroforge.physics_cli import BRIEF_FILE, REQUIREMENTS_FILE
from aeroforge.search_cli import FINALISTS_FILE, run_search, worker_pool

BUDGET, SEED, WORKERS, RANDOMNESS = 60, 5, 4, 0.5
HOG = "import time\nt = time.time()\nwhile time.time() - t < 3600: pass\n"


def _folder(tmp: Path, req: Requirements) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SAMPLE_BRIEF, tmp / BRIEF_FILE)
    (tmp / REQUIREMENTS_FILE).write_text(req.model_dump_json(), encoding="utf-8")
    return tmp


@pytest.mark.slow
@pytest.mark.parametrize("grid", sized("small", "full"))
def test_same_seed_gives_the_same_finalists_idle_and_under_cpu_load(
    sample_req: Requirements, tmp_path: Path, grid: str, request: pytest.FixtureRequest
) -> None:
    if grid == "small":
        request.getfixturevalue("small_grid")
    history = tmp_path / HISTORY_FILE
    idle_dir, busy_dir = (
        _folder(tmp_path / "idle", sample_req),
        _folder(tmp_path / "busy", sample_req),
    )
    with worker_pool(WORKERS) as pool:
        run_search(pool, idle_dir, SEED, BUDGET, history, RANDOMNESS)
    hogs = [
        subprocess.Popen([sys.executable, "-I", "-c", HOG])
        for _ in range(2 * (os.cpu_count() or 2))
    ]
    try:
        with worker_pool(WORKERS) as pool:
            run_search(pool, busy_dir, SEED, BUDGET, history, RANDOMNESS)
    finally:
        for proc in hogs:
            proc.kill()
            proc.wait()
    assert (idle_dir / FINALISTS_FILE).read_bytes() == (busy_dir / FINALISTS_FILE).read_bytes()
