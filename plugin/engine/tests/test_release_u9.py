"""U9: release 1.0.0 (versions, migration, self-update, start-up, plain errors, self-containment)."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from types import ModuleType

import pytest

import aeroforge
from aeroforge.descriptor import DESC_SIZE, DESC_VERSION
from aeroforge.errors import GeometryError
from aeroforge.facet_ends import FacetError
from aeroforge.genetable import genome_length
from aeroforge.migrate import MARKER_FILE, migrate_home
from aeroforge.plain import SETUP_FIX, explain, explain_text

REPO = Path(__file__).resolve().parents[3]
PLUGIN = REPO / "plugin"
BRIEF = Path(__file__).parent / "fixtures" / "brief_sample.yaml"
START_LIMIT_S = 3.0


def _load_script(name: str) -> ModuleType:
    """A plugin script (not a package) imported by path."""
    spec = importlib.util.spec_from_file_location(name, PLUGIN / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "aeroforge", *args],
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    )


def test_all_manifests_carry_the_same_version() -> None:
    plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    pyproject = (PLUGIN / "engine" / "pyproject.toml").read_text(encoding="utf-8")
    versions = {plugin["version"], market["plugins"][0]["version"], market["metadata"]["version"]}
    assert versions == {"1.0.0"}
    assert 'version = "1.0.0"' in pyproject


def test_descriptions_name_the_1_0_features() -> None:
    plugin = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    text = plugin["description"].lower()
    assert all(word in text for word in ("mission", "flat-panel", "controls", "alienness"))


def test_installed_engine_reports_a_version() -> None:
    assert aeroforge.__version__ != "0.0.0"


def _history_row(desc_len: int, version: int | None) -> str:
    row: dict[str, object] = {"id": "d", "desc": [0.0] * desc_len}
    if version is not None:
        row["desc_version"] = version
    return json.dumps(row) + "\n"


def test_migration_moves_an_old_history_and_starts_a_new_one(tmp_path: Path) -> None:
    old = _history_row(16, None) + _history_row(DESC_SIZE, DESC_VERSION)
    (tmp_path / "history.jsonl").write_text(old, encoding="utf-8")
    moved = migrate_home(tmp_path, date(2026, 12, 1))
    assert [m.copy for m in moved] == ["history.2026-12-01.jsonl"]
    assert (tmp_path / "history.2026-12-01.jsonl").read_text(encoding="utf-8") == old
    assert (tmp_path / "history.jsonl").read_text(encoding="utf-8") == ""


def test_migration_keeps_a_current_history_in_place(tmp_path: Path) -> None:
    current = _history_row(DESC_SIZE, DESC_VERSION)
    (tmp_path / "history.jsonl").write_text(current, encoding="utf-8")
    assert migrate_home(tmp_path, date(2026, 12, 1)) == []
    assert (tmp_path / "history.jsonl").read_text(encoding="utf-8") == current


def test_migration_moves_a_marks_file_of_another_genome_length(tmp_path: Path) -> None:
    stale = {"items": [{"genome": [0.0] * (genome_length() - 5)}]}
    fresh = {"items": [{"genome": [0.0] * genome_length()}]}
    (tmp_path / "marks_old.json").write_text(json.dumps(stale), encoding="utf-8")
    (tmp_path / "marks_new.json").write_text(json.dumps(fresh), encoding="utf-8")
    moved = migrate_home(tmp_path, date(2026, 12, 1))
    assert [m.source for m in moved] == ["marks_old.json"]
    assert (tmp_path / "marks_old.2026-12-01.json").is_file()
    assert (tmp_path / "marks_new.json").is_file()


def test_migration_runs_once_and_never_overwrites_a_dated_copy(tmp_path: Path) -> None:
    (tmp_path / "history.2026-12-01.jsonl").write_text("keep\n", encoding="utf-8")
    (tmp_path / "history.jsonl").write_text(_history_row(16, None), encoding="utf-8")
    moved = migrate_home(tmp_path, date(2026, 12, 1))
    assert moved[0].copy == "history.2026-12-01.1.jsonl"
    assert (tmp_path / "history.2026-12-01.jsonl").read_text(encoding="utf-8") == "keep\n"
    assert (tmp_path / MARKER_FILE).read_text(encoding="utf-8").strip() == aeroforge.__version__
    (tmp_path / "history.jsonl").write_text(_history_row(16, None), encoding="utf-8")
    assert migrate_home(tmp_path, date(2026, 12, 2)) == []  # marker set: nothing moves again


def test_a_version_mismatch_plans_a_reinstall_without_changing_anything() -> None:
    setup = _load_script("setup_env")
    setup.engine_version = lambda _py: "0.3.0"  # the venv holds an older engine
    decided = setup.plan(dev=False)
    assert decided["action"] == "reinstall"
    assert decided["plugin_version"] == "1.0.0"
    assert decided["engine_version"] == "0.3.0"


def test_matching_versions_plan_no_action() -> None:
    setup = _load_script("setup_env")
    setup.engine_version = lambda _py: setup.plugin_version()
    setup.is_target_python = lambda _exe: True
    setup.venv_python = lambda _dir: Path(sys.executable)
    assert setup.plan(dev=False)["action"] == "none"
    assert setup.plan(dev=False, force=True)["action"] == "reinstall"


def test_check_flag_is_a_dry_run() -> None:
    proc = subprocess.run(
        [sys.executable, str(PLUGIN / "scripts" / "setup_env.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert json.loads(proc.stdout)["action"] in ("create", "reinstall", "none")


def _fake_registry(tmp_path: Path, installed_text: str) -> Path:
    plugins = tmp_path / "plugins"
    source = tmp_path / "market" / "plugin"
    cached = plugins / "cache" / "aero-forge-market" / "aero-forge" / "1.0.0"
    for root in (source, cached):
        (root / ".claude-plugin").mkdir(parents=True)
        (root / ".claude-plugin" / "plugin.json").write_text('{"version": "1.0.0"}')
    (source / "skills.md").write_text("new instructions")
    (cached / "skills.md").write_text(installed_text)
    markets = {"aero-forge-market": {"installLocation": str(tmp_path / "market")}}
    installed = {
        "plugins": {
            "aero-forge@aero-forge-market": [{"installPath": str(cached), "version": "1.0.0"}]
        }
    }
    (plugins / "known_marketplaces.json").write_text(json.dumps(markets))
    (plugins / "installed_plugins.json").write_text(json.dumps(installed))
    return plugins


def test_refresh_detects_a_stale_copy_with_an_unchanged_version(tmp_path: Path) -> None:
    refresh = _load_script("refresh_plugin")
    stale = refresh.status(_fake_registry(tmp_path, "old instructions"))
    assert stale["stale"] is True
    assert stale["installed_version"] == stale["source_version"]
    assert any("plugin install" in c for c in stale["commands"])


def test_refresh_reports_a_current_copy_as_not_stale(tmp_path: Path) -> None:
    refresh = _load_script("refresh_plugin")
    assert refresh.status(_fake_registry(tmp_path, "new instructions"))["stale"] is False


def test_refresh_without_an_install_names_the_problem(tmp_path: Path) -> None:
    refresh = _load_script("refresh_plugin")
    (tmp_path / "known_marketplaces.json").write_text("{}")
    (tmp_path / "installed_plugins.json").write_text('{"plugins": {}}')
    with pytest.raises(refresh.RegistryError, match="not installed"):
        refresh.status(tmp_path)


def test_validate_starts_in_under_three_seconds() -> None:
    _cli("validate", str(BRIEF))  # warm the file cache; the limit is for a normal start
    start = time.perf_counter()
    proc = _cli("validate", str(BRIEF))
    elapsed = time.perf_counter() - start
    assert proc.returncode == 0
    assert elapsed < START_LIMIT_S


def test_light_commands_do_not_import_the_slow_libraries() -> None:
    code = (
        "import sys, aeroforge.cli as c; "
        "c.main(['controls']); "
        "slow = [m for m in ('cadquery', 'aerosandbox', 'ribs', 'trimesh') if m in sys.modules]; "
        "print(slow)"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert proc.stdout.strip().endswith("[]")


def test_a_facet_error_gets_a_one_line_message_and_a_fix() -> None:
    plain = explain(FacetError("shape break between stations"))
    assert "flat-panel" in plain.message
    assert "\n" not in plain.line()
    assert plain.fix


def test_an_aero_error_a_timeout_and_a_geometry_error_each_have_a_message() -> None:
    from aeroforge.aero import AeroError

    assert "aerodynamics" in explain(AeroError("no lift slope")).message
    assert explain_text("timed out after 120 s") is not None
    assert "CAD" in explain(GeometryError("prop1", "expected 1 solid")).message


def test_an_infeasible_brief_names_its_check_and_a_fix() -> None:
    from aeroforge.derive import InfeasibleError

    plain = explain(InfeasibleError("stall", "stall speed needs 3 m2"))
    assert "stall" in plain.message
    assert "span_max" in plain.fix


def test_an_environment_error_tells_the_user_to_run_setup() -> None:
    assert explain(ModuleNotFoundError("No module named 'cadquery'")).fix == SETUP_FIX


def test_a_bad_brief_exits_2_with_a_message(tmp_path: Path) -> None:
    bad = tmp_path / "brief.yaml"
    bad.write_text("mission: [unclosed\n", encoding="utf-8")
    proc = _cli("validate", str(bad))
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["error"]


def _copy_working_tree(dest: Path) -> None:
    """Every tracked or untracked-not-ignored file, as `git archive` of the working tree."""
    files = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")
    for name in filter(None, files):
        src = REPO / name
        if src.is_file() and not name.startswith("designs/"):
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / name)


def test_a_copy_of_the_tree_runs_validate_controls_and_derive(tmp_path: Path) -> None:
    _copy_working_tree(tmp_path)
    engine_src = tmp_path / "plugin" / "engine" / "src"
    env = {"PYTHONPATH": str(engine_src)}
    brief = tmp_path / "plugin" / "engine" / "tests" / "fixtures" / "brief_sample.yaml"
    where = _cli("--help", env=env)
    assert where.returncode == 0
    probe = subprocess.run(
        [sys.executable, "-c", "import aeroforge;print(aeroforge.__file__)"],
        capture_output=True,
        text=True,
        env={**os.environ, **env},
    )
    assert str(tmp_path) in probe.stdout  # the copy's engine ran, not the editable install
    out = tmp_path / "requirements.json"
    runs = [
        _cli("validate", str(brief), env=env),
        _cli("controls", "--brief", str(brief), env=env),
        _cli("derive", str(brief), "--out", str(out), env=env),
    ]
    assert [r.returncode for r in runs] == [0, 0, 0]
    assert out.is_file()
    assert (tmp_path / "plugin" / "skills" / "forge" / "controls-guide.md").is_file()
