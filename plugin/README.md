# aero-forge 2.0

Claude Code plugin that designs a novel, physics-checked small fixed-wing UAV, or a team of them,
from a mission sentence. Size comes from physics, shape from a quality-diversity search, geometry from code:
Claude never writes geometry. Bodies can be **flat-panel** (straight edges and flat sheets, so
the skin can be cut from board), wings can be faceted, and about 100 **controls** (an
`alienness` dial, payload, speeds, body panel count, layouts allowed, filters) steer the search.
You get CAD with internals, a cut list, rendered views, a report and a self-contained 3D viewer.

**New in 2.0: teams.** `/forge team <mission>` designs any number of drones for one job: copies of one,
different types, or a carrier with minis that dock at its wingtips. It works out how many the job
needs, takes every drone apart into modules the crew can swap, chooses motors, batteries, speed
controllers and servos you can buy, and shows the whole team in one 3D page. A single drone is
also sized for its real weight now, so it comes out heavier and more honest than in 1.1.

**Since 1.1.** The search still judges every candidate at the brief's baseline mass (fast), then
`refine` repairs the 10 finalists at their **own** component mass (battery, wing area, cruise
speed, box layout; small shape changes only if needed). Only REPAIRED finalists go on to the critic
when any exist. A virtual **wind tunnel** (vortex-lattice sweep) runs on the three shown, and the
viewer gains a **Wind tunnel** tab (panels coloured by pressure, an alpha slider, streamlines,
CL/CD/Cm plots, and an "Experimental flow" switch, off by default). `refine` and `verify` place the
CG so that the lower of two static-margin estimates is at least 5 % (the CG rule), and report.md
says where to balance the aircraft and how far the estimates disagree. **Read [Limits](#limits)
before building anything.**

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

## Teams
```
/aero-forge:forge team Patrol 10 km of coast with one carrier and two small camera drones on its wings
```
- **What it asks.** One table for the whole team and one go. The first line says whether one drone
  would do the job just as well.
- **Copies** are free: ten of one type take as long to design as one. `copies: auto` works out how many
  the job needs (a route, an area, points to visit, or one always in the air), with the reason.
- **The time dial.** `--minutes 120` is the limit for the whole team. It lowers refine first, then the
  search, and refuses a time that is too short, naming the shortest that works. A run that is
  stopped carries on where it was.
- **A carrier with minis.** One mini on each wingtip, or one on one side. A docked mini carries its own
  weight on its own wing. Nine extra checks cover the docked aircraft, one mini missing, a stuck
  joint and coming in to dock.
- **Change one drone.** "Make the minis stranger" designs only the mini again; the rest stays.
- **Files** in `designs/<id>/`: `team.yaml` (yours), `team.md` (report), `team.html` (all drones at one
  scale, docked, taken apart), `modules.yaml`, `team_parts.csv`, and one normal design folder per type,
  with `docked.html` and `docked.md` for a carrier.
- `modules: "on"` and `real_parts: "on"` in a brief give a single drone both as well.

**Limits of teams.** Docking in the air is unproven and aero-forge does not write the software for it;
every mini must be able to land without it. The weights, forces and sizes of the joints are assumed,
and the joints are not drawn yet. The parts list has few servos and plugs, was looked up in December
2026, and marks what it could not match as "not a stock part". Nothing here is a permission to fly.

## Outputs (`designs/<id>/`)
`brief.yaml requirements.json design.yaml genome.json finalists.json verified.json check.json
critique.json views/{iso,top,front,side}.png parts/*.step assembly.step assembly.glb report.md
viewer.html` and, for flat-panel bodies and faceted wings, `panels/panels.csv` (one row per
sheet to cut: part, area, edge lengths, bevel angles) and `panels/panels.svg` (every sheet laid
flat and numbered). `panels.csv` is the authority for what to cut: the STEP file keeps the
triangulated faces of a merged sheet.
- `report.md`: each check PASS or FAIL with margin, the controls table, the funnel (what each
  filter removed), novelty, seed, assumed constants. A design that `refine` did not repair and that fails
  any check carries a LOOKS-ONLY banner naming every failed check. When no finalist passes, the one
  closest to passing is delivered and the report says so.
- `refined.md`: what `refine` changed per finalist (REPAIRED, REPAIRED (LOOK ADJUSTED), PARTIAL, CANNOT REPAIR with its blocking check), before and after checks, gene changes. Repaired finalists rank first in `verify`. `finalists.json` is never edited.
- `report.md` also has Limits, Balance and stability (CG range in mm behind the nose, static margin
  by each method), Refine (status and gene changes), Wind tunnel (lift slope, static margin,
  best and cruise L/D, gaps against the engine's tiers, limitations) and Timings sections.
- `tunnel/<finalist>.json` and `.md`: the wind tunnel sweep of each finalist shown to the critic.
- `viewer.html`: opens from a disk (three.js loads from cdn.jsdelivr.net, so it needs a network
  connection); click a part for its name and design fields.
- `wind_tunnel.html`: the pick in moving air, with air lines coloured by speed and the pressure on its
  skin, at several nose angles. It is for looking at; lift, drag and L/D on it are the engine's.
- Delivered designs are appended to `~/.aero-forge/history.jsonl`; the next design must differ.

## Run time
Every engine command records its wall time in `designs/<id>/timings.json`; report.md ends with a
Timings table, and the run's stages are copied to `~/.aero-forge/timings.jsonl`. Before "go",
`/forge new` shows the expected total for the chosen budget: from the newest run recorded on
this machine, or from assumed stage times until there is one. **Measured: 71 minutes** for one
whole `/forge new` at the default budget of 1,500 (coastline survey mission, 16 workers, the dev
laptop, 2026-12-24), **46 of them in refine**; search took 18 and verify 1. It is the sum of the
stages, not one unbroken run: refine stopped once on a bug, since fixed, and was restarted. Refine's
time depends on how much the finalists need repairing. The table offers the budget that fits about
45 minutes; `--budget` sets any other. On Windows, keep the terminal in front: Windows slows
programs behind another window. The workers of `search`, `refine` and `verify` opt out of that, the
short single-process stages do not. A command warns when it got too little processor time. `search`,
`refine` and `verify` run in the background. Starting `validate`, `controls` and `derive` takes
about 2 s.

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
Conceptual design only: low-order aerodynamics, analytic structure and mass estimates.

- **No aero-forge design has been flown.** Nothing here is flight-cleared.
- **The wind tunnel is a vortex-lattice (VLM) calculation**, not a tunnel and not CFD: no flow
  separation, no body thickness. The air on `wind_tunnel.html` (a panel method) is for looking
  at: it never shows stall, and no check uses it.
- **CFD is unvalidated.** An OpenFOAM trial read 37 % low in lift on a plain NACA 0012 wing. It is
  parked on branch `p6-cfd`; no check, report or viewer uses it.
- **The stability methods disagree.** On the reference designs their static margins differ by up to
  41 % of the mean chord. When 5 % cannot be reached in both without failing another check, the CG
  stays and the report says "static margin disputed". Glide test before powered flight.
- **Mass was within 15 % on 3 of 5 real aircraft.** The other two came out 42 % and 34 % too light,
  after the mass lines were calibrated on those same five. Power, endurance and static margin are
  also optimistic. Weigh every part. Details: `Fix/validation.md` in the repository.
- **A pass can be thinner than the engine's error.** Real stall speed was 1.16 times the predicted
  one and real cruise power 1.79 times (one aircraft each), so only a stall margin of +0.14, a power
  margin of +0.44 or an energy margin of +0.79 would cover them. Below that, report.md prints
  "passes on paper; margin is smaller than the engine's known error" under its check table. The
  1.1 test design (coastline survey, f05) gets it on all three: stall +0.07, power +0.02,
  energy +0.09.

Faceted wings are the smooth parent section plus an assumed corner drag; strict edge alignment is
exact for wings and tails but best effort for bodies. Some bodies give up panels when they cannot
hold the design (noted in the report). The search can deliver fewer finalists than asked at a
high `alienness` (it says so and never pads).
