# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

aero-forge is a Claude Code plugin (`plugin/`) plus its Python engine
(`plugin/engine/src/aeroforge/`). A mission sentence becomes a brief with up to 15 controls, a
quality-diversity search finds novel small fixed-wing UAVs, and the engine delivers CAD, a panel
cut list, renders, `report.md` and `viewer.html`. Claude never writes geometry: size comes from
physics, shape from search, geometry from code. The repo root is also the plugin marketplace
(`.claude-plugin/marketplace.json`).

## Commands

Setup (once per machine; Python 3.11 venv in `~/.aero-forge/venv`, about 7 min):

```
python plugin/scripts/setup_env.py --dev      # editable install with pytest and ruff
claude plugin validate ./plugin
```

Run everything else from `plugin/engine` with the venv's Python
(`~/.aero-forge/venv/Scripts/python.exe` on Windows, `bin/python` elsewhere), written `PY` here:

```
PY -m aeroforge --help
PY -m pytest -m "smoke and not timing" # quick tests, about 70 s: run after every edit
PY -m pytest tests/test_vec3.py        # one file; add ::test_name for one test
PY -m ruff check .
PY -m ruff format --check .
```

From the repo root, with any Python:

```
python plugin/scripts/run_tests.py --cloud                 # full run of HEAD on GitHub's machines
python plugin/scripts/run_tests.py --cloud --failed NAME   # only what run NAME left red
python plugin/scripts/run_tests.py --cloud --release       # full-size tier, before a version tag
python plugin/scripts/run_tests.py --here                  # full run on this PC (no internet)
```

- **Never wait for a test.** Commit, start the full run in the background, and write the next
  step's code. Do not poll it. When it ends, read only `test_runs/<name>/summary.txt` (15 lines);
  for a red test, its entry in `failures.txt` there. The run uses its own checkout of the commit.
- **Use both computers.** The full run goes to the cloud, so the laptop is free for a design run.
  On the laptop, run one heavy job at a time: the per-candidate timeout has a wall-clock limit.
- Markers: `slow`, `release` (left out unless `-m release`), `timing` (runs alone), `windows`,
  `laptop`. The shared random designs are decoded once into `~/.aero-forge/test_cache/`.

- **Check which code is being imported.** The venv is shared per user, and its editable install
  may point at a different clone, in which case tests and the CLI silently run that clone.
  `PY -c "import aeroforge; print(aeroforge.__file__)"` shows it. Setting `PYTHONPATH=src`
  (PowerShell: `$env:PYTHONPATH='src'`) makes this repo's code win without reinstalling.
- Every pytest run appends to `test_runs/log.md` (not in git). `testUpdate_1.1.md` is the old log
  (2.2 MB): never open it.
- A test module joins the smoke tier by being listed in `SMOKE_MODULES` in `tests/conftest.py`.
- Ruff: line length 100, and `ANN` rules are on, so functions need type annotations.

## Architecture

**Command pipeline**, one design directory (`designs/<id>/`, gitignored) passed between commands:

`brief.yaml` → `derive` (`requirements.json`) → `search` (`finalists.json`) → `refine`
(`refined.json`) → `verify` (`verified.json`) → `build`/`render --finalist F` → visual critic
(`critique.json`) → `build --full` → `report` (`report.md`, `viewer.html`, `wind_tunnel.html`).

`tunnel` (virtual wind tunnel, VLM) writes `tunnel/<finalist>.json` beside these. `report` also writes
`wind_tunnel.html`, the pick in moving air: `tunnel_shape.py` (panels), `tunnel_panels.py` (air),
`tunnel_page.py` (page). It is for looks; its numbers come from the tunnel file.

**Teams** (plan 4): `designs/<team>/team.yaml` (`team.py`) plus one normal design directory per type.
`team-plan` → `team-run` (`team_work.py` in its own process, `team_state.json`) → critic per type →
`team-finish` (`team.md`, `team.html`, `modules.yaml`, `team_parts.csv`). Docking is `docked.py` and
`dock_*.py`, modules `split.py`, `joints.py` and `modules.py`, bought parts `parts_fit.py`. Their
numbers are in `module_rules.yaml`, `parts.yaml` and `team_page_rules.yaml`.

**Design evaluation**, the core that spans many modules:

- `genome.decode(genome, requirements)` turns a vector into a frozen pydantic `Design`
  (`models.py`: SI units, degrees), applying the control bounds and repairs. Geometry, styling,
  descriptors and mass all read the `Design`, not the genome.
- `prepare.py` balances it (body shift, fin sizing, box slide) before `checks.py` scores normalised
  margins (>= 0 passes). Aero is tier 1 (AeroBuildup) or tier 2 (VLM).
- **Two mass bases.** `baseline` judges at the MTOW derived from the brief; `own` at the sum of the
  design's component masses. `search` stays on `baseline`; `refine` repairs finalists at `own`.
- `search.py` is a CVT archive (pyribs) over the 25-number geometric descriptor (`descriptor.py`).

**Data-driven tuning.** Constants, genes, controls, layouts and checks are tables in
`aeroforge/data/*.yaml`, loaded through `constants.py`. Entries carry `value`, `unit`, `source`.
Controls are resolved (`resolve.py`) into gene bounds (`bounds.py`).

**CLI contract** (`cli.py`), which the skill depends on: stdout is a JSON summary; exit 0 ok,
1 check or design failed, 2 bad input, 3 environment; failures carry `message` and `fix`. Heavy
imports are deferred (inside dispatch functions, or `lazy.py`) so light commands start fast.

**Plugin layer.** `skills/forge/SKILL.md` drives `/forge` (`controls-guide.md` maps a mission to
controls), `agents/visual-critic.md` picks a finalist, `hooks/` validates `designs/**/brief.yaml`
after each write, and `scripts/` holds setup and cache refresh.

## Status

2.0.0 is built and waits for the user's gates (`Fix/gates_pending.md`); 1.1 is the released version.
**The active plan is `Fix/plan4.md`** (T1-T8: any number of drones); read its Goal, Rules and the
current step only. 1.1 was P1-P7 (`plan2.md`, an old reference).
P8-P12 come after plan 4 (`Fix/plan3.md`; WIP on `p8-wip` and `p9-wip`, not merged). `cg_rule.py` places the CG in refine, verify, tunnel and check, never in the
search. The OpenFOAM trial is parked on branch
`p6-cfd`; no check or viewer uses it. `Fix/validation.md` lists the known biases against real
aircraft. `missing_mass.py` adds itemized masses on the own-mass basis only.

## Project rules

From `Fix/plan4.md` (its Rules win) and the README:

- Branch `tN-wip` from the step before, commit after each build item (`tN: …`), push the branch,
  and log each step in `CHANGELOG.md` (15 lines at most). Merge to main only when the full run is
  green and the user has passed the step's gate. Questions go in `Fix/gates_pending.md`.
- **Stop and ask** before changing any frozen or reference value (`tests/fixtures/baseline_*`,
  `winners/`, `reference.yaml` outputs) or anything that would slow the search stage.
- If a plan Decision goes unanswered, take the recommended option and say so at the top of that
  step's CHANGELOG entry.
- Assumed constants go in yaml, marked `# assumed` or with an "assumed" `source`.
- No silent dead controls: every control either acts or leaves a decoder or report note.
- Gates decode the committed `tests/fixtures/p1_ref/`; they never re-run a search (results differ
  between PCs).
- A shipped change bumps the version in `plugin.json`, `marketplace.json` and `pyproject.toml`
  together: Claude Code caches installed plugins by version.

## Missing documents

`plan2.md` sits at the repo root, although older text calls it `Fix/plan2.md`. `RULES.md`,
`Fix/plan.md`, `Fix/SYSTEM_BAREBONES.md` and `Fix/design_eval_coastline.md` are not in this repo;
the SPEC cited in docstrings as `SPEC §N` is `SPEC.md`. For current status and known failures, read
"1.1.0" and "Known issues" in `CHANGELOG.md`.
