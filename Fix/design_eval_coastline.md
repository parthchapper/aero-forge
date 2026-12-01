# Design evaluation: coastline-survey-45min (1.0, pick f04)

Review only; no engine code changed. Hand numbers use my own drag build-up (Cf mixed laminar/turbulent, FF 1.29, e 0.8, eta 0.525) and Helmbold slopes: expect about +/-20 %.

## 1. Summary
Brief: 0.2 kg camera (box 0.12x0.08x0.07, looking down), span <= 1.8 m, cruise 16 m/s, 45 min, hand launch, n 4.5, gust 10. Derived MTOW 2.055 kg, S_min 0.370 m2, battery 35.9 Wh. Pick f04 (three-surface: forward-swept canard + main wing with winglets + anhedral tail, smooth body). Search: 780 evaluated, 55 qualified.

| id | layout | S m2 | sum kg | mass margin | L/D | failed checks |
|---|---|---|---|---|---|---|
| f00 | conventional | 0.50 | 3.33 | -0.62 | 6.5 | lateral, mass, power, energy, eff |
| f01 | tandem | 0.81 | 4.44 | -1.16 | 6.4 | mass, energy, eff |
| f02 | conventional | 0.74 | 2.79 | -0.36 | 9.1 | static, mass, eff |
| f03 | canard | 0.67 | 3.75 | -0.83 | 4.5 | static, lateral, mass, power, energy, eff |
| **f04 (pick)** | three_surface | 0.81 | 2.69 | -0.31 | 9.1 | stall_order, mass, eff |
| f05 | conventional | 0.81 | 3.18 | -0.55 | 7.6 | lateral, mass, eff |
| f06 | joined | 0.81 | 2.97 | -0.44 | 12.0 | mass only |
| f07 | joined | 0.81 | 3.24 | -0.58 | 7.9 | static, mass, power, energy, eff |
| f08 | conventional | 0.81 | 3.31 | -0.61 | 7.5 | lateral, mass, energy, eff |
| f09 | free | 0.50 | 2.22 | -0.08 | 7.3 | stall_order, mass, power, energy, eff |

Every other check passes on f04 (stall, trim, static, lateral, power, energy, structure, fit, payload_view). Report banner: LOOKS-ONLY, NOT FLYABLE (mass, efficiency).

## 2. Mass failure (pick): 2.688 kg of components vs MTOW 2.055 kg (+31 %)
| group | g | % of sum | realistic? |
|---|---|---|---|
| Wing/tail skins (4 surfaces, 0.6 kg/m2 wetted) | 1156 | 43 | heavy: about 2x a foam/glass wing |
| Body shell (0.8 kg/m2) | 357 | 13 | ok for glass, heavy for foam |
| Spars, 16/14 mm CF on every surface | 411 | 15 | 73 g/m is real, but fixed size on canard, tail and fin is overkill |
| Payload (camera) | 200 | 7 | given |
| Battery 35.9 Wh at 180 Wh/kg | 200 | 7 | realistic (Li-ion pack) |
| Avionics (FC, GPS, radio; wiring lumped in) | 150 | 6 | realistic, no separate wiring item |
| Motor + ESC (308 W; 3000 / 15000 W/kg) | 123 | 5 | realistic to slightly heavy |
| Servos 4 x 20 g | 80 | 3 | realistic |
| Prop | 12 | 0.4 | ok |

Drivers: (a) S = 0.81 m2 is 2.2x S_min (0.37): the area gene (1-3x) is pinned at the span cap and skins scale with area; (b) the baseline that sets MTOW is the S_min design (1.70 kg raw x 1.2075 margin), so the pick is 58 % heavier than its own baseline. Quick sample: 40 random decodes under this brief have sum/MTOW median 1.33, and 1 of 40 closes. Structure constants are conservative, not wrong: 4 mm foam board is about 0.15-0.3 kg/m2 against the engine's 0.8 (4 mm x 200 kg/m3); realistic structure is about 1.0-1.3 kg, not 1.9.

## 3. Hand check of the pick (geometry only)
| quantity | hand | engine | gap |
|---|---|---|---|
| Lifting area (main 0.409 + canard 0.187 + tail 0.214) | 0.81 m2 | 0.81 | 0 |
| Wing loading at MTOW / at component sum | 2.54 / 3.32 kg/m2 | 2.54 | 0 |
| Stall speed, CLmax 1.24 (engine) / 1.0 | 5.7 (MTOW) / 6.6 (2.69 kg); 6.4-7.3 at CLmax 1.0 | 5.73 | 0 at MTOW; +14 % at real mass |
| Cruise L/D at 16 m/s | 7.5 (MTOW) to 9.1 (2.69 kg) | 9.05 | **+20 % vs hand at MTOW** (borderline) |
| Loiter (11.35 m/s) electric power | 42 W (MTOW) / 52 W (2.69 kg) | 34.8 W | **-17 % / -33 %** |
| Pack for 45 min at loiter (80 % usable, 1.15 margin) | 45-56 Wh | 35.9 Wh | **needs +26 to +55 %** |
| Electric power at the 16 m/s cruise | 82-89 W | not reported | 45 min at 16 m/s needs 66-96 Wh |
| Worst power point, P5 (4.5 g, 21 m/s) | 150-165 W shaft | 118 W | **-22 to -29 %** |

Engine weight is req.mtow x g everywhere (aero.py:96), so all of its flight numbers assume 2.055 kg, not the 2.69 kg the design weighs.

## 4. Would it fly?
- CG 1.041 m (1.04 with and without payload); main-wing MAC 0.237 m. Engine: NP 1.071 m, SM 12.5 %. Hand NP 1.03-1.06 m (canard in upwash or not), SM about -3 to +9 % MAC. NP agrees within 0.03 m, but 0.01 m of CG is 4 % MAC, so the margin is thin and the hand estimate does not confirm 12.5 %. Static is checked at the aft CG only.
- Volumes (vs main wing): canard 1.39, tail 0.88 (ample); vertical about 0.03 fin alone, 0.059 with winglets (low-normal).
- Hand launch: 11 m/s vs Vs 5.7-6.6 m/s gives 1.7-1.9x, fine. Static T/W 0.94 at MTOW, about 0.72 at 2.69 kg (limit 0.5). A 2.7 kg throw at 11 m/s is heavy for a hand.
- stall_order FAILS: peak cl/clmax at 84 % span (limit 70 %) and the canard does not stall first (-3 %). With 38 deg sweep, taper 0.91 and +1.1 deg twist at the tip, this means a tip stall and pitch-up at low speed.

## 5. Fix (minimal) and dry confirmation
- Brief change: `controls: {wing_area_scale: [1.0, 1.1], layout: conventional}`; keep span 1.8, mass and speed. Sample of 40 decodes: sum/MTOW median 1.04, 38 % close mass (was median 1.33, 2.5 %). With only `wing_area_scale: [1.0, 1.3]`: median 1.08, 15 % close.
- Cost: S about 0.41 m2 (Vs about 8 m/s, launch margin 1.4x), AR about 7.9. Batteries must grow for the real weight: raise endurance margin or accept about 35 min.
- Not brief-fixable: a 45 min survey flown at 16 m/s needs about 66-96 Wh (3 kg pack class).
- `/aero-forge:forge dry` on the revised brief: feasible, MTOW 2.055 kg, no warnings, 20 of 20 decoded. It also says feasible for the original brief, so dry cannot predict the mass failure (it checks only the baseline).

## 6. Buildability (panels.csv)
- 66 rows = 120 pieces, total cut area 1.99 m2, 10 sheets on 1200x800 mm stock: 7 of 10 flagged OVERSIZE (sheet 1 is 907x954, the others are 1223-1240 mm long strips).
- Wing panels only: surface0 36 pieces, surface1 36, surface2 12, surface3 36. The smooth body has no cut list, so it needs moulding or turning, not 4 mm sheet.
- Fragile: strips 4-40 mm wide and 1.2 m long (e.g. surface0-F014, 0.0005 m2, about 4 mm wide); 11 pieces under 20 cm2; creases 5-10 deg on surface1/2/3. A 1.2 m span needs a joined, lapped panel set.
- At the engine's own faceted density (0.8 kg/m2) the 1.99 m2 of sheet weighs 1.6 kg, not the 1.16 kg used for the wing skins.

## Verdict: flyable with changes (not as delivered)
As built the pick weighs about 2.7 kg against 2.055 kg, tip-stalls, and its battery is 26-55 % short for 45 min even at the best-endurance speed.

## Top 3 engine issues for 1.1
1. **Flight checks use baseline MTOW, not the design's mass.** aero.py:96 sets weight to req.mtow_kg x g. f04 fails mass by 31 % yet passes stall, power and energy at 2.055 kg; at 2.69 kg hand stall is +14 %, loiter power +21-49 %, T/W 0.72. Fix: evaluate at max(MTOW, component sum) or fail energy and stall with it.
2. **Mass is not a search driver.** The passable bar is static, trim, lateral, stall, structure, fit, payload_view; verify accepts up to 7 other failures at r 0.5. All 10 finalists fail mass (-8 % to -116 %), 6 sit at the 0.81 m2 area cap against a baseline sized at 0.37 m2; the controls-guide cue "long endurance -> wing_area_scale [1.5, 3]" guarantees this. Fix: put mass on the bar, or size the baseline at the mean of the area range, and make `plan` report the sample mass closure.
3. **Mass and buildability model disagree with themselves.** Faceted wing skins use 0.6 kg/m2 while the engine's panel spec is 0.8 kg/m2 (cut list 1.99 m2 = 1.6 kg vs 1.16 kg modelled); both are 3-5x real foam board; a fixed 16 mm spar on every surface; 7 of 10 sheets are oversize. Related: endurance is sized at the min-power loiter speed (11.35 m/s), not the brief's 16 m/s cruise (about 2x the energy), and static margin is checked at the aft CG only.
