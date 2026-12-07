# aero-forge bundle (v1.0.0)

Self-contained copy of the Claude Code plugin and its Python engine (tracked files of `plugin/` at the repo tip, plus the marketplace file). Nothing outside this folder is needed except Python >= 3.8 and internet access for the first setup (it installs Python 3.11 via uv and the pinned dependencies into `~/.aero-forge/venv`, about 7 min).

1. In Claude Code, from this folder: `/plugin marketplace add ./` then `/plugin install aero-forge@aero-forge-market`
2. `/aero-forge:forge setup`
3. `/aero-forge:forge new <your mission>`

Engine only (no Claude Code): `python plugin/scripts/setup_env.py --dev`, then `~/.aero-forge/venv/Scripts/python.exe -m aeroforge --help` (POSIX: `bin/python`) from `plugin/engine`.
Validate the plugin: `claude plugin validate ./plugin`.
