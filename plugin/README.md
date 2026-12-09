# aero-forge 1.0

Claude Code plugin that designs one novel, physics-checked small fixed-wing UAV from a mission
sentence. Size comes from physics, shape from a quality-diversity search, geometry from code:
Claude never writes geometry. Bodies can be **flat-panel** (straight edges and flat sheets, so
the skin can be cut from board), wings can be faceted, and about 100 **controls** (an
`alienness` dial, payload, speeds, body panel count, layouts allowed, filters) steer the search.
You get CAD with internals, a cut list, rendered views, a report and a self-contained 3D viewer.

## Install
```
/plugin marketplace add ./          # from the repository root
/plugin install aero-forge@aero-forge-market
/aero-forge:forge setup             # one time: Python 3.11 venv in ~/.aero-forge/venv
```
Setup needs any Python 3.8 or newer on PATH; it finds Python 3.11 or installs it with `uv`.
The engine (aerosandbox, CadQuery, pyribs, trimesh) is a large download on first setup.

### Updating
- Run `/aero-forge:forge setup` again: it compares the engine's version with the plugin's and
  reinstalls the engine when they differ (`python plugin/scripts/setup_env.py --check` only reports).
- If the plugin itself looks old (for example an old `/forge` menu): Claude Code caches an
  installed plugin by version number, so a changed file under the same version stays stale.
  `/aero-forge:forge refresh` (or `python plugin/scripts/refresh_plugin.py`) compares the cached
  copy with the marketplace source; `--apply` clears the cache and reinstalls. Restart Claude
  Code afterwards. Bump the version in `plugin.json`, `marketplace.json` and `pyproject.toml`
  together for every shipped change.
- The first 1.0 run moves a `history.jsonl` or marks file that has the old descriptor or genome
  size to a dated copy (`history.2026-12-01.jsonl`) and starts a new one. Nothing is deleted.

## Use
- `/aero-forge:forge new <mission>`: writes `designs/<id>/brief.yaml` with the controls your
  words imply, shows them in a table, and waits for your go before the search runs.
  - "A hand-launched survey plane carrying a 0.5 kg camera in an 18 x 10 x 7 cm box, 2.2 m span
    at most, 18 m/s cruise, one hour aloft. Make it look nothing like a normal plane."
  - "A catapult-launched dash drone: 50 g payload in a 10 cm cube, 3 m span at most, 80 m/s dash.
    Flat panels only, about 40 of them, canard or tandem."
- `/aero-forge:forge dry <mission>`: same brief and table, no search (decodes 20 genomes inside
  the bounds so you see what the controls allow).
- `/aero-forge:forge controls [group]`: the controls in rank order with range, default and effect.
- `/aero-forge:forge status`, `/aero-forge:forge refresh`, `/aero-forge:forge setup`.

## Outputs (`designs/<id>/`)
`brief.yaml requirements.json design.yaml genome.json finalists.json verified.json check.json
critique.json views/{iso,top,front,side}.png parts/*.step assembly.step assembly.glb report.md
viewer.html` and, for flat-panel bodies and faceted wings, `panels/panels.csv` (one row per
sheet to cut: part, area, edge lengths, bevel angles) and `panels/panels.svg` (every sheet laid
flat and numbered). `panels.csv` is the authority for what to cut: the STEP file keeps the
triangulated faces of a merged sheet.
- `report.md`: each check PASS or FAIL with margin, the controls table, the funnel (what each
  filter removed), novelty, seed, assumed constants. Designs that fail mass, power or efficiency
  carry a LOOKS-ONLY banner.
- `refined.md`: what `refine` changed per finalist (REPAIRED, REPAIRED (LOOK ADJUSTED), PARTIAL, CANNOT REPAIR with its blocking check), before and after checks, gene changes. Repaired finalists rank first in `verify`. `finalists.json` is never edited.
- `viewer.html`: opens from disk; click a part for its name and design fields.
- Delivered designs are appended to `~/.aero-forge/history.jsonl`; the next design must differ.

## Run time
A 700-candidate search took about 7.5 minutes on a laptop (10 workers); the default 4,000 should take about 40 minutes (estimated from the 700 run, not timed; it varies with the brief and CPU), mostly decoding flat-panel bodies. `search`, `refine` and `verify` run in the background. `refine` timing: see the CHANGELOG (P3 gate run). Starting `validate`, `controls` and `derive` takes about 2 s.

## Errors
Every failure prints JSON with `message` (one plain line) and `fix` (one thing to try). Exit
codes: 0 ok, 1 check or design failed, 2 bad input (names the field or control), 3 environment
(run `/aero-forge:forge setup`).

## Parts
- `skills/forge/SKILL.md` and `controls-guide.md`: the `/forge` workflow and the mission-to-controls procedure.
- `agents/visual-critic.md`: scores three finalist renders and picks one.
- `hooks/`: validates `designs/**/brief.yaml` after every write.
- `engine/`: the Python package (`python -m aeroforge <cmd>`); `scripts/`: `setup_env.py`, `refresh_plugin.py`.

## Limits
Conceptual design only: low-order aerodynamics, analytic structure and mass estimates. Faceted
wings are the smooth parent section plus an assumed corner drag; strict edge alignment is exact
for wings and tails but best effort for bodies. Some bodies give up panels when they cannot
hold the design (noted in the report). The search can deliver fewer finalists than asked at a
high `alienness` (it says so and never pads). Not flight-cleared: check every design before
building or flying it.
