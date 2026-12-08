# P2 frozen-value diff (before: main 4c9671a; after: p2-wip)

## Summary

- 65 designs (44 references and 3 at tier 2 on the sample brief, the 10 P1 finalists at tier 1 and f00-f02 at tier 2, the 5 winners).
- Own mass new/old: min 0.50, median 0.66, max 0.73. Cause: skin and shell areal density 0.6-0.8 -> 0.18 kg/m2.
- Margins that became passing (check: count over both bases): efficiency 3, energy 4, lateral 10, mass 32, power 16, stall 2, stall_order 2, structure 6, trim 4.
- Margins that became failing: efficiency 38, energy 2, power 1, static 2, structure 2.
- Passable at baseline (search bar): 41 -> 45 of 65.
- Search-stage spar tubes below change only through re-balancing (fin scale, shift) after the mass change; catalogue sizing runs on finalists only (P2 decision 3A).

## Derived requirements (derive sizes the baseline MTOW from the mass model)

| brief | value | old | new | change |
|---|---|---|---|---|
| sample | mtow_kg | 3.1938 | 1.6727 | -47.6% |
| sample | battery_wh | 70.700 | 40.660 | -42.5% |
| sample | lifting_area_min_m2 | 0.5669 | 0.3030 | -46.6% |
| sample | ref_length_m | 1.2047 | 0.8807 | -26.9% |
| sample | baseline_cruise_ld_tier1 | 14.606 | 11.875 | -18.7% |
| sample | baseline_cruise_ld_tier2 | 15.262 | 12.298 | -19.4% |
| P1 coastline (fresh derive; fixture kept) | mtow_kg | 1.677 | 0.925 | -44.8% |
| P1 coastline (fresh derive; fixture kept) | battery_wh | 28.89 | 17.38 | -39.8% |
| P1 coastline (fresh derive; fixture kept) | lifting_area_min_m2 | 0.304 | 0.172 | -43.4% |

The tables below judge every design against the *frozen* requirements (golden req, committed
P1 and winners requirements), so they isolate the mass-model change. A new search on either brief
would size smaller aircraft than the committed fixtures.

## Frozen tests that move (standard tier on p2-wip: 674 passed, 9 failed, 6 of them the known bundle failures)

| test | frozen file | cause |
|---|---|---|
| test_baseline_0_3::test_derive_on_the_sample_brief_reproduces_the_0_3_requirements | baseline_0.3/requirements_sample.json | derived requirements above |
| test_baseline_step10::test_derive_on_the_sample_brief_reproduces_the_frozen_requirements | baseline_pre_step10/requirements_sample.json | derived requirements above |
| test_p1_own_mass::test_baseline_values_equal_what_the_1_0_code_gave_for_every_reference_at_tier_1 | p1_ref/golden_main_baseline.json (tier1) | check margins below |
| test_p1_own_mass::test_baseline_values_equal_what_the_1_0_code_gave_at_tier_2 (slow, same file) | p1_ref/golden_main_baseline.json (tier2, p1_tier2) | check margins below |

## Search-stage spar tube [mm] (re-balance after the mass change)

| group | design | part | old | new | change |
|---|---|---|---|---|---|
| p1_tier1 | f06 | surface2 | 16 | 20 | +25.0% |
| tier1_refs | biplane | surface2 | 25 | 20 | -20.0% |
| tier1_refs | box_wing | surface2 | 25 | 16 | -36.0% |
| tier1_refs | canard_biplane | surface2 | 20 | 16 | -20.0% |
| tier1_refs | canard_delta | surface2 | 16 | 14 | -12.5% |
| tier1_refs | polyhedral | surface2 | 25 | 20 | -20.0% |
| tier1_refs | swept_wing | surface2 | 25 | 20 | -20.0% |
| tier1_refs | three_surface | surface2 | 20 | 16 | -20.0% |
| tier1_refs | twin_boom_fins_only | surface2 | 20 | 16 | -20.0% |
| tier1_refs | twin_engine | surface2 | 25 | 20 | -20.0% |
| winners | winner_0 | surface2 | 10 | 8 | -20.0% |

## Own mass [kg] (sheet density)

| group | design | part | old | new | change |
|---|---|---|---|---|---|
| p1_tier1 | f00 |  | 2.807 | 1.496 | -46.7% |
| p1_tier1 | f01 |  | 2.954 | 1.594 | -46.0% |
| p1_tier1 | f02 |  | 3.458 | 1.743 | -49.6% |
| p1_tier1 | f03 |  | 3.161 | 1.737 | -45.1% |
| p1_tier1 | f04 |  | 2.25 | 1.293 | -42.6% |
| p1_tier1 | f05 |  | 3.064 | 1.716 | -44.0% |
| p1_tier1 | f06 |  | 2.343 | 1.332 | -43.1% |
| p1_tier1 | f07 |  | 2.327 | 1.251 | -46.3% |
| p1_tier1 | f08 |  | 2.689 | 1.44 | -46.4% |
| p1_tier1 | f09 |  | 3.734 | 2.177 | -41.7% |
| p1_tier2 | f00 |  | 2.636 | 1.475 | -44.1% |
| p1_tier2 | f01 |  | 2.925 | 1.593 | -45.5% |
| p1_tier2 | f02 |  | 3.458 | 1.743 | -49.6% |
| tier1_refs | biplane |  | 3.512 | 2.028 | -42.3% |
| tier1_refs | box_wing |  | 3.286 | 2.003 | -39.1% |
| tier1_refs | bwb |  | 2.93 | 1.87 | -36.2% |
| tier1_refs | canard |  | 2.727 | 1.891 | -30.6% |
| tier1_refs | canard_biplane |  | 2.991 | 1.943 | -35.0% |
| tier1_refs | canard_delta |  | 2.78 | 1.84 | -33.8% |
| tier1_refs | canard_pusher |  | 2.648 | 1.878 | -29.1% |
| tier1_refs | conventional |  | 2.645 | 1.854 | -29.9% |
| tier1_refs | cruciform_tail |  | 2.753 | 1.904 | -30.9% |
| tier1_refs | delta |  | 2.75 | 1.832 | -33.4% |
| tier1_refs | flying_wing |  | 2.964 | 1.881 | -36.5% |
| tier1_refs | flying_wing_fin |  | 3.167 | 1.965 | -38.0% |
| tier1_refs | flying_wing_winglets |  | 2.677 | 1.796 | -32.9% |
| tier1_refs | forward_swept |  | 2.658 | 1.87 | -29.6% |
| tier1_refs | forward_swept_flying_wing |  | 3.696 | 2.11 | -42.9% |
| tier1_refs | gull_wing |  | 2.641 | 1.857 | -29.7% |
| tier1_refs | high_wing |  | 2.636 | 1.853 | -29.7% |
| tier1_refs | inverted_gull |  | 2.656 | 1.857 | -30.1% |
| tier1_refs | inverted_v_tail |  | 2.602 | 1.828 | -29.7% |
| tier1_refs | joined_v |  | 2.734 | 1.909 | -30.2% |
| tier1_refs | joined_wing |  | 2.66 | 1.878 | -29.4% |
| tier1_refs | low_wing |  | 2.69 | 1.862 | -30.8% |
| tier1_refs | plank |  | 4.05 | 2.361 | -41.7% |
| tier1_refs | pod_canard |  | 3.339 | 2.072 | -38.0% |
| tier1_refs | polyhedral |  | 2.747 | 1.877 | -31.7% |
| tier1_refs | prandtl_plane |  | 2.709 | 1.894 | -30.1% |
| tier1_refs | rounded_elliptic |  | 2.672 | 1.891 | -29.3% |
| tier1_refs | sailplane |  | 2.856 | 1.947 | -31.9% |
| tier1_refs | swept_wing |  | 2.807 | 1.896 | -32.4% |
| tier1_refs | t_tail |  | 2.674 | 1.867 | -30.2% |
| tier1_refs | tandem |  | 2.95 | 1.978 | -32.9% |
| tier1_refs | tandem_flea |  | 2.965 | 1.896 | -36.0% |
| tier1_refs | three_surface |  | 2.849 | 1.906 | -33.1% |
| tier1_refs | triplane |  | 3.232 | 1.998 | -38.2% |
| tier1_refs | triple_tandem |  | 3.368 | 2.033 | -39.6% |
| tier1_refs | twin_boom |  | 3.062 | 2.008 | -34.4% |
| tier1_refs | twin_boom_fins_only |  | 3.198 | 2.012 | -37.1% |
| tier1_refs | twin_boom_inverted_v |  | 2.95 | 1.937 | -34.3% |
| tier1_refs | twin_boom_twin_engine |  | 3.112 | 2.03 | -34.7% |
| tier1_refs | twin_engine |  | 2.936 | 1.882 | -35.9% |
| tier1_refs | v_tail_pusher |  | 2.87 | 1.895 | -34.0% |
| tier1_refs | winglets |  | 3.108 | 2.054 | -33.9% |
| tier1_refs | x_tail |  | 2.718 | 1.878 | -30.9% |
| tier1_refs | y_tail |  | 2.993 | 1.955 | -34.7% |
| tier2_refs | canard |  | 2.696 | 1.902 | -29.5% |
| tier2_refs | conventional |  | 2.638 | 1.854 | -29.7% |
| tier2_refs | flying_wing |  | 3.009 | 1.893 | -37.1% |
| winners | winner_0 |  | 2.792 | 1.882 | -32.6% |
| winners | winner_1 |  | 2.709 | 1.925 | -29.0% |
| winners | winner_2 |  | 2.971 | 2.157 | -27.4% |
| winners | winner_3 |  | 2.764 | 1.922 | -30.5% |
| winners | winner_4 |  | 2.869 | 1.92 | -33.1% |

## Check margins (consequence of the mass change)

| group | design | basis | check | old | new | pass flip |
|---|---|---|---|---|---|---|
| p1_tier1 | f00 | baseline | efficiency | -0.376 | -0.332 |  |
| p1_tier1 | f00 | baseline | energy | -0.079 | -0.033 |  |
| p1_tier1 | f00 | baseline | lateral | +1.144 | +1.436 |  |
| p1_tier1 | f00 | baseline | mass | -0.674 | +0.108 | yes |
| p1_tier1 | f00 | baseline | power | -0.031 | +0.019 | yes |
| p1_tier1 | f00 | baseline | static | +0.464 | +0.262 |  |
| p1_tier1 | f00 | baseline | structure | +0.790 | +0.784 |  |
| p1_tier1 | f00 | own | efficiency | -0.085 | -0.393 |  |
| p1_tier1 | f00 | own | energy | -0.682 | -0.605 |  |
| p1_tier1 | f00 | own | lateral | +1.144 | +1.436 |  |
| p1_tier1 | f00 | own | mass | -0.674 | +0.108 | yes |
| p1_tier1 | f00 | own | power | -0.697 | +0.097 | yes |
| p1_tier1 | f00 | own | stall | +0.168 | +0.393 |  |
| p1_tier1 | f00 | own | static | +0.464 | +0.262 |  |
| p1_tier1 | f00 | own | structure | +0.726 | +0.800 |  |
| p1_tier1 | f00 | own | trim | +0.434 | +0.699 |  |
| p1_tier1 | f01 | baseline | efficiency | -0.448 | -0.426 |  |
| p1_tier1 | f01 | baseline | energy | -0.146 | -0.122 |  |
| p1_tier1 | f01 | baseline | lateral | +6.785 | +6.949 |  |
| p1_tier1 | f01 | baseline | mass | -0.761 | +0.050 | yes |
| p1_tier1 | f01 | baseline | power | -0.115 | -0.083 |  |
| p1_tier1 | f01 | baseline | static | +0.404 | +0.396 |  |
| p1_tier1 | f01 | baseline | structure | +0.091 | +0.026 |  |
| p1_tier1 | f01 | own | efficiency | -0.146 | -0.450 |  |
| p1_tier1 | f01 | own | energy | -0.718 | -0.664 |  |
| p1_tier1 | f01 | own | lateral | +6.785 | +6.949 |  |
| p1_tier1 | f01 | own | mass | -0.761 | +0.050 | yes |
| p1_tier1 | f01 | own | power | -0.883 | -0.046 |  |
| p1_tier1 | f01 | own | stall | +0.141 | +0.369 |  |
| p1_tier1 | f01 | own | static | +0.404 | +0.396 |  |
| p1_tier1 | f01 | own | structure | -0.270 | +0.058 | yes |
| p1_tier1 | f01 | own | trim | +0.396 | +0.674 |  |
| p1_tier1 | f02 | baseline | efficiency | -0.554 | -0.555 |  |
| p1_tier1 | f02 | baseline | energy | -0.281 | -0.294 |  |
| p1_tier1 | f02 | baseline | lateral | +0.058 | +0.300 |  |
| p1_tier1 | f02 | baseline | mass | -1.062 | -0.039 |  |
| p1_tier1 | f02 | baseline | power | -0.266 | -0.293 |  |
| p1_tier1 | f02 | baseline | static | +0.022 | +0.341 |  |
| p1_tier1 | f02 | baseline | structure | +0.645 | +0.694 |  |
| p1_tier1 | f02 | own | efficiency | -0.209 | -0.540 |  |
| p1_tier1 | f02 | own | energy | -0.777 | -0.743 |  |
| p1_tier1 | f02 | own | lateral | +0.058 | +0.300 |  |
| p1_tier1 | f02 | own | mass | -1.062 | -0.039 |  |
| p1_tier1 | f02 | own | power | -1.260 | -0.321 |  |
| p1_tier1 | f02 | own | stall | +0.136 | +0.386 |  |
| p1_tier1 | f02 | own | static | +0.022 | +0.341 |  |
| p1_tier1 | f02 | own | structure | +0.506 | +0.687 |  |
| p1_tier1 | f02 | own | trim | +0.390 | +0.692 |  |
| p1_tier1 | f03 | baseline | efficiency | -0.453 | -0.430 |  |
| p1_tier1 | f03 | baseline | energy | -0.169 | -0.145 |  |
| p1_tier1 | f03 | baseline | lateral | +7.343 | +7.366 |  |
| p1_tier1 | f03 | baseline | mass | -0.885 | -0.036 |  |
| p1_tier1 | f03 | baseline | power | -0.165 | -0.131 |  |
| p1_tier1 | f03 | baseline | static | +0.433 | +0.438 |  |
| p1_tier1 | f03 | baseline | structure | +0.550 | +0.513 |  |
| p1_tier1 | f03 | own | efficiency | -0.127 | -0.413 |  |
| p1_tier1 | f03 | own | energy | -0.731 | -0.671 |  |
| p1_tier1 | f03 | own | lateral | +7.343 | +7.366 |  |
| p1_tier1 | f03 | own | mass | -0.885 | -0.036 |  |
| p1_tier1 | f03 | own | power | -1.229 | -0.162 |  |
| p1_tier1 | f03 | own | stall | +0.138 | +0.361 |  |
| p1_tier1 | f03 | own | static | +0.433 | +0.438 |  |
| p1_tier1 | f03 | own | structure | +0.344 | +0.501 |  |
| p1_tier1 | f03 | own | trim | +0.393 | +0.666 |  |
| p1_tier1 | f04 | baseline | efficiency | -0.337 | -0.335 |  |
| p1_tier1 | f04 | baseline | energy | -0.055 | -0.048 |  |
| p1_tier1 | f04 | baseline | lateral | +0.770 | +1.192 |  |
| p1_tier1 | f04 | baseline | mass | -0.342 | +0.229 | yes |
| p1_tier1 | f04 | baseline | power | -0.007 | +0.001 | yes |
| p1_tier1 | f04 | baseline | static | +0.010 | +0.209 |  |
| p1_tier1 | f04 | baseline | structure | +0.739 | +0.754 |  |
| p1_tier1 | f04 | own | efficiency | -0.168 | -0.469 |  |
| p1_tier1 | f04 | own | energy | -0.640 | -0.600 |  |
| p1_tier1 | f04 | own | lateral | +0.770 | +1.192 |  |
| p1_tier1 | f04 | own | mass | -0.342 | +0.229 | yes |
| p1_tier1 | f04 | own | power | -0.322 | +0.160 | yes |
| p1_tier1 | f04 | own | stall | +0.224 | +0.412 |  |
| p1_tier1 | f04 | own | static | +0.010 | +0.209 |  |
| p1_tier1 | f04 | own | structure | +0.694 | +0.789 |  |
| p1_tier1 | f04 | own | trim | +0.508 | +0.718 |  |
| p1_tier1 | f05 | baseline | efficiency | -0.488 | -0.488 |  |
| p1_tier1 | f05 | baseline | energy | -0.139 | -0.139 |  |
| p1_tier1 | f05 | baseline | lateral | +0.284 | +0.283 |  |
| p1_tier1 | f05 | baseline | mass | -0.827 | -0.023 |  |
| p1_tier1 | f05 | baseline | power | -0.078 | -0.079 |  |
| p1_tier1 | f05 | baseline | static | +0.249 | +0.261 |  |
| p1_tier1 | f05 | baseline | structure | +0.244 | +0.236 |  |
| p1_tier1 | f05 | own | efficiency | -0.143 | -0.477 |  |
| p1_tier1 | f05 | own | energy | -0.727 | -0.703 |  |
| p1_tier1 | f05 | own | lateral | +0.284 | +0.283 |  |
| p1_tier1 | f05 | own | mass | -0.827 | -0.023 |  |
| p1_tier1 | f05 | own | power | -0.755 | -0.092 |  |
| p1_tier1 | f05 | own | stall | +0.240 | +0.432 |  |
| p1_tier1 | f05 | own | static | +0.249 | +0.261 |  |
| p1_tier1 | f05 | own | structure | -0.054 | +0.225 | yes |
| p1_tier1 | f05 | own | trim | +0.496 | +0.736 |  |
| p1_tier1 | f06 | baseline | efficiency | -0.219 | -0.234 |  |
| p1_tier1 | f06 | baseline | energy | +0.088 | +0.060 |  |
| p1_tier1 | f06 | baseline | lateral | +0.238 | +0.243 |  |
| p1_tier1 | f06 | baseline | mass | -0.397 | +0.206 | yes |
| p1_tier1 | f06 | baseline | power | +0.163 | +0.140 |  |
| p1_tier1 | f06 | baseline | stall | +0.319 | +0.319 |  |
| p1_tier1 | f06 | baseline | static | +0.020 | -0.147 | yes |
| p1_tier1 | f06 | baseline | structure | +0.677 | +0.681 |  |
| p1_tier1 | f06 | baseline | trim | +0.622 | +0.622 |  |
| p1_tier1 | f06 | own | efficiency | +0.005 | -0.367 | yes |
| p1_tier1 | f06 | own | energy | -0.582 | -0.537 |  |
| p1_tier1 | f06 | own | lateral | +0.238 | +0.243 |  |
| p1_tier1 | f06 | own | mass | -0.397 | +0.206 | yes |
| p1_tier1 | f06 | own | power | -0.135 | +0.265 | yes |
| p1_tier1 | f06 | own | stall | +0.196 | +0.393 |  |
| p1_tier1 | f06 | own | static | +0.020 | -0.147 | yes |
| p1_tier1 | f06 | own | structure | +0.610 | +0.725 |  |
| p1_tier1 | f06 | own | trim | +0.471 | +0.699 |  |
| p1_tier1 | f07 | baseline | efficiency | -0.342 | -0.300 |  |
| p1_tier1 | f07 | baseline | energy | +0.039 | +0.101 |  |
| p1_tier1 | f07 | baseline | lateral | +0.080 | +0.278 |  |
| p1_tier1 | f07 | baseline | mass | -0.387 | +0.254 | yes |
| p1_tier1 | f07 | baseline | power | +0.099 | +0.156 |  |
| p1_tier1 | f07 | baseline | stall | +0.325 | +0.326 |  |
| p1_tier1 | f07 | baseline | static | +0.270 | +0.117 |  |
| p1_tier1 | f07 | baseline | structure | +0.057 | +0.102 |  |
| p1_tier1 | f07 | baseline | trim | +0.628 | +0.628 |  |
| p1_tier1 | f07 | own | efficiency | -0.130 | -0.467 |  |
| p1_tier1 | f07 | own | energy | -0.636 | -0.584 |  |
| p1_tier1 | f07 | own | lateral | +0.080 | +0.278 |  |
| p1_tier1 | f07 | own | mass | -0.387 | +0.254 | yes |
| p1_tier1 | f07 | own | power | -0.173 | +0.277 | yes |
| p1_tier1 | f07 | own | stall | +0.205 | +0.418 |  |
| p1_tier1 | f07 | own | static | +0.270 | +0.117 |  |
| p1_tier1 | f07 | own | structure | -0.166 | +0.272 | yes |
| p1_tier1 | f07 | own | trim | +0.484 | +0.723 |  |
| p1_tier1 | f08 | baseline | efficiency | -0.445 | -0.412 |  |
| p1_tier1 | f08 | baseline | energy | -0.069 | -0.027 |  |
| p1_tier1 | f08 | baseline | lateral | +3.265 | +3.265 |  |
| p1_tier1 | f08 | baseline | mass | -0.603 | +0.141 | yes |
| p1_tier1 | f08 | baseline | power | +0.002 | +0.047 |  |
| p1_tier1 | f08 | baseline | static | +0.340 | +0.351 |  |
| p1_tier1 | f08 | baseline | structure | +0.636 | +0.639 |  |
| p1_tier1 | f08 | own | efficiency | -0.163 | -0.490 |  |
| p1_tier1 | f08 | own | energy | -0.696 | -0.655 |  |
| p1_tier1 | f08 | own | lateral | +3.265 | +3.265 |  |
| p1_tier1 | f08 | own | mass | -0.603 | +0.141 | yes |
| p1_tier1 | f08 | own | power | -0.421 | +0.117 | yes |
| p1_tier1 | f08 | own | stall | +0.207 | +0.419 |  |
| p1_tier1 | f08 | own | static | +0.340 | +0.351 |  |
| p1_tier1 | f08 | own | structure | +0.498 | +0.679 |  |
| p1_tier1 | f08 | own | trim | +0.486 | +0.725 |  |
| p1_tier1 | f09 | baseline | efficiency | -0.506 | -0.506 |  |
| p1_tier1 | f09 | baseline | energy | -0.266 | -0.266 |  |
| p1_tier1 | f09 | baseline | lateral | +3.436 | +3.570 |  |
| p1_tier1 | f09 | baseline | mass | -1.227 | -0.298 |  |
| p1_tier1 | f09 | baseline | power | -0.335 | -0.335 |  |
| p1_tier1 | f09 | baseline | static | +0.466 | +0.418 |  |
| p1_tier1 | f09 | baseline | structure | +0.945 | +0.944 |  |
| p1_tier1 | f09 | own | efficiency | -0.154 | -0.390 |  |
| p1_tier1 | f09 | own | energy | -0.779 | -0.727 |  |
| p1_tier1 | f09 | own | lateral | +3.436 | +3.570 |  |
| p1_tier1 | f09 | own | mass | -1.227 | -0.298 |  |
| p1_tier1 | f09 | own | power | -2.386 | -0.687 |  |
| p1_tier1 | f09 | own | stall | +0.197 | +0.387 |  |
| p1_tier1 | f09 | own | static | +0.466 | +0.418 |  |
| p1_tier1 | f09 | own | structure | +0.892 | +0.930 |  |
| p1_tier1 | f09 | own | trim | +0.473 | +0.693 |  |
| p1_tier2 | f00 | baseline | efficiency | -0.349 | -0.323 |  |
| p1_tier2 | f00 | baseline | energy | +0.048 | +0.077 |  |
| p1_tier2 | f00 | baseline | lateral | +0.644 | +0.761 |  |
| p1_tier2 | f00 | baseline | mass | -0.572 | +0.121 | yes |
| p1_tier2 | f00 | baseline | power | +0.111 | +0.137 |  |
| p1_tier2 | f00 | baseline | stall_order | +0.448 | +0.442 |  |
| p1_tier2 | f00 | baseline | static | +0.337 | +0.431 |  |
| p1_tier2 | f00 | baseline | structure | +0.811 | +0.809 |  |
| p1_tier2 | f00 | own | efficiency | -0.067 | -0.394 |  |
| p1_tier2 | f00 | own | energy | -0.641 | -0.583 |  |
| p1_tier2 | f00 | own | lateral | +0.644 | +0.761 |  |
| p1_tier2 | f00 | own | mass | -0.572 | +0.121 | yes |
| p1_tier2 | f00 | own | power | -0.291 | +0.201 | yes |
| p1_tier2 | f00 | own | stall | +0.194 | +0.397 |  |
| p1_tier2 | f00 | own | stall_order | +0.427 | +0.450 |  |
| p1_tier2 | f00 | own | static | +0.337 | +0.431 |  |
| p1_tier2 | f00 | own | structure | +0.752 | +0.824 |  |
| p1_tier2 | f00 | own | trim | +0.469 | +0.703 |  |
| p1_tier2 | f01 | baseline | efficiency | -0.455 | -0.439 |  |
| p1_tier2 | f01 | baseline | energy | -0.082 | -0.063 |  |
| p1_tier2 | f01 | baseline | lateral | +2.320 | +2.445 |  |
| p1_tier2 | f01 | baseline | mass | -0.744 | +0.050 | yes |
| p1_tier2 | f01 | baseline | power | -0.027 | -0.005 |  |
| p1_tier2 | f01 | baseline | static | +0.500 | +0.424 |  |
| p1_tier2 | f01 | baseline | structure | +0.196 | +0.154 |  |
| p1_tier2 | f01 | own | efficiency | -0.145 | -0.464 |  |
| p1_tier2 | f01 | own | energy | -0.703 | -0.658 |  |
| p1_tier2 | f01 | own | lateral | +2.320 | +2.445 |  |
| p1_tier2 | f01 | own | mass | -0.744 | +0.050 | yes |
| p1_tier2 | f01 | own | power | -0.622 | +0.024 | yes |
| p1_tier2 | f01 | own | stall | +0.145 | +0.369 |  |
| p1_tier2 | f01 | own | stall_order | +0.358 | +0.523 |  |
| p1_tier2 | f01 | own | static | +0.500 | +0.424 |  |
| p1_tier2 | f01 | own | structure | -0.110 | +0.181 | yes |
| p1_tier2 | f01 | own | trim | +0.402 | +0.674 |  |
| p1_tier2 | f02 | baseline | efficiency | -0.579 | -0.582 |  |
| p1_tier2 | f02 | baseline | energy | -0.276 | -0.302 |  |
| p1_tier2 | f02 | baseline | lateral | -1.024 | -0.875 |  |
| p1_tier2 | f02 | baseline | mass | -1.062 | -0.039 |  |
| p1_tier2 | f02 | baseline | power | -0.264 | -0.315 |  |
| p1_tier2 | f02 | baseline | stall_order | -0.045 | +0.204 | yes |
| p1_tier2 | f02 | baseline | static | -0.800 | -0.452 |  |
| p1_tier2 | f02 | baseline | structure | +0.550 | +0.637 |  |
| p1_tier2 | f02 | own | efficiency | -0.240 | -0.567 |  |
| p1_tier2 | f02 | own | energy | -0.777 | -0.748 |  |
| p1_tier2 | f02 | own | lateral | -1.024 | -0.875 |  |
| p1_tier2 | f02 | own | mass | -1.062 | -0.039 |  |
| p1_tier2 | f02 | own | power | -1.292 | -0.343 |  |
| p1_tier2 | f02 | own | stall | +0.136 | +0.386 |  |
| p1_tier2 | f02 | own | stall_order | -0.121 | +0.204 | yes |
| p1_tier2 | f02 | own | static | -0.800 | -0.452 |  |
| p1_tier2 | f02 | own | structure | +0.350 | +0.629 |  |
| p1_tier2 | f02 | own | trim | +0.390 | +0.692 |  |
| tier1_refs | biplane | baseline | efficiency | -0.288 | -0.227 |  |
| tier1_refs | biplane | baseline | energy | -0.452 | -0.436 |  |
| tier1_refs | biplane | baseline | lateral | -0.207 | +0.209 | yes |
| tier1_refs | biplane | baseline | mass | -0.100 | +0.365 | yes |
| tier1_refs | biplane | baseline | power | -0.665 | -0.618 |  |
| tier1_refs | biplane | baseline | static | +0.271 | +0.234 |  |
| tier1_refs | biplane | baseline | structure | +0.809 | +0.808 |  |
| tier1_refs | biplane | own | efficiency | -0.278 | -0.332 |  |
| tier1_refs | biplane | own | energy | -0.596 | -0.353 |  |
| tier1_refs | biplane | own | lateral | -0.207 | +0.209 | yes |
| tier1_refs | biplane | own | mass | -0.100 | +0.365 | yes |
| tier1_refs | biplane | own | power | -0.941 | +0.172 | yes |
| tier1_refs | biplane | own | stall | -0.003 | +0.237 | yes |
| tier1_refs | biplane | own | static | +0.271 | +0.234 |  |
| tier1_refs | biplane | own | structure | +0.790 | +0.876 |  |
| tier1_refs | biplane | own | trim | +0.177 | +0.525 |  |
| tier1_refs | box_wing | baseline | efficiency | -0.246 | -0.186 |  |
| tier1_refs | box_wing | baseline | energy | -0.446 | -0.431 |  |
| tier1_refs | box_wing | baseline | lateral | -0.264 | -0.436 |  |
| tier1_refs | box_wing | baseline | mass | -0.029 | +0.373 | yes |
| tier1_refs | box_wing | baseline | power | -0.651 | -0.609 |  |
| tier1_refs | box_wing | baseline | static | +0.242 | +0.214 |  |
| tier1_refs | box_wing | baseline | structure | +0.817 | +0.819 |  |
| tier1_refs | box_wing | own | efficiency | -0.244 | -0.284 |  |
| tier1_refs | box_wing | own | energy | -0.548 | -0.297 |  |
| tier1_refs | box_wing | own | lateral | -0.264 | -0.436 |  |
| tier1_refs | box_wing | own | mass | -0.029 | +0.373 | yes |
| tier1_refs | box_wing | own | power | -0.729 | +0.207 | yes |
| tier1_refs | box_wing | own | stall | +0.029 | +0.242 |  |
| tier1_refs | box_wing | own | static | +0.242 | +0.214 |  |
| tier1_refs | box_wing | own | structure | +0.812 | +0.885 |  |
| tier1_refs | box_wing | own | trim | +0.230 | +0.531 |  |
| tier1_refs | bwb | baseline | efficiency | +3.928 | -13.221 | yes |
| tier1_refs | bwb | baseline | energy | +1.659 | +1.657 |  |
| tier1_refs | bwb | baseline | lateral | -1.245 | -1.268 |  |
| tier1_refs | bwb | baseline | mass | +0.083 | +0.414 |  |
| tier1_refs | bwb | baseline | power | +0.668 | +0.667 |  |
| tier1_refs | bwb | baseline | static | +0.405 | +0.404 |  |
| tier1_refs | bwb | baseline | structure | -0.007 | -0.111 |  |
| tier1_refs | bwb | baseline | trim | -3.062 | -3.910 |  |
| tier1_refs | bwb | own | efficiency | +3.909 | -23.197 | yes |
| tier1_refs | bwb | own | energy | +2.292 | +3.236 |  |
| tier1_refs | bwb | own | lateral | -1.245 | -1.268 |  |
| tier1_refs | bwb | own | mass | +0.083 | +0.414 |  |
| tier1_refs | bwb | own | power | +0.717 | +0.866 |  |
| tier1_refs | bwb | own | stall | +0.110 | +0.289 |  |
| tier1_refs | bwb | own | static | +0.405 | +0.404 |  |
| tier1_refs | bwb | own | structure | +0.067 | +0.326 |  |
| tier1_refs | bwb | own | trim | -2.852 | -2.509 |  |
| tier1_refs | canard | baseline | efficiency | +0.246 | +0.261 |  |
| tier1_refs | canard | baseline | energy | +0.136 | +0.123 |  |
| tier1_refs | canard | baseline | lateral | +0.250 | +0.349 |  |
| tier1_refs | canard | baseline | mass | +0.146 | +0.408 |  |
| tier1_refs | canard | baseline | power | +0.225 | +0.219 |  |
| tier1_refs | canard | baseline | static | +0.388 | +0.391 |  |
| tier1_refs | canard | baseline | structure | +0.829 | +0.828 |  |
| tier1_refs | canard | own | efficiency | +0.164 | -0.035 | yes |
| tier1_refs | canard | own | energy | -0.161 | +0.003 | yes |
| tier1_refs | canard | own | lateral | +0.250 | +0.349 |  |
| tier1_refs | canard | own | mass | +0.146 | +0.408 |  |
| tier1_refs | canard | own | power | +0.372 | +0.583 |  |
| tier1_refs | canard | own | stall | +0.119 | +0.266 |  |
| tier1_refs | canard | own | static | +0.388 | +0.391 |  |
| tier1_refs | canard | own | structure | +0.856 | +0.891 |  |
| tier1_refs | canard | own | trim | +0.366 | +0.560 |  |
| tier1_refs | canard_biplane | baseline | efficiency | -0.164 | -0.122 |  |
| tier1_refs | canard_biplane | baseline | energy | -0.371 | -0.360 |  |
| tier1_refs | canard_biplane | baseline | lateral | +0.125 | +0.499 |  |
| tier1_refs | canard_biplane | baseline | mass | +0.064 | +0.392 |  |
| tier1_refs | canard_biplane | baseline | power | -0.437 | -0.411 |  |
| tier1_refs | canard_biplane | baseline | static | +0.323 | +0.319 |  |
| tier1_refs | canard_biplane | baseline | structure | +0.836 | +0.830 |  |
| tier1_refs | canard_biplane | own | efficiency | -0.176 | -0.264 |  |
| tier1_refs | canard_biplane | own | energy | -0.458 | -0.255 |  |
| tier1_refs | canard_biplane | own | lateral | +0.125 | +0.499 |  |
| tier1_refs | canard_biplane | own | mass | +0.064 | +0.392 |  |
| tier1_refs | canard_biplane | own | power | -0.295 | +0.317 | yes |
| tier1_refs | canard_biplane | own | stall | +0.075 | +0.255 |  |
| tier1_refs | canard_biplane | own | static | +0.323 | +0.319 |  |
| tier1_refs | canard_biplane | own | structure | +0.846 | +0.894 |  |
| tier1_refs | canard_biplane | own | trim | +0.301 | +0.546 |  |
| tier1_refs | canard_delta | baseline | efficiency | +0.008 | -0.001 | yes |
| tier1_refs | canard_delta | baseline | energy | -0.366 | -0.408 |  |
| tier1_refs | canard_delta | baseline | lateral | +0.032 | +0.112 |  |
| tier1_refs | canard_delta | baseline | mass | +0.129 | +0.424 |  |
| tier1_refs | canard_delta | baseline | power | -0.303 | -0.352 |  |
| tier1_refs | canard_delta | baseline | static | +0.464 | +0.467 |  |
| tier1_refs | canard_delta | baseline | structure | +0.597 | +0.561 |  |
| tier1_refs | canard_delta | baseline | trim | -1.029 | -1.715 |  |
| tier1_refs | canard_delta | own | efficiency | +0.017 | +0.027 |  |
| tier1_refs | canard_delta | own | energy | -0.281 | +0.097 | yes |
| tier1_refs | canard_delta | own | lateral | +0.032 | +0.112 |  |
| tier1_refs | canard_delta | own | mass | +0.129 | +0.424 |  |
| tier1_refs | canard_delta | own | power | -0.051 | +0.400 | yes |
| tier1_refs | canard_delta | own | stall | +0.129 | +0.291 |  |
| tier1_refs | canard_delta | own | static | +0.464 | +0.467 |  |
| tier1_refs | canard_delta | own | structure | +0.636 | +0.709 |  |
| tier1_refs | canard_delta | own | trim | -0.676 | -0.193 |  |
| tier1_refs | canard_pusher | baseline | efficiency | +0.303 | +0.293 |  |
| tier1_refs | canard_pusher | baseline | energy | +0.154 | +0.137 |  |
| tier1_refs | canard_pusher | baseline | lateral | +1.443 | +1.439 |  |
| tier1_refs | canard_pusher | baseline | mass | +0.171 | +0.412 |  |
| tier1_refs | canard_pusher | baseline | power | +0.239 | +0.230 |  |
| tier1_refs | canard_pusher | baseline | static | +0.388 | +0.389 |  |
| tier1_refs | canard_pusher | baseline | structure | +0.774 | +0.774 |  |
| tier1_refs | canard_pusher | own | efficiency | +0.207 | -0.009 | yes |
| tier1_refs | canard_pusher | own | energy | -0.104 | +0.037 | yes |
| tier1_refs | canard_pusher | own | lateral | +1.443 | +1.439 |  |
| tier1_refs | canard_pusher | own | mass | +0.171 | +0.412 |  |
| tier1_refs | canard_pusher | own | power | +0.408 | +0.594 |  |
| tier1_refs | canard_pusher | own | stall | +0.132 | +0.269 |  |
| tier1_refs | canard_pusher | own | static | +0.388 | +0.389 |  |
| tier1_refs | canard_pusher | own | structure | +0.815 | +0.862 |  |
| tier1_refs | canard_pusher | own | trim | +0.384 | +0.563 |  |
| tier1_refs | conventional | baseline | efficiency | +0.250 | +0.252 |  |
| tier1_refs | conventional | baseline | energy | +0.151 | +0.152 |  |
| tier1_refs | conventional | baseline | lateral | +0.189 | +0.186 |  |
| tier1_refs | conventional | baseline | mass | +0.172 | +0.420 |  |
| tier1_refs | conventional | baseline | power | +0.228 | +0.230 |  |
| tier1_refs | conventional | baseline | static | +0.245 | +0.230 |  |
| tier1_refs | conventional | baseline | structure | +0.533 | +0.519 |  |
| tier1_refs | conventional | own | efficiency | +0.143 | -0.089 | yes |
| tier1_refs | conventional | own | energy | -0.151 | -0.035 |  |
| tier1_refs | conventional | own | lateral | +0.189 | +0.186 |  |
| tier1_refs | conventional | own | mass | +0.172 | +0.420 |  |
| tier1_refs | conventional | own | power | +0.400 | +0.594 |  |
| tier1_refs | conventional | own | stall | +0.133 | +0.274 |  |
| tier1_refs | conventional | own | static | +0.245 | +0.230 |  |
| tier1_refs | conventional | own | structure | +0.610 | +0.697 |  |
| tier1_refs | conventional | own | trim | +0.386 | +0.570 |  |
| tier1_refs | cruciform_tail | baseline | efficiency | +0.192 | +0.211 |  |
| tier1_refs | cruciform_tail | baseline | energy | +0.125 | +0.133 |  |
| tier1_refs | cruciform_tail | baseline | lateral | +0.703 | +0.775 |  |
| tier1_refs | cruciform_tail | baseline | mass | +0.138 | +0.404 |  |
| tier1_refs | cruciform_tail | baseline | power | +0.214 | +0.219 |  |
| tier1_refs | cruciform_tail | baseline | static | +0.238 | +0.237 |  |
| tier1_refs | cruciform_tail | baseline | structure | +0.528 | +0.525 |  |
| tier1_refs | cruciform_tail | own | efficiency | +0.109 | -0.109 | yes |
| tier1_refs | cruciform_tail | own | energy | -0.208 | -0.080 |  |
| tier1_refs | cruciform_tail | own | lateral | +0.703 | +0.775 |  |
| tier1_refs | cruciform_tail | own | mass | +0.138 | +0.404 |  |
| tier1_refs | cruciform_tail | own | power | +0.354 | +0.574 |  |
| tier1_refs | cruciform_tail | own | stall | +0.116 | +0.265 |  |
| tier1_refs | cruciform_tail | own | static | +0.238 | +0.237 |  |
| tier1_refs | cruciform_tail | own | structure | +0.590 | +0.696 |  |
| tier1_refs | cruciform_tail | own | trim | +0.361 | +0.558 |  |
| tier1_refs | delta | baseline | efficiency | -6.035 | -2.457 |  |
| tier1_refs | delta | baseline | energy | +2.520 | -7.078 | yes |
| tier1_refs | delta | baseline | lateral | -0.331 | -0.212 |  |
| tier1_refs | delta | baseline | mass | +0.139 | +0.426 |  |
| tier1_refs | delta | baseline | power | +0.600 | +0.857 |  |
| tier1_refs | delta | baseline | static | +0.495 | +0.495 |  |
| tier1_refs | delta | baseline | structure | +0.255 | -0.150 | yes |
| tier1_refs | delta | baseline | trim | -9.456 | -17.989 |  |
| tier1_refs | delta | own | efficiency | -4.626 | -1.830 |  |
| tier1_refs | delta | own | energy | -3.591 | -1.890 |  |
| tier1_refs | delta | own | lateral | -0.331 | -0.212 |  |
| tier1_refs | delta | own | mass | +0.139 | +0.426 |  |
| tier1_refs | delta | own | power | +0.755 | +1.047 |  |
| tier1_refs | delta | own | stall | +0.131 | +0.291 |  |
| tier1_refs | delta | own | static | +0.495 | +0.495 |  |
| tier1_refs | delta | own | structure | +0.179 | +0.187 |  |
| tier1_refs | delta | own | trim | -8.362 | -11.652 |  |
| tier1_refs | flying_wing | baseline | efficiency | -2931.208 | -10.282 |  |
| tier1_refs | flying_wing | baseline | energy | +1.774 | +1.717 |  |
| tier1_refs | flying_wing | baseline | lateral | -0.979 | -1.014 |  |
| tier1_refs | flying_wing | baseline | mass | +0.072 | +0.411 |  |
| tier1_refs | flying_wing | baseline | power | +0.666 | +0.660 |  |
| tier1_refs | flying_wing | baseline | static | +0.450 | +0.449 |  |
| tier1_refs | flying_wing | baseline | structure | -0.075 | -0.191 |  |
| tier1_refs | flying_wing | baseline | trim | -3.431 | -4.390 |  |
| tier1_refs | flying_wing | own | efficiency | +3.857 | -17.763 | yes |
| tier1_refs | flying_wing | own | energy | +2.220 | +2.850 |  |
| tier1_refs | flying_wing | own | lateral | -0.979 | -1.014 |  |
| tier1_refs | flying_wing | own | mass | +0.072 | +0.411 |  |
| tier1_refs | flying_wing | own | power | +0.710 | +0.859 |  |
| tier1_refs | flying_wing | own | stall | +0.105 | +0.287 |  |
| tier1_refs | flying_wing | own | static | +0.450 | +0.449 |  |
| tier1_refs | flying_wing | own | structure | -0.008 | +0.270 | yes |
| tier1_refs | flying_wing | own | trim | -3.217 | -2.773 |  |
| tier1_refs | flying_wing_fin | baseline | efficiency | +1.353 | +1.248 |  |
| tier1_refs | flying_wing_fin | baseline | energy | +1.016 | +0.970 |  |
| tier1_refs | flying_wing_fin | baseline | lateral | -0.547 | -0.608 |  |
| tier1_refs | flying_wing_fin | baseline | mass | +0.008 | +0.385 |  |
| tier1_refs | flying_wing_fin | baseline | power | +0.551 | +0.541 |  |
| tier1_refs | flying_wing_fin | baseline | static | +0.446 | +0.446 |  |
| tier1_refs | flying_wing_fin | baseline | structure | +0.059 | -0.025 | yes |
| tier1_refs | flying_wing_fin | baseline | trim | -2.364 | -3.130 |  |
| tier1_refs | flying_wing_fin | own | efficiency | +1.346 | +0.674 |  |
| tier1_refs | flying_wing_fin | own | energy | +0.455 | +0.674 |  |
| tier1_refs | flying_wing_fin | own | lateral | -0.547 | -0.608 |  |
| tier1_refs | flying_wing_fin | own | mass | +0.008 | +0.385 |  |
| tier1_refs | flying_wing_fin | own | power | +0.557 | +0.751 |  |
| tier1_refs | flying_wing_fin | own | stall | +0.075 | +0.271 |  |
| tier1_refs | flying_wing_fin | own | static | +0.446 | +0.446 |  |
| tier1_refs | flying_wing_fin | own | structure | +0.066 | +0.369 |  |
| tier1_refs | flying_wing_fin | own | trim | -2.346 | -1.973 |  |
| tier1_refs | flying_wing_winglets | baseline | efficiency | -51.199 | -48.471 |  |
| tier1_refs | flying_wing_winglets | baseline | energy | +4.492 | +4.519 |  |
| tier1_refs | flying_wing_winglets | baseline | lateral | +1.102 | +1.103 |  |
| tier1_refs | flying_wing_winglets | baseline | mass | +0.162 | +0.438 |  |
| tier1_refs | flying_wing_winglets | baseline | power | +0.785 | +0.785 |  |
| tier1_refs | flying_wing_winglets | baseline | static | +0.454 | +0.454 |  |
| tier1_refs | flying_wing_winglets | baseline | structure | -0.291 | -0.402 |  |
| tier1_refs | flying_wing_winglets | baseline | trim | -3.973 | -4.877 |  |
| tier1_refs | flying_wing_winglets | own | efficiency | -22.275 | -11.144 |  |
| tier1_refs | flying_wing_winglets | own | energy | -16.616 | -12.096 |  |
| tier1_refs | flying_wing_winglets | own | lateral | +1.102 | +1.103 |  |
| tier1_refs | flying_wing_winglets | own | mass | +0.162 | +0.438 |  |
| tier1_refs | flying_wing_winglets | own | power | +0.868 | +0.966 |  |
| tier1_refs | flying_wing_winglets | own | stall | +0.149 | +0.303 |  |
| tier1_refs | flying_wing_winglets | own | static | +0.454 | +0.454 |  |
| tier1_refs | flying_wing_winglets | own | structure | -0.118 | +0.147 | yes |
| tier1_refs | flying_wing_winglets | own | trim | -3.423 | -3.003 |  |
| tier1_refs | forward_swept | baseline | efficiency | +0.260 | +0.260 |  |
| tier1_refs | forward_swept | baseline | energy | +0.154 | +0.154 |  |
| tier1_refs | forward_swept | baseline | lateral | +0.239 | +0.259 |  |
| tier1_refs | forward_swept | baseline | mass | +0.168 | +0.414 |  |
| tier1_refs | forward_swept | baseline | power | +0.231 | +0.231 |  |
| tier1_refs | forward_swept | baseline | static | +0.190 | +0.161 |  |
| tier1_refs | forward_swept | baseline | structure | +0.480 | +0.462 |  |
| tier1_refs | forward_swept | own | efficiency | +0.157 | -0.075 | yes |
| tier1_refs | forward_swept | own | energy | -0.145 | -0.029 |  |
| tier1_refs | forward_swept | own | lateral | +0.239 | +0.259 |  |
| tier1_refs | forward_swept | own | mass | +0.168 | +0.414 |  |
| tier1_refs | forward_swept | own | power | +0.399 | +0.593 |  |
| tier1_refs | forward_swept | own | stall | +0.131 | +0.271 |  |
| tier1_refs | forward_swept | own | static | +0.190 | +0.161 |  |
| tier1_refs | forward_swept | own | structure | +0.564 | +0.664 |  |
| tier1_refs | forward_swept | own | trim | +0.383 | +0.566 |  |
| tier1_refs | forward_swept_flying_wing | baseline | efficiency | +0.111 | +0.011 |  |
| tier1_refs | forward_swept_flying_wing | baseline | energy | +0.266 | +0.195 |  |
| tier1_refs | forward_swept_flying_wing | baseline | lateral | -1.413 | -2.130 |  |
| tier1_refs | forward_swept_flying_wing | baseline | mass | -0.157 | +0.339 | yes |
| tier1_refs | forward_swept_flying_wing | baseline | power | +0.293 | +0.252 |  |
| tier1_refs | forward_swept_flying_wing | baseline | static | +0.428 | +0.419 |  |
| tier1_refs | forward_swept_flying_wing | baseline | structure | +0.337 | +0.335 |  |
| tier1_refs | forward_swept_flying_wing | baseline | trim | -0.278 | -0.454 |  |
| tier1_refs | forward_swept_flying_wing | own | efficiency | +0.203 | -0.249 | yes |
| tier1_refs | forward_swept_flying_wing | own | energy | -0.360 | -0.301 |  |
| tier1_refs | forward_swept_flying_wing | own | lateral | -1.413 | -2.130 |  |
| tier1_refs | forward_swept_flying_wing | own | mass | -0.157 | +0.339 | yes |
| tier1_refs | forward_swept_flying_wing | own | power | +0.155 | +0.487 |  |
| tier1_refs | forward_swept_flying_wing | own | stall | +0.001 | +0.245 |  |
| tier1_refs | forward_swept_flying_wing | own | static | +0.428 | +0.419 |  |
| tier1_refs | forward_swept_flying_wing | own | structure | +0.232 | +0.566 |  |
| tier1_refs | forward_swept_flying_wing | own | trim | -0.388 | -0.142 |  |
| tier1_refs | gull_wing | baseline | efficiency | +0.255 | +0.250 |  |
| tier1_refs | gull_wing | baseline | energy | +0.155 | +0.154 |  |
| tier1_refs | gull_wing | baseline | lateral | +0.187 | +0.187 |  |
| tier1_refs | gull_wing | baseline | mass | +0.173 | +0.419 |  |
| tier1_refs | gull_wing | baseline | power | +0.232 | +0.231 |  |
| tier1_refs | gull_wing | baseline | static | +0.248 | +0.231 |  |
| tier1_refs | gull_wing | baseline | structure | +0.531 | +0.515 |  |
| tier1_refs | gull_wing | own | efficiency | +0.147 | -0.091 | yes |
| tier1_refs | gull_wing | own | energy | -0.147 | -0.038 |  |
| tier1_refs | gull_wing | own | lateral | +0.187 | +0.187 |  |
| tier1_refs | gull_wing | own | mass | +0.173 | +0.419 |  |
| tier1_refs | gull_wing | own | power | +0.404 | +0.594 |  |
| tier1_refs | gull_wing | own | stall | +0.134 | +0.274 |  |
| tier1_refs | gull_wing | own | static | +0.248 | +0.231 |  |
| tier1_refs | gull_wing | own | structure | +0.609 | +0.696 |  |
| tier1_refs | gull_wing | own | trim | +0.387 | +0.569 |  |
| tier1_refs | high_wing | baseline | efficiency | +0.256 | +0.253 |  |
| tier1_refs | high_wing | baseline | energy | +0.154 | +0.154 |  |
| tier1_refs | high_wing | baseline | lateral | +0.213 | +0.224 |  |
| tier1_refs | high_wing | baseline | mass | +0.175 | +0.420 |  |
| tier1_refs | high_wing | baseline | power | +0.231 | +0.231 |  |
| tier1_refs | high_wing | baseline | static | +0.245 | +0.229 |  |
| tier1_refs | high_wing | baseline | structure | +0.534 | +0.519 |  |
| tier1_refs | high_wing | own | efficiency | +0.147 | -0.089 | yes |
| tier1_refs | high_wing | own | energy | -0.145 | -0.034 |  |
| tier1_refs | high_wing | own | lateral | +0.213 | +0.224 |  |
| tier1_refs | high_wing | own | mass | +0.175 | +0.420 |  |
| tier1_refs | high_wing | own | power | +0.405 | +0.595 |  |
| tier1_refs | high_wing | own | stall | +0.135 | +0.275 |  |
| tier1_refs | high_wing | own | static | +0.245 | +0.229 |  |
| tier1_refs | high_wing | own | structure | +0.612 | +0.697 |  |
| tier1_refs | high_wing | own | trim | +0.388 | +0.570 |  |
| tier1_refs | inverted_gull | baseline | efficiency | +0.246 | +0.250 |  |
| tier1_refs | inverted_gull | baseline | energy | +0.157 | +0.160 |  |
| tier1_refs | inverted_gull | baseline | lateral | +0.209 | +0.241 |  |
| tier1_refs | inverted_gull | baseline | mass | +0.168 | +0.419 |  |
| tier1_refs | inverted_gull | baseline | power | +0.233 | +0.235 |  |
| tier1_refs | inverted_gull | baseline | static | +0.236 | +0.222 |  |
| tier1_refs | inverted_gull | baseline | structure | +0.526 | +0.513 |  |
| tier1_refs | inverted_gull | own | efficiency | +0.140 | -0.093 | yes |
| tier1_refs | inverted_gull | own | energy | -0.157 | -0.040 |  |
| tier1_refs | inverted_gull | own | lateral | +0.209 | +0.241 |  |
| tier1_refs | inverted_gull | own | mass | +0.168 | +0.419 |  |
| tier1_refs | inverted_gull | own | power | +0.400 | +0.594 |  |
| tier1_refs | inverted_gull | own | stall | +0.132 | +0.274 |  |
| tier1_refs | inverted_gull | own | static | +0.236 | +0.222 |  |
| tier1_refs | inverted_gull | own | structure | +0.603 | +0.695 |  |
| tier1_refs | inverted_gull | own | trim | +0.384 | +0.569 |  |
| tier1_refs | inverted_v_tail | baseline | efficiency | +0.262 | +0.257 |  |
| tier1_refs | inverted_v_tail | baseline | energy | +0.175 | +0.176 |  |
| tier1_refs | inverted_v_tail | baseline | lateral | -0.994 | -1.019 |  |
| tier1_refs | inverted_v_tail | baseline | mass | +0.185 | +0.428 |  |
| tier1_refs | inverted_v_tail | baseline | power | +0.243 | +0.244 |  |
| tier1_refs | inverted_v_tail | baseline | static | +0.208 | +0.209 |  |
| tier1_refs | inverted_v_tail | baseline | structure | +0.510 | +0.491 |  |
| tier1_refs | inverted_v_tail | own | efficiency | +0.140 | -0.104 | yes |
| tier1_refs | inverted_v_tail | own | energy | -0.139 | -0.037 |  |
| tier1_refs | inverted_v_tail | own | lateral | -0.994 | -1.019 |  |
| tier1_refs | inverted_v_tail | own | mass | +0.185 | +0.428 |  |
| tier1_refs | inverted_v_tail | own | power | +0.423 | +0.603 |  |
| tier1_refs | inverted_v_tail | own | stall | +0.141 | +0.280 |  |
| tier1_refs | inverted_v_tail | own | static | +0.208 | +0.209 |  |
| tier1_refs | inverted_v_tail | own | structure | +0.597 | +0.687 |  |
| tier1_refs | inverted_v_tail | own | trim | +0.398 | +0.577 |  |
| tier1_refs | joined_v | baseline | efficiency | +0.135 | +0.134 |  |
| tier1_refs | joined_v | baseline | energy | -0.100 | -0.100 |  |
| tier1_refs | joined_v | baseline | lateral | -0.166 | -0.156 |  |
| tier1_refs | joined_v | baseline | mass | +0.144 | +0.402 |  |
| tier1_refs | joined_v | baseline | power | +0.000 | -0.000 | yes |
| tier1_refs | joined_v | baseline | static | +0.478 | +0.477 |  |
| tier1_refs | joined_v | baseline | structure | +0.508 | +0.489 |  |
| tier1_refs | joined_v | own | efficiency | +0.081 | -0.100 | yes |
| tier1_refs | joined_v | own | energy | -0.223 | -0.074 |  |
| tier1_refs | joined_v | own | lateral | -0.166 | -0.156 |  |
| tier1_refs | joined_v | own | mass | +0.144 | +0.402 |  |
| tier1_refs | joined_v | own | power | +0.209 | +0.505 |  |
| tier1_refs | joined_v | own | stall | +0.116 | +0.261 |  |
| tier1_refs | joined_v | own | static | +0.478 | +0.477 |  |
| tier1_refs | joined_v | own | structure | +0.574 | +0.663 |  |
| tier1_refs | joined_v | own | trim | +0.361 | +0.554 |  |
| tier1_refs | joined_wing | baseline | efficiency | +0.159 | +0.158 |  |
| tier1_refs | joined_wing | baseline | energy | -0.093 | -0.093 |  |
| tier1_refs | joined_wing | baseline | lateral | +0.264 | +0.275 |  |
| tier1_refs | joined_wing | baseline | mass | +0.167 | +0.412 |  |
| tier1_refs | joined_wing | baseline | power | +0.008 | +0.008 |  |
| tier1_refs | joined_wing | baseline | static | +0.478 | +0.477 |  |
| tier1_refs | joined_wing | baseline | structure | +0.511 | +0.487 |  |
| tier1_refs | joined_wing | own | efficiency | +0.096 | -0.083 | yes |
| tier1_refs | joined_wing | own | energy | -0.191 | -0.041 |  |
| tier1_refs | joined_wing | own | lateral | +0.264 | +0.275 |  |
| tier1_refs | joined_wing | own | mass | +0.167 | +0.412 |  |
| tier1_refs | joined_wing | own | power | +0.247 | +0.522 |  |
| tier1_refs | joined_wing | own | stall | +0.127 | +0.267 |  |
| tier1_refs | joined_wing | own | static | +0.478 | +0.477 |  |
| tier1_refs | joined_wing | own | structure | +0.587 | +0.665 |  |
| tier1_refs | joined_wing | own | trim | +0.378 | +0.561 |  |
| tier1_refs | low_wing | baseline | efficiency | +0.224 | +0.244 |  |
| tier1_refs | low_wing | baseline | energy | +0.138 | +0.146 |  |
| tier1_refs | low_wing | baseline | lateral | +0.195 | +0.188 |  |
| tier1_refs | low_wing | baseline | mass | +0.158 | +0.417 |  |
| tier1_refs | low_wing | baseline | power | +0.220 | +0.226 |  |
| tier1_refs | low_wing | baseline | static | +0.237 | +0.227 |  |
| tier1_refs | low_wing | baseline | structure | +0.528 | +0.517 |  |
| tier1_refs | low_wing | own | efficiency | +0.128 | -0.093 | yes |
| tier1_refs | low_wing | own | energy | -0.176 | -0.043 |  |
| tier1_refs | low_wing | own | lateral | +0.195 | +0.188 |  |
| tier1_refs | low_wing | own | mass | +0.158 | +0.417 |  |
| tier1_refs | low_wing | own | power | +0.379 | +0.590 |  |
| tier1_refs | low_wing | own | stall | +0.126 | +0.273 |  |
| tier1_refs | low_wing | own | static | +0.237 | +0.227 |  |
| tier1_refs | low_wing | own | structure | +0.599 | +0.696 |  |
| tier1_refs | low_wing | own | trim | +0.376 | +0.568 |  |
| tier1_refs | plank | baseline | efficiency | -0.182 | -0.245 |  |
| tier1_refs | plank | baseline | energy | -0.017 | -0.069 |  |
| tier1_refs | plank | baseline | lateral | -2.240 | -3.410 |  |
| tier1_refs | plank | baseline | mass | -0.268 | +0.261 | yes |
| tier1_refs | plank | baseline | power | +0.049 | +0.001 |  |
| tier1_refs | plank | baseline | static | +0.367 | +0.345 |  |
| tier1_refs | plank | baseline | structure | +0.902 | +0.902 |  |
| tier1_refs | plank | own | efficiency | -0.072 | -0.389 |  |
| tier1_refs | plank | own | energy | -0.550 | -0.492 |  |
| tier1_refs | plank | own | lateral | -2.240 | -3.410 |  |
| tier1_refs | plank | own | mass | -0.268 | +0.261 | yes |
| tier1_refs | plank | own | power | -0.276 | +0.251 | yes |
| tier1_refs | plank | own | stall | -0.156 | +0.117 | yes |
| tier1_refs | plank | own | static | +0.367 | +0.345 |  |
| tier1_refs | plank | own | structure | +0.876 | +0.928 |  |
| tier1_refs | plank | own | trim | -0.093 | +0.363 | yes |
| tier1_refs | pod_canard | baseline | efficiency | -0.028 | -0.017 |  |
| tier1_refs | pod_canard | baseline | energy | -0.007 | -0.019 |  |
| tier1_refs | pod_canard | baseline | lateral | -0.317 | -0.047 |  |
| tier1_refs | pod_canard | baseline | mass | -0.046 | +0.351 | yes |
| tier1_refs | pod_canard | baseline | power | +0.115 | +0.108 |  |
| tier1_refs | pod_canard | baseline | static | +0.380 | +0.382 |  |
| tier1_refs | pod_canard | baseline | structure | +0.832 | +0.831 |  |
| tier1_refs | pod_canard | own | efficiency | -0.008 | -0.233 |  |
| tier1_refs | pod_canard | own | energy | -0.416 | -0.272 |  |
| tier1_refs | pod_canard | own | lateral | -0.317 | -0.047 |  |
| tier1_refs | pod_canard | own | mass | -0.046 | +0.351 | yes |
| tier1_refs | pod_canard | own | power | +0.063 | +0.444 |  |
| tier1_refs | pod_canard | own | stall | +0.025 | +0.232 |  |
| tier1_refs | pod_canard | own | static | +0.380 | +0.382 |  |
| tier1_refs | pod_canard | own | structure | +0.824 | +0.886 |  |
| tier1_refs | pod_canard | own | trim | +0.224 | +0.518 |  |
| tier1_refs | polyhedral | baseline | efficiency | +0.209 | +0.227 |  |
| tier1_refs | polyhedral | baseline | energy | +0.132 | +0.139 |  |
| tier1_refs | polyhedral | baseline | lateral | +0.177 | +0.203 |  |
| tier1_refs | polyhedral | baseline | mass | +0.140 | +0.412 |  |
| tier1_refs | polyhedral | baseline | power | +0.216 | +0.221 |  |
| tier1_refs | polyhedral | baseline | static | +0.234 | +0.226 |  |
| tier1_refs | polyhedral | baseline | structure | +0.528 | +0.519 |  |
| tier1_refs | polyhedral | own | efficiency | +0.125 | -0.103 | yes |
| tier1_refs | polyhedral | own | energy | -0.195 | -0.061 |  |
| tier1_refs | polyhedral | own | lateral | +0.177 | +0.203 |  |
| tier1_refs | polyhedral | own | mass | +0.140 | +0.412 |  |
| tier1_refs | polyhedral | own | power | +0.359 | +0.583 |  |
| tier1_refs | polyhedral | own | stall | +0.117 | +0.270 |  |
| tier1_refs | polyhedral | own | static | +0.234 | +0.226 |  |
| tier1_refs | polyhedral | own | structure | +0.591 | +0.696 |  |
| tier1_refs | polyhedral | own | trim | +0.363 | +0.565 |  |
| tier1_refs | prandtl_plane | baseline | efficiency | +0.134 | +0.142 |  |
| tier1_refs | prandtl_plane | baseline | energy | -0.109 | -0.107 |  |
| tier1_refs | prandtl_plane | baseline | lateral | +0.498 | +0.547 |  |
| tier1_refs | prandtl_plane | baseline | mass | +0.152 | +0.407 |  |
| tier1_refs | prandtl_plane | baseline | power | -0.010 | -0.007 |  |
| tier1_refs | prandtl_plane | baseline | static | +0.460 | +0.458 |  |
| tier1_refs | prandtl_plane | baseline | structure | +0.554 | +0.543 |  |
| tier1_refs | prandtl_plane | own | efficiency | +0.079 | -0.090 | yes |
| tier1_refs | prandtl_plane | own | energy | -0.217 | -0.056 |  |
| tier1_refs | prandtl_plane | own | lateral | +0.498 | +0.547 |  |
| tier1_refs | prandtl_plane | own | mass | +0.152 | +0.407 |  |
| tier1_refs | prandtl_plane | own | power | +0.213 | +0.510 |  |
| tier1_refs | prandtl_plane | own | stall | +0.120 | +0.264 |  |
| tier1_refs | prandtl_plane | own | static | +0.460 | +0.458 |  |
| tier1_refs | prandtl_plane | own | structure | +0.617 | +0.701 |  |
| tier1_refs | prandtl_plane | own | trim | +0.367 | +0.558 |  |
| tier1_refs | rounded_elliptic | baseline | efficiency | +0.248 | +0.245 |  |
| tier1_refs | rounded_elliptic | baseline | energy | +0.141 | +0.140 |  |
| tier1_refs | rounded_elliptic | baseline | lateral | +0.311 | +0.320 |  |
| tier1_refs | rounded_elliptic | baseline | mass | +0.163 | +0.408 |  |
| tier1_refs | rounded_elliptic | baseline | power | +0.222 | +0.222 |  |
| tier1_refs | rounded_elliptic | baseline | static | +0.236 | +0.217 |  |
| tier1_refs | rounded_elliptic | baseline | structure | +0.801 | +0.795 |  |
| tier1_refs | rounded_elliptic | own | efficiency | +0.149 | -0.079 | yes |
| tier1_refs | rounded_elliptic | own | energy | -0.155 | -0.043 |  |
| tier1_refs | rounded_elliptic | own | lateral | +0.311 | +0.320 |  |
| tier1_refs | rounded_elliptic | own | mass | +0.163 | +0.408 |  |
| tier1_refs | rounded_elliptic | own | power | +0.388 | +0.584 |  |
| tier1_refs | rounded_elliptic | own | stall | +0.128 | +0.266 |  |
| tier1_refs | rounded_elliptic | own | static | +0.236 | +0.217 |  |
| tier1_refs | rounded_elliptic | own | structure | +0.833 | +0.869 |  |
| tier1_refs | rounded_elliptic | own | trim | +0.379 | +0.560 |  |
| tier1_refs | sailplane | baseline | efficiency | +0.223 | +0.221 |  |
| tier1_refs | sailplane | baseline | energy | +0.368 | +0.368 |  |
| tier1_refs | sailplane | baseline | lateral | -0.194 | -0.199 |  |
| tier1_refs | sailplane | baseline | mass | +0.106 | +0.391 |  |
| tier1_refs | sailplane | baseline | power | +0.364 | +0.364 |  |
| tier1_refs | sailplane | baseline | static | +0.237 | +0.227 |  |
| tier1_refs | sailplane | baseline | structure | -0.715 | -0.758 |  |
| tier1_refs | sailplane | own | efficiency | +0.140 | -0.144 | yes |
| tier1_refs | sailplane | own | energy | -0.215 | -0.136 |  |
| tier1_refs | sailplane | own | lateral | -0.194 | -0.199 |  |
| tier1_refs | sailplane | own | mass | +0.106 | +0.391 |  |
| tier1_refs | sailplane | own | power | +0.439 | +0.603 |  |
| tier1_refs | sailplane | own | stall | +0.097 | +0.254 |  |
| tier1_refs | sailplane | own | static | +0.237 | +0.227 |  |
| tier1_refs | sailplane | own | structure | -0.541 | -0.245 |  |
| tier1_refs | sailplane | own | trim | +0.333 | +0.546 |  |
| tier1_refs | swept_wing | baseline | efficiency | +0.103 | +0.114 |  |
| tier1_refs | swept_wing | baseline | energy | -0.062 | -0.059 |  |
| tier1_refs | swept_wing | baseline | lateral | +0.102 | +0.125 |  |
| tier1_refs | swept_wing | baseline | mass | +0.121 | +0.406 |  |
| tier1_refs | swept_wing | baseline | power | +0.048 | +0.051 |  |
| tier1_refs | swept_wing | baseline | static | +0.380 | +0.380 |  |
| tier1_refs | swept_wing | baseline | structure | +0.488 | +0.489 |  |
| tier1_refs | swept_wing | own | efficiency | +0.050 | -0.148 | yes |
| tier1_refs | swept_wing | own | energy | -0.265 | -0.117 |  |
| tier1_refs | swept_wing | own | lateral | +0.102 | +0.125 |  |
| tier1_refs | swept_wing | own | mass | +0.121 | +0.406 |  |
| tier1_refs | swept_wing | own | power | +0.210 | +0.514 |  |
| tier1_refs | swept_wing | own | stall | +0.109 | +0.268 |  |
| tier1_refs | swept_wing | own | static | +0.380 | +0.380 |  |
| tier1_refs | swept_wing | own | structure | +0.546 | +0.686 |  |
| tier1_refs | swept_wing | own | trim | +0.351 | +0.562 |  |
| tier1_refs | t_tail | baseline | efficiency | +0.237 | +0.241 |  |
| tier1_refs | t_tail | baseline | energy | +0.145 | +0.147 |  |
| tier1_refs | t_tail | baseline | lateral | +0.236 | +0.265 |  |
| tier1_refs | t_tail | baseline | mass | +0.163 | +0.415 |  |
| tier1_refs | t_tail | baseline | power | +0.225 | +0.227 |  |
| tier1_refs | t_tail | baseline | static | +0.244 | +0.232 |  |
| tier1_refs | t_tail | baseline | structure | +0.531 | +0.520 |  |
| tier1_refs | t_tail | own | efficiency | +0.136 | -0.095 | yes |
| tier1_refs | t_tail | own | energy | -0.165 | -0.047 |  |
| tier1_refs | t_tail | own | lateral | +0.236 | +0.265 |  |
| tier1_refs | t_tail | own | mass | +0.163 | +0.415 |  |
| tier1_refs | t_tail | own | power | +0.389 | +0.589 |  |
| tier1_refs | t_tail | own | stall | +0.129 | +0.272 |  |
| tier1_refs | t_tail | own | static | +0.244 | +0.232 |  |
| tier1_refs | t_tail | own | structure | +0.605 | +0.696 |  |
| tier1_refs | t_tail | own | trim | +0.380 | +0.567 |  |
| tier1_refs | tandem | baseline | efficiency | -0.018 | +0.010 | yes |
| tier1_refs | tandem | baseline | energy | -0.194 | -0.185 |  |
| tier1_refs | tandem | baseline | lateral | -0.593 | -0.402 |  |
| tier1_refs | tandem | baseline | mass | +0.076 | +0.381 |  |
| tier1_refs | tandem | baseline | power | -0.116 | -0.103 |  |
| tier1_refs | tandem | baseline | static | +0.168 | +0.139 |  |
| tier1_refs | tandem | baseline | structure | +0.779 | +0.771 |  |
| tier1_refs | tandem | own | efficiency | -0.041 | -0.185 |  |
| tier1_refs | tandem | own | energy | -0.361 | -0.190 |  |
| tier1_refs | tandem | own | lateral | -0.593 | -0.402 |  |
| tier1_refs | tandem | own | mass | +0.076 | +0.381 |  |
| tier1_refs | tandem | own | power | +0.009 | +0.425 |  |
| tier1_refs | tandem | own | stall | +0.084 | +0.250 |  |
| tier1_refs | tandem | own | static | +0.168 | +0.139 |  |
| tier1_refs | tandem | own | structure | +0.795 | +0.850 |  |
| tier1_refs | tandem | own | trim | +0.314 | +0.540 |  |
| tier1_refs | tandem_flea | baseline | efficiency | +0.016 | +0.088 |  |
| tier1_refs | tandem_flea | baseline | energy | -0.091 | -0.065 |  |
| tier1_refs | tandem_flea | baseline | lateral | -0.333 | +0.151 | yes |
| tier1_refs | tandem_flea | baseline | mass | +0.072 | +0.406 |  |
| tier1_refs | tandem_flea | baseline | power | +0.013 | +0.041 |  |
| tier1_refs | tandem_flea | baseline | static | +0.206 | +0.206 |  |
| tier1_refs | tandem_flea | baseline | structure | +0.682 | +0.670 |  |
| tier1_refs | tandem_flea | own | efficiency | -0.014 | -0.169 |  |
| tier1_refs | tandem_flea | own | energy | -0.346 | -0.138 |  |
| tier1_refs | tandem_flea | own | lateral | -0.333 | +0.151 | yes |
| tier1_refs | tandem_flea | own | mass | +0.072 | +0.406 |  |
| tier1_refs | tandem_flea | own | power | +0.112 | +0.505 |  |
| tier1_refs | tandem_flea | own | stall | +0.081 | +0.265 |  |
| tier1_refs | tandem_flea | own | static | +0.206 | +0.206 |  |
| tier1_refs | tandem_flea | own | structure | +0.704 | +0.797 |  |
| tier1_refs | tandem_flea | own | trim | +0.309 | +0.558 |  |
| tier1_refs | three_surface | baseline | efficiency | +0.088 | +0.157 |  |
| tier1_refs | three_surface | baseline | energy | +0.007 | +0.034 |  |
| tier1_refs | three_surface | baseline | lateral | +0.183 | +0.286 |  |
| tier1_refs | three_surface | baseline | mass | +0.108 | +0.403 |  |
| tier1_refs | three_surface | baseline | power | +0.124 | +0.147 |  |
| tier1_refs | three_surface | baseline | static | +0.377 | +0.377 |  |
| tier1_refs | three_surface | baseline | structure | +0.632 | +0.628 |  |
| tier1_refs | three_surface | own | efficiency | +0.033 | -0.134 | yes |
| tier1_refs | three_surface | own | energy | -0.288 | -0.107 |  |
| tier1_refs | three_surface | own | lateral | +0.183 | +0.286 |  |
| tier1_refs | three_surface | own | mass | +0.108 | +0.403 |  |
| tier1_refs | three_surface | own | power | +0.250 | +0.546 |  |
| tier1_refs | three_surface | own | stall | +0.096 | +0.261 |  |
| tier1_refs | three_surface | own | static | +0.377 | +0.377 |  |
| tier1_refs | three_surface | own | structure | +0.671 | +0.764 |  |
| tier1_refs | three_surface | own | trim | +0.332 | +0.553 |  |
| tier1_refs | triplane | baseline | efficiency | -0.256 | -0.210 |  |
| tier1_refs | triplane | baseline | energy | -0.436 | -0.424 |  |
| tier1_refs | triplane | baseline | lateral | -0.771 | -0.045 |  |
| tier1_refs | triplane | baseline | mass | -0.012 | +0.374 | yes |
| tier1_refs | triplane | baseline | power | -0.608 | -0.575 |  |
| tier1_refs | triplane | baseline | static | +0.253 | +0.263 |  |
| tier1_refs | triplane | baseline | structure | +0.835 | +0.837 |  |
| tier1_refs | triplane | own | efficiency | -0.255 | -0.325 |  |
| tier1_refs | triplane | own | energy | -0.547 | -0.336 |  |
| tier1_refs | triplane | own | lateral | -0.771 | -0.045 |  |
| tier1_refs | triplane | own | mass | -0.012 | +0.374 | yes |
| tier1_refs | triplane | own | power | -0.639 | +0.210 | yes |
| tier1_refs | triplane | own | stall | +0.036 | +0.242 |  |
| tier1_refs | triplane | own | static | +0.253 | +0.263 |  |
| tier1_refs | triplane | own | structure | +0.833 | +0.894 |  |
| tier1_refs | triplane | own | trim | +0.241 | +0.531 |  |
| tier1_refs | triple_tandem | baseline | efficiency | -0.234 | -0.176 |  |
| tier1_refs | triple_tandem | baseline | energy | -0.364 | -0.346 |  |
| tier1_refs | triple_tandem | baseline | lateral | -0.616 | +0.104 | yes |
| tier1_refs | triple_tandem | baseline | mass | -0.054 | +0.363 | yes |
| tier1_refs | triple_tandem | baseline | power | -0.421 | -0.382 |  |
| tier1_refs | triple_tandem | baseline | static | +0.066 | +0.080 |  |
| tier1_refs | triple_tandem | baseline | structure | +0.812 | +0.812 |  |
| tier1_refs | triple_tandem | own | efficiency | -0.224 | -0.318 |  |
| tier1_refs | triple_tandem | own | energy | -0.547 | -0.341 |  |
| tier1_refs | triple_tandem | own | lateral | -0.616 | +0.104 | yes |
| tier1_refs | triple_tandem | own | mass | -0.054 | +0.363 | yes |
| tier1_refs | triple_tandem | own | power | -0.541 | +0.262 | yes |
| tier1_refs | triple_tandem | own | stall | +0.015 | +0.234 |  |
| tier1_refs | triple_tandem | own | static | +0.066 | +0.080 |  |
| tier1_refs | triple_tandem | own | structure | +0.802 | +0.878 |  |
| tier1_refs | triple_tandem | own | trim | +0.207 | +0.521 |  |
| tier1_refs | twin_boom | baseline | efficiency | +0.113 | +0.114 |  |
| tier1_refs | twin_boom | baseline | energy | +0.124 | +0.124 |  |
| tier1_refs | twin_boom | baseline | lateral | +0.234 | +0.227 |  |
| tier1_refs | twin_boom | baseline | mass | +0.041 | +0.371 |  |
| tier1_refs | twin_boom | baseline | power | +0.209 | +0.209 |  |
| tier1_refs | twin_boom | baseline | static | +0.485 | +0.486 |  |
| tier1_refs | twin_boom | baseline | structure | +0.688 | +0.676 |  |
| tier1_refs | twin_boom | baseline | trim | -0.128 | -0.288 |  |
| tier1_refs | twin_boom | own | efficiency | +0.090 | -0.168 | yes |
| tier1_refs | twin_boom | own | energy | -0.300 | -0.186 |  |
| tier1_refs | twin_boom | own | lateral | +0.234 | +0.227 |  |
| tier1_refs | twin_boom | own | mass | +0.041 | +0.371 |  |
| tier1_refs | twin_boom | own | power | +0.251 | +0.526 |  |
| tier1_refs | twin_boom | own | stall | +0.067 | +0.245 |  |
| tier1_refs | twin_boom | own | static | +0.485 | +0.486 |  |
| tier1_refs | twin_boom | own | structure | +0.700 | +0.789 |  |
| tier1_refs | twin_boom | own | trim | -0.090 | +0.108 | yes |
| tier1_refs | twin_boom_fins_only | baseline | efficiency | -0.002 | +0.044 | yes |
| tier1_refs | twin_boom_fins_only | baseline | energy | +0.065 | +0.089 |  |
| tier1_refs | twin_boom_fins_only | baseline | lateral | +0.048 | +0.153 |  |
| tier1_refs | twin_boom_fins_only | baseline | mass | -0.001 | +0.370 | yes |
| tier1_refs | twin_boom_fins_only | baseline | power | +0.170 | +0.188 |  |
| tier1_refs | twin_boom_fins_only | baseline | static | +0.257 | +0.260 |  |
| tier1_refs | twin_boom_fins_only | baseline | structure | +0.748 | +0.747 |  |
| tier1_refs | twin_boom_fins_only | own | efficiency | -0.002 | -0.229 |  |
| tier1_refs | twin_boom_fins_only | own | energy | -0.387 | -0.247 |  |
| tier1_refs | twin_boom_fins_only | own | lateral | +0.048 | +0.153 |  |
| tier1_refs | twin_boom_fins_only | own | mass | -0.001 | +0.370 | yes |
| tier1_refs | twin_boom_fins_only | own | power | +0.169 | +0.503 |  |
| tier1_refs | twin_boom_fins_only | own | stall | +0.047 | +0.244 |  |
| tier1_refs | twin_boom_fins_only | own | static | +0.257 | +0.260 |  |
| tier1_refs | twin_boom_fins_only | own | structure | +0.747 | +0.833 |  |
| tier1_refs | twin_boom_fins_only | own | trim | +0.257 | +0.533 |  |
| tier1_refs | twin_boom_inverted_v | baseline | efficiency | -0.732 | -0.734 |  |
| tier1_refs | twin_boom_inverted_v | baseline | energy | +0.222 | +0.079 |  |
| tier1_refs | twin_boom_inverted_v | baseline | lateral | -0.408 | +0.226 | yes |
| tier1_refs | twin_boom_inverted_v | baseline | mass | +0.076 | +0.394 |  |
| tier1_refs | twin_boom_inverted_v | baseline | power | -6.429 | -1.124 |  |
| tier1_refs | twin_boom_inverted_v | baseline | static | +0.129 | +0.121 |  |
| tier1_refs | twin_boom_inverted_v | baseline | structure | +0.632 | +0.659 |  |
| tier1_refs | twin_boom_inverted_v | baseline | trim | -11.333 | -1.738 |  |
| tier1_refs | twin_boom_inverted_v | own | efficiency | -0.759 | -0.859 |  |
| tier1_refs | twin_boom_inverted_v | own | energy | -0.839 | -0.857 |  |
| tier1_refs | twin_boom_inverted_v | own | lateral | -0.408 | +0.226 | yes |
| tier1_refs | twin_boom_inverted_v | own | mass | +0.076 | +0.394 |  |
| tier1_refs | twin_boom_inverted_v | own | power | -5.118 | -1.270 |  |
| tier1_refs | twin_boom_inverted_v | own | stall | +0.086 | +0.259 |  |
| tier1_refs | twin_boom_inverted_v | own | static | +0.129 | +0.121 |  |
| tier1_refs | twin_boom_inverted_v | own | structure | +0.662 | +0.784 |  |
| tier1_refs | twin_boom_inverted_v | own | trim | -11.476 | -0.223 |  |
| tier1_refs | twin_boom_twin_engine | baseline | efficiency | +0.019 | +0.023 |  |
| tier1_refs | twin_boom_twin_engine | baseline | energy | -0.098 | -0.080 |  |
| tier1_refs | twin_boom_twin_engine | baseline | lateral | +0.101 | +0.094 |  |
| tier1_refs | twin_boom_twin_engine | baseline | mass | +0.026 | +0.364 |  |
| tier1_refs | twin_boom_twin_engine | baseline | power | +0.063 | +0.077 |  |
| tier1_refs | twin_boom_twin_engine | baseline | static | +0.421 | +0.426 |  |
| tier1_refs | twin_boom_twin_engine | baseline | structure | +0.859 | +0.858 |  |
| tier1_refs | twin_boom_twin_engine | baseline | trim | +0.203 | +0.252 |  |
| tier1_refs | twin_boom_twin_engine | own | efficiency | +0.011 | -0.166 | yes |
| tier1_refs | twin_boom_twin_engine | own | energy | -0.362 | -0.193 |  |
| tier1_refs | twin_boom_twin_engine | own | lateral | +0.101 | +0.094 |  |
| tier1_refs | twin_boom_twin_engine | own | mass | +0.026 | +0.364 |  |
| tier1_refs | twin_boom_twin_engine | own | power | +0.095 | +0.455 |  |
| tier1_refs | twin_boom_twin_engine | own | stall | +0.060 | +0.240 |  |
| tier1_refs | twin_boom_twin_engine | own | static | +0.421 | +0.426 |  |
| tier1_refs | twin_boom_twin_engine | own | structure | +0.863 | +0.904 |  |
| tier1_refs | twin_boom_twin_engine | own | trim | +0.229 | +0.529 |  |
| tier1_refs | twin_engine | baseline | efficiency | +0.099 | +0.187 |  |
| tier1_refs | twin_engine | baseline | energy | +0.087 | +0.125 |  |
| tier1_refs | twin_engine | baseline | lateral | +0.108 | +0.204 |  |
| tier1_refs | twin_engine | baseline | mass | +0.081 | +0.411 |  |
| tier1_refs | twin_engine | baseline | power | +0.183 | +0.211 |  |
| tier1_refs | twin_engine | baseline | static | +0.222 | +0.242 |  |
| tier1_refs | twin_engine | baseline | structure | +0.517 | +0.532 |  |
| tier1_refs | twin_engine | own | efficiency | +0.053 | -0.138 | yes |
| tier1_refs | twin_engine | own | energy | -0.295 | -0.100 |  |
| tier1_refs | twin_engine | own | lateral | +0.108 | +0.204 |  |
| tier1_refs | twin_engine | own | mass | +0.081 | +0.411 |  |
| tier1_refs | twin_engine | own | power | +0.268 | +0.570 |  |
| tier1_refs | twin_engine | own | stall | +0.087 | +0.269 |  |
| tier1_refs | twin_engine | own | static | +0.222 | +0.242 |  |
| tier1_refs | twin_engine | own | structure | +0.555 | +0.702 |  |
| tier1_refs | twin_engine | own | trim | +0.319 | +0.563 |  |
| tier1_refs | v_tail_pusher | baseline | efficiency | +0.105 | +0.086 |  |
| tier1_refs | v_tail_pusher | baseline | energy | +0.116 | +0.112 |  |
| tier1_refs | v_tail_pusher | baseline | lateral | +1.575 | +1.604 |  |
| tier1_refs | v_tail_pusher | baseline | mass | +0.101 | +0.407 |  |
| tier1_refs | v_tail_pusher | baseline | power | +0.201 | +0.197 |  |
| tier1_refs | v_tail_pusher | baseline | static | +0.245 | +0.278 |  |
| tier1_refs | v_tail_pusher | baseline | structure | +0.458 | +0.426 |  |
| tier1_refs | v_tail_pusher | own | efficiency | +0.043 | -0.232 | yes |
| tier1_refs | v_tail_pusher | own | energy | -0.286 | -0.204 |  |
| tier1_refs | v_tail_pusher | own | lateral | +1.575 | +1.604 |  |
| tier1_refs | v_tail_pusher | own | mass | +0.101 | +0.407 |  |
| tier1_refs | v_tail_pusher | own | power | +0.303 | +0.540 |  |
| tier1_refs | v_tail_pusher | own | stall | +0.098 | +0.267 |  |
| tier1_refs | v_tail_pusher | own | static | +0.245 | +0.278 |  |
| tier1_refs | v_tail_pusher | own | structure | +0.511 | +0.640 |  |
| tier1_refs | v_tail_pusher | own | trim | +0.336 | +0.561 |  |
| tier1_refs | winglets | baseline | efficiency | +0.063 | +0.107 |  |
| tier1_refs | winglets | baseline | energy | +0.058 | +0.076 |  |
| tier1_refs | winglets | baseline | lateral | -0.064 | +0.047 | yes |
| tier1_refs | winglets | baseline | mass | +0.027 | +0.357 |  |
| tier1_refs | winglets | baseline | power | +0.165 | +0.180 |  |
| tier1_refs | winglets | baseline | static | +0.233 | +0.250 |  |
| tier1_refs | winglets | baseline | structure | +0.717 | +0.724 |  |
| tier1_refs | winglets | own | efficiency | +0.049 | -0.152 | yes |
| tier1_refs | winglets | own | energy | -0.337 | -0.189 |  |
| tier1_refs | winglets | own | lateral | -0.064 | +0.047 | yes |
| tier1_refs | winglets | own | mass | +0.027 | +0.357 |  |
| tier1_refs | winglets | own | power | +0.195 | +0.507 |  |
| tier1_refs | winglets | own | stall | +0.061 | +0.237 |  |
| tier1_refs | winglets | own | static | +0.233 | +0.250 |  |
| tier1_refs | winglets | own | structure | +0.725 | +0.817 |  |
| tier1_refs | winglets | own | trim | +0.280 | +0.524 |  |
| tier1_refs | x_tail | baseline | efficiency | -0.190 | +0.118 | yes |
| tier1_refs | x_tail | baseline | energy | -1.954 | +0.111 | yes |
| tier1_refs | x_tail | baseline | lateral | +0.062 | +1.565 |  |
| tier1_refs | x_tail | baseline | mass | +0.149 | +0.412 |  |
| tier1_refs | x_tail | baseline | power | +0.111 | +0.197 |  |
| tier1_refs | x_tail | baseline | static | +0.218 | +0.406 |  |
| tier1_refs | x_tail | baseline | structure | +0.468 | +0.491 |  |
| tier1_refs | x_tail | baseline | trim | -6.640 | +0.257 | yes |
| tier1_refs | x_tail | own | efficiency | -0.251 | -0.204 |  |
| tier1_refs | x_tail | own | energy | -0.459 | -0.167 |  |
| tier1_refs | x_tail | own | lateral | +0.062 | +1.565 |  |
| tier1_refs | x_tail | own | mass | +0.149 | +0.412 |  |
| tier1_refs | x_tail | own | power | +0.267 | +0.554 |  |
| tier1_refs | x_tail | own | stall | +0.120 | +0.269 |  |
| tier1_refs | x_tail | own | static | +0.218 | +0.406 |  |
| tier1_refs | x_tail | own | structure | +0.545 | +0.688 |  |
| tier1_refs | x_tail | own | trim | -5.572 | +0.563 | yes |
| tier1_refs | y_tail | baseline | efficiency | +0.055 | +0.036 |  |
| tier1_refs | y_tail | baseline | energy | +0.090 | +0.085 |  |
| tier1_refs | y_tail | baseline | lateral | +2.138 | +2.160 |  |
| tier1_refs | y_tail | baseline | mass | +0.063 | +0.388 |  |
| tier1_refs | y_tail | baseline | power | +0.184 | +0.180 |  |
| tier1_refs | y_tail | baseline | static | +0.247 | +0.285 |  |
| tier1_refs | y_tail | baseline | structure | +0.456 | +0.422 |  |
| tier1_refs | y_tail | own | efficiency | +0.018 | -0.257 | yes |
| tier1_refs | y_tail | own | energy | -0.332 | -0.253 |  |
| tier1_refs | y_tail | own | lateral | +2.138 | +2.160 |  |
| tier1_refs | y_tail | own | mass | +0.063 | +0.388 |  |
| tier1_refs | y_tail | own | power | +0.249 | +0.511 |  |
| tier1_refs | y_tail | own | stall | +0.079 | +0.256 |  |
| tier1_refs | y_tail | own | static | +0.247 | +0.285 |  |
| tier1_refs | y_tail | own | structure | +0.489 | +0.631 |  |
| tier1_refs | y_tail | own | trim | +0.307 | +0.548 |  |
| tier2_refs | canard | baseline | efficiency | +0.482 | +0.378 |  |
| tier2_refs | canard | baseline | energy | +0.982 | +0.671 |  |
| tier2_refs | canard | baseline | lateral | +0.277 | +0.213 |  |
| tier2_refs | canard | baseline | mass | +0.156 | +0.404 |  |
| tier2_refs | canard | baseline | power | +0.575 | +0.495 |  |
| tier2_refs | canard | baseline | stall_order | +0.055 | +0.099 |  |
| tier2_refs | canard | baseline | static | +0.500 | +0.500 |  |
| tier2_refs | canard | baseline | structure | +0.829 | +0.830 |  |
| tier2_refs | canard | own | efficiency | +0.319 | -0.024 | yes |
| tier2_refs | canard | own | energy | +0.005 | +0.054 |  |
| tier2_refs | canard | own | lateral | +0.277 | +0.213 |  |
| tier2_refs | canard | own | mass | +0.156 | +0.404 |  |
| tier2_refs | canard | own | power | +0.631 | +0.672 |  |
| tier2_refs | canard | own | stall | +0.124 | +0.264 |  |
| tier2_refs | canard | own | stall_order | +0.073 | +0.157 |  |
| tier2_refs | canard | own | static | +0.500 | +0.500 |  |
| tier2_refs | canard | own | structure | +0.857 | +0.888 |  |
| tier2_refs | canard | own | trim | +0.373 | +0.558 |  |
| tier2_refs | conventional | baseline | efficiency | +0.250 | +0.250 |  |
| tier2_refs | conventional | baseline | energy | +0.356 | +0.358 |  |
| tier2_refs | conventional | baseline | lateral | +0.103 | +0.483 |  |
| tier2_refs | conventional | baseline | mass | +0.174 | +0.420 |  |
| tier2_refs | conventional | baseline | power | +0.344 | +0.345 |  |
| tier2_refs | conventional | baseline | static | +0.500 | +0.500 |  |
| tier2_refs | conventional | baseline | structure | +0.532 | +0.524 |  |
| tier2_refs | conventional | own | efficiency | +0.119 | -0.132 | yes |
| tier2_refs | conventional | own | energy | -0.129 | -0.039 |  |
| tier2_refs | conventional | own | lateral | +0.103 | +0.483 |  |
| tier2_refs | conventional | own | mass | +0.174 | +0.420 |  |
| tier2_refs | conventional | own | power | +0.478 | +0.627 |  |
| tier2_refs | conventional | own | stall | +0.134 | +0.274 |  |
| tier2_refs | conventional | own | static | +0.500 | +0.500 |  |
| tier2_refs | conventional | own | structure | +0.609 | +0.706 |  |
| tier2_refs | conventional | own | trim | +0.388 | +0.570 |  |
| tier2_refs | flying_wing | baseline | efficiency | +0.541 | +0.518 |  |
| tier2_refs | flying_wing | baseline | energy | +0.885 | +0.868 |  |
| tier2_refs | flying_wing | baseline | lateral | -0.906 | -0.966 |  |
| tier2_refs | flying_wing | baseline | mass | +0.058 | +0.407 |  |
| tier2_refs | flying_wing | baseline | power | +0.532 | +0.528 |  |
| tier2_refs | flying_wing | baseline | static | +0.500 | +0.500 |  |
| tier2_refs | flying_wing | baseline | structure | +0.250 | +0.244 |  |
| tier2_refs | flying_wing | baseline | trim | -0.283 | -0.583 |  |
| tier2_refs | flying_wing | own | efficiency | +0.483 | +0.025 |  |
| tier2_refs | flying_wing | own | energy | +0.012 | +0.111 |  |
| tier2_refs | flying_wing | own | lateral | -0.906 | -0.966 |  |
| tier2_refs | flying_wing | own | mass | +0.058 | +0.407 |  |
| tier2_refs | flying_wing | own | power | +0.562 | +0.700 |  |
| tier2_refs | flying_wing | own | stall | +0.098 | +0.285 |  |
| tier2_refs | flying_wing | own | static | +0.500 | +0.500 |  |
| tier2_refs | flying_wing | own | structure | +0.294 | +0.554 |  |
| tier2_refs | flying_wing | own | trim | -0.232 | -0.097 |  |
| winners | winner_0 | baseline | efficiency | +0.129 | +0.166 |  |
| winners | winner_0 | baseline | energy | +0.074 | +0.089 |  |
| winners | winner_0 | baseline | lateral | +0.120 | +0.259 |  |
| winners | winner_0 | baseline | mass | +0.126 | +0.411 |  |
| winners | winner_0 | baseline | power | +0.170 | +0.182 |  |
| winners | winner_0 | baseline | stall | +0.042 | +0.042 |  |
| winners | winner_0 | baseline | static | +0.188 | +0.204 |  |
| winners | winner_0 | baseline | structure | +0.569 | +0.572 |  |
| winners | winner_0 | baseline | trim | +0.251 | +0.251 |  |
| winners | winner_0 | own | efficiency | +0.058 | -0.147 | yes |
| winners | winner_0 | own | energy | -0.256 | -0.110 |  |
| winners | winner_0 | own | lateral | +0.120 | +0.259 |  |
| winners | winner_0 | own | mass | +0.126 | +0.411 |  |
| winners | winner_0 | own | power | +0.305 | +0.560 |  |
| winners | winner_0 | own | stall | +0.105 | +0.265 |  |
| winners | winner_0 | own | static | +0.188 | +0.204 |  |
| winners | winner_0 | own | structure | +0.621 | +0.729 |  |
| winners | winner_0 | own | trim | +0.345 | +0.558 |  |
| winners | winner_1 | baseline | efficiency | +0.208 | +0.216 |  |
| winners | winner_1 | baseline | energy | +0.044 | +0.047 |  |
| winners | winner_1 | baseline | lateral | +0.584 | +0.615 |  |
| winners | winner_1 | baseline | mass | +0.152 | +0.397 |  |
| winners | winner_1 | baseline | power | +0.151 | +0.153 |  |
| winners | winner_1 | baseline | static | +0.488 | +0.490 |  |
| winners | winner_1 | baseline | structure | +0.527 | +0.495 |  |
| winners | winner_1 | baseline | trim | +0.177 | +0.018 |  |
| winners | winner_1 | own | efficiency | +0.128 | -0.072 | yes |
| winners | winner_1 | own | energy | -0.182 | -0.052 |  |
| winners | winner_1 | own | lateral | +0.584 | +0.615 |  |
| winners | winner_1 | own | mass | +0.152 | +0.397 |  |
| winners | winner_1 | own | power | +0.327 | +0.556 |  |
| winners | winner_1 | own | stall | +0.122 | +0.260 |  |
| winners | winner_1 | own | static | +0.488 | +0.490 |  |
| winners | winner_1 | own | structure | +0.594 | +0.632 |  |
| winners | winner_1 | own | trim | +0.278 | +0.348 |  |
| winners | winner_2 | baseline | efficiency | +0.225 | +0.126 |  |
| winners | winner_2 | baseline | energy | +0.018 | -0.033 | yes |
| winners | winner_2 | baseline | lateral | +1.446 | +1.228 |  |
| winners | winner_2 | baseline | mass | +0.070 | +0.325 |  |
| winners | winner_2 | baseline | power | +0.137 | +0.086 |  |
| winners | winner_2 | baseline | static | +0.321 | +0.311 |  |
| winners | winner_2 | baseline | structure | +0.903 | +0.895 |  |
| winners | winner_2 | own | efficiency | +0.199 | -0.046 | yes |
| winners | winner_2 | own | energy | -0.207 | -0.131 |  |
| winners | winner_2 | own | lateral | +1.446 | +1.228 |  |
| winners | winner_2 | own | mass | +0.070 | +0.325 |  |
| winners | winner_2 | own | power | +0.222 | +0.448 |  |
| winners | winner_2 | own | stall | +0.121 | +0.251 |  |
| winners | winner_2 | own | static | +0.321 | +0.311 |  |
| winners | winner_2 | own | structure | +0.909 | +0.922 |  |
| winners | winner_2 | own | trim | +0.368 | +0.542 |  |
| winners | winner_3 | baseline | efficiency | +0.164 | +0.199 |  |
| winners | winner_3 | baseline | energy | +0.081 | +0.095 |  |
| winners | winner_3 | baseline | lateral | +0.289 | +0.426 |  |
| winners | winner_3 | baseline | mass | +0.135 | +0.398 |  |
| winners | winner_3 | baseline | power | +0.186 | +0.197 |  |
| winners | winner_3 | baseline | static | +0.435 | +0.437 |  |
| winners | winner_3 | baseline | structure | +0.789 | +0.784 |  |
| winners | winner_3 | own | efficiency | +0.088 | -0.103 | yes |
| winners | winner_3 | own | energy | -0.227 | -0.083 |  |
| winners | winner_3 | own | lateral | +0.289 | +0.426 |  |
| winners | winner_3 | own | mass | +0.135 | +0.398 |  |
| winners | winner_3 | own | power | +0.329 | +0.562 |  |
| winners | winner_3 | own | stall | +0.111 | +0.259 |  |
| winners | winner_3 | own | static | +0.435 | +0.437 |  |
| winners | winner_3 | own | structure | +0.817 | +0.868 |  |
| winners | winner_3 | own | trim | +0.355 | +0.551 |  |
| winners | winner_4 | baseline | efficiency | +0.124 | +0.180 |  |
| winners | winner_4 | baseline | energy | +0.130 | +0.130 |  |
| winners | winner_4 | baseline | lateral | +0.291 | +0.487 |  |
| winners | winner_4 | baseline | mass | +0.102 | +0.399 |  |
| winners | winner_4 | baseline | power | +0.218 | +0.222 |  |
| winners | winner_4 | baseline | static | +0.237 | +0.149 |  |
| winners | winner_4 | baseline | structure | +0.755 | +0.750 |  |
| winners | winner_4 | own | efficiency | +0.061 | -0.134 | yes |
| winners | winner_4 | own | energy | -0.273 | -0.113 |  |
| winners | winner_4 | own | lateral | +0.291 | +0.487 |  |
| winners | winner_4 | own | mass | +0.102 | +0.399 |  |
| winners | winner_4 | own | power | +0.318 | +0.561 |  |
| winners | winner_4 | own | stall | +0.099 | +0.263 |  |
| winners | winner_4 | own | static | +0.237 | +0.149 |  |
| winners | winner_4 | own | structure | +0.780 | +0.822 |  |
| winners | winner_4 | own | trim | +0.337 | +0.556 |  |
