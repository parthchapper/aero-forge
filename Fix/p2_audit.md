# P2 audit (mass model consistency)

Reviewed on a `git archive` snapshot of p2-wip at 9adb2f6 against main 4c9671a (13 commits). Each
Build and Tests item of P2 in plan2.md was checked against the code and against real outputs: the 44
references on the sample brief, the 10 P1 finalists on the P1 brief (tier 1 and tier 2), the
cut-list masses of every faceted P1 finalist, and the file and function length rules. Scripts and
logs of the real-output runs are not committed; the numbers are quoted in the table.

## Plan items

| Plan item | Status |
|---|---|
| Snapshot frozen values before the change, diff after, one approved batch | done (`Fix/p2_frozen_before.json`, `p2_frozen_diff.md`); the diff judges the unsized search-stage designs only (see A3) |
| One skin areal density read by mass.py and panels.py; material named in report.md | done; the constant exists once. Wings agree with the cut list to 0-10 % (A9) |
| Spar sized from the catalogue (6, 8, 10, 12, 16 mm, yaml, assumed) at SF 1.5 | built, but breaks balance: see A1 |
| Mass breakdown table by part in report.md | done; wiring row says "not in the mass model" |
| Test: box body through both paths | done (by hand, both mirrored and not) |
| Test: spar diameter monotone with load | done |
| Test: structure on all 44 references | weak: cap of 6, no balance or passable check (A2) |
| Test: every frozen-value change listed | done for search-stage designs; sized designs not listed (A3) |
| User gate: mass breakdown of f00 | accepted by the user, but the breakdown shows f00 failing static (A1, A3) |

## Findings

| ID | File:line | Severity | Issue | Failure scenario | Fix |
|---|---|---|---|---|---|
| A1 | spar_sizing.py:125 `sized_prepared`, checks.py:374 | Critical | Spars are resized after the design was balanced and nothing re-balances. Shrinking 16-25 mm tubes to 6-12 mm takes 100-250 g off the wings and moves the CG forward. Measured: on the 44 references (tier 1, sample brief) static passes on 44 of 44 unsized and on 17 of 44 sized; passable 27 -> 7. On the 10 P1 finalists (tier 1) static passes on 9 unsized and on 3 sized (f00 -1.52, f09 -2.03). At tier 2, f00 sits at 0.333 MAC aft margin against the 0.125 target and a 0.20 band edge (static -0.885): `Fix/p2_gate_f00.md` shows it. | `verify` sizes every finalist, so most finalists stop being passable, the winner falls back to a failing design, and a user would receive a design that fails the pass bar for static. It also changes structure results (f01: +0.026 unsized, -0.037 sized) because the load follows the CG. | `Adjust` carries the sized tubes; `decode` applies them; sizing repeats `prepare`/`prepare_tier2` with the tubes so every pass is balanced, until no tube changes. The memo key and the design notes carry the tubes. |
| A2 | tests/test_p2_mass.py:187 | Medium | The structure test allows up to 6 failing references (`<= 6`, a magic cap equal to the pre-P2 count) instead of naming them, and no test asserts that a sized design is still balanced or passable. That is how A1 got through. | A new structure failure, or the A1 balance loss, passes the suite. | Name the failing references and fail on any other; add tests that sized references keep static and the passable bar, and a tier-2 test on f00 through `verify_candidate`. |
| A3 | Fix/p2_frozen_diff.md, Fix/p2_gate_f00.md | Medium | The frozen diff judges unsized (search-stage) designs; the sized designs `verify`/`check` produce, and the gate pick, were not diffed. The gate also judges f00 against the committed P1 requirement (MTOW 1.677 kg) while a fresh P2 derive of the P1 brief gives 0.925 kg (-45 %), so "own mass is -20.8 % of the baseline" and the mass PASS are artefacts of the stale baseline. | The user accepted a gate that showed static FAIL, believing the mass margin. | After the A1 fix: regenerate `p2_gate_f00.md` and a sized before/after table (45 references and P1 finalists); note the stale-baseline caveat in the gate text. |
| A4 | spar_sizing.py:96 `_sized`, `smallest_passing(None, ...)` | Medium | A fin (root panel canted over `vertical_cant_deg`) is outside `check_structure`, so sizing gives it the smallest catalogue tube (6 mm) with no load model and no note. | A tall fin or a fin scaled to `fin_scale_max` flies with a 6 mm tube that nothing checked, and the report does not say so. | Each fin that is sized without a load gets a design note ("no fin load model; smallest tube that fits"), tested. Loading fins stays a Known issue. |
| A5 | report.py:175 `report_md` | Medium | 72 lines, over the 50-line rule (69 on main; P2 added 3). Pre-existing breach made worse. | Rule breach; harder to review. | Move the check and mass sections out of `report_md` into a helper. |
| A6 | prepare.py (399 lines) | Medium | One line below the 400-line limit; the A1 fix needs about 12 more. | The fix breaks the file rule. | Move `prepared_aero` and `aero_at` (22 lines, added to prepare.py by P2 for sizing) to their own module. |
| A7 | constants.yaml `sheet_thickness_m` | Low | Defined, read nowhere. The 5 mm is only in the material name. | A user edits it expecting the cut list or mass to follow; nothing happens. | Remove the constant (the thickness is part of `sheet_material`). Fixed with A1's commits. |
| A8 | spar_sizing.py:136 | Low | With `spar_sizing_passes` = 0 the unsettled branch reads `notes` before it is bound. | A zero in yaml gives a NameError instead of a clear message. | Bind `notes` first; fixed with A1. |
| A9 | panels.py, mass.py:73 | Low | Wing skin mass uses the analytic wetted area (Raymer: S x (1.977 + 0.52 t/c)); the cut list sums the real sheets. On the faceted P1 finalists they differ by -5.5 % to +10.4 % (surface2 of f04 +10.4 %). Bodies agree exactly. Only the body path is tested (as the plan asks). | A weighed cut list does not match the mass table to better than ~10 % on tail surfaces. | Known issue. |
| A10 | tests/test_checks.py:157 | Low | Strict xfail: tier-1/tier-2 neutral point gap of 0.58 MAC on the P2 derive for legacy genome 2 (0.012 on the 1.0 requirement). User-approved deferral to P4. | Tier-1 static margins can be wrong for some genomes at the smaller P2 aircraft; the search ranks on them. | Known issue (user-approved, P4). |
| A11 | tests/fixtures/p1_ref/golden_main_baseline.json | Low | Refrozen in P2 (approved): "baseline equals 1.0" now compares with P2-time values, not the 1.0 code. | The P1 equality claim no longer has an independent oracle. | Known issue; it still catches later drift. |
| A12 | candidate.py:125 | Low | `Candidate.adjust` is built from report fields and cannot carry tubes, so a design rebuilt from genome + `Candidate.adjust` has decode's tubes. Delivery reads design.yaml, which carries the sized tubes, so nothing in the pipeline rebuilds from it today. | A future caller that rebuilds from `adjust` gets unsized spars. | Known issue; `Prepared.adjust` (used by sizing) now carries the tubes. |
| A13 | mass_report.py:79 | Low | "own mass is -20.8 % of it" reads as a percentage of the baseline, not as a difference. | Misread table. | Known issue (wording). |
| A14 | prepare.py `_solve_shift`, f09 | Low | Found while fixing A1: when the body shift is capped, a design that lost spar mass cannot be re-balanced. f09 (P1 finalist) passes static unsized (+0.418) and fails it sized (-0.975; shift capped, balance out_of_band). It is reported (shift_outcome, balance, decoder note), not hidden. | A finalist of this kind drops out of the pass bar at verify; the next one is delivered. | Known issue; pinned in `test_sized_finalists_keep_static_except_the_two_that_cannot_be_balanced`. |
| A15 | tests/fixtures/p1_ref/requirements.json | Low | The committed P1 requirement (MTOW 1.677 kg) is not what a P2 derive gives for the P1 brief (0.925 kg). The fixtures were kept on purpose (gates never re-search); every own-vs-baseline comparison on them uses the stale baseline. | Misreading "own mass is x % of baseline" on the P1 fixtures. | Known issue; stated in the regenerated gate file. |
| A16 | tests/test_baseline_0_3.py:55, tests/test_baseline_step10.py:76 | High | Found by the audit's standard-tier run: the approved refreeze of `requirements_sample.json` (derive output) also changed the input of the two decode tests, whose frozen designs (`references_sample.json`) were decoded on the old requirement. Both fail (`biplane.bodies[0].half_height_m` 0.0569 vs 0.0544). The standard tier was last run before the refreeze (674 passed, 9 failed) and never after it. | The standard tier is red for a reason that is not a known failure; a real decode regression would hide among the failures. | Decode tests read `requirements_sample_1_0.json` (the old values, byte-identical to main's file, new file in each baseline folder); the derive tests keep the refrozen file. No frozen value changes. |

Verdict before fixes: one Critical (A1), no High, 5 Medium (A2-A6), 7 Low (A7-A13). Found later: A14, A15 (Low) while fixing, and A16 (High) in the standard-tier run. The mass constants, the cut-list masses,
the breakdown table (adds up to the own mass on 3 references, refuses unknown parts) and the search
path (`size_spars` False everywhere in the search) are sound; the search is unchanged by P2 apart
from the mass model itself.

## Status after fixes

| ID | Status | Where |
|---|---|---|
| A1 | fixed | commit "p2 audit A1, A4, A6, A8": `Adjust.spar_tubes`, `spar_tubes.py`, `sized_spars`; static fails 27 -> 0 of 44 references, passable 7 -> 28 (`Fix/p2_sized_diff.md`) |
| A2 | fixed | tests/test_p2_mass.py: named failure list, static on every sized reference, finalists, tier-2 f00 through `verify_candidate`, tube application, zero passes |
| A3 | fixed | `Fix/p2_sized_diff.md` (sized before/after); `Fix/p2_gate_f00.md` regenerated with the stale-baseline caveat |
| A4 | fixed | fin note in `_sized`, test `test_a_fin_sized_without_a_load_model_says_so` |
| A5 | fixed | `report_md` 72 -> 31 lines, output byte-identical on winner_0 |
| A6 | fixed | `prepared_aero.py`; prepare.py 399 -> 388 lines |
| A7 | fixed | `sheet_thickness_m` removed |
| A8 | fixed | `spar_sizing_passes` < 1 raises; test |
| A16 | fixed | decode tests keep the 1.0 requirement as a separate fixture; standard tier back to the 6 known failures |
| A9-A15 | Known issues | CHANGELOG, P2 audit entry |

## Phase 3 results (final code, 2026-12-08)

- Standard tier (`-m "not slow"`): 679 passed, 8 failed, 2 skipped in 1,194 s. The 8 were the 6 known
  bundle failures (5 in test_release_u9, 1 in test_descriptor_v2: no SPEC.md, no plugin manifests)
  plus the 2 decode tests of A16; after the A16 fix both pass (11 passed in the two files), so
  681 passed and the 6 known failures remain. No source file changed after that run.
- Slow files, one at a time, all clean: test_mass 3 passed (432 s); test_p2_mass 1 (7 s);
  test_p1_own_mass 4 (26 s); test_checks 4 passed, 1 skipped, 1 xfailed (the strict neutral point xfail with
  its reason, A10) (19 s); test_balance 9 passed, 1 skipped (16 s); test_derive_power 2 (13 s);
  test_physics_cli 2 (13 s); test_faceted_u2 2 (41 s); test_faceted_u2_physics 4 (147 s);
  test_internals 4 (629 s); test_deliver 20 (25 s); test_search 4 passed, 1 skipped (3,460 s, the
  chained-runs test passed; it had been cut at 50 min); test_p1_determinism 1 (1,229 s).
- Tests in test_p2_mass.py: 26 (was 21). ruff check and format clean; no file over 400 lines, and
  no function newly over 50 lines (report_md left the list).
- Search untouched: `size_spars` is False on every search path; `with_spar_tubes` returns at once
  when there are no tubes; decode of 150 random genomes took 270.8 / 280.6 s before and 273.2 / 284.3 s after.
