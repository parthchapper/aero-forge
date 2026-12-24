# User gates waiting for review

Steps P6-P12 ran unattended (2026-12-21). Each step was merged when its numeric targets were met
or close; the user gates below were not waited for. Review them in any order. Commands run from
`plugin/engine` with the venv's Python (`PY`); `D` is a design folder.

## Plan 4 (started 2026-12-24)

### T1 gate A: the full run in the cloud. WAITING

- Look at: `test_runs/<newest name>/summary.txt`, first two lines. Pass if: GREEN and at most 60 minutes.
- Result: `test_runs/b43a40140369` (it holds part A, part B and T2) is GREEN: 1,159 passed, 0 failed, 23 minutes.
- Part B's commits were made while the runs went on; the laptop ran only the tests of the step being built.

### T1 gate B: the wind tunnel page. WAITING

- Look at: `designs/coastline-1-1-0/wind_tunnel.html` (smooth) and `designs/coastline-survey-bwb/wind_tunnel.html`
  (flat panels, LOOKS-ONLY, so it carries the red banner). Press every button and move the slider.
- Pass if: both look as good as `f05_wind_tunnel.html`.
- Known: three.js loads from cdn.jsdelivr.net, so the page needs a network connection, like `viewer.html`.

### T2 gate: the team plan. WAITING

- Run, from `plugin/engine`: `PY -m aeroforge team-plan tests/fixtures/teams/one_drone`, then `ten_copies`, `two_minis`
  (four propellers) and `one_mini` (three propellers). Read the `table` lines.
- Pass if: the tables say what you meant. Ten copies take the same minutes as one, minis come first, and the
  carrier's row says "2 (4 docked)" and "2 (3 docked)".

### T3 gate: two types in 120 minutes. WAITING

- Copy `plugin/engine/tests/fixtures/teams/two_types` to `designs/two_types`, then from `plugin/engine`:
  `PY -m aeroforge team-run ../../designs/two_types --minutes 120`. If it says `still_running`, run it again.
- Pass if: it ends in time, and each type has a passing design or says plainly that none passed.
- **Please decide: the new weight rule gives heavier drones.** Coastline brief, one run each way, same seed and budget:

  | | old rule | new rule |
  |---|---|---|
  | finalists that pass every check, same L/D bar | 6 of 10 | 7 of 10 |
  | the same, each against its own L/D bar (11.8 and 13.5) | 6 of 10 | 4 of 10 |
  | time in refine | 1,732 s | 648 s |
  | median weight of the repaired ones | 1.27 kg | 2.33 kg |

  Before refine, none passes every check either way. The new rule plans a heavier drone, so the search has room for
  big wings (up to 0.79 m2 at 2 m span), and refine has no reason to shrink one that passes.
  I kept the new rule, as the plan says to when at least as many pass. `mass_max_kg` in a brief still caps the weight.
  Say so if you want refine to look for the lightest passing version as well; that costs refine time.
- The first run of the new rule had a fault that made it worse (2.70 kg): a wing that was large enough grew with the
  weight anyway. Fixed. The time is from a laptop that also did other work, so read it as "about half or less".
- No frozen or reference value moves: files without a finished weight are judged as before.

### T4 gate: the counts. WAITING

From `plugin/engine`: `PY -m aeroforge team-plan tests/fixtures/teams/count_route` (then `count_area`, `count_always`).
All three: 18 m/s cruise, 5 m/s of wind (16.6 m/s over the ground on average), 15 min on the ground between flights.

- 10 km route, every point seen again within 15 min: **3 drones** (every 12 min). A trip takes 20 min, then 15 on the ground.
- 5 km2 in 80 m strips (20 % overlap) within 60 min: **2 drones**. One covers 3.83 km2 in one 60 min flight.
- Always one on station 6 km away: **2 drones**. Of every 67 min, one is on station for 40.
- Each count has 1 spare, listed apart. Pass if: you agree with the numbers and the reasons.
- Please check the assumed ones: 15 min on the ground, 40 min on station, flights of at most 90 min, a mini's job of 10 min.

### T5 gate: minis on the wingtips. WAITING

- Copy `plugin/engine/tests/fixtures/teams/two_minis` to `designs/two_minis`, then from `plugin/engine`:
  `PY -m aeroforge team-run ../../designs/two_minis --minutes 120`, then `PY -m aeroforge team-finish ../../designs/two_minis`.
  The same with `one_mini`. Then change the mini: `team-run ../../designs/two_minis --only mini` and `team-finish` again.
- Look at: `designs/two_minis/carrier/docked.html` (turn it round) and `docked.md` beside it.
- Pass if: the docked aircraft looks like your idea, the lopsided and docking numbers make sense, and the new mini
  fits without a new carrier (the carrier's `finalists.json` keeps its date).
- Tried so far on one hand-picked pair of designs, not on a searched team: with two minis 3.54 m wide and 3.66 kg, no aileron;
  with one mini 1.0 deg at cruise and 2.1 at 11 m/s; docking at 15 m/s needs 2.5 of the 5 deg allowed.
- The planner's 4.1 deg for docking is right at 11 m/s; at 14.4 m/s I get 2.4. The drones dock at cruise speed.

### T6 gate: modules and parts to buy. WAITING

- After T5's gate run, open `designs/two_minis/team.md`, sections "Modules" and "Parts to buy", and `team_parts.csv` beside it.
- Pass if: you could order the parts from the list, and you know what to swap after a crash.
- Please check: the camera comes out through its hatch (no nose that comes off, the battery sits in front of it), and tails are not shared.
- Not bought from a list: propellers and ESP32 boards. They are in the file, marked.
- Fixed on 2026-12-25: servo trays, motor mounts and the place of the speed controller follow the bought part; one that does not fit
  is refused. Assumed: a servo lies on its side, 0.5 mm room round servos and motors, 1 mm round a speed controller.

### T7 gate: the team page. WAITING

- After T5's gate run, open `designs/two_minis/team.html` (it needs the internet for three.js) and read `team.md` beside it.
- Try: docked, one away, docking (move the slider), then "side by side" with "take apart".
- Pass if: you see how the drones dock, how they come apart, and which one does what.
- Checked so far with the test carrier and mini in Chrome: all views draw, no console errors, 1.4 MB.

### T8 gate: `/forge team` on a clean install. WAITING (last one; pass the older gates first)

- Say "T8 gate": I then make the clean test install. In it, run `/aero-forge:forge team Patrol 10 km of coast with one carrier and two
  small camera drones on its wings`, 120 minutes, then "make the minis stranger".
- Pass if: it finishes in time, `team.html` and every wind tunnel page open, and each type has a passing design or an honest
  reason why not.
- After that I run the `release` tier in the cloud, merge, tag `v2.0.0`, push, and delete the test install.

### Question: one frozen test depends on the cloud machine's processor (nothing waits for this)

`test_derive_on_the_sample_brief_reproduces_the_frozen_requirements` failed once in the cloud: L/D 12.2983263 instead of 12.2983333.
It passes on the laptop and in the other cloud runs. Cause: a stopping rule in `derive` can end one step earlier or later when
the last digit of an airfoil result differs. I made it happen on the laptop with rounding noise, also with the code from before T3.
Recommended, and done: keep the test as strict as it is, name the processor in every red result, and run it again when it
fails. The real cure is a stopping rule that is not so sharp, but that moves frozen values, so it needs your OK.

### Question: may the old experimental flow be deleted? (nothing waits for this)

`viewer.html` no longer uses it. Recommended: yes, delete. Until you answer, everything stays on disk, unused:
`lbm*.py`, `viewer_lbm.py` and `viewer_tunnel.py` (the old tab) in `src/aeroforge/`, `test_p6_lbm*.py` and
`lbm_harness.py` in `tests/`, and the `viewer_lbm_*` lines of `constants.yaml`. Git keeps the history either way.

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
