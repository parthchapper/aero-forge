# P1 audit (own-mass check mode)

Reviewed on a `git archive` snapshot of p1-wip at 9c077d2 against main bbf39f1. Each Build and
Tests item of P1 in plan2.md was checked against the code and against real outputs (the gate run on
designs/p1_ref, and an independent re-run of the 1.0 code from bbf39f1 for the baseline values).

## Plan items

| Plan item | Status |
|---|---|
| Setup: test brief p1_coastline.yaml | done; assumed fields marked `# assumed` |
| Setup: reference finalists seed 7, pick f00, committed to tests/fixtures/p1_ref | done |
| Determinism: candidate timeout is CPU time, wall safety 3x | done (`run_limited`) |
| Decision A | A1 taken unattended, logged in CHANGELOG |
| Build: mass_basis through flight_state, trim, stall, power, energy, structure, efficiency | done; balance stays on baseline (documented) |
| Build: installed power and battery, both bases reported | done; power as built (user approved deviation), battery = req.battery_wh in both |
| Build: energy at cruise P3 | done for "own"; "baseline" keeps 1.0 loiter so frozen values hold |
| Build: `check D --mass-basis own`, report.md names the basis | done; report column only appears once a report is built from an own check (P3 refine) |
| Test: baseline byte-identical to main | partial: see A1 |
| Test: own margins lower when own mass > baseline | done (tier 1, first 3 heavy finalists incl. f00); gate shows it at tier 2 |
| Test: energy at cruise >= loiter | done |
| Test: own mass = baseline gives identical results | done (range mission identical; endurance differs only in energy point) |

## Findings

| ID | File:line | Severity | Issue | Failure scenario | Fix |
|---|---|---|---|---|---|
| A1 | tests/test_p1_own_mass.py:61, fixtures/p1_ref/golden_main_tier1.json | Medium | "Baseline equals 1.0" is tested on only 4 references at tier 1, none at tier 2, and none on the P1 brief. The plan asks for all frozen and reference values. | A change that moves tier-2 baseline values (VLM path, stall order, prepare_tier2 weight) passes the suite. | Golden regenerated from bbf39f1 code: every reference at tier 1, 3 references and 3 P1 finalists at tier 2. Tier-2 part is a slow test. |
| A2 | physics_cli.py:139 `check_cmd` | Medium | 53 lines, over the 50-line rule (was 37 in main). | Rule breach; harder to review. | Split the genome lookup and output naming out. |
| A3 | cli.py:31 `_parser` | Medium | 65 lines (55 in main, P1 added 10). Pre-existing breach made worse. | Same. | Move the check sub-parser into its own helper. |
| A4 | physics_cli.py:177 | Medium | `check design.yaml --mass-basis own` writes its own-mass report to `check.json`, the delivered baseline file name. | A user checks a delivered design at own mass and silently replaces the baseline check.json that report/deliver read. | File mode: baseline keeps `check.json`; own writes `check_own.json`, as dir mode does. |
| A5 | mass.py:160, aero.py:92, checks.py:300, physics_cli.py:147, prepare.py:374, cli.py:89 | Medium | Mass-basis names and validation repeated: three separate validators with three error types, and bare "baseline"/"own" literals in mass.py, prepare.py, physics_cli.py, cli.py. | A third basis added in one place and not the others is accepted by one layer and refused by another. | One home (`mass.py`: BASELINE, OWN, MASS_BASES, `require_mass_basis`); every layer uses it. |
| A6 | tests/test_p1_determinism.py | Low | Not discriminating: with budget 60 no candidate gets near the 120 s limit, so the test would also pass under the old wall-clock limit. The mechanism itself is covered by `test_a_candidate_is_not_dropped_because_the_machine_is_busy`. | A regression back to wall-clock time would not fail this slow test (the unit test still catches it). | Known issue. A discriminating version needs a per-run timeout override reaching spawned workers; not worth a 37-min test now. |
| A7 | candidate.py:132 `_abort` | Low | `PyThreadState_SetAsyncExc` stops a timed-out thread at its next bytecode. It can land inside library code that holds module state (e.g. a lock or a cache being filled). | A rare timed-out candidate leaves a half-built cache in a worker; the next candidate in that worker could misbehave. | Known issue; only on timeouts, which are rare. Watch for it in P3 refine. |
| A8 | candidate.py:161 | Low | `time.process_time()` counts every thread of the process. BLAS is pinned to 1 thread, but other native thread pools (OpenMP) are not limited. | On a machine where a library spins extra threads, CPU time runs faster than one core and candidates drop early. | Known issue. |
| A9 | checks.py | Low | 400 lines exactly: at the limit. | The next added line breaks the rule. | None now; P2 should split before adding. |

Verdict before fixes: no Critical or High findings. The own-mass numbers at the gate reproduce exactly.

## Independent check of the baseline values

The bbf39f1 code and the p1-wip code (9c077d2) were run side by side in the same venv on every
reference genome at tier 1 (44), three references at tier 2 and the P1 finalists f00-f02 at tier 2:
the two JSON outputs are **byte-identical**. The old 4-reference golden is a subset of the new one
and matched it exactly.

## Fixes (phase 2)

| ID | Status | Commit |
|---|---|---|
| A5 | fixed: `mass.py` holds BASIS_BASELINE, BASIS_OWN, MASS_BASES and `require_mass_basis`; unknown basis is ValueError everywhere (SpecError at the CLI). Also removes the clash between `aero.BASELINE` ("baseline") and `reference.BASELINE` ("conventional") | faf66fd |
| A3 | fixed: `_parser` 65 -> 46 lines | c5391f6 |
| A2 | fixed: `check_cmd` 53 -> 43 lines | f05e8d8 |
| A4 | fixed: own check of a design.yaml writes check_own.json; test added | f05e8d8, 54a93d8 |
| A1 | fixed: golden_main_baseline.json (bbf39f1 code) covers 44 tier-1, 3 tier-2 references and P1 f00-f02 at tier 2; tier-1 part in the standard tier, tier-2 part slow | 54a93d8 |
| A6-A9 | Low: logged as Known issues in the CHANGELOG | |
