# P2 frozen-value diff (for one batch approval)

Branch p2-wip. Old = main 8e18b6d (`Fix/p2_frozen_before.json`). New = p2-wip tip. Made with `Fix/p2_frozen.py`. Nothing under `tests/fixtures/` has been changed yet.

## Summary

**Impact on the search's passable bar (read this first).**
- Under the baseline basis, 6 of the 10 p1_ref finalists now fail a passable-bar check (all 10 passed before):
  - static: f01 (−0.04), f04, f05, f08
  - lateral: f00, f06
  - **f01, the gate pick, no longer qualifies** (static −0.04, too stable).
- On 150 random genomes under the test brief (frozen p1_ref requirements, seed 7):
  - passable 11 → 4 of 150
  - mass closes 8 → 149 of 150
- Bar failures, main vs P2: lateral 98 → 98, static 82 → 88, structure 58 → 62, trim 42 → 48, fit 23 → 22, stall 5 → 5. Borderline designs tip over.
- The P1 search found 46 qualifying candidates at budget 700, and about a third as many should qualify now. Not measured with a search: test_search slow runs after the refreeze.
- No spar is undersized. All 80 failing wing structure checks in that sample sit at the largest tube that fits (1.0 behaviour).

- **Decoder output is unchanged.** All 41,001 frozen decode values (44 references x 2 requirement sets x 2 baselines, random20) and the 4 winners' decodes are identical. Mass and spar sizing act in `prepare` (balance), not in `decode`.
- **Requirements (derive) change.** Sample brief: MTOW 3.194 -> 1.615 kg (-49 %), battery 70.7 -> 39.6 Wh (-44 %), minimum lifting area 0.567 -> 0.293 m2, baseline cruise L/D 14.6 -> 11.7 (tier 1). The stub requirements are unchanged.
- **Checks change.** p1_ref: 220 of 492 values (both bases). References on the sample brief: 430 of 880 margins.
- **Mass closure now passes on all 10 p1_ref finalists**, under both bases (before: all 10 failed, by 8 % to 116 %). The P1 pick f01 goes from 2.406 kg to 1.310 kg (components at the frozen p1_ref requirements, baseline basis).
- **Standard tier:** 666 passed, 2 skipped, 5 failed. All 5 failures are listed under "Refreeze proposal" below.

## Pass/fail flips by cause

**1. A9: motor and ESC sized at own-mass power (basis "own" only). 5 flips.** f00 lateral and static P->F; f02 and f05 static P->F; f09 power P->F. The heavier drive sits at the motor mount, so it moves the CG.

**2. Sheet material, 0.18 kg/m2 for every skin (was 0.6 for wings, 0.8 for bodies). 69 flips.**
- Mass F->P: every p1_ref finalist (both bases) and 11 references.
- Static P->F (balance did not slide the boxes: battery and stack slides are 0 m on f01, f04, f05 and f08; the cause of the 0 m slide is not yet confirmed):
  - baseline: f05
  - own: f01, f04, f07, f08
  - The fixed masses (battery, payload, motor) now dominate a much lighter airframe, so the CG sits too far forward or aft.
- Lateral P->F: f00 and f06 (both bases), canard_biplane, twin_boom_fins_only, twin_boom_twin_engine. Balance slides the stack aft (0.41 m on f06), which shortens the fin's moment arm. f00's fin is already at its 3.0x cap.
- Power, energy and efficiency P->F on some references (joined_v, joined_wing, plank, swept_wing, tandem_flea, twin_boom, forward_swept_flying_wing). The sample baseline MTOW halves, so installed power (150 W/kg x MTOW) halves too.
- Efficiency P->F under "own" on f01, f04 and f08. The baseline L/D bar drops less than these designs' L/D does.
- 22 references gain passes: mass, efficiency, structure (bwb, flying_wing), lateral (delta, sailplane), trim (x_tail).

**3. Spar sizing (smallest stock tube from 6 mm that passes at the trimmed P5/P6 loads, SF 1.5). 8 flips.**
- Static P->F: baseline f01, f04, f08; own f00. Lighter tail spars move the CG forward, and balance does not correct it (0 m box slides). Own f08 static F->P.
- Structure:
  - F->P: flying_wing and flying_wing_fin.
  - P->F: flying_wing_winglets. It is back at its pre-P2 margin (-0.293, was -0.291). The derived MTOW dropped, so the decoder scaled the wing down and the largest tube that fits is now 10 mm, which fails deflection.
  - On net, no structure failure is new relative to main.
- prepare time per design: 0.314 s, was 0.313 s. Search speed is unchanged.

What limits the balance (checked in balance.py):
- Each box slides only as far as it still fits inside its host body, with the gap to the next box (`_reach` / `_fits`).
- On f01, f04 and f05 the body shift is also `capped`.
- Before P2 the same finalists slid 0 m too (outcome `clamped_in_band`). What changed is that the clamped CG no longer lands in the static band once the airframe is 3–4x lighter.
- P3 refine's box-position gene has the same fit limit, so it may not help. Its tier-2 tail-volume scale (0.8–1.3), wing area and span move the neutral point instead, and are the likelier repair. This is not guaranteed.

Structure failures on the 44 references now (plan test "structure still passes on all 44, or failures listed"):
- flying_wing_winglets −0.293 (was −0.291)
- sailplane −0.682 (was −0.698)
- None among the p1_ref finalists.
- Both failed on main too, and both are at their largest fitting tube.

## Refreeze proposal (one batch)

1. **Sample-brief requirements** (`test_baseline_0_3::test_derive_on_the_sample_brief...`, `test_baseline_step10::test_derive_on_the_sample_brief...`). `requirements_sample.json` in `baseline_0.3/` and `baseline_pre_step10/` is also the input of the reference-decode tests, whose outputs did not change.
   - Recommended: freeze the new derive output as `tests/fixtures/p2/requirements_sample.json` and point only the two derive tests at it. The 0.3 and pre-step-10 decode fixtures stay byte-identical.
   - Alternative: overwrite both `requirements_sample.json` files. That would also force regenerating `references_sample.json` (2 x 44 designs) for no decoder change.
2. **p1_ref check reports** (`test_mass_basis::test_baseline_checks_are_byte_identical...`). Rewrite `report` in `tests/fixtures/p1_ref/finalists.json` with the new tier-1 baseline reports. Genomes, `requirements.json` (MTOW 2.055 kg, the gate reference) and `verified.json` stay as they are.
3. **Two P1 tests whose premise no longer holds on p1_ref.** `test_own_mass_lowers_stall_power_and_energy_margins_on_the_pick` and `test_check_on_a_design_dir...reports_both_bases` assume own mass > baseline MTOW. The pick now weighs 1.31 kg against 2.055 kg. Proposal: assert the direction by sign. Own margins (stall, power, energy) and own installed power are lower when own mass > baseline, and higher when it is less. This keeps the plan's test and covers the new data. The heavy direction stays covered by a copy of the requirements with MTOW set to half the own mass.

After approval: one commit with the fixture and test changes, then the standard tier and the affected slow files one at a time (test_search slow, test_deliver, the 1,000-genome population tests).

## Gate: mass breakdown of the P1 reference pick f01 (regenerated)

At the frozen p1_ref requirements, basis "own" (report.md table):

- skins, shells and panels: 5 mm depron / foam board, 0.18 kg/m2 (assumed until a sheet is weighed)
- breakdown at mass basis 'own' (motors and ESCs sized at that basis):

| part | mass kg | share |
|---|---|---|
| wing and tail skins | 0.252 | 20.0 % |
| body shells | 0.129 | 10.2 % |
| spars | 0.145 | 11.5 % |
| motors | 0.063 | 5.0 % |
| ESCs | 0.013 | 1.0 % |
| propellers | 0.012 | 0.9 % |
| battery | 0.200 | 15.8 % |
| servos | 0.100 | 7.9 % |
| payload | 0.200 | 15.8 % |
| avionics | 0.150 | 11.9 % |
| wiring and connectors | not modelled | - |
| **total** | **1.263** | baseline MTOW 2.055 kg |

spars: surface0 12/10 mm, surface1 8/6 mm, surface2 6/4 mm


Line by line against 1.0 (same requirements, **baseline basis**, so motors and ESCs are sized at 150 W/kg x 2.055 kg = 308.3 W in both columns; at the own basis above, A9 sizes them at 189.4 W, giving motors 0.063 + ESCs 0.013 = 0.076 kg):

| part | 1.0 (main) kg | P2 kg |
|---|---|---|
| wing and tail skins | 0.841 | 0.252 |
| body shells | 0.569 | 0.129 |
| spars | 0.211 | 0.145 |
| motors + ESCs | 0.123 | 0.123 |
| propellers | 0.012 | 0.012 |
| battery | 0.200 | 0.200 |
| servos | 0.100 | 0.100 |
| payload | 0.200 | 0.200 |
| avionics | 0.150 | 0.150 |
| total | 2.406 | 1.310 |

For information: re-deriving the test brief with P2 gives MTOW 0.951 kg and battery 19.0 Wh, with the pick's own mass at 0.929 kg. Gates keep the frozen requirements.

## Every changed value, by cause

### Cause 1: A9 (before -> A9)
## baseline_0.3: 0 of 21789 values changed


### baseline_pre_step10: 0 of 19212 values changed


### p1_ref: 95 of 492 values changed

| value | old | new | % change |
|---|---|---|---|
| checks_own.f00.efficiency.margin | -0.1291603856680097 | -0.13284169147321537 | -2.9 |
| checks_own.f00.energy.margin | -0.6931964560998691 | -0.7036690861180253 | -1.5 |
| checks_own.f00.lateral.margin | 0.03502324392638843 | -0.7188115135167081 | -2152.4 |
| checks_own.f00.lateral.passed | True | False | -100.0 |
| checks_own.f00.mass.margin | -0.9421521001058121 | -1.0022894681976722 | -6.4 |
| checks_own.f00.power.margin | -0.23947595630724364 | -0.27816178808204395 | -16.2 |
| checks_own.f00.stall.margin | 0.05257121101270699 | 0.0380148025528621 | -27.7 |
| checks_own.f00.static.margin | 0.010698105996562547 | -0.6320847617392961 | -6008.4 |
| checks_own.f00.static.passed | True | False | -100.0 |
| checks_own.f00.structure.margin | 0.7852244487985415 | 0.7523042120371775 | -4.2 |
| checks_own.f00.trim.margin | 0.10237868979807194 | 0.07458447989259115 | -27.1 |
| checks_own.f01.efficiency.margin | 0.14469463919091177 | 0.15113079803960638 | +4.4 |
| checks_own.f01.energy.margin | -0.33085226182764393 | -0.3332889419350684 | -0.7 |
| checks_own.f01.lateral.margin | 0.4089691513415619 | 0.4089333732646949 | -0.0 |
| checks_own.f01.mass.margin | -0.17050444824570982 | -0.1813877108996913 | -6.4 |
| checks_own.f01.power.margin | 0.13538614304671684 | 0.13370913878143076 | -1.2 |
| checks_own.f01.stall.margin | 0.23125536690471418 | 0.22768977089095654 | -1.5 |
| checks_own.f01.static.margin | 0.17903288712743545 | 0.291466687552348 | +62.8 |
| checks_own.f01.structure.margin | 0.6227879621276056 | 0.6193410291592815 | -0.6 |
| checks_own.f01.trim.margin | 0.40903168908719467 | 0.4035369100135369 | -1.3 |
| checks_own.f02.efficiency.margin | -0.1356171379759949 | -0.1293071412079943 | +4.7 |
| checks_own.f02.energy.margin | -0.6567677153963752 | -0.6632818934665047 | -1.0 |
| checks_own.f02.lateral.margin | 5.310862336942887 | 4.840677720437012 | -8.9 |
| checks_own.f02.mass.margin | -0.7231514522696619 | -0.7693100556060233 | -6.4 |
| checks_own.f02.power.margin | -0.1564070470289115 | -0.17533075792012384 | -12.1 |
| checks_own.f02.stall.margin | 0.10598001463022412 | 0.0940849492593593 | -11.2 |
| checks_own.f02.static.margin | 0.2502265847161885 | -0.17456189784182316 | -169.8 |
| checks_own.f02.static.passed | True | False | -100.0 |
| checks_own.f02.structure.margin | 0.6908404162259433 | 0.6937235085686962 | +0.4 |
| checks_own.f02.trim.margin | 0.20072826575942598 | 0.1793179208415826 | -10.7 |
| checks_own.f03.efficiency.margin | -0.03530884394983936 | -0.05386345396768479 | -52.5 |
| checks_own.f03.energy.margin | -0.6292566228816585 | -0.6462838964355131 | -2.7 |
| checks_own.f03.lateral.margin | 4.354025755216302 | 3.981049680664728 | -8.6 |
| checks_own.f03.mass.margin | -0.7804112478693819 | -0.830224731775938 | -6.4 |
| checks_own.f03.power.margin | -0.07999266343042906 | -0.12670145373928893 | -58.4 |
| checks_own.f03.stall.margin | 0.015852487854128808 | 0.0021799090800959805 | -86.2 |
| checks_own.f03.static.margin | 0.35457342317610047 | 0.08984883136091978 | -74.7 |
| checks_own.f03.structure.margin | 0.7369187914849463 | 0.7436278106794607 | +0.9 |
| checks_own.f03.trim.margin | 0.03145367433709262 | 0.004355066156594684 | -86.2 |
| checks_own.f04.efficiency.margin | 0.0051796170632427375 | 0.012291544667274888 | +137.3 |
| checks_own.f04.energy.margin | -0.48641503374843215 | -0.49100972217567973 | -0.9 |
| checks_own.f04.lateral.margin | 0.24424088609890157 | 0.21901204432798374 | -10.3 |
| checks_own.f04.mass.margin | -0.33917337047740315 | -0.3608227345504288 | -6.4 |
| checks_own.f04.power.margin | 0.05960334787638415 | 0.053089211012370206 | -10.9 |
| checks_own.f04.stall.margin | 0.24380046386536705 | 0.23771252795447786 | -2.5 |
| checks_own.f04.static.margin | 0.2261084496352135 | 0.2975362682780768 | +31.6 |
| checks_own.f04.structure.margin | 0.33555060588057195 | 0.34467870497786923 | +2.7 |
| checks_own.f04.trim.margin | 0.42816226154976617 | 0.41891780996244743 | -2.2 |
| checks_own.f05.efficiency.margin | -0.12284479812301513 | -0.11956195319624027 | +2.7 |
| checks_own.f05.energy.margin | -0.5776148743689078 | -0.5839019327663173 | -1.1 |
| checks_own.f05.lateral.margin | 3.4335375308861575 | 3.350514048861919 | -2.4 |
| checks_own.f05.mass.margin | -0.4209318894200464 | -0.44779988236175144 | -6.4 |
| checks_own.f05.power.margin | -0.082159495578185 | -0.0949039550882002 | -15.5 |
| checks_own.f05.stall.margin | 0.06679343386844426 | 0.058011883968724316 | -13.1 |
| checks_own.f05.static.margin | 0.07348166932103291 | -0.15520994708661925 | -311.2 |
| checks_own.f05.static.passed | True | False | -100.0 |
| checks_own.f05.structure.margin | 0.10863477182994123 | 0.06154936670227837 | -43.3 |
| checks_own.f05.trim.margin | 0.12912550492895059 | 0.11265838925584806 | -12.8 |
| checks_own.f06.efficiency.margin | -0.18754361416750534 | -0.17436262935931926 | +7.0 |
| checks_own.f06.energy.margin | -0.653427194665606 | -0.6560712900853781 | -0.4 |
| checks_own.f06.lateral.margin | 0.4033758182116569 | 0.6635658196802008 | +64.5 |
| checks_own.f06.mass.margin | -0.6040245413007356 | -0.6425792992561018 | -6.4 |
| checks_own.f06.power.margin | -0.08385203994169355 | -0.0894049407107896 | -6.6 |
| checks_own.f06.stall.margin | 0.15951292708694306 | 0.14947182172427517 | -6.3 |
| checks_own.f06.static.margin | 0.43068189890496716 | 0.18148430088615475 | -57.9 |
| checks_own.f06.structure.margin | 0.6098023298596911 | 0.591669389846699 | -3.0 |
| checks_own.f06.trim.margin | 0.29358148026604186 | 0.27660181795897704 | -5.8 |
| checks_own.f07.efficiency.margin | -0.07029422955140334 | -0.05186390920800882 | +26.2 |
| checks_own.f07.energy.margin | -0.534359530704884 | -0.5331160224836606 | +0.2 |
| checks_own.f07.lateral.margin | 2.9889614059954606 | 3.139178142779154 | +5.0 |
| checks_own.f07.mass.margin | -0.3661558372734594 | -0.389527486461127 | -6.4 |
| checks_own.f07.power.margin | 0.05176948459008655 | 0.05719601315617123 | +10.5 |
| checks_own.f07.stall.margin | 0.02631121608575833 | 0.018017796112748643 | -31.5 |
| checks_own.f07.static.margin | 0.4097482544362653 | 0.02924583420169731 | -92.9 |
| checks_own.f07.structure.margin | 0.5025963244591178 | 0.5246377034490213 | +4.4 |
| checks_own.f07.trim.margin | 0.051930152079605274 | 0.035710951248737265 | -31.2 |
| checks_own.f08.efficiency.margin | 0.007881046458539922 | 0.01595523338709406 | +102.5 |
| checks_own.f08.energy.margin | -0.4364803117012292 | -0.43851961852389393 | -0.5 |
| checks_own.f08.lateral.margin | 0.9505682742991614 | 1.0709320789707655 | +12.7 |
| checks_own.f08.mass.margin | -0.22378638719337993 | -0.23807062467380852 | -6.4 |
| checks_own.f08.power.margin | 0.09487081451765103 | 0.0930473327874082 | -1.9 |
| checks_own.f08.stall.margin | 0.20439890446151762 | 0.19976918108745084 | -2.3 |
| checks_own.f08.static.margin | 0.3219209931898951 | 0.0631828270803388 | -80.4 |
| checks_own.f08.structure.margin | 0.7725488623167878 | 0.7681749593387264 | -0.6 |
| checks_own.f08.trim.margin | 0.3670188967779671 | 0.359630636462551 | -2.0 |
| checks_own.f09.efficiency.margin | -0.10023287319124902 | -0.09377624727520072 | +6.4 |
| checks_own.f09.energy.margin | -0.5612762498721813 | -0.566087559623103 | -0.9 |
| checks_own.f09.lateral.margin | 0.5956215304612386 | 0.5213764843723055 | -12.5 |
| checks_own.f09.mass.margin | -0.4032802422678557 | -0.4290215343275059 | -6.4 |
| checks_own.f09.power.margin | 0.005112700453303189 | -0.0033913421901773442 | -166.3 |
| checks_own.f09.power.passed | True | False | -100.0 |
| checks_own.f09.stall.margin | 0.04308057511006764 | 0.034343758264462725 | -20.3 |
| checks_own.f09.static.margin | 0.39649987516449553 | 0.23274937502989199 | -41.3 |
| checks_own.f09.structure.margin | 0.18968791113156105 | 0.19230834321798213 | +1.4 |
| checks_own.f09.trim.margin | 0.08430521426832141 | 0.06750802279719778 | -19.9 |

### reference_checks_sample: 0 of 880 values changed


### requirements: 0 of 84 values changed


### winners_decoded: 0 of 1073 values changed


### Cause 2: sheet material density (A9 -> density)
## baseline_0.3: 0 of 21789 values changed


### baseline_pre_step10: 0 of 19212 values changed


### p1_ref: 207 of 492 values changed

| value | old | new | % change |
|---|---|---|---|
| checks_baseline.f00.efficiency.margin | -0.43282100110403343 | -0.4346905087795826 | -0.4 |
| checks_baseline.f00.energy.margin | -0.21648031913643218 | -0.2663360614190353 | -23.0 |
| checks_baseline.f00.lateral.margin | 0.03502324392638843 | -0.4133288479984597 | -1280.2 |
| checks_baseline.f00.lateral.passed | True | False | -100.0 |
| checks_baseline.f00.mass.margin | -0.9421521001058121 | 0.018902806049353477 | +102.0 |
| checks_baseline.f00.mass.passed | False | True |  |
| checks_baseline.f00.power.margin | -0.09568728608353771 | -0.18260780547686856 | -90.8 |
| checks_baseline.f00.static.margin | 0.010698105996562547 | 0.3452636069563534 | +3127.3 |
| checks_baseline.f00.structure.margin | 0.8472215250491849 | 0.8819080101150272 | +4.1 |
| checks_baseline.f01.efficiency.margin | 0.05914235079516908 | 0.05336081538127063 | -9.8 |
| checks_baseline.f01.energy.margin | 0.15532877007139004 | 0.143497960319622 | -7.6 |
| checks_baseline.f01.lateral.margin | 0.4089691513415619 | 0.39570966873600355 | -3.2 |
| checks_baseline.f01.mass.margin | -0.17050444824570982 | 0.32991892413346446 | +293.5 |
| checks_baseline.f01.mass.passed | False | True |  |
| checks_baseline.f01.power.margin | 0.17632586608800702 | 0.16855103901022606 | -4.4 |
| checks_baseline.f01.static.margin | 0.17903288712743545 | 0.13707814387458808 | -23.4 |
| checks_baseline.f01.structure.margin | 0.6227879621276055 | 0.6236697401534903 | +0.1 |
| checks_baseline.f02.efficiency.margin | -0.39210590811740914 | -0.3930323209855675 | -0.2 |
| checks_baseline.f02.energy.margin | -0.1816272176494945 | -0.18202717479706507 | -0.2 |
| checks_baseline.f02.lateral.margin | 5.310862336942887 | 5.429733898489736 | +2.2 |
| checks_baseline.f02.mass.margin | -0.7231514522696619 | 0.14833400270368957 | +120.5 |
| checks_baseline.f02.mass.passed | False | True |  |
| checks_baseline.f02.power.margin | -0.0588405947834645 | -0.058366716806020964 | +0.8 |
| checks_baseline.f02.static.margin | 0.2502265847161885 | 0.3302501389113245 | +32.0 |
| checks_baseline.f02.structure.margin | 0.7534654791210483 | 0.7450189104900454 | -1.1 |
| checks_baseline.f03.efficiency.margin | -0.3524845139652883 | -0.3542616497978669 | -0.5 |
| checks_baseline.f03.energy.margin | -0.07683382673998221 | -0.0835388314496821 | -8.7 |
| checks_baseline.f03.lateral.margin | 4.354025755216302 | 4.42911311681792 | +1.7 |
| checks_baseline.f03.mass.margin | -0.7804112478693819 | 0.00210216598866391 | +100.3 |
| checks_baseline.f03.mass.passed | False | True |  |
| checks_baseline.f03.power.margin | 0.03193536132169461 | 0.028836405439111944 | -9.7 |
| checks_baseline.f03.static.margin | 0.35457342317610047 | 0.33579807538394046 | -5.3 |
| checks_baseline.f03.structure.margin | 0.8100482926436733 | 0.7948450990513019 | -1.9 |
| checks_baseline.f03.trim.margin | 0.4559985358315575 | 0.4006763899202788 | -12.1 |
| checks_baseline.f04.efficiency.margin | -0.15753013828136975 | -0.17317447612341147 | -9.9 |
| checks_baseline.f04.energy.margin | 0.0219298565558024 | 0.011397876275633516 | -48.0 |
| checks_baseline.f04.lateral.margin | 0.24424088609890157 | 0.24400828876485198 | -0.1 |
| checks_baseline.f04.mass.margin | -0.33917337047740315 | 0.2581721558559252 | +176.1 |
| checks_baseline.f04.mass.passed | False | True |  |
| checks_baseline.f04.power.margin | 0.12052137224581119 | 0.11615585047087706 | -3.6 |
| checks_baseline.f04.stall.margin | 0.34654151094688945 | 0.3465401940452199 | -0.0 |
| checks_baseline.f04.static.margin | 0.2261084496352135 | 0.20020499456115243 | -11.5 |
| checks_baseline.f04.structure.margin | 0.38583040395181173 | 0.3464438812836189 | -10.2 |
| checks_baseline.f04.trim.margin | 0.572992003084426 | 0.5729902820015412 | -0.0 |
| checks_baseline.f05.efficiency.margin | -0.29497938984160127 | -0.2999043378414466 | -1.7 |
| checks_baseline.f05.energy.margin | -0.08585643210366736 | -0.09944073762245244 | -15.8 |
| checks_baseline.f05.lateral.margin | 3.4335375308861575 | 3.281223412357903 | -4.4 |
| checks_baseline.f05.mass.margin | -0.4209318894200464 | 0.279961016529283 | +166.5 |
| checks_baseline.f05.mass.passed | False | True |  |
| checks_baseline.f05.power.margin | -0.015708050037895056 | -0.02708952111116635 | -72.5 |
| checks_baseline.f05.static.margin | 0.07348166932103291 | -0.37433641516048566 | -609.4 |
| checks_baseline.f05.static.passed | True | False | -100.0 |
| checks_baseline.f05.structure.margin | 0.32783835286284574 | 0.2817276153307162 | -14.1 |
| checks_baseline.f06.efficiency.margin | -0.42427892519478533 | -0.5834162080577234 | -37.5 |
| checks_baseline.f06.energy.margin | -0.1892969870625897 | -0.37504169041920443 | -98.1 |
| checks_baseline.f06.lateral.margin | 0.4033758182116569 | -0.8464040953528053 | -309.8 |
| checks_baseline.f06.lateral.passed | True | False | -100.0 |
| checks_baseline.f06.mass.margin | -0.6040245413007356 | 0.04982671129046307 | +108.2 |
| checks_baseline.f06.mass.passed | False | True |  |
| checks_baseline.f06.power.margin | -0.04868706950080997 | -0.325771526850886 | -569.1 |
| checks_baseline.f06.static.margin | 0.43068189890496716 | 0.33362556752389116 | -22.5 |
| checks_baseline.f06.structure.margin | 0.6416665302364051 | 0.6648971666243672 | +3.6 |
| checks_baseline.f07.efficiency.margin | -0.24828182130364462 | -0.2122420120647327 | +14.5 |
| checks_baseline.f07.energy.margin | 0.003928841444550594 | 0.04017618877933966 | +922.6 |
| checks_baseline.f07.lateral.margin | 2.9889614059954606 | 3.215717347561804 | +7.6 |
| checks_baseline.f07.mass.margin | -0.3661558372734594 | 0.29461717227146866 | +180.5 |
| checks_baseline.f07.mass.passed | False | True |  |
| checks_baseline.f07.power.margin | 0.09110562049308141 | 0.117172594319823 | +28.6 |
| checks_baseline.f07.static.margin | 0.4097482544362653 | 0.4148400780740742 | +1.2 |
| checks_baseline.f07.structure.margin | 0.6292784698775093 | 0.6322526957437006 | +0.5 |
| checks_baseline.f08.efficiency.margin | -0.10905518188427099 | -0.08836909509916593 | +19.0 |
| checks_baseline.f08.energy.margin | 0.06826323859099093 | 0.08517268865393005 | +24.8 |
| checks_baseline.f08.lateral.margin | 0.9505682742991614 | 1.0279483764947654 | +8.1 |
| checks_baseline.f08.mass.margin | -0.22378638719337993 | 0.310502640561561 | +238.7 |
| checks_baseline.f08.mass.passed | False | True |  |
| checks_baseline.f08.power.margin | 0.13714404247220152 | 0.14801993659945065 | +7.9 |
| checks_baseline.f08.static.margin | 0.3219209931898951 | 0.2825145737104991 | -12.2 |
| checks_baseline.f08.structure.margin | 0.7725488623167878 | 0.7722389931758817 | -0.0 |
| checks_baseline.f09.efficiency.margin | -0.2819401856857219 | -0.2921995256018357 | -3.6 |
| checks_baseline.f09.energy.margin | -0.04528870648837315 | -0.055516933507831066 | -22.6 |
| checks_baseline.f09.lateral.margin | 0.5956215304612386 | 0.5394385357908436 | -9.4 |
| checks_baseline.f09.mass.margin | -0.4032802422678557 | 0.27319872154390795 | +167.7 |
| checks_baseline.f09.mass.passed | False | True |  |
| checks_baseline.f09.power.margin | 0.0485600462549446 | 0.04096970893911524 | -15.6 |
| checks_baseline.f09.static.margin | 0.39649987516449553 | 0.376139035586188 | -5.1 |
| checks_baseline.f09.structure.margin | 0.3946503975938157 | 0.3554371398599121 | -9.9 |
| checks_own.f00.efficiency.margin | -0.13284169147321537 | -0.44360662839295595 | -233.9 |
| checks_own.f00.energy.margin | -0.7036690861180253 | -0.6114832244320326 | +13.1 |
| checks_own.f00.lateral.margin | -0.7188115135167081 | -0.38158916335944343 | +46.9 |
| checks_own.f00.mass.margin | -1.0022894681976722 | 0.020109368137610144 | +102.0 |
| checks_own.f00.mass.passed | False | True |  |
| checks_own.f00.power.margin | -0.27816178808204395 | -0.18654408269145897 | +32.9 |
| checks_own.f00.stall.margin | 0.0380148025528621 | 0.3270330119834852 | +760.3 |
| checks_own.f00.static.margin | -0.6320847617392961 | 0.31718213512132865 | +150.2 |
| checks_own.f00.static.passed | False | True |  |
| checks_own.f00.structure.margin | 0.7523042120371775 | 0.8835251098795294 | +17.4 |
| checks_own.f00.trim.margin | 0.07458447989259115 | 0.5471154330399802 | +633.6 |
| checks_own.f01.efficiency.margin | 0.15113079803960638 | -0.20647285524761863 | -236.6 |
| checks_own.f01.efficiency.passed | True | False | -100.0 |
| checks_own.f01.energy.margin | -0.3332889419350684 | -0.16341991628161506 | +51.0 |
| checks_own.f01.lateral.margin | 0.4089333732646949 | 0.39553270188447526 | -3.3 |
| checks_own.f01.mass.margin | -0.1813877108996913 | 0.3509775788653877 | +293.5 |
| checks_own.f01.mass.passed | False | True |  |
| checks_own.f01.power.margin | 0.13370913878143076 | 0.18645198102428173 | +39.4 |
| checks_own.f01.stall.margin | 0.22768977089095654 | 0.4275660109549511 | +87.8 |
| checks_own.f01.static.margin | 0.291466687552348 | -0.2897041895901688 | -199.4 |
| checks_own.f01.static.passed | True | False | -100.0 |
| checks_own.f01.structure.margin | 0.6193410291592815 | 0.7232350567562067 | +16.8 |
| checks_own.f01.trim.margin | 0.4035369100135369 | 0.672319328185973 | +66.6 |
| checks_own.f02.efficiency.margin | -0.1293071412079943 | -0.4709821803255764 | -264.2 |
| checks_own.f02.energy.margin | -0.6632818934665047 | -0.5702047646427744 | +14.0 |
| checks_own.f02.lateral.margin | 4.840677720437012 | 5.647560281918965 | +16.7 |
| checks_own.f02.mass.margin | -0.7693100556060233 | 0.1578021305358399 | +120.5 |
| checks_own.f02.mass.passed | False | True |  |
| checks_own.f02.power.margin | -0.17533075792012384 | -0.08755045605766111 | +50.1 |
| checks_own.f02.stall.margin | 0.0940849492593593 | 0.3749819330587631 | +298.6 |
| checks_own.f02.static.margin | -0.17456189784182316 | 0.1810438996604587 | +203.7 |
| checks_own.f02.static.passed | False | True |  |
| checks_own.f02.structure.margin | 0.6937235085686962 | 0.7679336959505016 | +10.7 |
| checks_own.f02.trim.margin | 0.1793179208415826 | 0.6093524159970396 | +239.8 |
| checks_own.f03.efficiency.margin | -0.05386345396768479 | -0.35539126338486654 | -559.8 |
| checks_own.f03.energy.margin | -0.6462838964355131 | -0.5579474075003369 | +13.7 |
| checks_own.f03.lateral.margin | 3.981049680664728 | 4.431052767085801 | +11.3 |
| checks_own.f03.mass.margin | -0.830224731775938 | 0.0022363467964508256 | +100.3 |
| checks_own.f03.mass.passed | False | True |  |
| checks_own.f03.power.margin | -0.12670145373928893 | 0.028772612328294183 | +122.7 |
| checks_own.f03.power.passed | False | True |  |
| checks_own.f03.stall.margin | 0.0021799090800959805 | 0.2632606375136557 | +11976.7 |
| checks_own.f03.static.margin | 0.08984883136091978 | 0.33433403894138936 | +272.1 |
| checks_own.f03.structure.margin | 0.7436278106794607 | 0.7947970739858585 | +6.9 |
| checks_own.f03.trim.margin | 0.004355066156594684 | 0.4018405397526576 | +9127.0 |
| checks_own.f04.efficiency.margin | 0.012291544667274888 | -0.3522111150402414 | -2965.5 |
| checks_own.f04.efficiency.passed | True | False | -100.0 |
| checks_own.f04.energy.margin | -0.49100972217567973 | -0.38892847516242646 | +20.8 |
| checks_own.f04.lateral.margin | 0.21901204432798374 | 0.28299607728620424 | +29.2 |
| checks_own.f04.mass.margin | -0.3608227345504288 | 0.2746512296339629 | +176.1 |
| checks_own.f04.mass.passed | False | True |  |
| checks_own.f04.power.margin | 0.053089211012370206 | 0.09830069424470182 | +85.2 |
| checks_own.f04.stall.margin | 0.23771252795447786 | 0.44346520873845596 | +86.6 |
| checks_own.f04.static.margin | 0.2975362682780768 | -0.05107443641079919 | -117.2 |
| checks_own.f04.static.passed | True | False | -100.0 |
| checks_own.f04.structure.margin | 0.34467870497786923 | 0.4506705865903878 | +30.8 |
| checks_own.f04.trim.margin | 0.41891780996244743 | 0.6902690261154696 | +64.8 |
| checks_own.f05.efficiency.margin | -0.11956195319624027 | -0.4642124276457513 | -288.3 |
| checks_own.f05.energy.margin | -0.5839019327663173 | -0.4778968222008188 | +18.2 |
| checks_own.f05.lateral.margin | 3.350514048861919 | 3.400113664664911 | +1.5 |
| checks_own.f05.mass.margin | -0.44779988236175144 | 0.29783086864817343 | +166.5 |
| checks_own.f05.mass.passed | False | True |  |
| checks_own.f05.power.margin | -0.0949039550882002 | -0.06668133054723668 | +29.7 |
| checks_own.f05.stall.margin | 0.058011883968724316 | 0.3439876401868037 | +493.0 |
| checks_own.f05.static.margin | -0.15520994708661925 | -0.047863273250895955 | +69.2 |
| checks_own.f05.structure.margin | 0.06154936670227837 | 0.3162055536036541 | +413.7 |
| checks_own.f05.trim.margin | 0.11265838925584806 | 0.5696477837723217 | +405.6 |
| checks_own.f06.efficiency.margin | -0.17436262935931926 | -0.602918550181777 | -245.8 |
| checks_own.f06.energy.margin | -0.6560712900853781 | -0.7130948605511761 | -8.7 |
| checks_own.f06.lateral.margin | 0.6635658196802008 | -0.8981497669488379 | -235.4 |
| checks_own.f06.lateral.passed | True | False | -100.0 |
| checks_own.f06.mass.margin | -0.6425792992561018 | 0.05300713967070532 | +108.2 |
| checks_own.f06.mass.passed | False | True |  |
| checks_own.f06.power.margin | -0.0894049407107896 | -0.35202624816099226 | -293.7 |
| checks_own.f06.stall.margin | 0.14947182172427517 | 0.35419874266549384 | +137.0 |
| checks_own.f06.static.margin | 0.18148430088615475 | 0.2877936663415242 | +58.6 |
| checks_own.f06.structure.margin | 0.591669389846699 | 0.6751845288274322 | +14.1 |
| checks_own.f06.trim.margin | 0.27660181795897704 | 0.582940736025171 | +110.8 |
| checks_own.f07.efficiency.margin | -0.05186390920800882 | -0.42498463561652494 | -719.4 |
| checks_own.f07.energy.margin | -0.5331160224836606 | -0.4269462866772777 | +19.9 |
| checks_own.f07.lateral.margin | 3.139178142779154 | 3.003104213987338 | -4.3 |
| checks_own.f07.mass.margin | -0.389527486461127 | 0.3134225236930517 | +180.5 |
| checks_own.f07.mass.passed | False | True |  |
| checks_own.f07.power.margin | 0.05719601315617123 | 0.045675356115257394 | -20.1 |
| checks_own.f07.stall.margin | 0.018017796112748643 | 0.3097366382175654 | +1619.1 |
| checks_own.f07.static.margin | 0.02924583420169731 | -0.11685957185694552 | -499.6 |
| checks_own.f07.static.passed | True | False | -100.0 |
| checks_own.f07.structure.margin | 0.5246377034490213 | 0.6253696830396016 | +19.2 |
| checks_own.f07.trim.margin | 0.035710951248737265 | 0.5235364913808119 | +1366.0 |
| checks_own.f08.efficiency.margin | 0.01595523338709406 | -0.32676767664328144 | -2148.0 |
| checks_own.f08.efficiency.passed | True | False | -100.0 |
| checks_own.f08.energy.margin | -0.43851961852389393 | -0.3121332232705976 | +28.8 |
| checks_own.f08.lateral.margin | 1.0709320789707655 | 0.7696372621535406 | -28.1 |
| checks_own.f08.mass.margin | -0.23807062467380852 | 0.3303219580442138 | +238.7 |
| checks_own.f08.mass.passed | False | True |  |
| checks_own.f08.power.margin | 0.0930473327874082 | 0.1344329754767041 | +44.5 |
| checks_own.f08.stall.margin | 0.19976918108745084 | 0.41146053107931524 | +106.0 |
| checks_own.f08.static.margin | 0.0631828270803388 | -0.16691328637123526 | -364.2 |
| checks_own.f08.static.passed | True | False | -100.0 |
| checks_own.f08.structure.margin | 0.7681749593387264 | 0.8168974467432348 | +6.3 |
| checks_own.f08.trim.margin | 0.359630636462551 | 0.6536212935225585 | +81.7 |
| checks_own.f09.efficiency.margin | -0.09377624727520072 | -0.4627891629035209 | -393.5 |
| checks_own.f09.energy.margin | -0.566087559623103 | -0.4818188283141084 | +14.9 |
| checks_own.f09.lateral.margin | 0.5213764843723055 | 0.6415185289889855 | +23.0 |
| checks_own.f09.mass.margin | -0.4290215343275059 | 0.290636937812668 | +167.7 |
| checks_own.f09.mass.passed | False | True |  |
| checks_own.f09.power.margin | -0.0033913421901773442 | -0.01949512080943168 | -474.8 |
| checks_own.f09.stall.margin | 0.034343758264462725 | 0.3196420710792651 | +830.7 |
| checks_own.f09.static.margin | 0.23274937502989199 | 0.3286924943515369 | +41.2 |
| checks_own.f09.structure.margin | 0.19230834321798213 | 0.33848457104683916 | +76.0 |
| checks_own.f09.trim.margin | 0.06750802279719778 | 0.5371130885546883 | +695.6 |
| pick_mass_items_kg.body0 | 0.5686547286730307 | 0.1289144032688468 | -77.3 |
| pick_mass_items_kg.surface0 | 0.5910652826959621 | 0.17731958480878862 | -70.0 |
| pick_mass_items_kg.surface1 | 0.18465965086672106 | 0.05539789526001632 | -70.0 |
| pick_mass_items_kg.surface2 | 0.06548907104940073 | 0.019646721314820217 | -70.0 |
| requirements_rederived.baseline_cruise_ld_tier1 | 13.707182889429683 | 11.066752119670499 | -19.3 |
| requirements_rederived.baseline_cruise_ld_tier2 | 14.67111094111297 | 11.63245207822618 | -20.7 |
| requirements_rederived.battery_wh | 35.944136362453165 | 19.489656575977957 | -45.8 |
| requirements_rederived.lifting_area_min_m2 | 0.3698317793271542 | 0.18177462815084108 | -50.8 |
| requirements_rederived.mtow_kg | 2.0554398243679013 | 0.9831134580411275 | -52.2 |
| requirements_rederived.ref_length_m | 0.973020737228922 | 0.6821605735207461 | -29.9 |

### reference_checks_sample: 431 of 880 values changed

| value | old | new | % change |
|---|---|---|---|
| biplane.efficiency.margin | -0.2878711185239608 | -0.23105991570902049 | +19.7 |
| biplane.energy.margin | -0.4520750654911163 | -0.4258808104777051 | +5.8 |
| biplane.lateral.margin | -0.20711893065175183 | -0.32131332068940927 | -55.1 |
| biplane.mass.margin | -0.09968293859714274 | 0.08658330838888388 | +186.9 |
| biplane.mass.passed | False | True |  |
| biplane.power.margin | -0.665434549118873 | -0.7069775778595564 | -6.2 |
| biplane.stall.margin | 0.04311363236797628 | 0.04374675154951146 | +1.5 |
| biplane.static.margin | 0.27149412132098916 | 0.3717303401281098 | +36.9 |
| biplane.structure.margin | 0.8085840921563345 | 0.8508592784346356 | +5.2 |
| biplane.trim.margin | 0.25193503222221514 | 0.25292461178749015 | +0.4 |
| box_wing.efficiency.margin | -0.24615340299333147 | -0.20934939425779292 | +15.0 |
| box_wing.energy.margin | -0.4463624495513108 | -0.42462956749118363 | +4.9 |
| box_wing.lateral.margin | -0.26355329593614296 | -0.6236508532623717 | -136.6 |
| box_wing.mass.margin | -0.02887579171660236 | 0.09893596773147337 | +442.6 |
| box_wing.mass.passed | False | True |  |
| box_wing.power.margin | -0.6509107209943612 | -0.7028395674905107 | -8.0 |
| box_wing.stall.margin | 0.04278492656517117 | 0.04347535699735016 | +1.6 |
| box_wing.static.margin | 0.24157324896869029 | 0.29865316145024 | +23.6 |
| box_wing.structure.margin | 0.8170735190704937 | 0.8119318802376888 | -0.6 |
| box_wing.trim.margin | 0.25142099933754497 | 0.2525004961835401 | +0.4 |
| bwb.efficiency.margin | 3.927830557189002 | 0.4268126583115681 | -89.1 |
| bwb.energy.margin | 1.65883062673816 | 0.4870812977859126 | -70.6 |
| bwb.lateral.margin | -1.2452547965749834 | -2.772241399839298 | -122.6 |
| bwb.mass.margin | 0.0825651861665604 | 0.17173195925240126 | +108.0 |
| bwb.power.margin | 0.6676367688090105 | 0.34067879893703823 | -49.0 |
| bwb.stall.margin | 0.0711120084634191 | 0.08382827134300962 | +17.9 |
| bwb.static.margin | 0.40460987292475303 | 0.3600053773047523 | -11.0 |
| bwb.structure.margin | -0.007156428246936981 | 0.007259982105466701 | +201.4 |
| bwb.structure.passed | False | True |  |
| bwb.trim.margin | -3.062047276900479 | -1.097536906685747 | +64.2 |
| canard.efficiency.margin | 0.24610274259777296 | 0.2528410716757974 | +2.7 |
| canard.energy.margin | 0.13646422882985962 | 0.13302978888541447 | -2.5 |
| canard.lateral.margin | 0.24989682678236833 | 0.3947305747304259 | +58.0 |
| canard.mass.margin | 0.1461843024370568 | 0.16656509825238272 | +13.9 |
| canard.power.margin | 0.22509488200267996 | 0.16296115864302516 | -27.6 |
| canard.stall.margin | 0.04665566692376415 | 0.045061057150354245 | -3.4 |
| canard.static.margin | 0.3884499094110445 | 0.12901597647089072 | -66.8 |
| canard.structure.margin | 0.8293979512556211 | 0.8479421436517248 | +2.2 |
| canard.trim.margin | 0.2574628942740415 | 0.2549768099911771 | -1.0 |
| canard_biplane.efficiency.margin | -0.16446887596995605 | -0.20941360543881482 | -27.3 |
| canard_biplane.energy.margin | -0.3713136418458908 | -0.372652037147458 | -0.4 |
| canard_biplane.lateral.margin | 0.1251757764031182 | -0.2161981033505211 | -272.7 |
| canard_biplane.lateral.passed | True | False | -100.0 |
| canard_biplane.mass.margin | 0.06356930061699505 | 0.09506458985631228 | +49.5 |
| canard_biplane.power.margin | -0.436647643583442 | -0.548835230382871 | -25.7 |
| canard_biplane.stall.margin | 0.04438929818518373 | 0.04337640991205547 | -2.3 |
| canard_biplane.static.margin | 0.32311433275976525 | 0.31165211037034085 | -3.5 |
| canard_biplane.structure.margin | 0.8362372522744094 | 0.8560267380295188 | +2.4 |
| canard_biplane.trim.margin | 0.25392825700734817 | 0.2523458389601735 | -0.6 |
| canard_delta.efficiency.margin | 0.007813638497314422 | 0.09733024763171227 | +1145.6 |
| canard_delta.energy.margin | -0.3656295563099728 | -0.3867753190776085 | -5.8 |
| canard_delta.lateral.margin | 0.032052503169019544 | 0.14807189614215574 | +362.0 |
| canard_delta.mass.margin | 0.12945208181106632 | 0.18910949372233848 | +46.1 |
| canard_delta.power.margin | -0.30306532177606993 | -0.35067816998299817 | -15.7 |
| canard_delta.stall.margin | 0.0663422171205348 | 0.08135021795604609 | +22.6 |
| canard_delta.static.margin | 0.4640457215372713 | 0.45928419114076496 | -1.0 |
| canard_delta.structure.margin | 0.5965412070108247 | 0.6502525914912827 | +9.0 |
| canard_delta.trim.margin | -1.0292054116063445 | -1.4143262003127186 | -37.4 |
| canard_pusher.efficiency.margin | 0.3026116784452048 | 0.27711263916046375 | -8.4 |
| canard_pusher.energy.margin | 0.15415923921780628 | 0.1361261305500288 | -11.7 |
| canard_pusher.lateral.margin | 1.4425651160749102 | 1.5226269690524419 | +5.5 |
| canard_pusher.mass.margin | 0.1707641927739933 | 0.17817800150476817 | +4.3 |
| canard_pusher.power.margin | 0.2391645277366092 | 0.16460208958588143 | -31.2 |
| canard_pusher.stall.margin | 0.04672202893748305 | 0.04593510109786178 | -1.7 |
| canard_pusher.static.margin | 0.38826984117643343 | 0.106724519698618 | -72.5 |
| canard_pusher.structure.margin | 0.774244919811325 | 0.8017349965290383 | +3.6 |
| canard_pusher.trim.margin | 0.25756626624749257 | 0.256340007093834 | -0.5 |
| conventional.energy.margin | 0.15057199799483686 | 0.1493424337492461 | -0.8 |
| conventional.lateral.margin | 0.18901060804739345 | 0.18872556008996866 | -0.2 |
| conventional.mass.margin | 0.17194333265480508 | 0.17208136986878364 | +0.1 |
| conventional.power.margin | 0.2284349848930265 | 0.1696197896333887 | -25.7 |
| conventional.stall.margin | 0.04763988594797346 | 0.04762940928337707 | -0.0 |
| conventional.static.margin | 0.24487742521512532 | 0.19912499256289312 | -18.7 |
| conventional.structure.margin | 0.5329002583067389 | 0.6808616401260859 | +27.8 |
| conventional.trim.margin | 0.2589952721918391 | 0.2589789689036523 | -0.0 |
| cruciform_tail.efficiency.margin | 0.1922785770597741 | 0.2155591495084677 | +12.1 |
| cruciform_tail.energy.margin | 0.1249609246895732 | 0.131213176127923 | +5.0 |
| cruciform_tail.lateral.margin | 0.7030564230546061 | 1.014525577792433 | +44.3 |
| cruciform_tail.mass.margin | 0.13797957321170418 | 0.15342841908690982 | +11.2 |
| cruciform_tail.power.margin | 0.21375792496184473 | 0.15953255856760273 | -25.4 |
| cruciform_tail.stall.margin | 0.04763988594797346 | 0.04762940928337707 | -0.0 |
| cruciform_tail.static.margin | 0.23784461257134798 | 0.20829237745816767 | -12.4 |
| cruciform_tail.structure.margin | 0.5275122468364303 | 0.6857789457474941 | +30.0 |
| cruciform_tail.trim.margin | 0.2589952721918391 | 0.2589789689036523 | -0.0 |
| delta.efficiency.margin | -6.035397743256498 | -2.8280527771315844 | +53.1 |
| delta.energy.margin | 2.5195964070012864 | 1.4891593904950162 | -40.9 |
| delta.lateral.margin | -0.3314123981275642 | 0.27781084396311473 | +183.8 |
| delta.lateral.passed | False | True |  |
| delta.mass.margin | 0.13893837025758723 | 0.20099778257230994 | +44.7 |
| delta.power.margin | 0.6004395797710573 | 0.46196137377205265 | -23.1 |
| delta.stall.margin | 0.06366357945942253 | 0.07969929741414089 | +25.2 |
| delta.static.margin | 0.4945977215005277 | 0.4890988453819418 | -1.1 |
| delta.structure.margin | 0.254765628016753 | 0.6785915043966788 | +166.4 |
| delta.trim.margin | -9.455616608520359 | -9.335617695115054 | +1.3 |
| flying_wing.efficiency.margin | -2931.2076286917463 | 0.4920695058301638 | +100.0 |
| flying_wing.efficiency.passed | False | True |  |
| flying_wing.energy.margin | 1.7742631876717403 | 0.5458104040550289 | -69.2 |
| flying_wing.lateral.margin | -0.9792053320755941 | -2.119389017233684 | -116.4 |
| flying_wing.mass.margin | 0.07203716023567033 | 0.1711327298074961 | +137.6 |
| flying_wing.power.margin | 0.6661976490453764 | 0.35905595185529876 | -46.1 |
| flying_wing.stall.margin | 0.07114496791019077 | 0.08380877199555137 | +17.8 |
| flying_wing.static.margin | 0.4497193121334321 | 0.42177187130096916 | -6.2 |
| flying_wing.structure.margin | -0.07544057814222127 | -0.0657418589869851 | +12.9 |
| flying_wing.trim.margin | -3.43050641512256 | -1.4001394425201232 | +59.2 |
| flying_wing_fin.efficiency.margin | 1.353425916832265 | 0.25637008540702566 | -81.1 |
| flying_wing_fin.energy.margin | 1.0159085485533421 | 0.37579689014582957 | -63.0 |
| flying_wing_fin.lateral.margin | -0.5471636729838673 | -1.4535292348283348 | -165.6 |
| flying_wing_fin.mass.margin | 0.008248822855813711 | 0.13071594446768997 | +1484.7 |
| flying_wing_fin.power.margin | 0.5511555649540134 | 0.28772742581471117 | -47.8 |
| flying_wing_fin.stall.margin | 0.07114496791019077 | 0.08380877199555137 | +17.8 |
| flying_wing_fin.static.margin | 0.44622195610148957 | 0.4128381916288091 | -7.5 |
| flying_wing_fin.structure.margin | 0.0589187447293952 | -0.024536908131545444 | -141.6 |
| flying_wing_fin.structure.passed | True | False | -100.0 |
| flying_wing_fin.trim.margin | -2.3644413449482498 | -1.0561525448556461 | +55.3 |
| flying_wing_winglets.efficiency.margin | -51.19903595757201 | 1.6654209985722406 | +103.3 |
| flying_wing_winglets.efficiency.passed | False | True |  |
| flying_wing_winglets.energy.margin | 4.492049878338702 | 1.2706906627989618 | -71.7 |
| flying_wing_winglets.lateral.margin | 1.1019723024272812 | 0.35880854054961114 | -67.4 |
| flying_wing_winglets.mass.margin | 0.1617949312986866 | 0.20241281656120574 | +25.1 |
| flying_wing_winglets.power.margin | 0.7846154164352779 | 0.5380408549134549 | -31.4 |
| flying_wing_winglets.stall.margin | 0.06997526637829714 | 0.08429958766700225 | +20.5 |
| flying_wing_winglets.static.margin | 0.45373466903413495 | 0.3981089806420738 | -12.3 |
| flying_wing_winglets.structure.margin | -0.29111282825927365 | 0.22897162578488192 | +178.7 |
| flying_wing_winglets.structure.passed | False | True |  |
| flying_wing_winglets.trim.margin | -3.972650801202826 | -2.3331396956281263 | +41.3 |
| forward_swept.efficiency.margin | 0.26023281295337497 | 0.2552021945456372 | -1.9 |
| forward_swept.energy.margin | 0.15364234576764138 | 0.15230156375158024 | -0.9 |
| forward_swept.lateral.margin | 0.2394818363163589 | 0.1763737554965479 | -26.4 |
| forward_swept.mass.margin | 0.1676526059548337 | 0.1674686114695757 | -0.1 |
| forward_swept.power.margin | 0.23060546771908183 | 0.17187894147926694 | -25.5 |
| forward_swept.stall.margin | 0.04763988594797346 | 0.04762940928337707 | -0.0 |
| forward_swept.static.margin | 0.18959753177589983 | 0.18562198405074243 | -2.1 |
| forward_swept.structure.margin | 0.4802992316649523 | 0.6337932395006175 | +32.0 |
| forward_swept.trim.margin | 0.2589952721918391 | 0.2589789689036523 | -0.0 |
| forward_swept_flying_wing.efficiency.margin | 0.11099341059664804 | -0.06857360162287264 | -161.8 |
| forward_swept_flying_wing.efficiency.passed | True | False | -100.0 |
| forward_swept_flying_wing.energy.margin | 0.265934025881455 | 0.09956797583320814 | -62.6 |
| forward_swept_flying_wing.lateral.margin | -1.4129046063702744 | -3.4960372574252863 | -147.4 |
| forward_swept_flying_wing.mass.margin | -0.15732002774073947 | 0.08730880491563238 | +155.5 |
| forward_swept_flying_wing.mass.passed | False | True |  |
| forward_swept_flying_wing.power.margin | 0.2933951187783419 | 0.11382265268584764 | -61.2 |
| forward_swept_flying_wing.stall.margin | 0.07114496791019077 | 0.08380877199555137 | +17.8 |
| forward_swept_flying_wing.static.margin | 0.4283722682886681 | 0.38635722000436074 | -9.8 |
| forward_swept_flying_wing.structure.margin | 0.3373271092408541 | 0.16637150116605962 | -50.7 |
| forward_swept_flying_wing.trim.margin | -0.2778469005184545 | -0.1990886396901902 | +28.3 |
| gull_wing.efficiency.margin | 0.25511563213294813 | 0.2490610892182447 | -2.4 |
| gull_wing.energy.margin | 0.15515473420195067 | 0.15146305860671386 | -2.4 |
| gull_wing.lateral.margin | 0.18684417517575222 | 0.17011431247149508 | -9.0 |
| gull_wing.mass.margin | 0.17314125021070537 | 0.17157136472868537 | -0.9 |
| gull_wing.power.margin | 0.23157226403052303 | 0.1711705835751779 | -26.1 |
| gull_wing.stall.margin | 0.04772392809141576 | 0.047706499828680554 | -0.0 |
| gull_wing.static.margin | 0.24762601746623633 | 0.2017679496413238 | -18.5 |
| gull_wing.structure.margin | 0.5313965435141507 | 0.6786036388625161 | +27.7 |
| gull_wing.trim.margin | 0.2591260480966968 | 0.25909892935576545 | -0.0 |
| high_wing.efficiency.margin | 0.25583900108705543 | 0.25511767128201635 | -0.3 |
| high_wing.energy.margin | 0.15398094502568455 | 0.15282489176984626 | -0.8 |
| high_wing.lateral.margin | 0.21322162526614888 | 0.1754170553954073 | -17.7 |
| high_wing.mass.margin | 0.17474179922708058 | 0.1732559869219159 | -0.9 |
| high_wing.power.margin | 0.23065073746906845 | 0.17189931170520437 | -25.5 |
| high_wing.stall.margin | 0.047634436682706234 | 0.04762434790129352 | -0.0 |
| high_wing.static.margin | 0.24501028463290234 | 0.19934647522730753 | -18.6 |
| high_wing.structure.margin | 0.5339673947726176 | 0.6811060465487838 | +27.6 |
| high_wing.trim.margin | 0.2589867923262531 | 0.2589710925568331 | -0.0 |
| inverted_gull.efficiency.margin | 0.24573429506574998 | 0.2557403805034857 | +4.1 |
| inverted_gull.energy.margin | 0.15721194022051405 | 0.15959290116940786 | +1.5 |
| inverted_gull.lateral.margin | 0.20886128257292416 | 0.16977054029173994 | -18.7 |
| inverted_gull.mass.margin | 0.1684756824868606 | 0.173941341464924 | +3.2 |
| inverted_gull.power.margin | 0.2330396526306436 | 0.17667396423668172 | -24.2 |
| inverted_gull.stall.margin | 0.04773939737166912 | 0.04772046082786345 | -0.0 |
| inverted_gull.static.margin | 0.23573954845360684 | 0.18145763771808504 | -23.0 |
| inverted_gull.structure.margin | 0.5264021424203644 | 0.677254701367416 | +28.7 |
| inverted_gull.trim.margin | 0.2591501182041897 | 0.2591206530017185 | -0.0 |
| inverted_v_tail.efficiency.margin | 0.26195993963781944 | 0.27674772708497253 | +5.6 |
| inverted_v_tail.energy.margin | 0.17531134791567005 | 0.17557462681991545 | +0.2 |
| inverted_v_tail.lateral.margin | -0.9938456988380776 | -1.0529685614128466 | -5.9 |
| inverted_v_tail.mass.margin | 0.18537335893699672 | 0.1799659782076963 | -2.9 |
| inverted_v_tail.power.margin | 0.24345441565960382 | 0.18541758333507552 | -23.8 |
| inverted_v_tail.stall.margin | 0.04873090517102341 | 0.04855511539012076 | -0.4 |
| inverted_v_tail.static.margin | 0.2084574987349872 | 0.08190327810159755 | -60.7 |
| inverted_v_tail.structure.margin | 0.5099250186340565 | 0.7972809279821805 | +56.4 |
| inverted_v_tail.trim.margin | 0.26069208269874145 | 0.2604188166255668 | -0.1 |
| joined_v.efficiency.margin | 0.13452720522280315 | 0.14183495699760074 | +5.4 |
| joined_v.energy.margin | -0.0999729897105493 | -0.09124380628486994 | +8.7 |
| joined_v.lateral.margin | -0.16588966864993768 | -0.11598534686909102 | +30.1 |
| joined_v.mass.margin | 0.14411908048216995 | 0.1659414825277351 | +15.1 |
| joined_v.power.margin | 5.698507750177413e-05 | -0.054438753924501135 | -95631.6 |
| joined_v.power.passed | True | False | -100.0 |
| joined_v.stall.margin | 0.04401169999787009 | 0.04448513484555425 | +1.1 |
| joined_v.static.margin | 0.4782096358597139 | 0.4405786799375066 | -7.9 |
| joined_v.structure.margin | 0.5076906579132593 | 0.6070835219995038 | +19.6 |
| joined_v.trim.margin | 0.25333853779333126 | 0.2540778941739226 | +0.3 |
| joined_wing.efficiency.margin | 0.1587543736961547 | 0.1639516084944506 | +3.3 |
| joined_wing.energy.margin | -0.09314743623056486 | -0.08356403220694733 | +10.3 |
| joined_wing.lateral.margin | 0.26449989393721907 | 0.0742921179727676 | -71.9 |
| joined_wing.mass.margin | 0.16699690083016921 | 0.16457286721247327 | -1.5 |
| joined_wing.power.margin | 0.00783323895053627 | -0.0461704450061515 | -689.4 |
| joined_wing.power.passed | True | False | -100.0 |
| joined_wing.stall.margin | 0.04401169999787009 | 0.04448513484555425 | +1.1 |
| joined_wing.static.margin | 0.4776181568795469 | 0.4403398328764231 | -7.8 |
| joined_wing.structure.margin | 0.5106696004394017 | 0.6105037992857577 | +19.5 |
| joined_wing.trim.margin | 0.25333853779333126 | 0.2540778941739226 | +0.3 |
| low_wing.efficiency.margin | 0.22430073090170924 | 0.24543871760923014 | +9.4 |
| low_wing.energy.margin | 0.13765264638742403 | 0.14480389571670574 | +5.2 |
| low_wing.lateral.margin | 0.19506870961281125 | 0.1869674141628553 | -4.2 |
| low_wing.mass.margin | 0.1577166168007942 | 0.17142542214917728 | +8.7 |
| low_wing.power.margin | 0.2198382605644943 | 0.16623692950222183 | -24.4 |
| low_wing.stall.margin | 0.0476720486790736 | 0.04765886301612244 | -0.0 |
| low_wing.static.margin | 0.23727532786658814 | 0.186293754373538 | -21.5 |
| low_wing.structure.margin | 0.5281126819841891 | 0.679875427211904 | +28.7 |
| low_wing.trim.margin | 0.25904532118699924 | 0.2590248029479211 | -0.0 |
| plank.efficiency.margin | -0.182123157302488 | -0.22683987079042275 | -24.6 |
| plank.energy.margin | -0.01704188137634337 | -0.07650715400289052 | -348.9 |
| plank.lateral.margin | -2.239812817969094 | -4.279105583368259 | -91.0 |
| plank.mass.margin | -0.26808454861021624 | 0.029497819419244526 | +111.0 |
| plank.mass.passed | False | True |  |
| plank.power.margin | 0.049097203889808365 | -0.09813362411244508 | -299.9 |
| plank.power.passed | True | False | -100.0 |
| plank.stall.margin | -0.026967506105013295 | -0.04151181826784429 | -53.9 |
| plank.static.margin | 0.3668207369447525 | 0.3421967045605901 | -6.7 |
| plank.structure.margin | 0.9021713014464162 | 0.915406296785197 | +1.5 |
| plank.trim.margin | 0.13834782794481149 | 0.11376889902647791 | -17.8 |
| pod_canard.efficiency.margin | -0.028104067648207554 | -0.020195624008247866 | +28.1 |
| pod_canard.energy.margin | -0.00684516685589381 | -0.0269600497124 | -293.9 |
| pod_canard.fit.margin | -0.48148148148148145 | -0.43209876543209874 | +10.3 |
| pod_canard.lateral.margin | -0.31677009596554484 | -0.1662981594428363 | +47.5 |
| pod_canard.mass.margin | -0.04557110261116196 | 0.11089511130882285 | +343.3 |
| pod_canard.mass.passed | False | True |  |
| pod_canard.power.margin | 0.11496017741565664 | 0.02272422956671655 | -80.2 |
| pod_canard.stall.margin | 0.04665566692376415 | 0.045061057150354245 | -3.4 |
| pod_canard.static.margin | 0.380086044019429 | 0.11424515237938969 | -69.9 |
| pod_canard.structure.margin | 0.8322991497467754 | 0.8507313075812759 | +2.2 |
| pod_canard.trim.margin | 0.2574628942740415 | 0.2549768099911771 | -1.0 |
| polyhedral.efficiency.margin | 0.2092802306727505 | 0.23466508966108166 | +12.1 |
| polyhedral.energy.margin | 0.13150853239199486 | 0.13990261893091213 | +6.4 |
| polyhedral.lateral.margin | 0.17658757757402782 | 0.1799343765690238 | +1.9 |
| polyhedral.mass.margin | 0.1400042119185857 | 0.1672246623340403 | +19.4 |
| polyhedral.power.margin | 0.21572334643432045 | 0.16294446594119014 | -24.5 |
| polyhedral.stall.margin | 0.04769930389711696 | 0.047684101522898974 | -0.0 |
| polyhedral.static.margin | 0.23404751603047488 | 0.18911252173134763 | -19.2 |
| polyhedral.structure.margin | 0.5277159510284865 | 0.6802172414096858 | +28.9 |
| polyhedral.trim.margin | 0.25908773219114734 | 0.2590640763952221 | -0.0 |
| prandtl_plane.efficiency.margin | 0.13395409353127258 | 0.1523006552593031 | +13.7 |
| prandtl_plane.energy.margin | -0.10941675295364196 | -0.09526596022822573 | +12.9 |
| prandtl_plane.lateral.margin | 0.49805596451139567 | 0.36078127207275074 | -27.6 |
| prandtl_plane.mass.margin | 0.15184346621722256 | 0.15878096017450577 | +4.6 |
| prandtl_plane.power.margin | -0.010170342730266095 | -0.06037197146350741 | -493.6 |
| prandtl_plane.stall.margin | 0.0444684878926572 | 0.04486468620906094 | +0.9 |
| prandtl_plane.static.margin | 0.46049919771527553 | 0.44635006341183403 | -3.1 |
| prandtl_plane.structure.margin | 0.5538363408084674 | 0.6463522749117084 | +16.7 |
| prandtl_plane.trim.margin | 0.2540519030799467 | 0.25467036956657235 | +0.2 |
| rounded_elliptic.efficiency.margin | 0.24804332165437137 | 0.2480157736372713 | -0.0 |
| rounded_elliptic.energy.margin | 0.14094475310070126 | 0.14247620908751454 | +1.1 |
| rounded_elliptic.lateral.margin | 0.3111525216737775 | 0.28422469458596017 | -8.7 |
| rounded_elliptic.mass.margin | 0.16323252277554923 | 0.15875581922413143 | -2.7 |
| rounded_elliptic.power.margin | 0.22211617910529963 | 0.1639325346387084 | -26.2 |
| rounded_elliptic.stall.margin | 0.046628385801348475 | 0.04675062321774106 | +0.3 |
| rounded_elliptic.static.margin | 0.2362397460460861 | 0.17680816277269812 | -25.2 |
| rounded_elliptic.structure.margin | 0.8012980565898744 | 0.879383265765994 | +9.7 |
| rounded_elliptic.trim.margin | 0.2574203964381188 | 0.2576108052812374 | +0.1 |
| sailplane.efficiency.margin | 0.22303204988724343 | 0.26185332840829595 | +17.4 |
| sailplane.energy.margin | 0.3681153850008112 | 0.3537998830869027 | -3.9 |
| sailplane.lateral.margin | -0.19361908754095297 | 0.19579478774776576 | +201.1 |
| sailplane.lateral.passed | False | True |  |
| sailplane.mass.margin | 0.10566724588259686 | 0.1764728335838026 | +67.0 |
| sailplane.power.margin | 0.36384887235002655 | 0.31986256590405093 | -12.1 |
| sailplane.stall.margin | 0.044629207679250917 | 0.04482540966829647 | +0.4 |
| sailplane.static.margin | 0.23682354394302585 | 0.29129648069979774 | +23.0 |
| sailplane.structure.margin | -0.7147481207599722 | -0.8036764085604733 | -12.4 |
| sailplane.trim.margin | 0.2543028179578628 | 0.25460907024890705 | +0.1 |
| swept_wing.efficiency.margin | 0.10331810522733444 | 0.16674978989810815 | +61.4 |
| swept_wing.energy.margin | -0.06167782119573156 | -0.0363609057518544 | +41.0 |
| swept_wing.lateral.margin | 0.10224573248184302 | 0.17191574702076987 | +68.1 |
| swept_wing.mass.margin | 0.12107442105969529 | 0.16512289163524355 | +36.4 |
| swept_wing.power.margin | 0.0484217618067296 | -0.0009378025840236408 | -101.9 |
| swept_wing.power.passed | True | False | -100.0 |
| swept_wing.stall.margin | 0.04960681685075324 | 0.05297636889874062 | +6.8 |
| swept_wing.static.margin | 0.37964875779269636 | 0.2982628006924693 | -21.4 |
| swept_wing.structure.margin | 0.487631959479425 | 0.6752111772509837 | +38.5 |
| swept_wing.trim.margin | 0.2620529390714398 | 0.2672763416142042 | +2.0 |
| t_tail.efficiency.margin | 0.23669090458182646 | 0.2464624431203866 | +4.1 |
| t_tail.energy.margin | 0.14508249485719737 | 0.14752115504411129 | +1.7 |
| t_tail.lateral.margin | 0.2360264740909831 | 0.2359432130691994 | -0.0 |
| t_tail.mass.margin | 0.16287335021001859 | 0.1711488892209939 | +5.1 |
| t_tail.power.margin | 0.22499553333839253 | 0.1685240217924725 | -25.1 |
| t_tail.stall.margin | 0.04763988594797346 | 0.04762940928337707 | -0.0 |
| t_tail.static.margin | 0.24357834635959008 | 0.2006962050660238 | -17.6 |
| t_tail.structure.margin | 0.5313281819504867 | 0.6807820086831423 | +28.1 |
| t_tail.trim.margin | 0.2589952721918391 | 0.2589789689036523 | -0.0 |
| tandem.efficiency.margin | -0.01750035195739351 | 0.039131094421067505 | +323.6 |
| tandem.efficiency.passed | False | True |  |
| tandem.energy.margin | -0.1935557458684861 | -0.1654308128884223 | +14.5 |
| tandem.lateral.margin | -0.5929336209003022 | -0.7495271873141094 | -26.4 |
| tandem.mass.margin | 0.07627033273626599 | 0.13155723218638493 | +72.5 |
| tandem.power.margin | -0.11566019467429806 | -0.15754604952020562 | -36.2 |
| tandem.stall.margin | 0.04659980611899638 | 0.04664478895269591 | +0.1 |
| tandem.static.margin | 0.16841159118913843 | 0.15478669750255328 | -8.1 |
| tandem.structure.margin | 0.7786735323010899 | 0.8438094866741167 | +8.4 |
| tandem.trim.margin | 0.2573758744343663 | 0.2574459489942405 | +0.0 |
| tandem_flea.efficiency.margin | 0.01582792483272457 | 0.08833904380122413 | +458.1 |
| tandem_flea.energy.margin | -0.0912578215032174 | -0.05955272454107451 | +34.7 |
| tandem_flea.lateral.margin | -0.33337371560479345 | -0.008617707887640987 | +97.4 |
| tandem_flea.mass.margin | 0.07168082286964884 | 0.16597720659176438 | +131.6 |
| tandem_flea.power.margin | 0.013459115180430888 | -0.023379824047472308 | -273.7 |
| tandem_flea.power.passed | True | False | -100.0 |
| tandem_flea.stall.margin | 0.045752001716148266 | 0.04589840826806579 | +0.3 |
| tandem_flea.static.margin | 0.20642392810583357 | 0.0861186860518621 | -58.3 |
| tandem_flea.structure.margin | 0.6816463080613586 | 0.7764436906112017 | +13.9 |
| tandem_flea.trim.margin | 0.2560545406627955 | 0.2562828044563638 | +0.1 |
| three_surface.efficiency.margin | 0.08815265167481444 | 0.13783877597313746 | +56.4 |
| three_surface.energy.margin | 0.0072172990885988695 | 0.022396065972114975 | +210.3 |
| three_surface.lateral.margin | 0.18349484227892532 | 0.1731338891156565 | -5.6 |
| three_surface.mass.margin | 0.10798210395472456 | 0.14737599213086364 | +36.5 |
| three_surface.power.margin | 0.12371928387363453 | 0.07840197756539619 | -36.6 |
| three_surface.stall.margin | 0.042891286512526765 | 0.04245548986215959 | -1.0 |
| three_surface.static.margin | 0.37731943987067007 | 0.20516855273943624 | -45.6 |
| three_surface.structure.margin | 0.6318069700298143 | 0.7484384703536863 | +18.5 |
| three_surface.trim.margin | 0.2515873452339492 | 0.25090564632751877 | -0.3 |
| triplane.efficiency.margin | -0.2562871068291211 | -0.2505714260668735 | +2.2 |
| triplane.energy.margin | -0.43578873342528934 | -0.4231381762025135 | +2.9 |
| triplane.lateral.margin | -0.7707185698391473 | -1.6576943522667371 | -115.1 |
| triplane.mass.margin | -0.012066881316550917 | 0.09708218783780256 | +904.5 |
| triplane.mass.passed | False | True |  |
| triplane.power.margin | -0.607973965799055 | -0.6891266928101657 | -13.3 |
| triplane.stall.margin | 0.04185527152988251 | 0.04173371508563002 | -0.3 |
| triplane.static.margin | 0.25348714369835984 | 0.28578749447865115 | +12.7 |
| triplane.structure.margin | 0.8351494612166893 | 0.879840578511983 | +5.4 |
| triplane.trim.margin | 0.24996624126219327 | 0.24977592091210093 | -0.1 |
| triple_tandem.efficiency.margin | -0.23437342722073704 | -0.19582659634685282 | +16.4 |
| triple_tandem.energy.margin | -0.3642343802625109 | -0.3478322791894139 | +4.5 |
| triple_tandem.lateral.margin | -0.6160264619296413 | -0.7055195649329469 | -14.5 |
| triple_tandem.mass.margin | -0.054435614402750784 | 0.09301956853447994 | +270.9 |
| triple_tandem.mass.passed | False | True |  |
| triple_tandem.power.margin | -0.4212043738760409 | -0.47824829929097146 | -13.5 |
| triple_tandem.stall.margin | 0.040368857465787306 | 0.03904286506285149 | -3.3 |
| triple_tandem.static.margin | 0.06619869612563106 | 0.137988011080906 | +108.4 |
| triple_tandem.structure.margin | 0.8117094774074866 | 0.8262197404003677 | +1.8 |
| triple_tandem.trim.margin | 0.2476373123190207 | 0.24555668693904156 | -0.8 |
| twin_boom.efficiency.margin | 0.11347992016402283 | -0.7203307064074189 | -734.8 |
| twin_boom.efficiency.passed | True | False | -100.0 |
| twin_boom.energy.margin | 0.12387846365043331 | -0.22859208985391163 | -284.5 |
| twin_boom.energy.passed | True | False | -100.0 |
| twin_boom.lateral.margin | 0.23351946343588145 | 0.26210757089434766 | +12.2 |
| twin_boom.mass.margin | 0.0412107544660241 | 0.1164041101425651 | +182.5 |
| twin_boom.power.margin | 0.20873323191415608 | -1.0451175606627279 | -600.7 |
| twin_boom.power.passed | True | False | -100.0 |
| twin_boom.stall.margin | 0.04722883528181059 | 0.04712030155476154 | -0.2 |
| twin_boom.static.margin | 0.485039355952758 | 0.31159409636408475 | -35.8 |
| twin_boom.structure.margin | 0.687515174911721 | 0.671446896243795 | -2.3 |
| twin_boom.trim.margin | -0.12760836168246048 | -4.7256058552500715 | -3603.2 |
| twin_boom_fins_only.efficiency.margin | -0.0023720574648836965 | 0.046967488601170615 | +2080.0 |
| twin_boom_fins_only.efficiency.passed | False | True |  |
| twin_boom_fins_only.energy.margin | 0.0650261040751478 | 0.07431166022419476 | +14.3 |
| twin_boom_fins_only.lateral.margin | 0.04770995059145269 | -0.37946265587237515 | -895.4 |
| twin_boom_fins_only.lateral.passed | True | False | -100.0 |
| twin_boom_fins_only.mass.margin | -0.0013570222825525988 | 0.11449719844551935 | +8537.4 |
| twin_boom_fins_only.mass.passed | False | True |  |
| twin_boom_fins_only.power.margin | 0.17003903208650573 | 0.11642448668923949 | -31.5 |
| twin_boom_fins_only.stall.margin | 0.04722883528181076 | 0.04712030155476154 | -0.2 |
| twin_boom_fins_only.static.margin | 0.25668874583422086 | 0.22943048251965623 | -10.6 |
| twin_boom_fins_only.structure.margin | 0.7477616755951937 | 0.7910899134823713 | +5.8 |
| twin_boom_fins_only.trim.margin | 0.25835548013198095 | 0.25818650350564637 | -0.1 |
| twin_boom_inverted_v.efficiency.margin | -0.7319261175700771 | 0.22455914616460265 | +130.7 |
| twin_boom_inverted_v.efficiency.passed | False | True |  |
| twin_boom_inverted_v.energy.margin | 0.22220757265493285 | 0.18033793918551366 | -18.8 |
| twin_boom_inverted_v.lateral.margin | -0.4083949233922689 | -3.046348881014258 | -645.9 |
| twin_boom_inverted_v.mass.margin | 0.0763138500343279 | 0.16044457074804422 | +110.2 |
| twin_boom_inverted_v.power.margin | -6.429191503444871 | 0.18880664783128212 | +102.9 |
| twin_boom_inverted_v.power.passed | False | True |  |
| twin_boom_inverted_v.stall.margin | 0.04865792751621647 | 0.04854486518536176 | -0.2 |
| twin_boom_inverted_v.static.margin | 0.12937200155669717 | 0.46750996875103307 | +261.4 |
| twin_boom_inverted_v.structure.margin | 0.6316716637992829 | 0.6967028699808291 | +10.3 |
| twin_boom_inverted_v.trim.margin | -11.33293768134938 | -0.6950906239315756 | +93.9 |
| twin_boom_twin_engine.efficiency.margin | 0.01881965049567525 | 0.03868782404990666 | +105.6 |
| twin_boom_twin_engine.energy.margin | -0.09774640834207944 | 0.07340209894589943 | +175.1 |
| twin_boom_twin_engine.energy.passed | False | True |  |
| twin_boom_twin_engine.lateral.margin | 0.10119577331825567 | -0.28579617077090125 | -382.4 |
| twin_boom_twin_engine.lateral.passed | True | False | -100.0 |
| twin_boom_twin_engine.mass.margin | 0.02576077461319535 | 0.11449719844551921 | +344.5 |
| twin_boom_twin_engine.power.margin | 0.06336148789874298 | 0.13704006190493156 | +116.3 |
| twin_boom_twin_engine.stall.margin | 0.04722883528181059 | 0.04712030155476154 | -0.2 |
| twin_boom_twin_engine.static.margin | 0.4212455844625396 | 0.23762691537402936 | -43.6 |
| twin_boom_twin_engine.structure.margin | 0.859256971690419 | 0.8664322887021871 | +0.8 |
| twin_boom_twin_engine.trim.margin | 0.20292857311959042 | 0.25818650350564637 | +27.2 |
| twin_engine.efficiency.margin | 0.09853602897678163 | 0.18951807651578417 | +92.3 |
| twin_engine.energy.margin | 0.08724044015520757 | 0.12191089644310536 | +39.7 |
| twin_engine.lateral.margin | 0.10767219314464013 | 0.19681681719570882 | +82.8 |
| twin_engine.mass.margin | 0.08062501932721845 | 0.1642014652107196 | +103.7 |
| twin_engine.power.margin | 0.18338056604013528 | 0.14915107076971565 | -18.7 |
| twin_engine.stall.margin | 0.04763988594797346 | 0.04762940928337707 | -0.0 |
| twin_engine.static.margin | 0.22222910212275224 | 0.17941360003824558 | -19.3 |
| twin_engine.structure.margin | 0.5174551631197637 | 0.676555622145072 | +30.7 |
| twin_engine.trim.margin | 0.2589952721918391 | 0.2589789689036523 | -0.0 |
| v_tail_pusher.efficiency.margin | 0.10459041530179611 | 0.10269107451548264 | -1.8 |
| v_tail_pusher.energy.margin | 0.11590267989121578 | 0.10082188992819956 | -13.0 |
| v_tail_pusher.lateral.margin | 1.575458415261073 | 1.6006820586793984 | +1.6 |
| v_tail_pusher.mass.margin | 0.10129594205531173 | 0.15532623990384836 | +53.3 |
| v_tail_pusher.power.margin | 0.200811467416165 | 0.12819487214677366 | -36.2 |
| v_tail_pusher.stall.margin | 0.04876278546647406 | 0.048585704640122594 | -0.4 |
| v_tail_pusher.static.margin | 0.24483898028024795 | 0.05303278208319388 | -78.3 |
| v_tail_pusher.structure.margin | 0.45819813483094507 | 0.7627452360712131 | +66.5 |
| v_tail_pusher.trim.margin | 0.2607416353647862 | 0.2604663713928658 | -0.1 |
| winglets.efficiency.margin | 0.06331286700347774 | 0.12068741774450484 | +90.6 |
| winglets.energy.margin | 0.05806349686216887 | 0.07577649744487239 | +30.5 |
| winglets.lateral.margin | -0.06438061757084884 | -0.08222728664349709 | -27.7 |
| winglets.mass.margin | 0.026959373808003315 | 0.10554101730187533 | +291.5 |
| winglets.power.margin | 0.1651540443939673 | 0.11527153583967262 | -30.2 |
| winglets.stall.margin | 0.048584520458610635 | 0.049523016882899284 | +1.9 |
| winglets.static.margin | 0.2334329277796649 | 0.15142564155096874 | -35.1 |
| winglets.structure.margin | 0.7174596488201729 | 0.7718018711227101 | +7.6 |
| winglets.trim.margin | 0.26046453046489204 | 0.2619227978469073 | +0.6 |
| x_tail.efficiency.margin | -0.18994095764991312 | 0.1948539998029467 | +202.6 |
| x_tail.efficiency.passed | False | True |  |
| x_tail.energy.margin | -1.953800110651382 | 0.1394008345041468 | +107.1 |
| x_tail.energy.passed | False | True |  |
| x_tail.lateral.margin | 0.062214428556052595 | 1.3188383447166576 | +2019.8 |
| x_tail.mass.margin | 0.14887025969242998 | 0.16370353431765028 | +10.0 |
| x_tail.power.margin | 0.11053923304139288 | 0.16366161702326965 | +48.1 |
| x_tail.stall.margin | 0.04637625066584212 | 0.04518659739037612 | -2.6 |
| x_tail.static.margin | 0.21793487898657665 | 0.3972755281592024 | +82.3 |
| x_tail.structure.margin | 0.46784090355579094 | 0.6545013831072826 | +39.9 |
| x_tail.trim.margin | -6.639778364087121 | 0.2551726848014971 | +103.8 |
| x_tail.trim.passed | False | True |  |
| y_tail.efficiency.margin | 0.054627143674049194 | 0.043267433696724505 | -20.8 |
| y_tail.energy.margin | 0.08951307086774508 | 0.06734923324205189 | -24.8 |
| y_tail.lateral.margin | 2.138188028333891 | 2.4521863528939347 | +14.7 |
| y_tail.mass.margin | 0.06278141496576299 | 0.12872028855746057 | +105.0 |
| y_tail.power.margin | 0.18437120165668325 | 0.10421695941412522 | -43.5 |
| y_tail.stall.margin | 0.04876278546647406 | 0.048585704640122594 | -0.4 |
| y_tail.static.margin | 0.2469825388064662 | 0.058974031230564765 | -76.1 |
| y_tail.structure.margin | 0.456008119501187 | 0.7600630493475569 | +66.7 |
| y_tail.trim.margin | 0.2607416353647862 | 0.2604663713928658 | -0.1 |

### requirements: 12 of 84 values changed

| value | old | new | % change |
|---|---|---|---|
| sample.baseline_cruise_ld_tier1 | 14.605582002132467 | 11.875405020343951 | -18.7 |
| sample.baseline_cruise_ld_tier2 | 15.262291278818413 | 12.298333308033964 | -19.4 |
| sample.battery_wh | 70.69962157089581 | 40.659733920358065 | -42.5 |
| sample.lifting_area_min_m2 | 0.5669229601914959 | 0.30300234652191915 | -46.6 |
| sample.mtow_kg | 3.193795445398973 | 1.6727298700922508 | -47.6 |
| sample.ref_length_m | 1.2047085863769005 | 0.8807303827483829 | -26.9 |
| winners_rederived.baseline_cruise_ld_tier1 | 14.605582002132467 | 11.875405020343951 | -18.7 |
| winners_rederived.baseline_cruise_ld_tier2 | 15.262291278818413 | 12.298333308033964 | -19.4 |
| winners_rederived.battery_wh | 70.69962157089581 | 40.659733920358065 | -42.5 |
| winners_rederived.lifting_area_min_m2 | 0.5669229601914959 | 0.30300234652191915 | -46.6 |
| winners_rederived.mtow_kg | 3.193795445398973 | 1.6727298700922508 | -47.6 |
| winners_rederived.ref_length_m | 1.2047085863769005 | 0.8807303827483829 | -26.9 |

### winners_decoded: 0 of 1073 values changed


### Cause 3: spar sizing (density -> final)
## baseline_0.3: 0 of 21789 values changed


### baseline_pre_step10: 0 of 19212 values changed


### p1_ref: 159 of 492 values changed

| value | old | new | % change |
|---|---|---|---|
| checks_baseline.f00.efficiency.margin | -0.4346905087795826 | -0.43435610602369157 | +0.1 |
| checks_baseline.f00.energy.margin | -0.2663360614190353 | -0.2667621882016481 | -0.2 |
| checks_baseline.f00.lateral.margin | -0.4133288479984597 | -0.458549088662054 | -10.9 |
| checks_baseline.f00.mass.margin | 0.018902806049353477 | 0.19112850098879233 | +911.1 |
| checks_baseline.f00.power.margin | -0.18260780547686856 | -0.1849242116553752 | -1.3 |
| checks_baseline.f00.static.margin | 0.3452636069563534 | 0.3463026184155996 | +0.3 |
| checks_baseline.f00.structure.margin | 0.8819080101150272 | 0.10886905167385189 | -87.7 |
| checks_baseline.f01.efficiency.margin | 0.05336081538127063 | 0.050473220762257014 | -5.4 |
| checks_baseline.f01.energy.margin | 0.143497960319622 | 0.13911234992647584 | -3.1 |
| checks_baseline.f01.lateral.margin | 0.39570966873600355 | 0.39981615584411084 | +1.0 |
| checks_baseline.f01.mass.margin | 0.32991892413346446 | 0.36242861044799435 | +9.9 |
| checks_baseline.f01.power.margin | 0.16855103901022606 | 0.1659358879371094 | -1.6 |
| checks_baseline.f01.static.margin | 0.13707814387458808 | -0.03613930427691166 | -126.4 |
| checks_baseline.f01.static.passed | True | False | -100.0 |
| checks_baseline.f01.structure.margin | 0.6236697401534903 | 0.06266392116065929 | -90.0 |
| checks_baseline.f02.efficiency.margin | -0.3930323209855675 | -0.3930644589486265 | -0.0 |
| checks_baseline.f02.energy.margin | -0.18202717479706507 | -0.1819468961135943 | +0.0 |
| checks_baseline.f02.lateral.margin | 5.429733898489736 | 5.440333926095795 | +0.2 |
| checks_baseline.f02.mass.margin | 0.14833400270368957 | 0.2307789531662751 | +55.6 |
| checks_baseline.f02.power.margin | -0.058366716806020964 | -0.058098510506561576 | +0.5 |
| checks_baseline.f02.static.margin | 0.3302501389113245 | 0.3495908290961134 | +5.9 |
| checks_baseline.f02.structure.margin | 0.7450189104900454 | 0.2004659752925046 | -73.1 |
| checks_baseline.f03.efficiency.margin | -0.3542616497978669 | -0.35631924880152915 | -0.6 |
| checks_baseline.f03.energy.margin | -0.0835388314496821 | -0.08579844164357793 | -2.7 |
| checks_baseline.f03.lateral.margin | 4.42911311681792 | 4.391948334245181 | -0.8 |
| checks_baseline.f03.mass.margin | 0.00210216598866391 | 0.1703510715485922 | +8003.6 |
| checks_baseline.f03.power.margin | 0.028836405439111944 | 0.027740895805270033 | -3.8 |
| checks_baseline.f03.static.margin | 0.33579807538394046 | 0.3361700990523415 | +0.1 |
| checks_baseline.f03.structure.margin | 0.7948450990513019 | 0.4131003830116659 | -48.0 |
| checks_baseline.f03.trim.margin | 0.4006763899202788 | 0.3872686555955939 | -3.3 |
| checks_baseline.f04.efficiency.margin | -0.17317447612341147 | -0.17086741737409356 | +1.3 |
| checks_baseline.f04.energy.margin | 0.011397876275633516 | 0.01598972654071887 | +40.3 |
| checks_baseline.f04.lateral.margin | 0.24400828876485198 | 0.33512770674673603 | +37.3 |
| checks_baseline.f04.mass.margin | 0.2581721558559252 | 0.29338931478913355 | +13.6 |
| checks_baseline.f04.power.margin | 0.11615585047087706 | 0.11945229855310364 | +2.8 |
| checks_baseline.f04.static.margin | 0.20020499456115243 | -0.3944631614013079 | -297.0 |
| checks_baseline.f04.static.passed | True | False | -100.0 |
| checks_baseline.f04.structure.margin | 0.3464438812836189 | 0.31707300129426336 | -8.5 |
| checks_baseline.f06.efficiency.margin | -0.5834162080577234 | -0.5836037980600308 | -0.0 |
| checks_baseline.f06.energy.margin | -0.37504169041920443 | -0.37529535750800735 | -0.1 |
| checks_baseline.f06.lateral.margin | -0.8464040953528053 | -0.8915766076941675 | -5.3 |
| checks_baseline.f06.mass.margin | 0.04982671129046307 | 0.11064634774001827 | +122.1 |
| checks_baseline.f06.power.margin | -0.325771526850886 | -0.32616420274870317 | -0.1 |
| checks_baseline.f06.static.margin | 0.33362556752389116 | 0.33579601882234794 | +0.7 |
| checks_baseline.f06.structure.margin | 0.6648971666243672 | 0.05218131551614916 | -92.2 |
| checks_baseline.f07.efficiency.margin | -0.2122420120647327 | -0.21228555306871225 | -0.0 |
| checks_baseline.f07.energy.margin | 0.04017618877933966 | 0.040124243875591624 | -0.1 |
| checks_baseline.f07.lateral.margin | 3.215717347561804 | 3.2146960505714754 | -0.0 |
| checks_baseline.f07.mass.margin | 0.29461717227146866 | 0.32095151490412827 | +8.9 |
| checks_baseline.f07.power.margin | 0.117172594319823 | 0.11715051791988461 | -0.0 |
| checks_baseline.f07.static.margin | 0.4148400780740742 | 0.41520617909484003 | +0.1 |
| checks_baseline.f07.structure.margin | 0.6322526957437006 | 0.3845775331984778 | -39.2 |
| checks_baseline.f08.efficiency.margin | -0.08836909509916593 | -0.08580013211531347 | +2.9 |
| checks_baseline.f08.energy.margin | 0.08517268865393005 | 0.08987472734159019 | +5.5 |
| checks_baseline.f08.lateral.margin | 1.0279483764947654 | 1.2522610130151581 | +21.8 |
| checks_baseline.f08.mass.margin | 0.310502640561561 | 0.359655774692082 | +15.8 |
| checks_baseline.f08.power.margin | 0.14801993659945065 | 0.1512015864928211 | +2.1 |
| checks_baseline.f08.static.margin | 0.2825145737104991 | -0.20536119543581177 | -172.7 |
| checks_baseline.f08.static.passed | True | False | -100.0 |
| checks_baseline.f08.structure.margin | 0.7722389931758817 | 0.264875502325435 | -65.7 |
| checks_baseline.f09.efficiency.margin | -0.2921995256018357 | -0.29055623653788565 | +0.6 |
| checks_baseline.f09.energy.margin | -0.055516933507831066 | -0.05180364780480837 | +6.7 |
| checks_baseline.f09.lateral.margin | 0.5394385357908436 | 0.6149469984405928 | +14.0 |
| checks_baseline.f09.mass.margin | 0.27319872154390795 | 0.28782595332655875 | +5.4 |
| checks_baseline.f09.power.margin | 0.04096970893911524 | 0.04403461818570076 | +7.5 |
| checks_baseline.f09.static.margin | 0.376139035586188 | 0.3867736100767686 | +2.8 |
| checks_baseline.f09.structure.margin | 0.3554371398599121 | 0.34267367168402685 | -3.6 |
| checks_own.f00.efficiency.margin | -0.44360662839295595 | -0.529757705373459 | -19.4 |
| checks_own.f00.energy.margin | -0.6114832244320326 | -0.5961243470785984 | +2.5 |
| checks_own.f00.lateral.margin | -0.38158916335944343 | -0.054339480619825485 | +85.8 |
| checks_own.f00.mass.margin | 0.020109368137610144 | 0.20332819254126835 | +911.1 |
| checks_own.f00.power.margin | -0.18654408269145897 | -0.2549495281680843 | -36.7 |
| checks_own.f00.stall.margin | 0.3270330119834852 | 0.39320124339595175 | +20.2 |
| checks_own.f00.static.margin | 0.31718213512132865 | -0.01199887971999732 | -103.8 |
| checks_own.f00.static.passed | True | False | -100.0 |
| checks_own.f00.structure.margin | 0.8835251098795294 | 0.10515971989640094 | -88.1 |
| checks_own.f00.trim.margin | 0.5471154330399802 | 0.6317952689837812 | +15.5 |
| checks_own.f01.efficiency.margin | -0.20647285524761863 | -0.24024166733476318 | -16.4 |
| checks_own.f01.energy.margin | -0.16341991628161506 | -0.15393625101268257 | +5.8 |
| checks_own.f01.lateral.margin | 0.39553270188447526 | 0.3997924510339353 | +1.1 |
| checks_own.f01.mass.margin | 0.3509775788653877 | 0.38556235154041946 | +9.9 |
| checks_own.f01.power.margin | 0.18645198102428173 | 0.1766466037293123 | -5.3 |
| checks_own.f01.stall.margin | 0.4275660109549511 | 0.44302657796160094 | +3.6 |
| checks_own.f01.static.margin | -0.2897041895901688 | -0.5440795861131841 | -87.8 |
| checks_own.f01.structure.margin | 0.7232350567562067 | 0.3425877532508265 | -52.6 |
| checks_own.f01.trim.margin | 0.672319328185973 | 0.6897806071428355 | +2.6 |
| checks_own.f02.efficiency.margin | -0.4709821803255764 | -0.517818846387576 | -9.9 |
| checks_own.f02.energy.margin | -0.5702047646427744 | -0.5627176947255614 | +1.3 |
| checks_own.f02.lateral.margin | 5.647560281918965 | 5.824695705662169 | +3.1 |
| checks_own.f02.mass.margin | 0.1578021305358399 | 0.24550952464497353 | +55.6 |
| checks_own.f02.power.margin | -0.08755045605766111 | -0.12175231274363764 | -39.1 |
| checks_own.f02.stall.margin | 0.3749819330587631 | 0.4084214984946859 | +8.9 |
| checks_own.f02.static.margin | 0.1810438996604587 | 0.0014879503753223442 | -99.2 |
| checks_own.f02.structure.margin | 0.7679336959505016 | 0.316315956427522 | -58.8 |
| checks_own.f02.trim.margin | 0.6093524159970396 | 0.6500348765567271 | +6.7 |
| checks_own.f03.efficiency.margin | -0.35539126338486654 | -0.453182296413454 | -27.5 |
| checks_own.f03.energy.margin | -0.5579474075003369 | -0.5430347397401477 | +2.7 |
| checks_own.f03.lateral.margin | 4.431052767085801 | 4.587564386605905 | +3.5 |
| checks_own.f03.mass.margin | 0.0022363467964508256 | 0.1812245442006299 | +8003.6 |
| checks_own.f03.power.margin | 0.028772612328294183 | 0.0036129496531353647 | -87.4 |
| checks_own.f03.stall.margin | 0.2632606375136557 | 0.33260577858357093 | +26.3 |
| checks_own.f03.static.margin | 0.33433403894138936 | 0.1881031032479289 | -43.7 |
| checks_own.f03.structure.margin | 0.7947970739858585 | 0.4530160775195621 | -43.0 |
| checks_own.f03.trim.margin | 0.4018405397526576 | 0.4849088087087992 | +20.7 |
| checks_own.f04.efficiency.margin | -0.3522111150402414 | -0.3786265866854773 | -7.5 |
| checks_own.f04.energy.margin | -0.38892847516242646 | -0.3819222958932738 | +1.8 |
| checks_own.f04.lateral.margin | 0.28299607728620424 | 0.38513382175086014 | +36.1 |
| checks_own.f04.mass.margin | 0.2746512296339629 | 0.31211629232886545 | +13.6 |
| checks_own.f04.power.margin | 0.09830069424470182 | 0.09038929284562437 | -8.0 |
| checks_own.f04.stall.margin | 0.44346520873845596 | 0.45802857268266856 | +3.3 |
| checks_own.f04.static.margin | -0.05107443641079919 | -0.7169911208850979 | -1303.8 |
| checks_own.f04.structure.margin | 0.4506705865903878 | 0.44230639308697034 | -1.9 |
| checks_own.f04.trim.margin | 0.6902690261154696 | 0.7062669719716145 | +2.3 |
| checks_own.f06.efficiency.margin | -0.602918550181777 | -0.6274223821317577 | -4.1 |
| checks_own.f06.energy.margin | -0.7130948605511761 | -0.7110582574686025 | +0.3 |
| checks_own.f06.lateral.margin | -0.8981497669488379 | -1.0025999520775086 | -11.6 |
| checks_own.f06.mass.margin | 0.05300713967070532 | 0.11770888057448749 | +122.1 |
| checks_own.f06.power.margin | -0.35202624816099226 | -0.3925504186058158 | -11.5 |
| checks_own.f06.stall.margin | 0.35419874266549384 | 0.37665068320357703 | +6.3 |
| checks_own.f06.static.margin | 0.2877936663415242 | 0.23367989451007484 | -18.8 |
| checks_own.f06.structure.margin | 0.6751845288274322 | 0.09399947431330051 | -86.1 |
| checks_own.f06.trim.margin | 0.582940736025171 | 0.6114356292494328 | +4.9 |
| checks_own.f07.efficiency.margin | -0.42498463561652494 | -0.4460746455183309 | -5.0 |
| checks_own.f07.energy.margin | -0.4269462866772777 | -0.42448073400108377 | +0.6 |
| checks_own.f07.lateral.margin | 3.003104213987338 | 2.971480036694113 | -1.1 |
| checks_own.f07.mass.margin | 0.3134225236930517 | 0.34143778181290235 | +8.9 |
| checks_own.f07.power.margin | 0.045675356115257394 | 0.029521609108929037 | -35.4 |
| checks_own.f07.stall.margin | 0.3097366382175654 | 0.3239661347394023 | +4.6 |
| checks_own.f07.static.margin | -0.11685957185694552 | -0.19512057796875326 | -67.0 |
| checks_own.f07.structure.margin | 0.6253696830396016 | 0.3754357948457794 | -40.0 |
| checks_own.f07.trim.margin | 0.5235364913808119 | 0.5429782130208162 | +3.7 |
| checks_own.f08.efficiency.margin | -0.32676767664328144 | -0.3700066732033689 | -13.2 |
| checks_own.f08.energy.margin | -0.3121332232705976 | -0.3017940117234839 | +3.3 |
| checks_own.f08.lateral.margin | 0.7696372621535406 | 0.9328775166110861 | +21.2 |
| checks_own.f08.mass.margin | 0.3303219580442138 | 0.3826125262681723 | +15.8 |
| checks_own.f08.power.margin | 0.1344329754767041 | 0.11889374561068734 | -11.6 |
| checks_own.f08.stall.margin | 0.41146053107931524 | 0.4349049925724752 | +5.7 |
| checks_own.f08.static.margin | -0.16691328637123526 | 0.18908671268132973 | +213.3 |
| checks_own.f08.static.passed | False | True |  |
| checks_own.f08.structure.margin | 0.8168974467432348 | 0.4436621779076809 | -45.7 |
| checks_own.f08.trim.margin | 0.6536212935225585 | 0.6806676325804859 | +4.1 |
| checks_own.f09.efficiency.margin | -0.4627891629035209 | -0.47194525289111877 | -2.0 |
| checks_own.f09.energy.margin | -0.4818188283141084 | -0.47922667994296025 | +0.5 |
| checks_own.f09.lateral.margin | 0.6415185289889855 | 0.7276235782363635 | +13.4 |
| checks_own.f09.mass.margin | 0.290636937812668 | 0.3061978226878284 | +5.4 |
| checks_own.f09.power.margin | -0.01949512080943168 | -0.02395621081028441 | -22.9 |
| checks_own.f09.stall.margin | 0.3196420710792651 | 0.3271457583402494 | +2.3 |
| checks_own.f09.static.margin | 0.3286924943515369 | 0.13821650927257675 | -57.9 |
| checks_own.f09.structure.margin | 0.33848457104683916 | 0.32412965723341597 | -4.2 |
| checks_own.f09.trim.margin | 0.5371130885546883 | 0.5472671694804822 | +1.9 |
| pick_mass_items_kg.surface0_spar | 0.144876618899273 | 0.10624285385946693 | -26.7 |
| pick_mass_items_kg.surface1_spar | 0.05080917235147416 | 0.03233310967821083 | -36.4 |
| pick_mass_items_kg.surface2_spar | 0.01578179885022546 | 0.0060699226347020975 | -61.5 |
| requirements_rederived.baseline_cruise_ld_tier1 | 11.066752119670499 | 10.921683211717585 | -1.3 |
| requirements_rederived.baseline_cruise_ld_tier2 | 11.63245207822618 | 11.470809073498156 | -1.4 |
| requirements_rederived.battery_wh | 19.489656575977957 | 19.018043171206124 | -2.4 |
| requirements_rederived.lifting_area_min_m2 | 0.18177462815084108 | 0.17620439120027806 | -3.1 |
| requirements_rederived.mtow_kg | 0.9831134580411275 | 0.9512902226666446 | -3.2 |
| requirements_rederived.ref_length_m | 0.6821605735207461 | 0.6716273084625967 | -1.5 |

### reference_checks_sample: 399 of 880 values changed

| value | old | new | % change |
|---|---|---|---|
| biplane.efficiency.margin | -0.23105991570902049 | -0.23234891118900214 | -0.6 |
| biplane.energy.margin | -0.4258808104777051 | -0.42523280111503403 | +0.2 |
| biplane.lateral.margin | -0.32131332068940927 | -0.38507522699105984 | -19.8 |
| biplane.mass.margin | 0.08658330838888388 | 0.10036080822310454 | +15.9 |
| biplane.power.margin | -0.7069775778595564 | -0.7153762945898223 | -1.2 |
| biplane.stall.margin | 0.04374675154951146 | 0.04336423292013061 | -0.9 |
| biplane.static.margin | 0.3717303401281098 | 0.3561341767068624 | -4.2 |
| biplane.structure.margin | 0.8508592784346356 | 0.26128838462015724 | -69.3 |
| biplane.trim.margin | 0.25292461178749015 | 0.2523268048558086 | -0.2 |
| box_wing.efficiency.margin | -0.20934939425779292 | -0.21116416909854507 | -0.9 |
| box_wing.energy.margin | -0.42462956749118363 | -0.4240006643618128 | +0.1 |
| box_wing.lateral.margin | -0.6236508532623717 | -0.62817467645251 | -0.7 |
| box_wing.mass.margin | 0.09893596773147337 | 0.11310677561456316 | +14.3 |
| box_wing.power.margin | -0.7028395674905107 | -0.711455932999493 | -1.2 |
| box_wing.stall.margin | 0.04347535699735016 | 0.04307553575239725 | -0.9 |
| box_wing.static.margin | 0.29865316145024 | 0.26875630410029655 | -10.0 |
| box_wing.structure.margin | 0.8119318802376888 | 0.03841611962994553 | -95.3 |
| box_wing.trim.margin | 0.2525004961835401 | 0.2518754654611425 | -0.2 |
| bwb.efficiency.margin | 0.4268126583115681 | 0.3919701775055826 | -8.2 |
| bwb.energy.margin | 0.4870812977859126 | 0.4637185844775446 | -4.8 |
| bwb.lateral.margin | -2.772241399839298 | -2.925455689416763 | -5.5 |
| bwb.mass.margin | 0.17173195925240126 | 0.15695767587035753 | -8.6 |
| bwb.power.margin | 0.34067879893703823 | 0.325167540581845 | -4.6 |
| bwb.stall.margin | 0.08382827134300962 | 0.08385332197075987 | +0.0 |
| bwb.static.margin | 0.3600053773047523 | 0.35869786226293865 | -0.4 |
| bwb.structure.margin | 0.007259982105466701 | 0.082388967345425 | +1034.8 |
| bwb.trim.margin | -1.097536906685747 | -1.0176105751172284 | +7.3 |
| canard.efficiency.margin | 0.2528410716757974 | 0.2517796198471124 | -0.4 |
| canard.energy.margin | 0.13302978888541447 | 0.13267998438991263 | -0.3 |
| canard.lateral.margin | 0.3947305747304259 | 0.3919000241617228 | -0.7 |
| canard.mass.margin | 0.16656509825238272 | 0.1790720085237849 | +7.5 |
| canard.power.margin | 0.16296115864302516 | 0.15734025746844232 | -3.4 |
| canard.stall.margin | 0.045061057150354245 | 0.04501546032006345 | -0.1 |
| canard.static.margin | 0.12901597647089072 | 0.10709725827250825 | -17.0 |
| canard.structure.margin | 0.8479421436517248 | 0.10362509094509012 | -87.8 |
| canard.trim.margin | 0.2549768099911771 | 0.2549056609250813 | -0.0 |
| canard_biplane.efficiency.margin | -0.20941360543881482 | -0.21138684256343546 | -0.9 |
| canard_biplane.energy.margin | -0.372652037147458 | -0.3723920223506536 | +0.1 |
| canard_biplane.lateral.margin | -0.2161981033505211 | -0.2839186681619408 | -31.3 |
| canard_biplane.mass.margin | 0.09506458985631228 | 0.10496833858550597 | +10.4 |
| canard_biplane.power.margin | -0.548835230382871 | -0.5580281592557552 | -1.7 |
| canard_biplane.stall.margin | 0.04337640991205547 | 0.04317552183032592 | -0.5 |
| canard_biplane.static.margin | 0.31165211037034085 | 0.31849179395420585 | +2.2 |
| canard_biplane.structure.margin | 0.8560267380295188 | 0.22299231291448635 | -74.0 |
| canard_biplane.trim.margin | 0.2523458389601735 | 0.25203179573147966 | -0.1 |
| canard_delta.efficiency.margin | 0.09733024763171227 | 0.09863492290834394 | +1.3 |
| canard_delta.energy.margin | -0.3867753190776085 | -0.3859648726892895 | +0.2 |
| canard_delta.lateral.margin | 0.14807189614215574 | 0.15657727292755697 | +5.7 |
| canard_delta.mass.margin | 0.18910949372233848 | 0.18623993923529447 | -1.5 |
| canard_delta.power.margin | -0.35067816998299817 | -0.3568021994922285 | -1.7 |
| canard_delta.stall.margin | 0.08135021795604609 | 0.08204939861034335 | +0.9 |
| canard_delta.static.margin | 0.45928419114076496 | 0.45880579931779475 | -0.1 |
| canard_delta.structure.margin | 0.6502525914912827 | 0.18568595730638593 | -71.4 |
| canard_delta.trim.margin | -1.4143262003127186 | -1.4276736735906164 | -0.9 |
| canard_pusher.efficiency.margin | 0.27711263916046375 | 0.27606414114360533 | -0.4 |
| canard_pusher.energy.margin | 0.1361261305500288 | 0.13582212140482014 | -0.2 |
| canard_pusher.lateral.margin | 1.5226269690524419 | 1.5179268023258385 | -0.3 |
| canard_pusher.mass.margin | 0.17817800150476817 | 0.18172631821184138 | +2.0 |
| canard_pusher.power.margin | 0.16460208958588143 | 0.1587929145922713 | -3.5 |
| canard_pusher.stall.margin | 0.04593510109786178 | 0.045452852648315556 | -1.0 |
| canard_pusher.static.margin | 0.106724519698618 | 0.08472676099964843 | -20.6 |
| canard_pusher.structure.margin | 0.8017349965290383 | 0.44593885716019915 | -44.4 |
| canard_pusher.trim.margin | 0.256340007093834 | 0.2555880257212106 | -0.3 |
| conventional.energy.margin | 0.1493424337492461 | 0.15002976936348927 | +0.5 |
| conventional.lateral.margin | 0.18872556008996866 | 0.1908697356395253 | +1.1 |
| conventional.mass.margin | 0.17208136986878364 | 0.1717893251818281 | -0.2 |
| conventional.power.margin | 0.1696197896333887 | 0.16502733747956042 | -2.7 |
| conventional.stall.margin | 0.04762940928337707 | 0.04762100088355694 | -0.0 |
| conventional.static.margin | 0.19912499256289312 | 0.20239605118388337 | +1.6 |
| conventional.structure.margin | 0.6808616401260859 | 0.4596525257718401 | -32.5 |
| conventional.trim.margin | 0.2589789689036523 | 0.2589658840212111 | -0.0 |
| cruciform_tail.efficiency.margin | 0.2155591495084677 | 0.21627689845092485 | +0.3 |
| cruciform_tail.energy.margin | 0.131213176127923 | 0.13219452428551082 | +0.7 |
| cruciform_tail.lateral.margin | 1.014525577792433 | 1.0244677661714752 | +1.0 |
| cruciform_tail.mass.margin | 0.15342841908690982 | 0.15410467511993653 | +0.4 |
| cruciform_tail.power.margin | 0.15953255856760273 | 0.15504739983858581 | -2.8 |
| cruciform_tail.stall.margin | 0.04762940928337707 | 0.04762100088355694 | -0.0 |
| cruciform_tail.static.margin | 0.20829237745816767 | 0.21033902787484485 | +1.0 |
| cruciform_tail.structure.margin | 0.6857789457474941 | 0.4676788875285672 | -31.8 |
| cruciform_tail.trim.margin | 0.2589789689036523 | 0.2589658840212111 | -0.0 |
| delta.efficiency.margin | -2.8280527771315844 | -3.119996540788829 | -10.3 |
| delta.energy.margin | 1.4891593904950162 | 1.3373920217851731 | -10.2 |
| delta.lateral.margin | 0.27781084396311473 | 0.28102698793924513 | +1.2 |
| delta.mass.margin | 0.20099778257230994 | 0.2017942380268186 | +0.4 |
| delta.power.margin | 0.46196137377205265 | 0.43812601357572867 | -5.2 |
| delta.stall.margin | 0.07969929741414089 | 0.08050083056923428 | +1.0 |
| delta.static.margin | 0.4890988453819418 | 0.4891826681829819 | +0.0 |
| delta.structure.margin | 0.6785915043966788 | 0.0548819945291604 | -91.9 |
| delta.trim.margin | -9.335617695115054 | -8.769145943461375 | +6.1 |
| flying_wing.efficiency.margin | 0.4920695058301638 | 0.45889778586992586 | -6.7 |
| flying_wing.energy.margin | 0.5458104040550289 | 0.5233442484980484 | -4.1 |
| flying_wing.lateral.margin | -2.119389017233684 | -2.229562967890891 | -5.2 |
| flying_wing.mass.margin | 0.1711327298074961 | 0.1566918281280116 | -8.4 |
| flying_wing.power.margin | 0.35905595185529876 | 0.34494401188185175 | -3.9 |
| flying_wing.stall.margin | 0.08380877199555137 | 0.08382916909428414 | +0.0 |
| flying_wing.static.margin | 0.42177187130096916 | 0.42214118020528746 | +0.1 |
| flying_wing.structure.margin | -0.0657418589869851 | 0.01581851941211449 | +124.1 |
| flying_wing.structure.passed | False | True |  |
| flying_wing.trim.margin | -1.4001394425201232 | -1.314695091122511 | +6.1 |
| flying_wing_fin.efficiency.margin | 0.25637008540702566 | 0.23436219753768833 | -8.6 |
| flying_wing_fin.energy.margin | 0.37579689014582957 | 0.35931190748097225 | -4.4 |
| flying_wing_fin.lateral.margin | -1.4535292348283348 | -1.553734965180327 | -6.9 |
| flying_wing_fin.mass.margin | 0.13071594446768997 | 0.1206506907085479 | -7.7 |
| flying_wing_fin.power.margin | 0.28772742581471117 | 0.2737812447683412 | -4.8 |
| flying_wing_fin.stall.margin | 0.08380877199555137 | 0.08382916909428414 | +0.0 |
| flying_wing_fin.static.margin | 0.4128381916288091 | 0.4125982926894365 | -0.1 |
| flying_wing_fin.structure.margin | -0.024536908131545444 | 0.05064302783386845 | +306.4 |
| flying_wing_fin.structure.passed | False | True |  |
| flying_wing_fin.trim.margin | -1.0561525448556461 | -0.9988486079728924 | +5.4 |
| flying_wing_winglets.efficiency.margin | 1.6654209985722406 | 1.5728664245934505 | -5.6 |
| flying_wing_winglets.energy.margin | 1.2706906627989618 | 1.2281816993454842 | -3.3 |
| flying_wing_winglets.lateral.margin | 0.35880854054961114 | 0.29330316906693427 | -18.3 |
| flying_wing_winglets.mass.margin | 0.20241281656120574 | 0.19423082965193908 | -4.0 |
| flying_wing_winglets.power.margin | 0.5380408549134549 | 0.526675271803876 | -2.1 |
| flying_wing_winglets.stall.margin | 0.08429958766700225 | 0.08447811980672994 | +0.2 |
| flying_wing_winglets.static.margin | 0.3981089806420738 | 0.39550351811808987 | -0.7 |
| flying_wing_winglets.structure.margin | 0.22897162578488192 | -0.2925995110662567 | -227.8 |
| flying_wing_winglets.structure.passed | True | False | -100.0 |
| flying_wing_winglets.trim.margin | -2.3331396956281263 | -2.239233024219817 | +4.0 |
| forward_swept.efficiency.margin | 0.2552021945456372 | 0.25477181021191025 | -0.2 |
| forward_swept.energy.margin | 0.15230156375158024 | 0.1528110548669431 | +0.3 |
| forward_swept.lateral.margin | 0.1763737554965479 | 0.1798154079287303 | +2.0 |
| forward_swept.mass.margin | 0.1674686114695757 | 0.16856753795223353 | +0.7 |
| forward_swept.power.margin | 0.17187894147926694 | 0.167201828936168 | -2.7 |
| forward_swept.stall.margin | 0.04762940928337707 | 0.04762100088355694 | -0.0 |
| forward_swept.static.margin | 0.18562198405074243 | 0.19249472541346518 | +3.7 |
| forward_swept.structure.margin | 0.6337932395006175 | 0.3791770161617854 | -40.2 |
| forward_swept.trim.margin | 0.2589789689036523 | 0.2589658840212111 | -0.0 |
| forward_swept_flying_wing.efficiency.margin | -0.06857360162287264 | -0.05974665023184806 | +12.9 |
| forward_swept_flying_wing.energy.margin | 0.09956797583320814 | 0.10525910849269336 | +5.7 |
| forward_swept_flying_wing.lateral.margin | -3.4960372574252863 | -3.4224677490321307 | +2.1 |
| forward_swept_flying_wing.mass.margin | 0.08730880491563238 | 0.07973605800349393 | -8.7 |
| forward_swept_flying_wing.power.margin | 0.11382265268584764 | 0.11192567118155433 | -1.7 |
| forward_swept_flying_wing.stall.margin | 0.08380877199555137 | 0.08382916909428414 | +0.0 |
| forward_swept_flying_wing.static.margin | 0.38635722000436074 | 0.38881647602792424 | +0.6 |
| forward_swept_flying_wing.structure.margin | 0.16637150116605962 | 0.22219552422141634 | +33.6 |
| forward_swept_flying_wing.trim.margin | -0.1990886396901902 | -0.20110224322133258 | -1.0 |
| gull_wing.efficiency.margin | 0.2490610892182447 | 0.24897637237468048 | -0.0 |
| gull_wing.energy.margin | 0.15146305860671386 | 0.152091580116925 | +0.4 |
| gull_wing.lateral.margin | 0.17011431247149508 | 0.1733684426411714 | +1.9 |
| gull_wing.mass.margin | 0.17157136472868537 | 0.17125901419287687 | -0.2 |
| gull_wing.power.margin | 0.1711705835751779 | 0.16655229809117558 | -2.7 |
| gull_wing.stall.margin | 0.047706499828680554 | 0.04770849855888299 | +0.0 |
| gull_wing.static.margin | 0.2017679496413238 | 0.20502436931982743 | +1.6 |
| gull_wing.structure.margin | 0.6786036388625161 | 0.4557517691423813 | -32.8 |
| gull_wing.trim.margin | 0.25909892935576545 | 0.25910203944691407 | +0.0 |
| high_wing.efficiency.margin | 0.25511767128201635 | 0.2549247845422574 | -0.1 |
| high_wing.energy.margin | 0.15282489176984626 | 0.15342718739357286 | +0.4 |
| high_wing.lateral.margin | 0.1754170553954073 | 0.1791873459299773 | +2.1 |
| high_wing.mass.margin | 0.1732559869219159 | 0.1727025331566657 | -0.3 |
| high_wing.power.margin | 0.17189931170520437 | 0.1672695782239969 | -2.7 |
| high_wing.stall.margin | 0.04762434790129352 | 0.04761522451895705 | -0.0 |
| high_wing.static.margin | 0.19934647522730753 | 0.20277702442675255 | +1.7 |
| high_wing.structure.margin | 0.6811060465487838 | 0.4600471086726626 | -32.5 |
| high_wing.trim.margin | 0.2589710925568331 | 0.2589568949607218 | -0.0 |
| inverted_gull.efficiency.margin | 0.2557403805034857 | 0.25660031715721615 | +0.3 |
| inverted_gull.energy.margin | 0.15959290116940786 | 0.16070459566794723 | +0.7 |
| inverted_gull.lateral.margin | 0.16977054029173994 | 0.15860701613562178 | -6.6 |
| inverted_gull.mass.margin | 0.173941341464924 | 0.17256436041549625 | -0.8 |
| inverted_gull.power.margin | 0.17667396423668172 | 0.17234356595878325 | -2.5 |
| inverted_gull.stall.margin | 0.04772046082786345 | 0.047724225419489515 | +0.0 |
| inverted_gull.static.margin | 0.18145763771808504 | 0.18461396193494078 | +1.7 |
| inverted_gull.structure.margin | 0.677254701367416 | 0.45355676928664124 | -33.0 |
| inverted_gull.trim.margin | 0.2591206530017185 | 0.25912651074108567 | +0.0 |
| inverted_v_tail.efficiency.margin | 0.27674772708497253 | 0.2781428540710612 | +0.5 |
| inverted_v_tail.energy.margin | 0.17557462681991545 | 0.17687023700116888 | +0.7 |
| inverted_v_tail.lateral.margin | -1.0529685614128466 | -1.0751568814653427 | -2.1 |
| inverted_v_tail.mass.margin | 0.1799659782076963 | 0.18853926495140735 | +4.8 |
| inverted_v_tail.power.margin | 0.18541758333507552 | 0.18113385928220102 | -2.3 |
| inverted_v_tail.stall.margin | 0.04855511539012076 | 0.04862823415786624 | +0.2 |
| inverted_v_tail.static.margin | 0.08190327810159755 | 0.0837149314078105 | +2.2 |
| inverted_v_tail.structure.margin | 0.7972809279821805 | 0.42971217432247166 | -46.1 |
| inverted_v_tail.trim.margin | 0.2604188166255668 | 0.26053248624053926 | +0.0 |
| joined_v.efficiency.margin | 0.14183495699760074 | 0.14309518905364327 | +0.9 |
| joined_v.energy.margin | -0.09124380628486994 | -0.08986688754432125 | +1.5 |
| joined_v.lateral.margin | -0.11598534686909102 | -0.11597938204402633 | +0.0 |
| joined_v.mass.margin | 0.1659414825277351 | 0.1784299582568607 | +7.5 |
| joined_v.power.margin | -0.054438753924501135 | -0.05866068467534466 | -7.8 |
| joined_v.stall.margin | 0.04448513484555425 | 0.044145656077622775 | -0.8 |
| joined_v.static.margin | 0.4405786799375066 | 0.4393869534293122 | -0.3 |
| joined_v.structure.margin | 0.6070835219995038 | 0.07198822606940738 | -88.1 |
| joined_v.trim.margin | 0.2540778941739226 | 0.2535477722260801 | -0.2 |
| joined_wing.efficiency.margin | 0.1639516084944506 | 0.16514472313134007 | +0.7 |
| joined_wing.energy.margin | -0.08356403220694733 | -0.08211961714448016 | +1.7 |
| joined_wing.lateral.margin | 0.0742921179727676 | 0.05650622286852586 | -23.9 |
| joined_wing.mass.margin | 0.16457286721247327 | 0.17224807738329617 | +4.7 |
| joined_wing.power.margin | -0.0461704450061515 | -0.05034544552694856 | -9.0 |
| joined_wing.stall.margin | 0.04448513484555425 | 0.044145656077622775 | -0.8 |
| joined_wing.static.margin | 0.4403398328764231 | 0.4393226886113714 | -0.2 |
| joined_wing.structure.margin | 0.6105037992857577 | 0.073221741199415 | -88.0 |
| joined_wing.trim.margin | 0.2540778941739226 | 0.2535477722260801 | -0.2 |
| low_wing.efficiency.margin | 0.24543871760923014 | 0.2456237304583321 | +0.1 |
| low_wing.energy.margin | 0.14480389571670574 | 0.1455790331113621 | +0.5 |
| low_wing.lateral.margin | 0.1869674141628553 | 0.18898114183751732 | +1.1 |
| low_wing.mass.margin | 0.17142542214917728 | 0.17124802304798764 | -0.1 |
| low_wing.power.margin | 0.16623692950222183 | 0.16167466067161473 | -2.7 |
| low_wing.stall.margin | 0.04765886301612244 | 0.04765439617598055 | -0.0 |
| low_wing.static.margin | 0.186293754373538 | 0.18932170821643193 | +1.6 |
| low_wing.structure.margin | 0.679875427211904 | 0.4580523057088348 | -32.6 |
| low_wing.trim.margin | 0.2590248029479211 | 0.2590178520237448 | -0.0 |
| plank.efficiency.margin | -0.22683987079042275 | -0.2198343630787815 | +3.1 |
| plank.energy.margin | -0.07650715400289052 | -0.07133073570397375 | +6.8 |
| plank.lateral.margin | -4.279105583368259 | -4.207463019125093 | +1.7 |
| plank.mass.margin | 0.029497819419244526 | 0.08077477072564114 | +173.8 |
| plank.power.margin | -0.09813362411244508 | -0.10009406164800515 | -2.0 |
| plank.stall.margin | -0.04151181826784429 | -0.04332731666188943 | -4.4 |
| plank.static.margin | 0.3421967045605901 | 0.3456158132622356 | +1.0 |
| plank.structure.margin | 0.915406296785197 | 0.41559203016459945 | -54.6 |
| plank.trim.margin | 0.11376889902647791 | 0.11067656070841615 | -2.7 |
| pod_canard.efficiency.margin | -0.020195624008247866 | -0.01774745281054713 | +12.1 |
| pod_canard.energy.margin | -0.0269600497124 | -0.024496717458090844 | +9.1 |
| pod_canard.fit.margin | -0.43209876543209874 | -0.4074074074074074 | +5.7 |
| pod_canard.lateral.margin | -0.1662981594428363 | -0.1985986134894479 | -19.4 |
| pod_canard.mass.margin | 0.11089511130882285 | 0.12976796997375994 | +17.0 |
| pod_canard.power.margin | 0.02272422956671655 | 0.01816447868933021 | -20.1 |
| pod_canard.stall.margin | 0.045061057150354245 | 0.04501546032006345 | -0.1 |
| pod_canard.static.margin | 0.11424515237938969 | 0.09535725143289356 | -16.5 |
| pod_canard.structure.margin | 0.8507313075812759 | 0.11985072921418598 | -85.9 |
| pod_canard.trim.margin | 0.2549768099911771 | 0.2549056609250813 | -0.0 |
| polyhedral.efficiency.margin | 0.23466508966108166 | 0.23508834623113917 | +0.2 |
| polyhedral.energy.margin | 0.13990261893091213 | 0.14077415345055708 | +0.6 |
| polyhedral.lateral.margin | 0.1799343765690238 | 0.17949134501936387 | -0.2 |
| polyhedral.mass.margin | 0.1672246623340403 | 0.1688206347060232 | +1.0 |
| polyhedral.power.margin | 0.16294446594119014 | 0.15843043019055025 | -2.8 |
| polyhedral.stall.margin | 0.047684101522898974 | 0.04768317305660297 | -0.0 |
| polyhedral.static.margin | 0.18911252173134763 | 0.19198943579050015 | +1.5 |
| polyhedral.structure.margin | 0.6802172414096858 | 0.4585211217449859 | -32.6 |
| polyhedral.trim.margin | 0.2590640763952221 | 0.25906263163436266 | -0.0 |
| prandtl_plane.efficiency.margin | 0.1523006552593031 | 0.15370580697726377 | +0.9 |
| prandtl_plane.energy.margin | -0.09526596022822573 | -0.09372837398317174 | +1.6 |
| prandtl_plane.lateral.margin | 0.36078127207275074 | 0.3510580848876931 | -2.7 |
| prandtl_plane.mass.margin | 0.15878096017450577 | 0.16053064046783191 | +1.1 |
| prandtl_plane.power.margin | -0.06037197146350741 | -0.06451023372683894 | -6.9 |
| prandtl_plane.stall.margin | 0.04486468620906094 | 0.04455457178837592 | -0.7 |
| prandtl_plane.static.margin | 0.44635006341183403 | 0.4486026925237032 | +0.5 |
| prandtl_plane.structure.margin | 0.6463522749117084 | 0.2962470659675707 | -54.2 |
| prandtl_plane.trim.margin | 0.25467036956657235 | 0.2541863020502502 | -0.2 |
| rounded_elliptic.efficiency.margin | 0.2480157736372713 | 0.2487368684279307 | +0.3 |
| rounded_elliptic.energy.margin | 0.14247620908751454 | 0.1436479155065567 | +0.8 |
| rounded_elliptic.lateral.margin | 0.28422469458596017 | 0.27013876132532905 | -5.0 |
| rounded_elliptic.mass.margin | 0.15875581922413143 | 0.18315924640884815 | +15.4 |
| rounded_elliptic.power.margin | 0.1639325346387084 | 0.15958988059330295 | -2.6 |
| rounded_elliptic.stall.margin | 0.04675062321774106 | 0.04669033182993732 | -0.1 |
| rounded_elliptic.static.margin | 0.17680816277269812 | 0.1776238256029825 | +0.5 |
| rounded_elliptic.structure.margin | 0.879383265765994 | 0.003960126041623403 | -99.5 |
| rounded_elliptic.trim.margin | 0.2576108052812374 | 0.2575168926253962 | -0.0 |
| sailplane.efficiency.margin | 0.26185332840829595 | 0.2608903659963931 | -0.4 |
| sailplane.energy.margin | 0.3537998830869027 | 0.35150642643080254 | -0.6 |
| sailplane.lateral.margin | 0.19579478774776576 | 0.19803377739104627 | +1.1 |
| sailplane.mass.margin | 0.1764728335838026 | 0.16761301403960827 | -5.0 |
| sailplane.power.margin | 0.31986256590405093 | 0.3150377579312277 | -1.5 |
| sailplane.stall.margin | 0.04482540966829647 | 0.04450951241750141 | -0.7 |
| sailplane.static.margin | 0.29129648069979774 | 0.30243632681145927 | +3.8 |
| sailplane.structure.margin | -0.8036764085604733 | -0.6819566105137941 | +15.1 |
| sailplane.trim.margin | 0.25460907024890705 | 0.2541159543622215 | -0.2 |
| swept_wing.efficiency.margin | 0.16674978989810815 | 0.16835894802750964 | +1.0 |
| swept_wing.energy.margin | -0.0363609057518544 | -0.03451616290018613 | +5.1 |
| swept_wing.lateral.margin | 0.17191574702076987 | 0.17051547416563245 | -0.8 |
| swept_wing.mass.margin | 0.16512289163524355 | 0.1642653527332222 | -0.5 |
| swept_wing.power.margin | -0.0009378025840236408 | -0.005502154728729522 | -486.7 |
| swept_wing.stall.margin | 0.05297636889874062 | 0.05267900918707062 | -0.6 |
| swept_wing.static.margin | 0.2982628006924693 | 0.29656993764156264 | -0.6 |
| swept_wing.structure.margin | 0.6752111772509837 | 0.4484186876976216 | -33.6 |
| swept_wing.trim.margin | 0.2672763416142042 | 0.2668161277493545 | -0.2 |
| t_tail.efficiency.margin | 0.2464624431203866 | 0.2473295721885625 | +0.4 |
| t_tail.energy.margin | 0.14752115504411129 | 0.14863592954159494 | +0.8 |
| t_tail.lateral.margin | 0.2359432130691994 | 0.22798582072700474 | -3.4 |
| t_tail.mass.margin | 0.1711488892209939 | 0.17122064740843806 | +0.0 |
| t_tail.power.margin | 0.1685240217924725 | 0.16418455138613705 | -2.6 |
| t_tail.stall.margin | 0.04762940928337707 | 0.04762100088355694 | -0.0 |
| t_tail.static.margin | 0.2006962050660238 | 0.2038992076755528 | +1.6 |
| t_tail.structure.margin | 0.6807820086831423 | 0.45947152477201414 | -32.5 |
| t_tail.trim.margin | 0.2589789689036523 | 0.2589658840212111 | -0.0 |
| tandem.efficiency.margin | 0.039131094421067505 | 0.04112682853875465 | +5.1 |
| tandem.energy.margin | -0.1654308128884223 | -0.1635537246408456 | +1.1 |
| tandem.lateral.margin | -0.7495271873141094 | -0.7808177463299594 | -4.2 |
| tandem.mass.margin | 0.13155723218638493 | 0.16381206675726395 | +24.5 |
| tandem.power.margin | -0.15754604952020562 | -0.161914073849322 | -2.8 |
| tandem.stall.margin | 0.04664478895269591 | 0.0464759658601842 | -0.4 |
| tandem.static.margin | 0.15478669750255328 | 0.16136751521610637 | +4.3 |
| tandem.structure.margin | 0.8438094866741167 | 0.4009755960614914 | -52.5 |
| tandem.trim.margin | 0.2574459489942405 | 0.2571829381680812 | -0.1 |
| tandem_flea.efficiency.margin | 0.08833904380122413 | 0.08745693924336716 | -1.0 |
| tandem_flea.energy.margin | -0.05955272454107451 | -0.059017163718659296 | +0.9 |
| tandem_flea.lateral.margin | -0.008617707887640987 | -0.030729540348117073 | -256.6 |
| tandem_flea.mass.margin | 0.16597720659176438 | 0.1777652117032414 | +7.1 |
| tandem_flea.power.margin | -0.023379824047472308 | -0.028954309042854322 | -23.8 |
| tandem_flea.stall.margin | 0.04589840826806579 | 0.04577245562944154 | -0.3 |
| tandem_flea.static.margin | 0.0861186860518621 | 0.08374972789064358 | -2.8 |
| tandem_flea.structure.margin | 0.7764436906112017 | 0.20069953694042314 | -74.2 |
| tandem_flea.trim.margin | 0.2562828044563638 | 0.2560864326507629 | -0.1 |
| three_surface.efficiency.margin | 0.13783877597313746 | 0.1347598128627922 | -2.2 |
| three_surface.energy.margin | 0.022396065972114975 | 0.02132846840180983 | -4.8 |
| three_surface.lateral.margin | 0.1731338891156565 | 0.17516606594437076 | +1.2 |
| three_surface.mass.margin | 0.14737599213086364 | 0.15071948431999344 | +2.3 |
| three_surface.power.margin | 0.07840197756539619 | 0.07213518801830104 | -8.0 |
| three_surface.stall.margin | 0.04245548986215959 | 0.04221887438744738 | -0.6 |
| three_surface.static.margin | 0.20516855273943624 | 0.1977522130306297 | -3.6 |
| three_surface.structure.margin | 0.7484384703536863 | 0.0951885669447402 | -87.3 |
| three_surface.trim.margin | 0.25090564632751877 | 0.25053538841532 | -0.1 |
| triplane.efficiency.margin | -0.2505714260668735 | -0.24984445009746578 | +0.3 |
| triplane.energy.margin | -0.4231381762025135 | -0.42195981318867126 | +0.3 |
| triplane.lateral.margin | -1.6576943522667371 | -1.7758678121027016 | -7.1 |
| triplane.mass.margin | 0.09708218783780256 | 0.11178118769367419 | +15.1 |
| triplane.power.margin | -0.6891266928101657 | -0.6960704960982516 | -1.0 |
| triplane.stall.margin | 0.04173371508563002 | 0.04125150615122938 | -1.2 |
| triplane.static.margin | 0.28578749447865115 | 0.29622892284871377 | +3.7 |
| triplane.structure.margin | 0.879840578511983 | 0.44086148440771966 | -49.9 |
| triplane.trim.margin | 0.24977592091210093 | 0.24902069080287056 | -0.3 |
| triple_tandem.efficiency.margin | -0.19582659634685282 | -0.19766217478172948 | -0.9 |
| triple_tandem.energy.margin | -0.3478322791894139 | -0.3478744146638855 | -0.0 |
| triple_tandem.lateral.margin | -0.7055195649329469 | -0.8227222554226776 | -16.6 |
| triple_tandem.mass.margin | 0.09301956853447994 | 0.10228257179718957 | +10.0 |
| triple_tandem.power.margin | -0.47824829929097146 | -0.4867338260222807 | -1.8 |
| triple_tandem.stall.margin | 0.03904286506285149 | 0.03842686329924693 | -1.6 |
| triple_tandem.static.margin | 0.137988011080906 | 0.09602179045909097 | -30.4 |
| triple_tandem.structure.margin | 0.8262197404003677 | 0.22823530626568686 | -72.4 |
| triple_tandem.trim.margin | 0.24555668693904156 | 0.2445891362544729 | -0.4 |
| twin_boom.efficiency.margin | -0.7203307064074189 | -0.4825221225264075 | +33.0 |
| twin_boom.energy.margin | -0.22859208985391163 | -0.8391719275375333 | -267.1 |
| twin_boom.lateral.margin | 0.26210757089434766 | 0.1823674341771595 | -30.4 |
| twin_boom.mass.margin | 0.1164041101425651 | 0.12724894467095946 | +9.3 |
| twin_boom.power.margin | -1.0451175606627279 | -0.1984801598485469 | +81.0 |
| twin_boom.stall.margin | 0.04712030155476154 | 0.04714093904621063 | +0.0 |
| twin_boom.static.margin | 0.31159409636408475 | 0.08324664452480626 | -73.3 |
| twin_boom.structure.margin | 0.671446896243795 | 0.11119970886344052 | -83.4 |
| twin_boom.trim.margin | -4.7256058552500715 | -11.302452221646632 | -139.2 |
| twin_boom_fins_only.efficiency.margin | 0.046967488601170615 | 0.04879375571264276 | +3.9 |
| twin_boom_fins_only.energy.margin | 0.07431166022419476 | 0.07518183193737864 | +1.2 |
| twin_boom_fins_only.lateral.margin | -0.37946265587237515 | -0.41551095257913684 | -9.5 |
| twin_boom_fins_only.mass.margin | 0.11449719844551935 | 0.12603169514690998 | +10.1 |
| twin_boom_fins_only.power.margin | 0.11642448668923949 | 0.11162423909124185 | -4.1 |
| twin_boom_fins_only.stall.margin | 0.04712030155476154 | 0.04714093904621063 | +0.0 |
| twin_boom_fins_only.static.margin | 0.22943048251965623 | 0.23136875642613616 | +0.8 |
| twin_boom_fins_only.structure.margin | 0.7910899134823713 | 0.4162845195972034 | -47.4 |
| twin_boom_fins_only.trim.margin | 0.25818650350564637 | 0.2582186355868158 | +0.0 |
| twin_boom_inverted_v.efficiency.margin | 0.22455914616460265 | 0.22581751064335304 | +0.6 |
| twin_boom_inverted_v.energy.margin | 0.18033793918551366 | 0.18113128157236258 | +0.4 |
| twin_boom_inverted_v.lateral.margin | -3.046348881014258 | -3.0601347667986727 | -0.5 |
| twin_boom_inverted_v.mass.margin | 0.16044457074804422 | 0.16517449185509223 | +2.9 |
| twin_boom_inverted_v.power.margin | 0.18880664783128212 | 0.18461112393682677 | -2.2 |
| twin_boom_inverted_v.stall.margin | 0.04854486518536176 | 0.048651498861611776 | +0.2 |
| twin_boom_inverted_v.static.margin | 0.46750996875103307 | 0.46934241309754554 | +0.4 |
| twin_boom_inverted_v.structure.margin | 0.6967028699808291 | 0.1491785906902826 | -78.6 |
| twin_boom_inverted_v.trim.margin | -0.6950906239315756 | -0.7074181379932206 | -1.8 |
| twin_boom_twin_engine.efficiency.margin | 0.03868782404990666 | 0.04647215503152983 | +20.1 |
| twin_boom_twin_engine.energy.margin | 0.07340209894589943 | 0.07996296383535241 | +8.9 |
| twin_boom_twin_engine.lateral.margin | -0.28579617077090125 | -0.31426349521930746 | -10.0 |
| twin_boom_twin_engine.mass.margin | 0.11449719844551921 | 0.13413122034042183 | +17.1 |
| twin_boom_twin_engine.power.margin | 0.13704006190493156 | 0.13816703361029808 | +0.8 |
| twin_boom_twin_engine.stall.margin | 0.04712030155476154 | 0.04714093904621063 | +0.0 |
| twin_boom_twin_engine.static.margin | 0.23762691537402936 | 0.24387017324503837 | +2.6 |
| twin_boom_twin_engine.structure.margin | 0.8664322887021871 | 0.2060293105434024 | -76.2 |
| twin_boom_twin_engine.trim.margin | 0.25818650350564637 | 0.2582186355868158 | +0.0 |
| twin_engine.efficiency.margin | 0.18951807651578417 | 0.189971924788506 | +0.2 |
| twin_engine.energy.margin | 0.12191089644310536 | 0.12262751952639953 | +0.6 |
| twin_engine.lateral.margin | 0.19681681719570882 | 0.19781024164460628 | +0.5 |
| twin_engine.mass.margin | 0.1642014652107196 | 0.16529769665058766 | +0.7 |
| twin_engine.power.margin | 0.14915107076971565 | 0.14445258798955465 | -3.2 |
| twin_engine.stall.margin | 0.04762940928337707 | 0.04762100088355694 | -0.0 |
| twin_engine.static.margin | 0.17941360003824558 | 0.18102441462313135 | +0.9 |
| twin_engine.structure.margin | 0.676555622145072 | 0.45430492401030786 | -32.9 |
| twin_engine.trim.margin | 0.2589789689036523 | 0.2589658840212111 | -0.0 |
| v_tail_pusher.efficiency.margin | 0.10269107451548264 | 0.10371814299772834 | +1.0 |
| v_tail_pusher.energy.margin | 0.10082188992819956 | 0.10117945106055597 | +0.4 |
| v_tail_pusher.lateral.margin | 1.6006820586793984 | 1.59443557848447 | -0.4 |
| v_tail_pusher.mass.margin | 0.15532623990384836 | 0.1636166151743728 | +5.3 |
| v_tail_pusher.power.margin | 0.12819487214677366 | 0.12293345694538099 | -4.1 |
| v_tail_pusher.stall.margin | 0.048585704640122594 | 0.048663940969335524 | +0.2 |
| v_tail_pusher.static.margin | 0.05303278208319388 | 0.04675126699102948 | -11.8 |
| v_tail_pusher.structure.margin | 0.7627452360712131 | 0.34122217348954476 | -55.3 |
| v_tail_pusher.trim.margin | 0.2604663713928658 | 0.26058799247385966 | +0.0 |
| winglets.efficiency.margin | 0.12068741774450484 | 0.12132872324507118 | +0.5 |
| winglets.energy.margin | 0.07577649744487239 | 0.07650297927862298 | +1.0 |
| winglets.lateral.margin | -0.08222728664349709 | -0.14421222953711113 | -75.4 |
| winglets.mass.margin | 0.10554101730187533 | 0.14169271056837934 | +34.3 |
| winglets.power.margin | 0.11527153583967262 | 0.1103017712693923 | -4.3 |
| winglets.stall.margin | 0.049523016882899284 | 0.049022092008761155 | -1.0 |
| winglets.static.margin | 0.15142564155096874 | 0.1449221717021116 | -4.3 |
| winglets.structure.margin | 0.7718018711227101 | 0.3637392429614914 | -52.9 |
| winglets.trim.margin | 0.2619227978469073 | 0.26114462296781615 | -0.3 |
| x_tail.efficiency.margin | 0.1948539998029467 | 0.1970384895564555 | +1.1 |
| x_tail.energy.margin | 0.1394008345041468 | 0.13998722528726215 | +0.4 |
| x_tail.lateral.margin | 1.3188383447166576 | 1.3397064431024868 | +1.6 |
| x_tail.mass.margin | 0.16370353431765028 | 0.15746896501961785 | -3.8 |
| x_tail.power.margin | 0.16366161702326965 | 0.15940281135489937 | -2.6 |
| x_tail.stall.margin | 0.04518659739037612 | 0.045078653568694775 | -0.2 |
| x_tail.static.margin | 0.3972755281592024 | 0.38666354781117473 | -2.7 |
| x_tail.structure.margin | 0.6545013831072826 | 0.4165653250739697 | -36.4 |
| x_tail.trim.margin | 0.2551726848014971 | 0.25500426644593394 | -0.1 |
| y_tail.efficiency.margin | 0.043267433696724505 | 0.04379160033582963 | +1.2 |
| y_tail.energy.margin | 0.06734923324205189 | 0.06726486786610264 | -0.1 |
| y_tail.lateral.margin | 2.4521863528939347 | 2.46076949594585 | +0.4 |
| y_tail.mass.margin | 0.12872028855746057 | 0.13900575511950558 | +8.0 |
| y_tail.power.margin | 0.10421695941412522 | 0.09843145269579319 | -5.6 |
| y_tail.stall.margin | 0.048585704640122594 | 0.048663940969335524 | +0.2 |
| y_tail.static.margin | 0.058974031230564765 | 0.05226115886664032 | -11.4 |
| y_tail.structure.margin | 0.7600630493475569 | 0.3303784799885032 | -56.5 |
| y_tail.trim.margin | 0.2604663713928658 | 0.26058799247385966 | +0.0 |

### requirements: 12 of 84 values changed

| value | old | new | % change |
|---|---|---|---|
| sample.baseline_cruise_ld_tier1 | 11.875405020343951 | 11.71486355791266 | -1.4 |
| sample.baseline_cruise_ld_tier2 | 12.298333308033964 | 12.12432534557035 | -1.4 |
| sample.battery_wh | 40.659733920358065 | 39.56033644248616 | -2.7 |
| sample.lifting_area_min_m2 | 0.30300234652191915 | 0.292772980864563 | -3.4 |
| sample.mtow_kg | 1.6727298700922508 | 1.615091380982071 | -3.4 |
| sample.ref_length_m | 0.8807303827483829 | 0.8657360053811332 | -1.7 |
| winners_rederived.baseline_cruise_ld_tier1 | 11.875405020343951 | 11.71486355791266 | -1.4 |
| winners_rederived.baseline_cruise_ld_tier2 | 12.298333308033964 | 12.12432534557035 | -1.4 |
| winners_rederived.battery_wh | 40.659733920358065 | 39.56033644248616 | -2.7 |
| winners_rederived.lifting_area_min_m2 | 0.30300234652191915 | 0.292772980864563 | -3.4 |
| winners_rederived.mtow_kg | 1.6727298700922508 | 1.615091380982071 | -3.4 |
| winners_rederived.ref_length_m | 0.8807303827483829 | 0.8657360053811332 | -1.7 |

### winners_decoded: 0 of 1073 values changed


## Extra frozen expectation found after the refreeze (slow tier; approved by the user as part of the batch, option a)

Found by `pytest -m slow tests/test_plan_u8.py` (2 failed, 9 passed) after commit f974568. Approved (user, P2, option a): m11 is an infeasible example (VERDICT power, exit 1); the warning-path test runs a copy of m11 at a 95 m/s dash (1151 W needed, 131 W installed at 0.875 kg MTOW, 8.8 x).

| value | 1.0 / main | P2 | cause |
|---|---|---|---|
| m11_coastline_dash.yaml derive MTOW (dash ignored) | 1.258 kg | 0.875 kg | sheet density 0.18 kg/m2 (lighter baseline) |
| installed power = 150 W/kg x MTOW | 189 W | 131 W | follows MTOW |
| dash power check (need 1326 W at 100 m/s, limit 10 x installed) | warning, feasible, mtow 1.26 | **infeasible**, 10.1 x (exit 1) | installed power fell, dash drag did not |

Failing tests: `test_plan_flags_what_cannot_be_built_and_decodes_the_rest[m11_coastline_dash.yaml]` (expects feasible) and `test_the_coastline_dash_brief_is_flagged_before_any_run_with_power_and_fixes` (expects mtow 1.26 and the three-fix warning).

Options: (a) accept: m11 becomes an infeasible example (test expects exit 1 with fix "lower dash_speed_ms or raise the mass limit"; the warning test moves to a dash just under the limit, e.g. 95 m/s); (b) keep the brief feasible by raising its dash limit or mass (changes the U8 gate brief); (c) other.
