# User gates waiting for review

Steps P6-P12 ran unattended (2026-12-21). Each step was merged when its numeric targets were met
or close; the user gates below were not waited for. Review them in any order. Commands run from
`plugin/engine` with the venv's Python (`PY`); `D` is a design folder.

## Plan 4 (started 2026-12-24)

### Gate runs of 2026-12-25, for T3, T5, T6 and T7. The pages are ready to look at

- **Cloud, `t8-wip` d405ebe: every test passed, in two runs** (`d405ebeb1373`: 1,225 passed, 0 failed, 54 never started; those 54 passed in
  `d405ebeb1373-failed-54`). It covers T3 to T8.
- `two_minis` took 62 of its 120 minutes, `one_mini` 51, another mini 19, each `team-finish` 6 to 8. Every pick passes every required check:

  | run | type | weight | time | |
  |---|---|---|---|---|
  | `two_minis_first` | mini f03 | 0.90 kg | 20 min | passes with its bought motor; the calculated one misses power by 0.02 |
  | | carrier f01 | 2.74 kg | 42 min | passes, all nine docking checks too |
  | `two_minis` (another mini) | mini f05 | 0.72 kg | 18 min | passes |
  | | carrier f01 | 2.74 kg | not designed again | passes with the new mini; `finalists.json` and `refined.json` are unchanged |
  | `one_mini` | mini f06 | 0.98 kg | 18 min | passes with its bought motor; the calculated one misses power by 0.11 |
  | | carrier f00 | 2.29 kg | 33 min | passes, all nine docking checks too |

- Found on the way and fixed: a carrier without a body crashed T6's split; scipy's `linprog` hung refine for hours (T5).
- The propeller question is answered (yes) and the page faults of that night are fixed; see the next section.

- **Cloud, `t8-wip` 0974496: GREEN in one run, 1,293 passed, 0 failed, 18 minutes.** T3 to T7 are merged to main. Runs before it left tests out
  because the table of test times was old; it is measured again.

### `two_minis` again on 2026-12-25, from the same finalists (refine, verify, team-finish: 44 minutes)

| | carrier f03 (verify's pick) | carrier f04 (**the pick, chosen by the user on 2026-12-26**) |
|---|---|---|
| folder | `designs/two_minis_f03` | `designs/two_minis` |
| propellers while docked | 4, as asked | 4, as asked |
| weight | 3.08 kg | 2.61 kg |
| checks, nine docking checks too | all pass | all pass |
| wings come off | yes | yes |
| cannot be bought | its servo (6.3 kg cm; the strongest in our list has 5.5) | nothing |
| balance point | 26 mm left of the middle | in the middle |

- The mini is f05 in both: 0.97 kg, 1 propeller, wings come off (unhook the servo pushrods first), and no listed servo of 1.1 kg cm fits it.
- f04's CAD builds now. Verify put f03 first, and no critic looked at the pictures in this run.
- Found and fixed: `docked.md` said 0 deg of aileron for the carrier alone, also when its balance point is off the middle (f03: +1.1 deg).
- Known, not fixed: on a thin body with its battery far forward, a hatch can stick out of the skin. Such a design cannot be built, so it is never
  the pick (1 of about 70 finalists in the four real runs). A bought part that would cause it is refused.
- Nothing refuses or ranks lower a drone whose boxes sit side by side with the battery off the middle: see 2.0.1 below.

### T9, asked for before 2.0.0: the docking joint as real parts (2026-12-26)

- **Answered by the user, 2026-12-26:** the frozen values are updated (`Fix/t9_frozen_diff.md`), f08 takes f04's place in the refine test, and
  `team-run` searches carriers and minis with `fam_tc` of at least 0.135 unless the brief sets it.
- **`one_mini` has a new carrier, f01** (2.74 kg with bought parts, all of them can be bought; 3 propellers while docked, as asked). It passes every check
  with mini f06. 5 of its 10 finalists pass; before, none did. Its search had `pods_on: "on"` in `team.yaml`. The old carriers, f08 too, are kept.
- Tight: `dock_joint` +0.01. No part sticks out of the skin on any of 67 finalists of the real teams.
- A team made before this is designed again as a whole at its next `team-run`, also with `--only`: the new thickness changes its briefs.
- The small `two_minis` test uses seed 7: with 5 and 6 its only carrier or mini has no room for the joint or a hatch, and is refused.

### For 2.0.1 (the user, 2026-12-26). Not to be built before 2.0.0 is out

1. **Battery in the middle** when boxes sit side by side (`box_layout: side_by_side`). It was off the middle in 1.1 too, and the change alters
   normal single-drone results, so it needs the frozen values looked at first.
2. **Ranking:** among passing designs with the asked propeller count, prefer ones whose parts can all be bought, then the lighter one.
   Parts are chosen in `team-finish`, after the ranking, so they have to be known earlier or the pick has to be made again there.
3. **`dock_docked`'s margin:** leave yes/no checks out of the number shown. f03 and f04 both show +0.00.
4. **Small servos that fit the minis.** f05 needs 1.1 kg cm, and no listed servo that strong fits it.
5. Found by Claude, to be decided: a carrier asked for pod propellers can still be searched without pods and then has one propeller in the
   middle. `team-run` could set `pods_on` as well.
6. **Unload the mini's docking-side wingtip while docking** (the user, 2026-12-27): aileron up on that side, and check that the other
   aileron can balance it. Today `dock_path` only checks that the mini needs at most a third of its aileron on the way in, with both
   ailerons moving together, and it raises the carrier's outer flaps when that is too much; the mini's own tip is never unloaded.

### T1 gate A: the full run in the cloud. PASSED by the user, 2026-12-25

- Look at: `test_runs/<newest name>/summary.txt`, first two lines. Pass if: GREEN and at most 60 minutes.
- Result: `test_runs/b43a40140369` (it holds part A, part B and T2) is GREEN: 1,159 passed, 0 failed, 23 minutes.
- Part B's commits were made while the runs went on; the laptop ran only the tests of the step being built.

### T1 gate B: the wind tunnel page. PASSED by the user, 2026-12-25

- Look at: `designs/coastline-1-1-0/wind_tunnel.html` (smooth) and `designs/coastline-survey-bwb/wind_tunnel.html`
  (flat panels, LOOKS-ONLY, so it carries the red banner). Press every button and move the slider.
- Pass if: both look as good as `f05_wind_tunnel.html`.
- Known: three.js loads from cdn.jsdelivr.net, so the page needs a network connection, like `viewer.html`.

### T2 gate: the team plan. PASSED by the user, 2026-12-25 (T1 and T2 are merged to main)

- Run, from `plugin/engine`: `PY -m aeroforge team-plan tests/fixtures/teams/one_drone`, then `ten_copies`, `two_minis`
  (four propellers) and `one_mini` (three propellers). Read the `table` lines.
- Pass if: the tables say what you meant. Ten copies take the same minutes as one, minis come first, and the
  carrier's row says "2 (4 docked)" and "2 (3 docked)".

### T3 gate: two types in 120 minutes. PASSED by the user, 2026-12-25

- Answered by T5's run of `two_minis` (it has two types), so there is no separate run.
- Pass if: it ends in time, and each type has a passing design or says plainly that none passed.
- **Decided by the user, 2026-12-25: keep the new weight rule, and let refine look for the lightest version that still passes.**
  Coastline brief, same seed, the same 10 finalists:

  | | old rule | new rule | new rule, lighter |
  |---|---|---|---|
  | finalists that pass every check, same L/D bar | 6 of 10 | 7 of 10 | 7 of 10 |
  | the same, each against its own L/D bar (11.8, 13.5, 13.5) | 6 of 10 | 4 of 10 | 4 of 10 |
  | median weight of the repaired ones | 1.27 kg | 2.33 kg | 1.77 kg |
  | time in refine | 1,732 s | 643 s | 718 s |

- What stops it from getting lighter still is mostly the L/D bar: a smaller wing misses it, and a check that passed is never given up.
- No frozen or reference value moves: files without a finished weight are judged as before.

### T4 gate: the counts. PASSED by the user, 2026-12-25, with the assumed numbers (merged after T3)

From `plugin/engine`: `PY -m aeroforge team-plan tests/fixtures/teams/count_route` (then `count_area`, `count_always`).
All three: 18 m/s cruise, 5 m/s of wind (16.6 m/s over the ground on average), 15 min on the ground between flights.

- 10 km route, every point seen again within 15 min: **3 drones** (every 12 min). A trip takes 20 min, then 15 on the ground.
- 5 km2 in 80 m strips (20 % overlap) within 60 min: **2 drones**. One covers 3.83 km2 in one 60 min flight.
- Always one on station 6 km away: **2 drones**. Of every 67 min, one is on station for 40.
- Each count has 1 spare, listed apart. Pass if: you agree with the numbers and the reasons.
- Please check the assumed ones: 15 min on the ground, 40 min on station, flights of at most 90 min, a mini's job of 10 min.

### T5 gate: minis on the wingtips. PASSED by the user, 2026-12-25, once the asked propellers rank first (they do)

- Copy `plugin/engine/tests/fixtures/teams/two_minis` to `designs/two_minis`, then from `plugin/engine`:
  `PY -m aeroforge team-run ../../designs/two_minis --minutes 120`, then `PY -m aeroforge team-finish ../../designs/two_minis`.
  The same with `one_mini`. Then change the mini: `team-run ../../designs/two_minis --only mini` and `team-finish` again.
- Look at: `designs/two_minis/carrier/docked.html` (turn it round) and `docked.md` beside it.
- Pass if: the docked aircraft looks like your idea, the lopsided and docking numbers make sense, and the new mini
  fits without a new carrier (the carrier's `finalists.json` keeps its date).
- Tried so far on one hand-picked pair of designs, not on a searched team: with two minis 3.54 m wide and 3.66 kg, no aileron;
  with one mini 1.0 deg at cruise and 2.1 at 11 m/s; docking at 15 m/s needs 2.5 of the 5 deg allowed.
- The planner's 4.1 deg for docking is right at 11 m/s; at 14.4 m/s I get 2.4. The drones dock at cruise speed.

### T6 gate: modules and parts to buy. PASSED by the user, 2026-12-26 (merged on 2026-12-25)

- After T5's gate run, open `designs/two_minis/team.md`, sections "Modules" and "Parts to buy", and `team_parts.csv` beside it.
- Pass if: you could order the parts from the list, and you know what to swap after a crash.
- Please check: the camera comes out through its hatch (no nose that comes off, the battery sits in front of it), and tails are not shared.
- Not bought from a list: propellers and ESP32 boards. They are in the file, marked.
- Fixed on 2026-12-25: servo trays, motor mounts and the place of the speed controller follow the bought part; one that does not fit
  is refused. Assumed: a servo lies on its side, 0.5 mm room round servos and motors, 1 mm round a speed controller.

### T7 gate: the team page. PASSED by the user, 2026-12-25

- After T5's gate run, open `designs/two_minis/team.html` (it needs the internet for three.js) and read `team.md` beside it.
- Try: docked, one away, docking (move the slider), then "side by side" with "take apart".
- Pass if: you see how the drones dock, how they come apart, and which one does what.
- Checked so far with the test carrier and mini in Chrome: all views draw, no console errors, 1.4 MB.

### T8 gate: `/forge team` on a clean install. RUNNING (the user, from 2026-12-26)

- The test install is in `C:\dev\aero-forge-t8` (own home, Python environment and plugin). Start it with `C:\dev\aero-forge-t8\start.ps1` and log in
  once, because it does not use your normal Claude settings. Designs land in its `work` folder. In it, run `/aero-forge:forge team Patrol 10 km of coast with one carrier and two
  small camera drones on its wings`, 120 minutes, then "make the minis stranger".
- Pass if: it finishes in time, `team.html` and every wind tunnel page open, and each type has a passing design or an honest
  reason why not.
- While it runs: nothing heavy on this PC, and `C:\dev\aero-forge-t8` stays as it is.
- After "T8 gate passed", in this order: copy the designs from the test install to `designs/` under new names, run the `release` tier in the
  cloud, merge T8, tag `v2.0.0`, push, update the user's normal install, delete the test install.

### Answered on 2026-12-25

- The frozen derive test compares to 1e-5 in the cloud and to 1e-9 on the laptop. In both red runs only the L/D was off, by 5.7e-7.
- The old experimental flow and its tests are deleted, with the `viewer_tunnel_*` constants that only it used.

## P6: Wind tunnel tab (plan2 P6 gate): PASSED by the user, 2026-12-22

Look at: the pick's `viewer.html`, tab **Wind tunnel**.

- Make one on your machine from the committed reference (no search):
  `PY -m aeroforge refine D`, `verify D`, `tunnel D --finalist F`, `build D --full`, `render D`,
  `report D` with D holding `brief.yaml` (= `tests/fixtures/missions/p1_coastline.yaml`) and
  `finalists.json`, `requirements.json`, `verified.json` from `tests/fixtures/p1_ref/`.
- Pass if: red (net suction on the upper side) on the wings, CL rising as the alpha slider moves
  up, the streamlines turning round the tips, and the limitations note visible.
- Known: three.js loads from cdn.jsdelivr.net, so the page needs a network connection (plan2 said
  offline; not changed, see CHANGELOG P6).
