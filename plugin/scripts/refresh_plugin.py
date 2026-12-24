"""Detect and repair a stale installed copy of this plugin (Claude Code caches it by version).

Compares the installed copy's files with the marketplace source. Default is a report only;
`--apply` clears the cached copy and reinstalls. Standard library only. Exit 0 current or
refreshed, 1 stale (report mode), 3 cannot read the Claude Code plugin registry.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

PLUGIN = "aero-forge"
MARKET = "aero-forge-market"
PLUGINS_DIR = Path.home() / ".claude" / "plugins"
# what Claude Code loads from a plugin copy; the engine lives in the venv and is version-checked
LOADED_DIRS = ("skills", "agents", "hooks", "scripts", ".claude-plugin")
SKIP_SUFFIXES = {".pyc"}


class RegistryError(Exception):
    """The Claude Code plugin registry files are missing or unreadable."""


def tree_hash(root: Path) -> str:
    """SHA-256 over relative paths and bytes of the files Claude Code loads from a plugin copy."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        loaded = rel.parts and rel.parts[0] in LOADED_DIRS and "__pycache__" not in rel.parts
        if path.is_file() and loaded and path.suffix not in SKIP_SUFFIXES:
            digest.update(rel.as_posix().encode())
            digest.update(
                path.read_bytes().replace(bytes([13, 10]), bytes([10]))
            )  # CRLF and LF hash alike
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    """Parsed JSON file, RegistryError when it cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RegistryError(f"cannot read {path}: {exc}") from exc


def locate(plugins_dir: Path) -> tuple[Path, Path, str]:
    """(marketplace source plugin dir, installed copy dir, installed version)."""
    markets = read_json(plugins_dir / "known_marketplaces.json")
    installed = read_json(plugins_dir / "installed_plugins.json")
    entry = installed.get("plugins", {}).get(f"{PLUGIN}@{MARKET}")
    if MARKET not in markets or not entry:
        raise RegistryError(f"{PLUGIN}@{MARKET} is not installed: run the install steps in README")
    source = Path(markets[MARKET]["installLocation"]) / "plugin"
    return source, Path(entry[0]["installPath"]), str(entry[0]["version"])


def status(plugins_dir: Path = PLUGINS_DIR) -> dict:
    """Source and installed versions, whether the installed files differ, and the fix commands."""
    source, installed, version = locate(plugins_dir)
    source_version = read_json(source / ".claude-plugin" / "plugin.json")["version"]
    stale = version != source_version or tree_hash(source) != tree_hash(installed)
    commands = [
        f"claude plugin marketplace update {MARKET}",
        f"claude plugin uninstall {PLUGIN}@{MARKET}",
        f"claude plugin install {PLUGIN}@{MARKET}",
    ]
    return {
        "stale": stale,
        "source_version": source_version,
        "installed_version": version,
        "installed_path": str(installed),
        "commands": commands if stale else [],
    }


def apply(plugins_dir: Path = PLUGINS_DIR) -> dict:
    """Delete the cached copy, then update, uninstall and install the plugin through the CLI."""
    summary = status(plugins_dir)
    if not summary["stale"]:
        return summary
    cached = Path(summary["installed_path"])
    if cached.is_dir() and plugins_dir / "cache" in cached.parents:
        shutil.rmtree(cached)
    claude = shutil.which("claude")
    if claude is None:
        raise RegistryError("the `claude` command is not on PATH: run the commands above by hand")
    for command in summary["commands"]:
        proc = subprocess.run(
            [claude, *command.split()[1:]],
            capture_output=True,
            encoding="utf-8",  # what `claude` prints; the Windows default (cp1252) cannot read it
            errors="replace",
        )
        if proc.returncode != 0:
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
            raise RegistryError(f"`{command}` failed: " + " | ".join(tail))
    return {
        **summary,
        "stale": False,
        "refreshed": True,
        "restart": "restart Claude Code",
    }


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="clear the cache and reinstall")
    args = parser.parse_args()
    try:
        summary = apply() if args.apply else status()
    except RegistryError as err:
        print(json.dumps({"ok": False, "error": str(err)}, indent=2))
        return 3
    print(json.dumps(summary, indent=2))
    return 1 if summary["stale"] else 0


if __name__ == "__main__":
    sys.exit(main())
