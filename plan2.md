# aero-forge Plan 2: refine, wind tunnel, validation (P1–P7)

**Finished at P7 (v1.1.0, 2026-12-22).** P8–P12 (printable parts, organic structure, release 1.2) moved to `Fix/plan3.md`, which is self-contained. This file is history: read it for reference only.

`Fix/plan.md` (U0–U10, the 1.0 upgrade) is finished history; read it only for reference. Steps here are numbered P1–P7 and are independent of the old U numbers.

Order: P1 → P2 → P3 → P4 → P5 → P6 → P7 (tag v1.1.0).

Time impact (default run, measured machine): search unchanged (~40 min at the default budget); refine ≤15 min; tunnel ~6 min (top 3).

This file is self-contained. A fresh Claude Code session on any machine, with no chat history, must be able to run any step from this file and the repo alone.

## Context (read first, every step)

**What aero-forge is.** A Claude Code plugin plus a Python engine (`plugin/engine/src/aeroforge/`). It turns a mission sentence into ≤15 controls, searches thousands of genomes, and delivers 10 finalists with CAD, a panel cut list, report.md and viewer.html. v1.0.0 is tagged on GitHub `parthchapper/aero-forge`.

**The problem 1.1 solves.** The 1.0 search is fast, but it judges every design at a *baseline* mass (the MTOW derived from the brief), not at the design's own component mass. Mass closure is also not on the pass bar. The result is that on a normal brief all 10 finalists fail mass (by 8–116%), while they still pass stall, power and energy at the false light weight. Evidence: `Fix/design_eval_coastline.md`. The system map, with file:line hooks, is in `Fix/SYSTEM_BAREBONES.md`.

**The 1.1 approach.** Do not slow the search. Keep it as it is, then repair only the 10 finalists at their true mass (refine), then analyse them in a virtual wind tunnel and show the result in the viewer.

**Terms.**
- *baseline mass*: `req.mtow_kg` from `derive` (requirements.json).
- *own mass*: the sum of the design's component masses (`mass.py`).
- *passable bar*: the checks a candidate must pass to be a finalist (see SYSTEM_BAREBONES "Checks").
- *frozen values*: fixtures under `tests/fixtures/baseline_*`, `winners/` and `reference.yaml` outputs. Changing them needs the user's approval.
- *the test brief*: `tests/fixtures/missions/p1_coastline.yaml` (created in P1 setup, below). All gates use it so results are reproducible on any machine.

**Machine setup (once per machine).**
1. `git clone https://github.com/parthchapper/aero-forge` (or `git pull` on main). Confirm main contains `Fix/SYSTEM_BAREBONES.md` and `Fix/design_eval_coastline.md`. If they are missing, stop: the commit "docs: system barebones + plan archive" has not been pushed yet.
2. `python plugin/scripts/setup_env.py --dev`. This builds `~/.aero-forge/venv` and takes about 7 minutes on a clean machine. The engine Python is `~/.aero-forge/venv/Scripts/python.exe` (Windows) or `~/.aero-forge/venv/bin/python` (macOS/Linux). Run the CLI as `<venv python> -m aeroforge <cmd>` from `plugin/engine`; `aeroforge` is not on PATH.
3. Run the smoke test tier (about 30 s). It must pass before you start a step.
4. Read `CLAUDE.md`, `RULES.md`, `Fix/SYSTEM_BAREBONES.md`, and the CHANGELOG "Known issues" and "Deviations".

**Rules for every step.**
- Branch `pN-wip` (e.g. `p1-wip`) from the current main. Commit after each build item ("pN: …") so a crash loses at most one item. Log progress in `testUpdate.md` and the CHANGELOG.
- Line numbers in this plan are hints from v1.0.0; locate code by function name.
- Every Decision has a recommended option. Ask the user. If no one answers (unattended run), take the recommended option and say so at the top of the step's CHANGELOG entry.
- Hard stops (wait for the user): any frozen or reference value change; anything that would slow the search stage.
- Assumed constants go in yaml with the comment `# assumed`.
- No silent dead controls: every new control either acts or leaves a decoder or report note.
- Tests: the standard tier during the step, plus the step's own tests. Before the gate, run the affected slow test files one at a time (the full slow suite takes hours; don't run it in parallel with searches, because the 120 s candidate timeout is wall-clock).
- Don't merge or push until the user gate passes. Then merge to main and push.
- Finish each step with a short report: what was built, test counts, gate result, open issues.
- After every merge, run `/aero-forge:forge refresh` so the installed plugin doesn't keep a stale SKILL.md.
- Gates use the committed reference genomes (`tests/fixtures/p1_ref/`, created in P1), not a fresh search. Search results can differ between PCs, because worker timing differs.
- Setup troubleshooting: if CadQuery or OCP fails to install on Windows, try `setup_env.py` again with a clean `~/.aero-forge/venv`, and check that the Python version matches `setup_env.py`'s pin. Report the exact error rather than working around it.

---

## P1: Own-mass check mode

Read: SYSTEM_BAREBONES "Checks" and "Mass basis"; `aero.py` (`flight_state`), `trim.py`, `checks.py`, `mass.py` (`installed_power_w`), `mission_checks.py`, `derive.py`.

Setup item (do first): create `tests/fixtures/missions/p1_coastline.yaml` from this mission sentence, using the same brief fields the skill would produce (see `plugin/skills/forge/controls-guide.md`): *"Survey a 2 km coastline for 45 minutes, hand-launched, carrying a 200 g camera."* Commit it. Then produce the reference design for the gate: `search` with budget 700, seed 7, randomness 0.5, then `verify` into `designs/p1_ref/`. Record the pick ID and the seed in the CHANGELOG. Because `designs/` is gitignored and searches aren't reproducible across PCs, commit the 10 finalist genomes plus the brief to `tests/fixtures/p1_ref/` (finalists.json + requirements.json). From now on, every gate decodes these fixtures directly; no gate re-runs the search.

Determinism item (do second): change `candidate_timeout_s` from wall-clock time to process CPU time (keep a wall-clock safety limit 3× larger). Test: the same seed with the same worker count gives the same finalists on an idle machine and with a CPU-heavy process running alongside. Log it in the CHANGELOG as fixing the 1.1 known issue "timeout varies under load".

**Decision A.**
- A1 (recommended): add a `mass_basis` switch, "baseline" | "own". The search stays on "baseline" (fast, unchanged results); refine and verify use "own".
- A2: switch everything to "own". This changes search results and frozen values (hard stop).

Build:
- Thread `mass_basis` through `flight_state` → trim, stall, power, energy, structure, efficiency. With "own", the weight is the component mass sum.
- Installed power and battery: with "own", use the design's own battery Wh and an installed power scaled to own mass. Report both bases.
- Energy check: when the brief sets a cruise speed, size energy at cruise (P3); use loiter (P2) only for loiter missions. The 1.0 code always used loiter, which underestimates energy by about 2× on the test brief.
- CLI: `check D --mass-basis own`. report.md states the basis used for each check.

Tests:
- With `mass_basis="baseline"`, all frozen and reference values are byte-identical to main.
- On the P1 reference pick, "own" gives lower margins than "baseline" for stall, power and energy whenever own mass > baseline mass.
- Energy at cruise ≥ energy at loiter for the test brief.
- A design with own mass = baseline mass gives identical results under both bases.

**User gate:** `check designs/p1_ref --mass-basis own` and `--mass-basis baseline` side by side. The user judges whether the "own" numbers are believable. Pass = the user accepts them.

---

## P2: Mass model consistency

Read: `Fix/design_eval_coastline.md` (mass breakdown), `mass.py`, `panels.py`, the constants.yaml rows for skin density, spar and panel thickness.

Known facts (v1.0.0): faceted wing skins use 0.6 kg/m², the panel spec implies 0.8 kg/m² (4 mm × 200 kg/m³), both about 3–5× real foam board, and a fixed 16 mm carbon spar sits on every surface.

**Decision A.**
- A1 (recommended): one skin areal density shared by mass and the cut list, set from a named sheet material (default: 5 mm depron/foam board, about 0.15–0.20 kg/m², marked assumed until the user weighs a sheet). Spar sized from the P5/P6 load.
- A2: only make the existing constants agree.

Build:
- First, before any mass change: snapshot every frozen and reference value to `Fix/p2_frozen_before.json`. After the change, produce `Fix/p2_frozen_diff.md` (old, new, % change per value, grouped by cause). Ask the user to approve the refreeze once, as a batch, not value by value.
- A single constant for skin areal density, read by both `mass.py` and `panels.py`. The material name is written into report.md.
- Spar sizing: the smallest tube from a catalogue (6, 8, 10, 12, 16 mm carbon; yaml, assumed) that passes the structure check at SF 1.5.
- A mass breakdown table by part (skins, spars, motors, ESC, battery, servos, payload, avionics, wiring) in report.md.

Tests:
- Box body: mass = area × areal density through both paths.
- Spar diameter is monotone non-decreasing with load.
- The structure check still passes on all 44 references (or failures are listed for approval).
- Every frozen-value change is listed with old and new values (hard stop for approval before commit).

**User gate:** the mass breakdown of the P1 reference pick (regenerated). The user compares each line with what real parts weigh. Pass = the user accepts or gives corrected numbers to put in yaml.

---

## P3: Refine stage (repair the finalists)

Read: SYSTEM_BAREBONES "Where a refine stage would plug in"; `search_cli.py` (`run_search` → `run_verify`), `candidate.py` (`verify_candidate`), `checks.py`, `genetable.py`.

Build:
- New command `refine D`, run automatically after search and before verify. It writes `refined.json` (finalists.json stays untouched) and verify reads refined genomes when present.
- For each finalist: evaluate with `mass_basis="own"`. If any of mass, power, energy, stall, stall_order, static or trim fails, run a local search (coordinate search, max 30 decodes per finalist, `# assumed`) over only these genes: wing_area_scale, span, battery Wh, spar size, cruise speed (within the brief's range), box position. Never change layout, body style, coarseness or airfoil facets, so the look is kept.
- Tier 2, only when tier 1 leaves a finalist CANNOT REPAIR: also allow small shape changes. These are sweep ±5°, washout/twist ±3°, tail incidence ±2°, and tail volume scale 0.8–1.3 (all `# assumed`), with a further 20 decodes. This handles shape-caused failures such as tip stall from sweep. A design repaired this way gets the status REPAIRED (LOOK ADJUSTED), listing which shape genes changed and by how much.
- Objective: maximise the minimum normalised margin over the failing checks, with a penalty for distance from the original genome.
- Status per finalist: REPAIRED (all pass), REPAIRED (LOOK ADJUSTED), PARTIAL (fewer failures), or CANNOT REPAIR (with the blocking check). Include a before/after check table and the gene deltas.
- Ranking: REPAIRED first, then by the existing looks score. The LOOKS-ONLY banner appears only if no finalist is REPAIRED.
- Run the finalists in parallel on the existing worker pool.

Tests:
- A finalist that already passes everything comes back unchanged.
- A synthetic finalist failing only mass by about 10% is REPAIRED within the decode cap.
- Repaired genomes keep the same layout, body style and coarseness values (assert equality).
- refine never edits finalists.json.

**User gate:** refine → verify on the `tests/fixtures/p1_ref/` finalists. Pass = at least 5 of 10 REPAIRED (either kind; report how many are LOOK ADJUSTED), refine wall time ≤15 min, and the user confirms in viewer.html that the repaired pick still looks like the original. If fewer than 5 repair, report the blocking checks and stop. Don't widen the gene ranges without asking.

---

## P4: Wind tunnel solver

Read: `tier2.py` (existing AeroSandbox VLM), `aero.py`, AeroSandbox docs for `VortexLatticeMethod` (use WebFetch on the official docs for the installed version).

**Decision A.**
- A1 (recommended): full-configuration AeroSandbox VLM (already installed). Flat-panel wings and tails become lifting surfaces; the body is a thin lifting approximation or is omitted (state which).
- A2: OpenVSP VSPAERO (separate install, better bodies; document the install).
- A3: OpenFOAM true CFD (hours per design; pick only, optional flag).

Build:
- New command `tunnel D [--finalist F]`: an alpha sweep from −4° to 14° in 2° steps at cruise speed. It outputs CL, CD (induced from VLM, plus the engine's parasite estimate, labelled), Cm, L/D, the neutral point and the static margin.
- Per-panel output for the visuals: panel corners, Cp, and the velocity field on a coarse grid around the aircraft (for streamlines).
- Comparison table against the engine's tier-1/tier-2 numbers, flagging any difference over 20%.
- Writes `designs/<id>/tunnel/<finalist>.json`. Target ≤2 min per design.
- Body handling: VLM models thin lifting surfaces only. Represent the body as its planform (flat lifting surface) for flat-panel and blended bodies, and omit it for slender smooth fuselages. Write a `limitations` field into the JSON (e.g. "body thickness not modelled; drag = VLM induced + engine parasite estimate"). The viewer and report.md must show it.
- Velocity field: use a finite vortex core radius (`# assumed`, e.g. 5% of the local chord) so the field has no singular spikes near panel edges.

Tests:
- A rectangular wing at AR 8 has a lift slope within 10% of lifting-line theory.
- A conventional reference gives a static margin whose sign agrees with `check_static`.
- Runtime is under the target for 3 finalists.
- JSON schema validated.

**User gate:** read the comparison table for the P1 reference pick. Pass = every >20% gap has a stated, believable reason.

---

## P5: Validation against real aircraft

Read: `derive.py`, `checks.py`, `aero.py`, `mass.py`, the P4 tunnel output. Use WebSearch/WebFetch for published specs.

Build:
- Benchmark set `tests/fixtures/benchmarks/` with 4–6 well-documented RC aircraft spanning layouts. Suggested: a trainer/pusher (e.g. HobbyKing Bixler 2), a flying wing (Skywalker X8 or Ritewing Zephyr), a glider (E-flite Radian), and a high-wing trainer. For each, record from manufacturer pages and reviews, with source URLs: span, wing area, AUW, battery Wh, motor power, and the published stall/cruise speed and endurance. Mark each value "manufacturer" or "measured by reviewer".
- A genome or design file built to match each aircraft's geometry (an explicit design.yaml, not a search result).
- `validate` command: runs the engine checks plus the tunnel on each benchmark and reports predicted vs published for mass, stall speed, cruise power and endurance, with the % error.
- Margins from the error: for each quantity, a correction factor in `checks.yaml` (`# from validation`, with the value and the benchmark set). Apply them at mass_basis "own" only, so the search stays unchanged.
- Publish the table in `Fix/validation.md`. It lists every remaining known bias.

Tests:
- Every benchmark decodes and runs.
- The correction factors are applied (unit test on one check).
- Predicted vs published errors are recorded. No pass threshold: the point is to measure, not hide.

**User gate:** read `Fix/validation.md`. Pass = the user accepts the error sizes and the correction factors. Any error over 50% is investigated (cause stated) before acceptance.

---

## P6: Wind tunnel visual

Read: `viewer.py`, the viewer.html template, a `tunnel/<finalist>.json` from P4.

Build:
- A "Wind tunnel" tab in viewer.html:
  - surfaces coloured by Cp on a diverging scale, with a legend;
  - an alpha slider covering the sweep;
  - streamlines seeded on a plane at least 0.5 chord upstream, integrated through the P4 velocity grid (RK4, a fixed step), and stopped if they come within a core radius of a panel or leave the grid. Clamp the speed at 3× freestream;
  - CL, CD and Cm vs alpha plots, with the current alpha marked;
  - the JSON `limitations` text shown as a visible note on the tab.
- Fully self-contained and offline: reuse the viewer's three.js and inline the data.

Tests:
- viewer.html for the pick stays under 15 MB (`# assumed`).
- A headless check that every alpha's data arrays are present and the same length as the panel list.
- The old tabs are unchanged (snapshot of the non-tunnel HTML sections).

**User gate:** open viewer.html for the pick and move the slider. Pass = the user sees suction on the upper surfaces, higher CL with alpha, and flow turning around the tips.

---

## P7: Integrate and accept

Read: `plugin/skills/forge/SKILL.md`, `controls-guide.md`, `deliver_cli.py`, `report.py`.

Build:
- `/aero-forge:forge new` runs search → refine → verify → tunnel (top 3) → build → critic → report. The critic and the pick use only REPAIRED finalists when any exist.
- report.md gets a "Refine" section (status and gene deltas) and a "Wind tunnel" section (key numbers, plus a pointer to the viewer tab).
- Timings logged per stage. The expected total for the chosen budget appears in the controls table before "go".
- Default run time: set the default search budget so the whole `/forge new` (search + refine + verify + tunnel + build + critic) takes about 45 min on the measured machine. Measure it with one timed run; don't extrapolate. Keep `--budget` for longer runs.
- Version 1.1.0 in all manifests, plus the README and a CHANGELOG release section.

Tests:
- End to end on the test brief and on one other feasible mission fixture.
- The impossible brief (`brief_dash_500ms.yaml`) is still refused before the search.
- The no-silent-control gate still passes.

**User gate:** a clean install on a separate folder or PC, using the same method as 1.0's U10 acceptance: clone at the branch tip, use a fresh venv, run `/aero-forge:forge new` with the test brief's mission sentence at budget 700. Pass = a REPAIRED pick, the Wind tunnel tab working, the P5 correction factors applied, and the total time reported. Then merge, tag `v1.1.0`, and push main and the tag.
