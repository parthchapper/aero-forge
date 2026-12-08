# P2 user gate: mass breakdown of the P1 reference pick (f00)

Regenerated on p2-wip from `tests/fixtures/p1_ref/` (P1 brief, seed 7), tier 2, spars sized to the trimmed load. Compare each line with what real parts weigh; give corrected numbers to put in yaml.

## Mass breakdown (own mass by part)
| part | mass g | share | basis |
|---|---|---|---|
| skins | 415 | 31.3% | 5 mm foam board, 0.18 kg/m2 x wetted area |
| spars | 233 | 17.5% | carbon tube: surface0 16 mm, surface1 10 mm, surface2 6 mm |
| motors | 84 | 6.3% |  |
| ESC | 17 | 1.3% |  |
| propellers | 9 | 0.7% |  |
| battery | 161 | 12.1% |  |
| servos | 60 | 4.5% |  |
| payload | 200 | 15.0% |  |
| avionics | 150 | 11.3% |  |
| wiring | - | - | not in the mass model (assumed 0); weigh it and add a yaml row |
| **own mass** | **1329** | 100% | sum of the rows above |

- Baseline MTOW (search): 1677 g; own mass is -20.8% of it.

## Checks at own mass
| check | basis | result | margin | achieved |
|---|---|---|---|---|
| stall | own | PASS | +0.4274 | stall_speed 0.4751, launch_speed 0.4274, stall_speed_ms 5.249, clmax 0.9506 |
| trim | own | PASS | +0.7322 | deflection 0.8998, cl 0.7322, pitch_control surface1 |
| static | n/a | FAIL | -0.8852 | low 1.885, high -0.8852, static_margin_min 0.3327, static_margin_max 0.3328 |
| lateral | n/a | PASS | +0.8919 | cn_beta 0.8919, cl_beta 1.305, cn_beta_per_rad 0.0446, cl_beta_per_rad -0.06524 |
| stall_order | own | PASS | +0.5568 | foremost_first 0.5568, peak_inboard 0.935, peak_span_frac 0.0455 |
| mass | both (component sum vs baseline MTOW) | PASS | +0.2075 | closure 0.2075, component_sum_kg 1.329, mtow_kg 1.677 |
| power | own | PASS | +0.2553 | power 0.2553, thrust_to_weight 1.192, power_required_w 97.42, installed_power_w 251.6, installed_power_w_as_built 251.6, installed_power_w_scaled_to_own_mass 199.4 |
| energy | own | FAIL | -0.5749 | energy -0.5749, electric_power_w 72.49, point P3, energy_need_j 1.957e+05, battery_wh 28.89, energy_need_loiter_j 6.936e+04 |
| structure | own | PASS | +0.5656 | stress 0.7651, deflection 0.5656 |
| efficiency | own | FAIL | -0.4437 | efficiency -0.4437, cruise_ld 6.166, baseline_ld 13.85 |
| fit | n/a | PASS | +0.0000 | boxes 0, spar 0.5434, prop_clearance 1.219, shaft 0 |
| payload_view | n/a | PASS | +1.0000 | margin 1, view down, gap_m 0, tolerance_m 0.003 |

## Checks at baseline MTOW
| check | result | margin | achieved |
|---|---|---|---|
| stall | PASS | +0.3568 | stall_speed 0.4104, launch_speed 0.3568, stall_speed_ms 5.896, clmax 0.9506 |
| trim | PASS | +0.6620 | deflection 0.8678, cl 0.662, pitch_control surface1 |
| static | FAIL | -0.8852 | low 1.885, high -0.8852, static_margin_min 0.3327, static_margin_max 0.3328 |
| lateral | PASS | +0.8919 | cn_beta 0.8919, cl_beta 1.305, cn_beta_per_rad 0.0446, cl_beta_per_rad -0.06524 |
| stall_order | PASS | +0.5432 | foremost_first 0.5432, peak_inboard 0.935, peak_span_frac 0.0455 |
| mass | PASS | +0.2075 | closure 0.2075, component_sum_kg 1.329, mtow_kg 1.677 |
| power | PASS | +0.1511 | power 0.1511, thrust_to_weight 0.9445, power_required_w 111.1 |
| energy | PASS | +0.0971 | energy 0.09707, electric_power_w 28.09, point P2 |
| structure | PASS | +0.4919 | stress 0.7256, deflection 0.4919 |
| efficiency | FAIL | -0.3169 | efficiency -0.3169, cruise_ld 7.571, baseline_ld 13.85 |
| fit | PASS | +0.0000 | boxes 0, spar 0.5434, prop_clearance 1.219, shaft 0 |
| payload_view | PASS | +1.0000 | margin 1, view down, gap_m 0, tolerance_m 0.003 |

## Design notes
- coarseness 0.35: curved body nose and tail kept: straight edges would move the skin 4.7% of the body length, over the cap
- roots of [0, 2] moved forward so the tail upsweep keeps its angle
- tail upsweep dropped: a root chord sits on the rising tail cone
- body forced on: boxes do not fit surface0
- coarseness: body coarsening given up, the genes' body kept (a root chord of surface1 left the coarser body0)
- firewall of prop0 moved inside 0.035 m (2% of the host length): the body0 end is too slim for a motor plate
- coarseness 0.35: body0: 7 pairs of neighbouring sheets under 5 deg made coplanar by moving vertices up to 2.4 mm (0.2% of the body length, cap 3%)
- coarseness 0.35: body0 has 29 sheets (9 upper / 20 lower; budget 30 on the busier part), 15 face directions on its busier side (budget 8), 7 of 51 creases under 5 deg
- control body_panel_count overridden by the decoder: coarseness: body coarsening given up, the genes' body kept (a root chord of surface1 left the coarser body0)
