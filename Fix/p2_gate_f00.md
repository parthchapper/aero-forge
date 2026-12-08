# P2 user gate: mass breakdown of the P1 reference pick (f00), regenerated after the audit

Regenerated on p2-wip after the audit fix (Fix/p2_audit.md A1, A3) from `tests/fixtures/p1_ref/` (P1 brief, seed 7), tier 2, spars sized to the trimmed load **and balanced with those spars**. The first version of this file (git history, commit 9adb2f6) showed f00 failing static (-0.885, aft static margin 0.333 MAC against the 0.20 band edge) because the sized spars had moved the CG after the balance; that is fixed.

Caveats for the numbers below.
- The baseline MTOW is the *committed* P1 requirement (1.677 kg). A fresh P2 derive of the P1 brief gives 0.925 kg (-45 %), so "own mass vs baseline" and the mass check are judged against a stale baseline; read the part masses, not that comparison.
- Masses are assumed (5 mm foam board at 0.18 kg/m2, no wiring), as accepted at the gate.

## Mass breakdown (own mass by part)
| part | mass g | share | basis |
|---|---|---|---|
| skins | 400 | 31.4% | 5 mm foam board, 0.18 kg/m2 x wetted area |
| spars | 193 | 15.2% | carbon tube: surface0 12 mm, surface1 10 mm, surface2 6 mm |
| motors | 84 | 6.6% |  |
| ESC | 17 | 1.3% |  |
| propellers | 9 | 0.7% |  |
| battery | 161 | 12.6% |  |
| servos | 60 | 4.7% |  |
| payload | 200 | 15.7% |  |
| avionics | 150 | 11.8% |  |
| wiring | - | - | not in the mass model (assumed 0); weigh it and add a yaml row |
| **own mass** | **1274** | 100% | sum of the rows above |

- Baseline MTOW (search): 1677 g; own mass is -24.1% of it.

## Checks at own mass
| check | basis | result | margin | achieved |
|---|---|---|---|---|
| stall | own | PASS | +0.4395 | stall_speed 0.4862, launch_speed 0.4395, stall_speed_ms 5.138, clmax 0.9506 |
| trim | own | PASS | +0.7434 | deflection 0.9546, cl 0.7434, pitch_control surface1 |
| static | n/a | PASS | +0.4580 | low 0.5417, high 0.458, static_margin_min 0.1313, static_margin_max 0.1313 |
| lateral | n/a | PASS | +0.8471 | cn_beta 0.8471, cl_beta 1.301, cn_beta_per_rad 0.04236, cl_beta_per_rad -0.06506 |
| stall_order | own | PASS | +0.4527 | foremost_first 0.4527, peak_inboard 0.935, peak_span_frac 0.0455 |
| mass | both (component sum vs baseline MTOW) | PASS | +0.2406 | closure 0.2406, component_sum_kg 1.274, mtow_kg 1.677 |
| power | own | PASS | +0.2802 | power 0.2802, thrust_to_weight 1.244, power_required_w 94.16, installed_power_w 251.6, installed_power_w_as_built 251.6, installed_power_w_scaled_to_own_mass 191 |
| energy | own | FAIL | -0.5611 | energy -0.5611, electric_power_w 70.22, point P3, energy_need_j 1.896e+05, battery_wh 28.89, energy_need_loiter_j 6.767e+04 |
| structure | own | PASS | +0.1932 | stress 0.5961, deflection 0.1932 |
| efficiency | own | FAIL | -0.4497 | efficiency -0.4497, cruise_ld 6.099, baseline_ld 13.85 |
| fit | n/a | PASS | +0.0000 | boxes 0, spar 1.058, prop_clearance 1.219, shaft 0 |
| payload_view | n/a | PASS | +1.0000 | margin 1, view down, gap_m 0, tolerance_m 0.003 |

## Checks at baseline MTOW
| check | result | margin | achieved |
|---|---|---|---|
| stall | PASS | +0.3568 | stall_speed 0.4104, launch_speed 0.3568, stall_speed_ms 5.896, clmax 0.9506 |
| trim | PASS | +0.6620 | deflection 0.9341, cl 0.662, pitch_control surface1 |
| static | PASS | +0.4580 | low 0.5417, high 0.458, static_margin_min 0.1313, static_margin_max 0.1313 |
| lateral | PASS | +0.8471 | cn_beta 0.8471, cl_beta 1.301, cn_beta_per_rad 0.04236, cl_beta_per_rad -0.06506 |
| stall_order | PASS | +0.4400 | foremost_first 0.44, peak_inboard 0.935, peak_span_frac 0.0455 |
| mass | PASS | +0.2406 | closure 0.2406, component_sum_kg 1.274, mtow_kg 1.677 |
| power | PASS | +0.1578 | power 0.1578, thrust_to_weight 0.9445, power_required_w 110.2 |
| energy | PASS | +0.1038 | energy 0.1038, electric_power_w 27.92, point P2 |
| structure | PASS | +0.0284 | stress 0.5136, deflection 0.02839 |
| efficiency | FAIL | -0.2998 | efficiency -0.2998, cruise_ld 7.761, baseline_ld 13.85 |
| fit | PASS | +0.0000 | boxes 0, spar 1.058, prop_clearance 1.219, shaft 0 |
| payload_view | PASS | +1.0000 | margin 1, view down, gap_m 0, tolerance_m 0.003 |

## Design notes
- coarseness 0.35: curved body nose and tail kept: straight edges would move the skin 4.7% of the body length, over the cap
- roots of [0, 2] moved forward so the tail upsweep keeps its angle
- tail upsweep dropped: a root chord sits on the rising tail cone
- body forced on: boxes do not fit surface0
- coarseness: body coarsening given up, the genes' body kept (a root chord of surface1 left the coarser body0)
- firewall of prop0 moved inside 0.032 m (2% of the host length): the body0 end is too slim for a motor plate
- coarseness 0.35: body0: 7 pairs of neighbouring sheets under 5 deg made coplanar by moving vertices up to 2.2 mm (0.2% of the body length, cap 3%)
- coarseness 0.35: body0 has 29 sheets (9 upper / 20 lower; budget 30 on the busier part), 15 face directions on its busier side (budget 8), 7 of 51 creases under 5 deg
- control body_panel_count overridden by the decoder: coarseness: body coarsening given up, the genes' body kept (a root chord of surface1 left the coarser body0)
- surface2 spar: fin, no load model, so the smallest catalogue tube that fits (6 mm) and no strength check
