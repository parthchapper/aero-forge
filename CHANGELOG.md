# Changelog

This bundle had no CHANGELOG.md, CLAUDE.md, RULES.md, setup_env.py-built venv, `Fix/` folder
(`Fix/plan2.md`, `Fix/SYSTEM_BAREBONES.md`, `Fix/design_eval_coastline.md`) or `.claude-plugin/`
manifests. This file was created in P1 setup (2026-12-07). "Known issues" and "Deviations" from
the 1.0 CHANGELOG are therefore unavailable; only what P1 found is recorded below.

## Unreleased (1.1 work, branch p1-wip)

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
