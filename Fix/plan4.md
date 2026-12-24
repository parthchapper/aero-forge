# aero-forge Plan 4: any number of drones (T1–T8, release 2.0)

Active plan file: `Fix/plan4.md`. Order: T1 → T2 → T3 → T4 → T5 → T6 → T7 → T8 (tag v2.0.0). `Fix/plan3.md` (P8–P12, printable parts) comes after this plan. Nothing here needs it.

**To save usage, read "Goal", "Rules" and the step you are on. Skip the other steps.**

## Goal

One mission sentence gives a whole team: any number of drones, the same or different, including a big one that carries small ones on its wings, lets them go and takes them back in the air. The drones come apart into parts that can be swapped. Every run also ends with a wind tunnel page to look at.

**Words used here**
- *Team*: every drone for one mission.
- *Type*: one design. aero-forge designs each type once.
- *Copies*: how many of a type get built. Copies cost no design time.
- *Mini*: a small winged drone that rides on the carrier's wingtip. While it is docked, its propeller is one of the carrier's propellers.
- *Carrier*: the big drone that minis dock on.
- *Module*: a part that comes off by hand and can be swapped, such as a wing or a battery.
- *Full run*: the standard and slow tests together. *Design run*: `search`, `refine` or `team-run`.
- *Cloud*: GitHub's free test machines (GitHub Actions).

**State at the start** (main at 43cd00d, v1.1.0). One run designs one winged drone in `designs/<id>/`. The two timed runs took 44 and 71 min.

**Files from the user in `Fix/`.** Commit them first.
- This plan.
- `tunnel_prototype.py`: already makes the wind tunnel page for one design (T1).
- `mothership_sketch.html`: the user's idea in three stages, docked, one away and docking (T5, T7). The shapes in it are stand-ins.

**The approach.** Each type stays a normal design folder, made by the commands that exist today. The team code sits around them. A team of one drone must give the same files as a normal run.

---

## Rules (every step)

### Never wait for a test
1. Work on branch `tN-wip`. Commit after each build item and push the branch. Add files by name, never `git add -A`.
2. While building, run only this step's own test file and the quick tests: `-m "smoke and not timing"`.
3. When the step is built, commit, then start the full run in the background: `python plugin/scripts/run_tests.py --cloud`, with `run_in_background` and `timeout: 4200000`.
4. Start the next step straight away on `t(N+1)-wip`, branched from this step's last commit. Do not wait for the run, the merge or the user's gate.
5. Never poll, sleep, tail a log or check whether it is done. The completion notice comes by itself.
6. When it comes, read only `summary.txt` (15 lines at most).
   - **Green:** add the step to `Fix/gates_pending.md` with what the user should look at. Go on.
   - **Red:** commit what you have, fix it on `tN-wip`, merge that into the newer branch, re-run only the failed tests, go on.
7. If a step is finished while a full run is going, queue its commit. If two are queued, run only the newest, because it contains the other. A green run counts for every older step inside it.
8. Merge to main in order, and only when that step's full run is green and the user has passed its gate.

The runner does not exist until T1 part A is built. Part A is proved by its own first full run.

### Use both computers
The full run goes to the cloud, so the laptop is free for a design run at the same time. On the laptop itself, run one heavy job at a time: a slowed design can be dropped by the wall-clock limit.

### Save usage
- Never open `testUpdate.md` (2.2 MB), full logs, meshes, STEP files, generated HTML (the sketch too), or the page text inside `tunnel_prototype.py`.
- No status messages while something runs.
- A question for the user goes in `Fix/gates_pending.md`. Take the recommended option, say so in the CHANGELOG, and carry on.
- If a hard stop blocks an item, leave it and move to the next step that does not need it. T4 and T5 need T3 but not each other. T6 and T7 need T5.
- If usage runs out mid-step, the test run carries on without you. On the next start, read `summary.txt` and `git status` first.

### Hard stops (wait for the user)
- Any frozen or reference value change (`tests/fixtures/baseline_*`, `winners/`, `reference.yaml` outputs).
- Anything that slows the search, or changes the result of a normal single-drone run. The user has already approved one such change: T3 item 1.
- Deleting files, branches or designs. Exceptions: branches named `ci/…` and `ci-result/…`, old test cache files, and the test install that T8 makes.

### The rest
- Assumed numbers go in yaml, marked assumed. Every control either acts or says why it did not.
- Gates use committed fixtures where they can. T3, T5 and T8 need real design runs. T6 and T7 reuse the team made by T5.
- Log each step in `CHANGELOG.md` in at most 15 lines.

---

## T1: Tests in the cloud, and a wind tunnel page on every run

Two parts on two branches, `t1a-wip` and `t1b-wip`. Build part A first. Build part B while part A's first full run goes. If B is late, A still merges and T2 starts from A.

### Part A: the full run in one hour, without the laptop

Read: `tests/conftest.py`, `tests/progress_log.py`, `workers.py`, `constants.py`, `search_cli.make_run`, `refine_cli.py`, the tests named below.

**Where the time goes now** (worked out from `testUpdate.md`, 22–24 December):
- The 36 slow files that use one process take 279 min. 220 of those minutes are setup, almost all of it decoding the same 1,000 random designs again in each file.
- Every test search decodes 2,000 random designs before its first evaluation, even at a budget of 60.
- One end-to-end test takes over 90 min because it refines ten designs with two workers.

**Where the tests will run.** For a public repo, GitHub lends machines with 4 cores and 16 GB, up to 20 at once, free, and they use no Claude limit. aero-forge is public today. The standard tests already pass on Linux (CHANGELOG, v1.1.0).
- Tests only. GitHub's terms do not allow other work on these machines, so design runs stay on the laptop.
- If the user makes the repo private, the machines shrink to 2 cores and a small monthly allowance. Then use one Claude Code cloud session instead (`claude --cloud`, also 4 cores and 16 GB). It counts towards the Claude limit.

Build:
1. **Decode once.** The shared fixtures (`designs`, `full_designs`, `decoded`, `decoded_0_3`, the legacy and U2 sets) load from `~/.aero-forge/test_cache/<key>.pkl`.
   - The key hashes the genome set, the brief, every data yaml, and every source file that `genome.py` imports, directly or not.
   - If a file is missing, decode in parallel in one `worker_pool` and save it. Keep the five newest keys. In the cloud, keep them with GitHub's own cache under the same key.
   - In-process CLI tests that decode the same designs (`tune-style`) use it too. Tests about decode itself (`test_decode_is_deterministic`) never do.
2. **Small test searches.** A fixture sets `search_centroid_samples` to 200 and `search_cells` to 40 (both assumed) with `monkeypatch.setitem` on `load_table("constants")`. Only the parent process reads them. Keep samples well above cells, or the k-means step fails.
3. **Refine limits as arguments.** `run_refine` and `refine_finalist` take the evaluation limits as arguments; today's yaml values are the defaults. Workers read the yaml themselves, so a monkeypatch cannot reach them. T3 uses the same arguments.
4. **Shrink the long tests, keep what each one proves.** The full-size versions stay under a new `release` marker. They run in the cloud before a version tag, where one job may take 6 h.

| Test | Now | New size | Still proves |
|---|---|---|---|
| `test_p7_end_to_end`, test brief | 92–95 min | finalists f00 and f01, 10 refine evaluations each | the whole sequence, up to a finished report |
| `test_p7_end_to_end`, second mission | 32–38 min | budget 40, best 2 finalists, 10 refine evaluations each | the sequence with a real search |
| `test_search`, chained runs | 73 min | 2 runs of 150 | each winner passes tier 2 and differs from the earlier one |
| `test_randomness`, two slow tests | 49–50 min | budget 40 | exact replay; very long seeds |
| `test_p1_determinism` | 27 min | budget 60, small grid | a busy PC does not change the result |
| `test_search`, same seed twice | 14 min | full size, `release` only | the replay test above proves the same thing |
| `test_tune`, slow CLI test | 14 min | same size, from the cache | unchanged |
| `test_gallery`, top by style | 9 min | style pool of 100 | the command's output |

   If a smaller size breaks a test by construction (no passing winner, say), raise the size until it holds. Never loosen what a test checks.

5. **The runner**, `plugin/scripts/run_tests.py`:
   - `--part 3/18` runs one share of the tests on the machine it is on. Shares are balanced by the durations of the last run (`tests/durations.json`). A test longer than 5 min gets a machine of its own.
   - `--cloud` pushes the commit to `ci/<hash>`, waits, and prints the summary. It waits with `git ls-remote` once a minute, which needs no login beyond the one that pushes. Started again for the same commit, it goes on waiting for the same run.
   - `--here` runs everything on this machine with 6 threads left free, for days without internet.
6. **`timing` marker** for the tests that measure time or processor share: `test_candidate_timeout`, `test_p7_workers`, and the runtime and speed-limit tests. They fail falsely beside other work.
7. **The workflow**, `.github/workflows/full-run.yml`. It starts only on a push to `ci/**`, never on a pull request. Pin every action to a full commit hash.
   - *prepare* (15 min at most): install the engine, build the decode cache.
   - *tests* (40 min at most): 18 Linux machines, one part each, and one Windows machine for the tests that need Windows (`test_p7_workers`, process throttling). One of the 18 runs only the `timing` tests, one after another.
   - *finish*: join the results into `summary.txt`, push it to `ci-result/<hash>`, delete `ci/<hash>`. Only this job may write to the repo.
   - A test that did not finish is listed as NOT RUN, and the run counts as red.
   - `summary.txt` has at most 15 lines: passed, failed, not run, minutes, the five slowest, one line per failure. The runner saves it as `test_runs/<hash>/summary.txt` (gitignored).
8. **First cloud run.** Some frozen numbers were made on Windows and may differ on Linux. Run those failures once on the Windows machine. What passes there stays in the Windows group. What passes only on the laptop gets the marker `laptop`, and `--cloud` runs it at home at the end, when no design run is going. Never loosen a check to make the cloud pass.
9. **Stop the log growing.** Move `testUpdate.md` to `testUpdate_1.1.md`. `progress_log.py` writes to `test_runs/` from now on.
10. Update `CLAUDE.md`: this plan is the active one, the new test commands, "Never wait for a test" and "Use both computers". Remove the lines they replace. Replace the test rule in `Fix/plan3.md` too.

Tests:
- A cached design equals a fresh decode, on 20 rows of each set. Changing one constant changes the key.
- No test is lost: every test name in the old standard and slow tiers is in the full run or the release tier (compare with a saved list).
- The parts together hold every test exactly once.
- On a tiny fake suite: a failing test gives red and its name; a test that never ends is stopped and shown as NOT RUN.

Expected time: 30 to 45 min. This is an estimate, not a measurement. If the first run is over 60 min, split or shrink its slowest test, and list the change for the user.

**User gate A:** the first full run is green in 60 min or less, part B's commits were made during it, and the laptop did nothing but the `laptop` tests.

### Part B: a wind tunnel page on every run

Read: `Fix/tunnel_prototype.py` down to the line `PAGE =`, `deliver_cli.report_cmd`, `viewer_tunnel.py`, `tunnel_cli.py`, steps 5 to 8 of `skills/forge/SKILL.md`.

**What the user wants (24 December).** Every run ends with a page like `f05_wind_tunnel.html`, which he already has: the solid aircraft, air lines coloured by speed, pressure on the skin. It is mostly for looks. Spend the effort on looks and on every shape working, not on accuracy.

**The prototype already does this.** Run with the engine's Python, `tunnel_prototype.py designs/<id>` made f05's page in about a minute on two slow cores: 1.1 MB, six angles, no new library (`numba` comes with `ribs`). Its lift is within 6 % of the engine's. It also solves the five benchmark aircraft in `tests/fixtures/benchmarks`, with believable lift and clean air lines.

Build:
1. Move the prototype into the engine: the solver to `tunnel_panels.py`, the page to `tunnel_page.py`. Keep its look and its controls. Do not redesign them.
2. `report` writes `wind_tunnel.html` beside `report.md` and `viewer.html`, every time it runs, for the drone the run picked. A LOOKS-ONLY pick gets the page too, with the banner on it.
3. Lift, drag and lift ÷ drag on the page come from today's tunnel file. If the pick has none, `report` makes it first.
4. The final reply of `/forge` gives the path of `wind_tunnel.html` next to `viewer.html`. `report.md` links to it. Update steps 5, 7 and 8 of `SKILL.md`.
5. Make it work for every shape aero-forge builds. The prototype leaves out:
   - flat-panel bodies and wings: cut each flat face into panels of about 16 mm;
   - wings joined at their tips;
   - aircraft with one side different (T5): trace both sides, switch off the step that makes left and right equal, and lead the fin's hidden vortex out through the end of the body.
6. The page never stops a run. If the air cannot be solved, show the solid model without air lines and say so on the page.
7. Remove the old "Wind tunnel" tab and the graphics-chip flow (LBM) from `viewer.html`, and link to the new page instead. Rewrite the old tab's tests, and take `test_p6_lbm*` out of the full run. Leave the LBM files on disk (2,692 lines) and ask the user in `gates_pending.md` whether to delete them.
8. When part B is merged, run `refresh_plugin.py --apply`, so that the user's own runs make the page from then on.

Tests (few, because it is for looks):
- One smooth design, one with a flat-panel body, one with joined tips and one without a body: each page opens with no console errors, shows air lines, and every button works.
- No air line passes through the aircraft.
- f05's lift is within 20 % of the engine's.
- With the solver made to fail, `report` still finishes and the page still shows the model.
- A page stays under 5 MB.

**User gate B:** the pages of `coastline-1-1-0` and of one flat-panel design. Pass = both look as good as `f05_wind_tunnel.html`.

---

## T2: The team file

Read: `models.Brief`, `plan_cli.py`, `cli.py`, `hooks/validate_brief.py`.

Build:
- `team.py` with the models, and `designs/<team>/team.yaml`:

```yaml
mission: "Patrol 10 km of coast and take close photos of anything odd"
job: {kind: route, length_km: 10, revisit_min: 60}
types:
  carrier: {copies: 1, propellers: 4, carries: {mini: 2}}
  mini:    {avionics_kg: 0.05, alienness: 0.8}
```

- Job kinds and their fields. Every kind also takes `wind_ms` (5 if not given, assumed).
  - `route`: `length_km`, `revisit_min`, `closed` (no by default).
  - `area`: `area_km2`, `strip_m` (width one pass covers), `overlap` (0.2, assumed), `time_limit_min`.
  - `points`: `count`, `spacing_km`, `minutes_each`, `time_limit_min`.
  - `always_on`: `distance_km`, `turnaround_min`.
- Every type, minis included, takes the same choices as a single drone: `controls`, `alienness`, `seed`. So the user can steer a mini's design on its own.
- `carries: {mini: 2}` puts one mini on each wingtip. `{mini: 1}` puts one on one side only (right, unless `side: left`). More than two is refused. `air_docking` is on unless the user turns it off.
- `propellers` counts all of them while docked, 2 to 5. The carrier's own are the total minus the minis: 1 sits in the centre, 2 are a pair, 3 are both (the existing `prop_pattern` control). Without it, the carrier has its own pair.
- `avionics_kg` is the weight of the electronics, 0.15 if not given, as today. Add it to the brief as an optional field, with an optional `avionics_box_m`. With 0.15, `derive` makes a 15-minute camera mini weigh 0.96 kg. With 0.05 it is 0.71 kg.
- Docked drones take off and cruise together, so the mini's brief gets the carrier's launch and cruise speed.
- Copies of a mini default to carriers × number carried. Fewer than that is refused.
- Each type has a normal folder inside the team's folder (`designs/<team>/carrier/brief.yaml`), so today's commands and the brief hook work on it unchanged.
- `team-plan T`: checks the file, runs today's feasibility check on each type, puts minis first, and prints one table: type, job, copies, who carries it, expected minutes.
- Refuse, with a plain message and a fix: a mini that carries something, an unknown type name, a propeller count that does not add up, zero copies.
- At most 6 types per team by default (`team_types_max`, assumed). Copies have no limit.
- The hook also checks `designs/**/team.yaml`.

Tests:
- Each refusal above, with its message.
- Ten copies give the same plan and the same expected minutes as one copy.
- `team-plan` starts no search and writes no design files.

**User gate:** `team-plan` on four fixtures: one drone, ten copies of one type, four propellers with two minis, three propellers with one mini. Pass = the tables say what the user meant.

---

## T3: One command for the whole team, inside a time limit

Read: `search_cli.py`, `refine_cli.py`, `refine_search.py`, `derive.py`, `workers.py`, `timings.py`, `prepare.py`.

**Weight is flexible (decided by the user, 24 December).** A drone may weigh what it needs, as long as thrust, wing and battery follow. Today the search designs too light: on the coastline brief it plans for 0.925 kg and 17 Wh, but the finished drone weighs 1.3 kg and carries 32 Wh. Refine corrects this on every finalist, and took 46 of the last run's 71 min.

Build:
1. **Design for the real weight.**
   - `derive` sizes for the own-mass target it already works out, with the battery sized at cruise speed.
   - In refine and verify, weight alone never fails a design. Print the mass check's `closure` margin, but do not judge by it. The search keeps it, because every check there flies the planned weight.
   - A limit the user types (`mass_max_kg`) stays hard.
   - The motor, spar, battery and wing must follow the finished weight. Find every refine and verify check that still reads `req.mtow_kg` and give it the finished weight. The motor is one of them.
   - One limit stays. The engine assumes a hand throw of 11 m/s, so the stall speed must be 9.2 m/s or less. If the wing cannot grow enough, say so and suggest a catapult.
   - Prove it on the coastline brief: one run each way, same seed and budget. Compare finalists passing before and after refine, and refine's time. Keep the new way if it delivers at least as many passing designs.
   - List every frozen value that moves, old and new, for the user. Refreeze only after that.
2. **Make each check cheaper.** In one test on the reference finalists, 43 % of decodes repeated one already done in the same check.
   - Remember the last few designs inside a check. In 10 quick (tier-1) checks this cut CPU time by 24 % with identical results. In tier-2 checks the gain was not clear, so measure it.
   - Then port by hand what still applies from the unmerged branch `neon-audit-fix` (24 November). It reuses wings, bodies and VLM panels that did not change. Leave out its `_sample_triangles`, which moves the sample points.
   - Results must stay byte-identical. Drop any change that breaks this.
3. **`team-run T`** runs search → refine → verify, then the tunnel, build and render of the finalists to show, for every type. Minis go first.
   - It stops there, because the visual critic is Claude's part. **`team-finish T`** then does the full build, render and report of every pick, so each type gets its wind tunnel page.
   - The work runs in its own process. A background command can last 2 hours at most (`timeout: 7200000`), so the command only waits. After 110 min it returns `still_running`. Starting it again goes on waiting and never starts the work twice.
   - One shared worker pool. `run_refine` opens its own today; let it take one, as `run_verify` does. All ten finalists are refined side by side, so the slowest one sets the time and most workers sit idle at the end. The next type's search uses them.
   - A mini is first picked without the critic (verify's first choice), because the carrier needs its size and weight. The critic and the user see it at the end and can change it (item 5).
   - `team_state.json` records each finished stage. After a crash or a restart, the same command carries on from there.
   - One type failing does not stop the others. The final summary has at most 40 lines.
4. **`--minutes M`** sets the total time, split over the types from the recorded timings.
   - It lowers refine evaluations per finalist first (50 down to 20), because refine takes most of the time, then the search budget (1,500 down to 500). Both floors are assumed. Refining fewer finalists saves nothing, since they run side by side.
   - The summary gives the numbers used, so the run can be repeated. If M is too short, it refuses and gives the shortest time that works.
   - The same option works for one drone. Without it, nothing changes.
5. **Change one drone** (asked for by the user, 24 December).
   - `team-pick T mini=f03` takes another finalist from the same run.
   - `team-run T --only mini` designs that type again, with new controls if the user gave any.
   - Both keep the other types, and repeat only what depends on the change: the docked checks, the carrier's spar, the pages and the team report. If the carrier no longer passes, name the check that fails.

Tests:
- A team of one, with the same seed, gives the same bytes as the normal commands for finalists.json, refined.json and verified.json.
- Two types in a team give the same finalists as each type run alone.
- Stopped in the middle of refine and started again, it finishes without redoing finished stages. Started twice at once, the second only waits.
- A time that is too short is refused, with the shortest time named.
- Changing the mini leaves the carrier's finalists byte-identical.

**User gate:** `team-run` on two types (the `p1_coastline` and `m07_coastal_quiet` briefs) with `--minutes 120`. Pass = it ends in time, and each type has a passing design or says plainly that none passed.

---

## T4: How many drones, and does each type earn its place?

Read: `team.py`, `checks.run_checks`, `missing_mass.flown_items`, `known_error.py`.

Build:
- **Wind.** Average ground speed there and back = (cruise² − wind²) ÷ cruise. One way = cruise − wind.
- **The job fills in the brief.** A route sets the range to one full trip, scaled up for wind. The other kinds set the endurance to the time on the job plus travel. A mini rides out docked, so its endurance is its job, the way back to the carrier, and 5 min of docking tries (assumed). It must also reach the base or a landing place if docking fails. A number the user gives always wins.
- **Number of drones** (`team_size.py`). `copies: auto` works it out. A number the user gives always wins, and the tool says what that number achieves. Round every result up.
  - *Route, out and back:* 2 × length ÷ (ground speed × revisit time). For a closed loop, leave out the 2. Then × (flight time + turnaround) ÷ flight time, so charging is covered. If one drone cannot fly the whole trip on one charge, say how many launch sites the route needs.
  - *Area:* area ÷ (ground speed × strip width × (1 − overlap) × minutes on the job per flight × flights that fit in the time limit).
  - *Points:* number of points ÷ how many one drone can visit in the time limit (spacing ÷ ground speed + minutes at each).
  - *Always on:* (flight time + turnaround) ÷ (flight time − travel there and back).
  - A mini that recharges on the wing can make several trips. Print how many, but do not plan fewer minis because of it: air docking is unproven.
  - Spares are listed separately (1 per 5, assumed) and never hidden in the count.
- **Swap test.** Take each type's finished drone as it is, with its size, battery and motor fixed. Check it with `run_checks` (tier 2, own mass) against every other type's brief. Do not use its genome: decoding a genome under another brief builds a drone of a different size. If one drone does another's job about as well (smallest margin within 0.05, assumed), recommend one design with more copies. The user decides.
- **Plain test.** Work out the same job for one drone alone, and for copies of the best single type. If either does as well as the team, the report says so in its first line.

Tests:
- Each formula against a case worked out by hand.
- A drone checked against its own brief gives the same margins as `verify`, within 0.01.
- Two types with the same brief are recommended for merging. A slow long-range type and a fast short-range type are not.
- `auto` never gives zero, and an impossible job names what blocks it.

**User gate:** the counts for a 10 km route, a 5 km² area and an always-on job. Pass = the user agrees with the numbers and the reasons.

---

## T5: Minis on the wingtips, with air docking

Read: `models.Design`, `airplane.py`, `checks.run_checks`, `balance.py`, `cg_rule.py`, `spar_sizing.py`, `data/controls.yaml`.

**The user's idea.** The outermost propellers of the big drone are small planes of their own. Docked, they help pull it. When needed, they fly off, do their job, and dock again in the air. Two minis sit one on each wingtip. One mini sits on one side, so the aircraft is lopsided until it leaves.

**The rule that makes it work.** Each docked mini carries its own weight on its own wing. The carrier is then a normal design that can fly alone on its own propellers, and the search does not change.

**First numbers** (planner's estimate with the vortex-lattice method: a carrier with f05's weight and span but level tips, minis of 0.7 kg and 0.8 m span):
- Drag with two minis docked: 1.64 N. All three flying apart: 1.95 N. So docking saves about 16 %. With one mini it saves about 11 %.
- One mini alone: 1.7° of aileron keeps the carrier level at 14.4 m/s, and 2.9° at 11 m/s.
- One mini alone can push at most 28 % of the carrier's drag on top of its own. With more, the carrier's own motors (at 0.45 m) can no longer keep it straight.
- Two minis more than double the bending at the carrier's wing root: 9 N·m of its own at 4 g, 12 N·m more from a mini.
- Close to the carrier's wingtip, the air rolls the mini. Coming in from behind, it needs up to 4.3° of aileron to stay level, of about 15° it has. With the carrier's outer flaps raised 10°, it needs 2.3°.

Build:
1. **Shape rules**, set through today's controls.
   - Carrier: no joined tips, own propellers inboard, the last wing section within 10° of level (assumed), and a tip chord of at least 80 % of the mini's (assumed). f05 could not be a carrier, because its tips rise 41°.
   - Mini: free wingtips within 10° of level too, and its propeller on the centre line. Everything else about its shape stays open, so the search can make it as strange as the user asks.
2. **The docked aircraft** (`docked.py`). Copy the carrier's `Design` and add the mini's parts, inner tip against the carrier's tip. Two minis are mirrored parts. One mini is unmirrored parts on one side. The docked aircraft gets its own wind tunnel page. Find the angle the mini is held at so that it lifts its own weight at cruise.
3. **The joint** works sideways, so that one joint serves both letting go and docking.
   - The mini's spar ends in a tapered pin. The pin slides into a funnel in the carrier's wingtip, straight onto the end of the carrier's spar. A second small pin stops it twisting, and a latch holds it.
   - It is rigid, never a hinge: in a 1953 US test the small plane swung up round its hinge onto the bomber's wing, and both crashed.
   - To let go, the latch opens and a spring pushes the mini off.
   - Its printable shape belongs to plan 3.
4. **Air docking** (asked for by the user, 24 December). Flying a pin into a small hole is too precise for two drones in moving air. DARPA's Gremlins missed all nine tries in 2020, each by inches, and caught one in 2021. So the hardware makes the target bigger, with the cable and hook that NASA has studied for wingtips:
   - A thin line trails from the carrier's wingtip, through the middle of the funnel, with a small cone at its end.
   - The mini has a light V-shaped fork on its inner wingtip, 15 cm tall. It comes in from the side until the fork hooks the line.
   - A small winch reels in the line and guides the pin into the funnel. It pulls with 0.3 N at most, because a hard pull on its wingtip would turn the mini.
   - The mini then has to hold its height to about 7 cm instead of 1 cm, and can be up to 50 cm too far back.
   - Reserve the room, and 80 g per wingtip for pin, funnel, latch, winch, line and fork. The sizes, weights and forces in this item are assumed.
5. **Power and charging.** Contacts in the funnel run the docked mini's motor from the carrier's battery, so the mini leaves with a full one. Both batteries need the same number of cells. A small charge board (15 g, assumed) refills the mini after it docks. Count all of it in the carrier's battery.
6. **Stronger spar.** Size the carrier's spar with the minis on, for the worse of two cases: 4 g with the mini's lift 30 % off, and 1.5 g with no lift from the mini (both assumed). The extra spar and the joints count in the carrier's weight from the start.
7. **Checks**, in refine and verify only:
   1. *Docked.* Every normal check on the whole aircraft with all motors. The launch in the brief is the docked launch. Suggest a catapult when the docked span is over 2 m (assumed).
   2. *Lopsided.* With one mini on, level flight at cruise and at the slowest flight point needs 5° of aileron or less, and every motor stays within its limits. Aileron: outer 40 % of the wing, a quarter of the chord, 60 % effective (all assumed). This also covers a pair after one mini has left.
   3. *Alone.* The carrier passes its normal checks on its own motors.
   4. *Way out.* Pushed off sideways, the mini touches no propeller, wing or tail.
   5. *Stuck joint.* It can fly home and land with the minis still on.
   6. *Docking speed.* At one speed, both fly at least 20 % above their stall with 10 % of their power to spare (assumed).
   7. *Docking path.* From 50 cm out until contact, the mini needs at most a third of its aileron. No propeller comes within 10 cm of the line or the other aircraft (assumed).
   8. *Bump.* Both wingtips stand a contact at 0.5 m/s (assumed).
   9. *Failed docking.* After its job and 5 min of tries, the mini still reaches the base or a landing place on its own battery.
8. For the autopilot, list weight, balance point, motor split and aileron angle in each state (docked, lopsided, alone), and the docking speed, path and flap setting. aero-forge does not write the docking software.

The engine has no roll or yaw balance today. Add a small one (`lateral.py`) that solves for the aileron and the motor split with the vortex-lattice method. AeroSandbox accepts one-sided aircraft.

Tests:
- A carrier without minis gives the same files as a normal run.
- Two minis: no roll and no yaw.
- One mini, on the planner's case: a straight 1.46 × 0.16 m wing at 1.305 kg and a 0.8 × 0.1 m mini at 0.705 kg, both NACA 4412, 14.4 m/s. Leftover roll 0.36 N·m and aileron 1.7°, each within 10 %.
- The docking case, same two wings, each at the angle where it carries its own weight alone: with the mini's quarter-chord 25 cm behind the carrier's and the wingtips 2 cm apart, the mini needs 4.1° of aileron, within 10 %.
- A propeller too close to the line fails check 7. A carrier that only flies with its minis on fails check 3.

**User gate:** `team-run --minutes 120` for a carrier with two minis, then the same two types with one mini. Then change the mini (`team-run --only mini`). Pass = on its wind tunnel page the docked aircraft looks like the user's idea, the lopsided and docking numbers make sense, and the new mini fits without a new carrier.

---

## T6: Parts that swap, and parts you can buy

Read: `spar_tubes.py`, `spar_sizing.py`, `hardpoints.py`, `layout.py`, `own_mass.py`, `mass_report.py`, `refine_space.py`.

### Part A: modules

**What the user wants.** Modular like Zipline's drones, where the crew snaps together body, wings and battery, and swaps what breaks. There, the wings need repairs most often.

Build:
1. Split every finished drone into modules: body with the electronics, battery, left wing, right wing, tail, motor pods, camera nose. A wing longer than 60 cm (assumed) becomes two modules.
2. Cut where the spar can run through and the bending is low. Never cut through a flap, a servo or the payload hatch.
3. Size each joint for the forces at its cut, with the minis docked. Use at most three joint sizes in the whole team (assumed).
4. Reserve 25 g per joint, and 10 g per module for an ESP32 with its contacts (both assumed). Count them from the start, so that the weight is honest.
5. Share modules across the team where it works: the same battery, motor pod or tail on the carrier and the minis.
6. `modules.yaml` and one table in the report: module, weight, joint size, which drones use it. Count spares per module instead of per drone.
7. Plan 3 makes the joints printable. `modules.yaml` must hold what it needs: position, forces, size and contacts of every joint.

### Part B: real parts

Build:
- `parts.yaml`: battery packs, motors, speed controllers, servos, and the magnets, contacts and winch motor for the joints, 5 to 10 sizes each, with mass, size, rating and a source link. Spar tubes stay as they are.
- After refine, move each part up to the next real size and check the design again. If no real size passes, keep the calculated size and mark it "not a stock part".
- Across the team, use as few different sizes as possible while every type still passes and none gains over 3 % mass (assumed).
- `team_parts.csv`: part, which types use it, number needed with copies and spares.

Both parts are on for teams of two or more types. They are off otherwise unless asked for (`modules: "on"`, `real_parts: "on"`), so normal results do not change.

Tests:
- With both off, a single drone's files are byte-identical to main.
- Every CAD part belongs to exactly one module. No cut crosses a flap, a servo or the hatch. Every joint passes at its worst load.
- Every bought part in a finished team is in `parts.yaml` or marked.
- Sharing never turns a passing check into a failing one.

**User gate:** the module table and parts list of T5's team. Pass = the user could order the parts, and knows what to swap after a crash.

---

## T7: Team report and 3D view

Read: `report.py`, `viewer.py`, `mesh.py`, the outputs of T3. Sections for T4, T5 and T6 appear only when their results exist.

Build:
- `team.md`: the plain-test result first, then one table (type, job, copies, mass, battery, endurance, failed checks), T5's three states (docked, lopsided, alone) and its docking numbers, the module table, the parts list, a timeline of the mission, and the limits (nothing flight-tested, no flight permission implied, the known errors in `Fix/validation.md`).
- `team.html`: every type side by side at the same scale, links to each type's viewer and wind tunnel page. A carrier with minis gets the three stages of `mothership_sketch.html` (docked, one away, docking), with the real shapes. A slider takes each drone apart into its modules.
- One design's 3D file is 5.8 MB today and its viewer 8.7 MB. The team page needs a lighter mesh: outer parts only, coarser, at most 2 MB per type. Limit for the page: 20 MB (both assumed).
- Any LOOKS-ONLY banner on a type also shows at the top of the team report.

Tests:
- A team of one links to the same viewer.html as a normal run and adds nothing to it.
- All types use one scale (compare two bounding boxes with their design files).
- The page has every type and the right number of copies, stays under the limit with 6 types, and opens with no console errors.

**User gate:** open `team.html` for T5's carrier team. Pass = the user can see how the drones dock, how they come apart, and which one does what.

---

## T8: `/forge team` and release 2.0.0

Read: `skills/forge/SKILL.md`, `controls-guide.md`, `agents/visual-critic.md`.

Build:
- New mode `team <mission>`. In `new`, words like "drones", "fleet", "swarm" or "mothership", or a number above one, bring up one question: one drone or a team?
- `controls-guide.md` part D: turn the mission into the job, types, copies, propellers and what carries what. One table and one "go" for the whole team. Afterwards, "change the mini" or "make the mini stranger" runs T3's item 5.
- Claude's part stays small: `team-run` in the background, the critic once per type with at most 3 images, then `team-finish`. Claude reads only the team summary.
- README: what a team is, an example, the time dial, the limits. Version 2.0.0 in all three manifests. If plan 3 is released later, its version becomes 2.1.0.

Tests:
- End to end at small budgets: a team of one, two different types, a carrier with two minis, ten copies.
- The `release` tier, run in the cloud on the final commit.

**User gate:** a clean install, then `/forge team` with "Patrol 10 km of coast with one carrier and two small camera drones on its wings" and 120 minutes, then "make the minis stranger". Pass = it finishes in time, `team.html` and every wind tunnel page open, and each type has a passing design or an honest reason why not. Then merge, tag `v2.0.0` and push. Delete the test install afterwards (the last one left 1.8 GB behind).

---

## Left out on purpose

- Quadcopters, and bought drones as team members (the engine has no hover physics).
- The docking and autopilot software. aero-forge gives the numbers it needs.
- The printable shape of the joints: plan 3, after this one.
- New shape rules for stranger designs: a separate upgrade.
