# Changelog

This bundle had no CHANGELOG.md, CLAUDE.md, RULES.md, setup_env.py-built venv, `Fix/` folder
(`Fix/plan2.md`, `Fix/SYSTEM_BAREBONES.md`, `Fix/design_eval_coastline.md`) or `.claude-plugin/`
manifests. This file was created in P1 setup (2026-12-07). "Known issues" and "Deviations" from
the 1.0 CHANGELOG are therefore unavailable; only what P1 found is recorded below.

## Unreleased (1.1 work, branch p1-wip)

### P1: Own-mass check mode (in progress)

(entry filled in as items are committed)

## Known issues (found in P1 setup)
- `tests/test_release_u9.py` has 5 smoke failures on this bundle (`test_all_manifests_carry_the_same_version`,
  `test_descriptions_name_the_1_0_features`, `test_a_version_mismatch_plans_a_reinstall_without_changing_anything`,
  `test_matching_versions_plan_no_action`, `test_check_flag_is_a_dry_run`): they read
  `plugin/.claude-plugin/plugin.json` and the marketplace file, which the bundle does not contain.
  Not caused by P1.
