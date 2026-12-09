# Changelog

This bundle had no CHANGELOG.md, CLAUDE.md, RULES.md, setup_env.py-built venv, `Fix/` folder
(`Fix/plan2.md`, `Fix/SYSTEM_BAREBONES.md`, `Fix/design_eval_coastline.md`) or `.claude-plugin/`
manifests. This file was created in P1 setup (2026-12-07). "Known issues" and "Deviations" from
the 1.0 CHANGELOG are therefore unavailable; only what P1 found is recorded below.

## Unreleased (1.1 work, branches p1-wip, p2-wip)

### P2: Mass model consistency (user gate passed 2026-12-08)

user, P2: gate accepted, masses assumed. The f00 breakdown (Fix/p2_gate_f00.md) is accepted as it
stands; no real parts were weighed, so `sheet_areal_density_kg_m2` 0.18 stays assumed and wiring
stays unmodelled (Known issue). user, P2: refreeze of the 3 frozen fixtures approved as one batch.

user, P2: "choose recommended for everything". **Decision A: A1** (recommended): one sheet
material for mass and the cut list. **Spar load: 3A** (recommended, replaces the first pick 2A):
spars are sized to the *trimmed* P5/P6 lift, on finalists only (`verify`, `check`), never in the
search. 2A (analytic load x area share at decode) was built first and dropped: the trimmed lift is
not shared by area (tails carry ~0, a flying-wing body pushes down so the wing carries ~1.66 n W),
and 40 of 54 test designs then failed structure (4 before P2).

- **Sheet material.** `sheet_material` "5 mm foam board", `sheet_areal_density_kg_m2` 0.18
  (assumed until a sheet is weighed), `sheet_thickness_m` 0.005. Replaces
  `surface_areal_density_kg_m2` 0.6, `body_areal_density_kg_m2` 0.8 and the faceted panel
  4 mm x 200 kg/m3. Read by `mass.py` (wing skins, smooth and flat-panel bodies) and `panels.py`
  (new `mass_kg` column in panels.csv; material named on every panels.svg page).
- **Spar sizing** (`spar_sizing.py`). One beam model, `spar_margins`, used by `check_structure`
  and by sizing. Smallest tube of `spar_catalogue_od_m` (6, 8, 10, 12, 16 mm, assumed; walls from
  `spar_tubes_m`) that passes stress x 1.5 and tip deflection; decode's tube (largest stock tube
  the section holds) is the ceiling. Fins get the smallest tube that fits. Repeated until no tube
  changes (`spar_sizing_passes` 4), flown at max(baseline MTOW, own mass) so one design serves both
  bases. A surface that keeps decode's tube says why in the design notes.
- **report.md** has a "Mass breakdown (own mass by part)" table: skins, spars (tube per surface),
  motors, ESC, propellers, battery, servos, payload, avionics, wiring, own mass vs baseline MTOW.
- Frozen-value snapshot `Fix/p2_frozen_before.json`, diff `Fix/p2_frozen_diff.md`
  (tool: `Fix/p2_snapshot.py`).

**Deviations (need user review).**
- Spar sizing runs on finalists only (3A), so search-stage designs keep the 1.0 largest-fit tube.
- `spar_skin_thickness_m` (0.5 mm, spar room in the section) is unchanged: it is section geometry;
  changing it to the 5 mm sheet would move every decode.
- Wiring is not in the mass model; the table row says so (give a weighed value to add to yaml).

**Audit (Fix/p2_audit.md, 16 findings: 1 Critical, 1 High, 5 Medium, 9 Low).**
- **A1 (Critical, fixed).** Spar sizing ran after the balance, so lighter spars moved the CG out
  of the static band: static passed on 44 of 44 references unsized and on 17 of 44 sized (passable
  27 -> 7), and f00 at tier 2 failed static (-0.885) in the gate file. `Adjust.spar_tubes` now
  carries the sized tubes, `decode` applies them (never wider than decode's), `prepare` and
  `prepare_tier2` take them, and `sized_spars` repeats size -> balance until no tube changes.
  After: static fails 0 of 44, passable 28 of 44 (27 unsized); P1 finalists at tier 1 pass static
  on 8 of 10 (f06 fails unsized too; f09's body shift is capped and it says so). Numbers per design
  in `Fix/p2_sized_diff.md`; the f00 gate (`Fix/p2_gate_f00.md`) is regenerated.
- **A16 (High, fixed).** The approved refreeze of the two `requirements_sample.json` files left the
  decode tests `test_every_reference_decodes_to_the_same_design_as_in_0_3[sample]` and the step-10
  one red (their frozen designs were decoded on the old requirement); the standard tier had not been
  run after the refreeze. The decode tests now read `requirements_sample_1_0.json` (old values, new
  file); no frozen value changed.
- **Gate re-confirmed (user, P2, 2026-12-09).** The user saw the post-audit f00 numbers (own mass
  1,274 g, spars 12/10/6 mm, static passes) and confirmed them; the P2 gate stands on the
  regenerated `Fix/p2_gate_f00.md`. Masses stay assumed, wiring unmodelled.
- A2 (tests): the structure test names its 6 approved failures instead of a cap of 6; new tests for
  static on every sized reference, the sized tubes in decode and prepare, fins, and f00 through
  `verify_candidate` at tier 2.
- A4: a fin sized without a load model carries a design note. A5: `report_md` split (72 -> 31
  lines, output byte-identical). A6: `prepared_aero`/`aero_at` moved to `prepared_aero.py`.
  A7: unused `sheet_thickness_m` removed. A8: `spar_sizing_passes` < 1 is refused.
- **Known issues (Low, not fixed).** A9: wing cut-list mass differs from the skin mass item by -5.5 %
  to +10.4 % on faceted wings (analytic wetted area vs real sheets). A10: tier-1/tier-2 neutral
  point gap of 0.58 MAC on the P2 derive (strict xfail, user-approved, P4). A11: the refrozen
  golden no longer holds 1.0 values. A12: `Candidate.adjust` cannot carry tubes; delivery reads
  design.yaml. A13: wording of the baseline comparison line in the mass table. A14: f09 cannot be
  re-balanced after sizing (body shift capped) and fails static, reported. A15: the committed P1
  requirement (MTOW 1.677 kg) is stale against a fresh P2 derive (0.925 kg).

### P1: Own-mass check mode (user gate passed 2026-12-08)

user, P1: gate accepted. The own-mass numbers on f00 (designs/p1_ref) are believable, and the
as-built installed power for own-mass checks (deviation below) is approved.

**Decision A taken unattended: A1** (the recommended option). A `mass_basis` switch,
"baseline" | "own". The search stays on "baseline" (fast, results unchanged); refine and verify
can use "own". A2 (everything on "own") was not taken: it changes search results and frozen values.

**Reference design (setup item).** Test brief `tests/fixtures/missions/p1_coastline.yaml` ("Survey
a 2 km coastline for 45 minutes, hand-launched, carrying a 200 g camera"). Search with budget 700,
**seed 7**, randomness 0.5, 4 workers, fresh history, code at 6d3ccf8; then verify.
**Pick: f00** (passing at tier 2: f00, f01, f03). The 10 finalist genomes and the brief are
committed as `tests/fixtures/p1_ref/` (finalists.json, requirements.json, verified.json); gates
decode these and never re-run the search.

**Determinism item.** `candidate_timeout_s` (120 s) is now process CPU time; a wall-clock safety
limit of `candidate_wall_factor` (3.0, assumed) x that catches a stuck candidate. A timed-out
candidate thread is stopped so it cannot inflate the next candidate's CPU time. Fixes the 1.1
known issue **"timeout varies under load"**. Slow test: same seed gives byte-identical
finalists.json idle and beside a CPU-heavy process (passed, 2,221 s).

**Build.**
- `mass_basis` threaded through `flight_state` -> trim, stall, power, energy, structure,
  efficiency, tier 2. With "own", the weight is the component mass sum.
- Energy: with "own", sized at cruise (P3) when the brief sets a cruise speed; loiter (P2) is
  shown beside it. "baseline" is unchanged from 1.0, so frozen values do not move.
- CLI: `check D --mass-basis {baseline,own}`. A design dir is accepted (adopted genome.json, else
  the verified pick, or `--finalist F`); writes `check_<basis>.json`. report.md names the basis of
  each check (basis column only on own-mass reports).
- With "baseline", 44 tier-1 and 3 tier-2 references give byte-identical reports and designs to
  main bbf39f1.

**Deviation from the plan (assumed, needs user review at the gate).** The plan says own-mass power
uses "an installed power scaled to own mass". Scaling (150 W per kg of own mass) gave the 67 %
overweight pick a *larger* power margin than at baseline (f00: -0.014 own vs -0.031 baseline),
which contradicts the plan's own test (own margins lower when own mass > baseline). So own-mass
checks use the **installed power as built** (motor sized by mass.py at the baseline MTOW); the
scaled value is reported beside it. `constants.yaml` `own_installed_power: as_built | scaled`
holds the choice.

**Audit (2026-12-08, Fix/p1_audit.md).** No Critical or High findings. Fixed 5 Medium: one home for
the mass-basis names and validator (A5), `check_cmd` and `_parser` back under 50 lines (A2, A3),
an own check of a design.yaml no longer overwrites check.json (A4), baseline guard widened to
every reference at tier 1 plus tier-2 cases from the 1.0 code (A1).

## Known issues (found in P1 setup)
- P2: with sized spars, 6 of 44 references fail structure where no catalogue tube under decode's
  ceiling passes (bwb, delta, flying_wing, flying_wing_fin, flying_wing_winglets, sailplane);
  bwb, flying_wing, flying_wing_winglets and sailplane already failed in 1.0. Refine (P3) owns it.
- P2: at own mass most designs now fail `efficiency` (lighter designs fly at a lower CL than the
  wing was sized for). Refine (P3) can shrink the wing.
- P2: no part was weighed at the gate: the foam sheet density (0.18 kg/m2) and the spar catalogue
  are assumed, and wiring is not in the mass model (report row says so).
- P2: the slow test_search chained-runs test did not finish within a 50 min limit in the cloud
  container (not failed); run it on a local machine before the merge.
- P2: prepare.py is at 399 of 400 lines.
- P2: on the P2 derive of the sample brief (MTOW 1.67 kg) legacy genome 2 shows a 0.58 MAC
  tier-1/tier-2 neutral point gap (0.012 at the 1.0 req, same P2 code). The NP agreement test now
  runs on the 1.0 frozen req; a strict xfail records the gap on the current derive (P4 owns it).
- P2: a fresh derive of the P1 brief gives MTOW 0.925 kg (fixture 1.677 kg, kept so gates stay
  reproducible); a new search would size smaller aircraft than the P1 reference finalists.
- P1 audit A6: `test_p1_determinism.py` would also pass under the old wall-clock limit (no
  candidate nears 120 s at budget 60); the mechanism is covered by
  `test_a_candidate_is_not_dropped_because_the_machine_is_busy`.
- P1 audit A7: `_abort` stops a timed-out candidate thread with an async exception, which can land
  inside library code holding module state. Only on timeouts; watch in P3 refine.
- P1 audit A8: the CPU-time limit counts every thread of the worker; BLAS is pinned to 1 thread,
  other native pools (OpenMP) are not.
- P1 audit A9: checks.py is at 396 of 400 lines; split it before P2 adds to it.
- `tests/test_release_u9.py` has 5 smoke failures on this bundle (`test_all_manifests_carry_the_same_version`,
  `test_descriptions_name_the_1_0_features`, `test_a_version_mismatch_plans_a_reinstall_without_changing_anything`,
  `test_matching_versions_plan_no_action`, `test_check_flag_is_a_dry_run`): they read
  `plugin/.claude-plugin/plugin.json` and the marketplace file, which the bundle does not contain.
  Not caused by P1.
- `tests/test_descriptor_v2.py::test_every_number_is_named_and_documented_in_the_spec` fails on this
  bundle: it reads `SPEC.md` at the repo root, which the bundle does not contain. Not caused by P1.
- P1 standard tier (2026-12-08, `-m "not slow"`, 28 min): 652 passed, 6 failed (the 6 above),
  2 skipped. `test_an_installed_archive_runs_validate_controls_and_derive` first failed because the
  venv was built with uv (no pip/setuptools); it passed once those were installed.
