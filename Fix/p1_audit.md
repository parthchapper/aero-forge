# P1 audit (branch p1-wip, audited tip 12a6dba)

Method: review on a `git archive p1-wip` snapshot (not the working tree). Every P1 Build and Tests item in `Fix/plan2.md` was checked against the code and against real outputs. The real outputs are `check <copy of tests/fixtures/p1_ref> --mass-basis baseline|own` at tier 2, plus an energy split run (below). Also checked: frozen fixtures, `reference.yaml` and SPEC (`git diff main..p1-wip` is empty for all of them), sizes of the touched files and functions, magic numbers, and tests changed in P1 (no existing test was edited, only new ones added).

## Plan items

| Item | Result |
|---|---|
| Setup: test brief + `tests/fixtures/p1_ref/` | Present (b94e573, b9ab6d0). Gate numbers reproduce the CHANGELOG exactly on the fixture. |
| Determinism: CPU-time candidate limit, wall safety 3x | Built (4fe1240). Not load-independent after a timeout (A2). The idle-vs-load search test never ran under load (A1). |
| Build: `mass_basis` through flight_state → trim, stall, power, energy, structure, efficiency | Built. Only `flight_state` reads `mtow_kg` for the flight checks, and `flight_requirements` changes only `mtow_kg`. Aero samples do not depend on weight, so tier 1 reuses them correctly. Point speeds come from the brief (`derive._points`: stall target, cruise, launch), never from MTOW, so both bases fly the same speeds. Preparation (balance, incidence) stays at baseline: logged Deviation. |
| Build: installed power and battery at own mass; "report both bases" | Power check: built. Battery: `req.battery_wh` is the design's battery (no per-design battery), correct. "Report both bases": missing. No output shows installed power or battery per basis (A4). |
| Build: energy at P3 when the brief sets a cruise speed | Built only for "own". "baseline" keeps P2 because changing it would change frozen values (hard stop, logged Deviation). |
| Build: `check D --mass-basis own`; report.md names the basis | Built. `check D` checks the wrong design when the critic picked another finalist, and the summary does not name the checked finalist (A3). |
| Test: baseline byte-identical to main | Frozen fixtures and their tests are unchanged and pass. `test_baseline_checks_are_byte_identical_to_the_frozen_search_reports` compares all 10 finalists at tier 1. |
| Test: own lowers stall, power and energy margins on the pick | Present, strict `<`. Real values: stall +0.289 → +0.234, power +0.300 → +0.285, energy +0.278 → −0.303. |
| Test: energy at cruise ≥ energy at loiter | Present (P3 55.0 W vs P2 30.0 W at the pick). |
| Test: own = baseline mass gives identical results | Loosened: energy is excluded (A5). |

Energy split on f01 (tier 2), to read the gate correctly:

| weight | P2 (loiter) | P3 (cruise) |
|---|---|---|
| baseline 2.055 kg | +0.278 (30.0 W) | −0.259 (51.8 W) |
| own 2.390 kg | +0.130 (33.9 W) | −0.303 (55.0 W) |

The P2 → P3 switch moves the margin by about −0.54. The extra 0.335 kg moves it by only −0.04 to −0.15. The energy failure under "own" comes mainly from sizing at cruise, not from the mass.

## Findings

| ID | File:line | Severity | Issue | Failure scenario | Fix |
|---|---|---|---|---|---|
| A1 | tests/test_search.py:256-273 | Medium | The idle-vs-load test shares one `stop` Event across both runs. It is set after the idle run, so the burners of the "loaded" run exit at once. The test never runs under load. | The determinism claim "same finalists idle and under load" has no search-level evidence. A regression to wall-clock limits would still pass. | Clear the Event before each run. Add a fast unit test that runs `run_limited` beside 2 x cpu_count busy processes. It must pass on CPU-time code and fail on wall-clock code. **Fixed** (9a34ef0, test 2581e52; checked: the test fails with a wall-clock limit). |
| A2 | src/aeroforge/candidate.py:126 (`run_limited`) | Medium | After a timeout the stuck thread keeps running. `process_time` counts its CPU, so every later candidate in that worker reaches the limit 2x (3x, ...) sooner. The CHANGELOG calls this "rare", but 1.0 faceted pod searches had 35 timeouts (U5 Known issue). | After one timeout, which later candidates drop depends on how tasks were distributed to workers. Same seed, different finalists. The worker also runs slower for the rest of the search. | After a timeout, raise `SystemExit` in the stuck thread (`PyThreadState_SetAsyncExc`), so it stops at its next Python bytecode. Limit: a thread inside one long C call (OCC, BLAS) stops only when that call returns. **Fixed** (2581e52; checked: the thread-stop assert fails without `_stop`). |
| A3 | src/aeroforge/physics_cli.py:96 (`_pick_genome`) | Medium | `check D` checks `verified.json` order[0]. It ignores `critique.json`, while `build` delivers the critic's pick (`deliver_cli._order`). The summary does not say which finalist was checked. | After step 6 the critic picks f02. `check D --mass-basis own` reports f01's numbers as the delivered design's. | Use `deliver_cli._order` (critique-aware). Put `finalist` in the summary. **Fixed** (41e3f7d). |
| A4 | src/aeroforge/physics_cli.py:162 (summary) | Medium | Build item "Report both bases" (installed power and battery) is not met. Neither check.json nor the summary shows the installed power or battery a run used. | At the gate the user cannot see that "own" assumed 359 W installed instead of 308 W. | Add `flight_mass_kg`, `installed_power_w` (both bases) and `battery_wh` to the summary. Do not add them to `CheckResult.detail`, which is compared byte for byte with the frozen p1_ref reports. **Fixed** (41e3f7d). On f01: own 358.5 W, baseline 308.3 W. |
| A5 | tests/test_mass_basis.py:89 | Medium | Plan test "own = baseline mass gives identical results" was loosened: energy is excluded, because the energy point (P2/P3) is tied to the basis. | A weight-path bug in the energy check under "own" would pass this test. | Making the bases pick the same point changes "baseline" (frozen values): hard stop, kept as a Deviation. Close the gap within the rules: on a range copy of the test brief both bases size energy at P3, and every check, energy included, must match at equal mass. **Fixed for range missions** (2fba717, replaced in the next commit: the first version compared identical inputs and could not fail). Endurance missions keep the P2/P3 Deviation (hard stop). |
| A6 | tests/test_candidate_timeout.py:48-58 | Low | The spin test sets `stop` after its asserts, so a failing assert leaves the spinning thread running. Its wall-time assert (< 0.6 s) can flake on a loaded host. | One failure leaks a busy thread into the rest of the test session. | `try/finally` (done with A2). The wall bound is kept: it is what shows that the CPU limit fired. **Fixed** (2581e52). |
| A7 | src/aeroforge/cli.py:33 (`_parser`) | Low | 61 lines, over the 50-line rule. It was already 55 on main; P1 added 6. | None at run time. | Known issue: split the `check` parser out with the next CLI change. **Deferred** (CHANGELOG). |
| A8 | src/aeroforge/physics_cli.py:96 | Low | `build` delivers "the first verified finalist whose CAD builds". `check D` (after A3) takes the first of the critique-aware order without building CAD. | If the critic's pick fails to build, `check D` checks a design that was not delivered. The summary's `finalist` field (A3) makes this visible. | **Deferred** (CHANGELOG Known issues). |
| A9 | src/aeroforge/checks.py:220 | Low | With "own", motor and ESC masses stay sized at the baseline installed power (already logged). | About 0.02 kg low on f01. | **Deferred** (already a Known issue, P3 refine). |
| A11 | tests/test_candidate_timeout.py (load test) | Low | The new load test starts 3 x cpu_count busy processes and checks timing both ways; in the smoke tier it could make runs after every edit flaky. | Flaky smoke run on a busy host. | Moved to `NOT_SMOKE` (standard tier). **Fixed**. `_stop` also undoes the async exception if CPython reports more than one thread matched. |
| A10 | src/aeroforge/prepare.py (balance) | Info | Preparation (body shift, incidence, fin) trims at the baseline weight, also under "own". The trim check then re-trims at own weight. | None found: trim margin +0.413 under "own". | Logged Deviation. No change. |

No Critical or High findings. Medium: A1-A4 fixed, A5 fixed for range missions only (endurance blocked by a hard stop). Low: A6, A11 fixed; A7, A8, A9 deferred. No frozen, reference or SPEC change. Nothing in P1 slows the search: the poll loop costs one clock read per 0.05 s.
