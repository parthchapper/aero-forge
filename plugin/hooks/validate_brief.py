"""PostToolUse hook: validate designs/**/brief.yaml and designs/**/team.yaml with the engine.

Reads the hook JSON on stdin. Exit 0 for any other path or a valid file; exit 2 with at most
5 lines on stderr for an invalid one (Claude Code feeds them back to the model); exit 1 when
the engine cannot be imported (setup not run). Runs on the engine venv Python.
"""

import json
import sys
from pathlib import PureWindowsPath

DESIGNS_DIR, BRIEF_NAME, TEAM_NAME = "designs", "brief.yaml", "team.yaml"
MAX_LINES = 5
NO_MISSION = "give exactly one of endurance_min and range_km"
EXIT_OK, EXIT_ENV, EXIT_BLOCK = 0, 1, 2


def brief_path(event: dict) -> str | None:
    """The written file when it is designs/**/brief.yaml or team.yaml, else None."""
    raw = (event.get("tool_input") or {}).get("file_path")
    if not isinstance(raw, str):
        return None
    # PureWindowsPath splits on both separators, so one rule covers every OS.
    parts = PureWindowsPath(raw).parts
    if parts[-1:] not in ((BRIEF_NAME,), (TEAM_NAME,)) or DESIGNS_DIR not in parts[:-1]:
        return None
    return raw


def errors(path: str) -> list[str]:
    """Problems in the brief file; empty when it validates."""
    import yaml
    from pydantic import ValidationError

    from aeroforge.models import Brief

    try:
        with open(path, encoding="utf-8") as f:
            raw = yaml.safe_load(f)
        Brief.model_validate(raw)
    except (OSError, yaml.YAMLError) as exc:
        return [f"{type(exc).__name__}: {exc}"]
    except ValidationError as exc:
        if [e["msg"] for e in exc.errors()] == [f"Value error, {NO_MISSION}"] and in_team(path):
            return []  # team.yaml's job gives the range or endurance (plan 4 T4)
        return [f"{'.'.join(map(str, e['loc'])) or 'brief'}: {e['msg']}" for e in exc.errors()]
    return []


def in_team(path: str) -> bool:
    """True for the brief of a type of a team that leaves out both range and endurance."""
    from pathlib import Path

    text = Path(path).read_text(encoding="utf-8")
    left_out = "endurance_min" not in text and "range_km" not in text
    return left_out and (Path(path).parent.parent / TEAM_NAME).is_file()


def team_errors(path: str) -> list[str]:
    """What is wrong in the team file and how to fix it; empty when it is fine."""
    from pathlib import Path

    from aeroforge.team import TeamError, load_team

    try:
        load_team(Path(path))
    except TeamError as exc:
        return [str(exc), f"fix: {exc.fix}"]
    return []


def main() -> int:
    """Hook entry point."""
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return EXIT_OK
    path = brief_path(event) if isinstance(event, dict) else None
    if path is None:
        return EXIT_OK
    try:
        team = PureWindowsPath(path).name == TEAM_NAME
        found = team_errors(path) if team else errors(path)
    except ImportError as exc:
        print(f"aero-forge engine missing ({exc}); run /forge setup", file=sys.stderr)
        return EXIT_ENV
    if not found:
        return EXIT_OK
    what = "team file" if team else f"brief ({len(found)} problem(s))"
    head = f"invalid {what} {path}; fix and rewrite it:"
    print("\n".join([head, *found][:MAX_LINES]), file=sys.stderr)
    return EXIT_BLOCK


if __name__ == "__main__":
    sys.exit(main())
