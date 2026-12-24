---
name: forge
description: Design a novel, physics-checked small fixed-wing UAV from a mission sentence and deliver CAD, report and a 3D viewer. Use for "/forge setup", "/forge new <mission>", "/forge dry <mission>", "/forge controls [group]", "/forge status", "/forge refresh".
argument-hint: "setup | new <mission in plain words> | dry <mission> | controls [group] | status | refresh"
allowed-tools: Bash, Read, Write, Edit, Glob, AskUserQuestion, Agent
---

# aero-forge

Mode = first word of `$ARGUMENTS` (`setup`, `new`, `dry`, `controls`, `status`, `refresh`); the rest is the mission text.
The mission-to-controls procedure (brief, controls, checks, what to show) is `${CLAUDE_PLUGIN_ROOT}/skills/forge/controls-guide.md`: read it for `new`, `dry` and `controls`.

## Engine rules
- PY = `~/.aero-forge/venv/Scripts/python.exe` on Windows, `~/.aero-forge/venv/bin/python` elsewhere.
- Engine call = `PY -m aeroforge <cmd> ...`: one command per Bash call, no `cd`, `&&` or pipes.
- stdout is a JSON summary; exit 0 ok, 1 check failed, 2 bad input, 3 environment (→ run setup).
  A failure's JSON has `message` (one plain line) and `fix` (one thing to try): tell the user both,
  in your own words, instead of pasting the raw `error`.
- Read only JSON summaries and small JSON files. Never open STEP, GLB, STL or meshes.
- `search`, `refine` and `verify` take minutes to tens of minutes: run them with `run_in_background` and
  `timeout: 7200000` (the background default stops them at 10 min), then wait for the
  completion notice. Give every other engine call `timeout: 600000`.

## setup
1. `python "${CLAUDE_PLUGIN_ROOT}/scripts/setup_env.py"` (`python3` if `python` is missing;
   any Python ≥ 3.8). It creates the venv on Python 3.11, installs the engine, verifies imports,
   and reinstalls the engine when its version differs from this plugin's (`--check` only reports).
2. Report `venv_python` and `action` (create, reinstall, none) from its JSON, or the `error` and
   `fix` (exit 3 is the environment).

## refresh
Use when the plugin behaves like an old version (a stale copy is cached by version number).
1. `python "${CLAUDE_PLUGIN_ROOT}/scripts/refresh_plugin.py"` reports `stale`, both versions and
   the commands. Exit 0 = current: say so and stop.
2. If stale, ask the user, then run it with `--apply` (it clears the cached copy, updates the
   marketplace, reinstalls). Tell them to restart Claude Code, then run `/aero-forge:forge setup`.

## new
1. Brief and controls: follow controls-guide.md parts A and B. Id = short kebab-case slug of the
   mission; D = `designs/<id>` under the current folder (add `-2`, `-3` … if it exists). It writes
   `D/brief.yaml` with at most 15 tagged controls, checks it with `plan`, flags an infeasible
   mission with its reason, and shows the controls table. **Do not go on until the user says go.**
2. `PY -m aeroforge derive D/brief.yaml` (writes requirements.json). Exit 1 here means the plan
   check was skipped: give the check and error from the JSON, ask for a reworked brief, stop.
3. `PY -m aeroforge search D`, in the background. It reads the brief's `seed` and `randomness`;
   with no `seed` it draws a fresh one. Add `--seed S` or `--randomness R` only when the user
   asked for that value in this request. The JSON reports the `seed` and `randomness` used.
   If the JSON of `search`, `refine` or `verify` has a `warning`, or its `wall_clock_cutoffs` are
   not 0, tell the user in one line: the PC gave the engine too little processor time.
4. `PY -m aeroforge refine D`, in the background, then `PY -m aeroforge verify D`, in the
   background. `refine` repairs finalists that fail mass, power, energy, stall, stall order, static
   or trim (battery, wing area, aspect ratio, cruise speed, box layout; then sweep, twist and tail
   volume) and writes `D/refined.json` and `D/refined.md`; `verify` then judges the refined
   designs. Without `refined.json`, `verify` works as before. After a new `search`, run
   `refine` again: `verify` stops on a `refined.json` made from older finalists.
5. Read `D/verified.json`: the finalists to show = `critic_ids` (up to 3: only REPAIRED
   finalists when any exist; when none passes, only the one closest to passing and any that tie
   with it; `fallback` is true when none was accepted). `pick_note` is not empty when no finalist
   passes: give the user that line. For each id F: `PY -m aeroforge tunnel D --finalist F` (virtual wind tunnel, about
   30 s; a failure here is a warning, not a stop: `report` tries the pick again in step 7), then `PY -m aeroforge build D --finalist F`,
   then `PY -m aeroforge render D --finalist F`. If a build exits 1, replace F with the next id in
   `preferred` that is not already shown, keeping to REPAIRED ids while any are left.
6. Agent `aero-forge:visual-critic` with: the design dir D, the ids of step 5, their views
   `D/finalists/<F>/views/iso.png`, the user's mission sentence, the alienness dial and the
   brief's `critic_strangeness_weight` when it sets one. It writes `D/critique.json` (`pick`,
   per-finalist scores incl. `fit` with named reasons, `least_torpedo`). Then
   `PY -m aeroforge check-critique D --ids <the ids given>`; exit 2 = a field is missing or wrong:
   run the critic **once more**, telling it the error text; if the second file fails too, stop
   and show the error (never go on with an unchecked critique).
7. `PY -m aeroforge build D --full` (adopts the pick), `PY -m aeroforge render D`,
   `PY -m aeroforge report D`. report.md has Refine, Wind tunnel and Timings sections.
   `report` also writes `D/wind_tunnel.html` (about a minute): the pick in moving air, always, also
   for a LOOKS-ONLY pick. When the air could not be worked out it shows the model only and the
   report JSON says so in `wind_tunnel_note`: a warning, not a stop. A build exit 1 lists missing or uncontained internals: report it.
8. Reply: the absolute paths of `D/viewer.html` and `D/wind_tunnel.html`, then a 5-line summary from the JSON you have:
   (1) picked finalist + the critic's reason; (2) own mass against the mass target (derive JSON
   `mass_target_kg`) and battery;
   (3) failed checks of the pick (verify JSON `failed`, "all PASS" if none) and, when the pick
   was refined, its refine status with what changed (verify JSON `refine`, `D/refined.md`);
   (4) nearest reference and nearest past design with distances (report JSON);
   (5) warnings: `pick_note`, fallback, CAD errors, missing internals, `wind_tunnel_note` — or "no warnings". If the report JSON
   has a `looks_only` text, start the whole reply with it (report.md, viewer.html and wind_tunnel.html start with it).
   Then three more lines: panel count of the pick's body (`D/panels/panels.csv`, "none" for a smooth
   body), the `alienness` used, and the funnel's top filter (finalists.json `funnel`: the filter
   that removed most, with its count), plus the path to `D/panels/panels.svg` when it exists.
   Then one line: the search `seed` and `randomness` (search JSON), so the run can be replayed.
   Then one line: the total run time and the slowest stage (report.md "Timings"; every engine
   command records its wall time in `D/timings.json`), against the estimate shown before go.

## dry
controls-guide.md part C. Write the brief and run `plan` (it decodes 20 genomes). No question, no
search, no files beyond `D/brief.yaml`. Reply with the table, the verdict and the dry-run counts.

## controls
controls-guide.md part C: `PY -m aeroforge controls [--group G]`, shown in rank order.

## status
Glob `designs/*/brief.yaml` under the current folder. For each D list one line:
`<id> — <stage>` where stage is the last present of brief.yaml, requirements.json,
finalists.json, verified.json, critique.json, assembly.step, viewer.html; add the viewer path
when it exists. No engine calls.
