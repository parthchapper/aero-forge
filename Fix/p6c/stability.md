# p6c-stability: static margin, CG and a placement rule (2026-12-22)

Report only: nothing under `plugin/` is changed. Designs are the refined p1_ref finalists from the P6
gate run (`inputs/refined.json`). All ten reproduce their refined check margins within 0.002, and f00
reproduces the diagnosis (-0.8, 12.5 and 16.1 %).

## Answer
- **Only f00 is called unstable by any method.** Tier 1 reads -0.8 % at cruise and
  -3.2 % at 23.4 m/s; tier 2 reads 12.5 %. The other nine read at least 4.8 % in every method.
- **f00 with the CG forward:** trim, stall, stall order, power and launch all pass at 9 and 21 mm.
  Static margin does not pass in both tiers at either: 9 mm is too little for tier 1 (2.6 %), 21 mm is
  too much for tier 2 (26.0 %, cap 20 %).
- **The rule works on this set:** all 5 REPAIRED designs stay REPAIRED, and only f00 and f01 move. f00
  gets through by 0.5 points (tier 2 at 19.5 %).
- **Frozen values:** none moves if the rule is an option that only `verify` and `refine` switch on. If
  it became the default of `evaluate`, golden f01 would move (and f00 and f02 without step 3 below).

No figure here is measured. The rule protects against one method being wrong, not both.

## a. Static margin at the design's aft CG (% of mean chord)
| design | status | tier 1 cruise | tier 2 cruise | VLM tunnel | spread | tier 1 worst point | tier 2 worst point | neutral points, mm behind nose (T1 / T2 / tunnel) |
|---|---|---|---|---|---|---|---|---|
| f00 | REPAIRED | -0.8 | 12.5 | 16.1 | 16.9 | -3.2 | 12.5 | 313 / 333 / 339 |
| f01 | CANNOT REPAIR | 5.2 | 11.2 | 14.8 | 9.6 | 4.8 | 11.2 | 806 / 823 / 833 |
| f02 | PARTIAL | 13.8 | 12.5 | 14.0 | 1.5 | 13.8 | 12.5 | 1087 / 1083 / 1088 |
| f03 | PARTIAL | 5.5 | 12.5 | 17.2 | 11.7 | 5.2 | 12.5 | 562 / 578 / 590 |
| f04 | REPAIRED | 22.1 | 16.3 | 24.5 | 8.2 | 10.3 | 16.3 | 793 / 781 / 798 |
| f05 | CANNOT REPAIR | 21.1 | 13.6 | 15.9 | 7.5 | 19.7 | 13.6 | 748 / 726 / 733 |
| f06 | REPAIRED | 27.0 | 12.5 | 25.2 | 14.5 | 23.4 | 12.5 | 934 / 905 / 930 |
| f07 | REPAIRED (LOOK ADJUSTED) | 9.1 | 12.5 | 14.0 | 4.9 | 9.0 | 12.5 | 514 / 525 / 529 |
| f08 | REPAIRED | 12.3 | 12.5 | 24.3 | 12.1 | 6.9 | 12.5 | 444 / 445 / 461 |
| f09 | CANNOT REPAIR | 53.9 | 12.5 | refused | 41.4 | 53.9 | 12.5 | 1358 / 1189 |

- Spread is the largest minus the smallest of the three at cruise. "Worst point" is the lowest over the
  steady flight points, which is what the engine's `static` check reads.
- **Tier 2 and the tunnel are both VLM**, so they are not two opinions. They still differ by up to 12.7
  points (f06). I did not look into why.
- Tier 2 is at 12.5 % on seven designs because the balance puts it there. It is not evidence.
- Tier 1 is above the 20 % cap at cruise on f04, f05, f06 and f09. A 5 % floor does nothing about that.
- f09: the two tiers differ by 41 points and the tunnel refused to give a result (its lift is 6 % off a
  straight line). It is already CANNOT REPAIR.

## b. f00 with the CG moved forward (geometry and tail angles fixed)
| CG moved forward | tier | static margin (min to max) | static | trim | stall | stall order | power | largest elevator | elevator at launch |
|---|---|---|---|---|---|---|---|---|---|
| 0 mm | 1 | -3.2 to -0.3 % | -0.55 | +0.32 | +0.09 | n/a | +0.26 | 1.4 deg | +0.9 deg |
| 0 mm | 2 | 12.5 to 12.5 % | +0.50 | +0.32 | +0.09 | +0.40 | +0.39 | 1.0 deg | -0.5 deg |
| 9 mm | 1 | 2.6 to 5.6 % | -0.16 | +0.32 | +0.09 | n/a | +0.26 | 1.2 deg | +0.5 deg |
| 9 mm | 2 | 18.3 to 18.3 % | +0.11 | +0.32 | +0.09 | +0.43 | +0.40 | 1.0 deg | -1.0 deg |
| 21 mm | 1 | 10.3 to 13.3 % | +0.35 | +0.32 | +0.09 | n/a | +0.27 | 1.0 deg | +0.1 deg |
| 21 mm | 2 | 26.0 to 26.0 % | -0.40 | +0.32 | +0.09 | +0.46 | +0.40 | 1.6 deg | -1.6 deg |

Check columns are margins (0 or more passes). Tier 1 has no stall-order check.

- **Trim and stall margins do not move at all.** Trim is limited by lift coefficient, not elevator, and
  the engine's stall speed and launch check contain no CG term. So "stall and launch pass" is weak
  evidence. The elevator columns are the real test: at most 1.6 of the 15 deg allowed.
- Launch-speed margin +0.09 and thrust-to-weight margin +1.36 in every row.
- **Reaching it:** the battery alone does it, sliding 40 mm forward for 9 mm of CG and 93 mm for 21 mm
  (it reaches 20.9). No ballast; the fit check gives the same margin after the slide.
- The diagnosis quoted 9 to 21 mm from cruise figures. At the worst flight point tier 1 needs **13 mm**
  for 5 %, where tier 2 reads 20.7 %.

## c. Proposed rule for verify and refine (not search)
1. Balance on tier 2 as now, then read tier 1's static margin on the same design.
2. If the lower of the two, at the worst flight point, is under 5 %, move the CG forward just enough to
   bring it to 5 %.
3. Keep the move only if trim, stall and the existing 20 % cap still pass. Otherwise keep the old CG
   and say in the report that the methods disagree.

| design | status now | CG moves forward of the wings by | tier 1 / tier 2 after | trim, stall (lower tier) | fails after | stays REPAIRED |
|---|---|---|---|---|---|---|
| f00 | REPAIRED | 11 mm | 5.0 / 19.5 | +0.32, +0.09 | none (met) | yes |
| f01 | CANNOT REPAIR | 1 mm | 5.0 / 11.3 | +0.57, +0.27 | mass, power, energy (met) | - |
| f02 | PARTIAL | 0 mm | 13.8 / 12.5 | +0.52, +0.24 | lateral, mass, power (met) | - |
| f03 | PARTIAL | 0 mm | 5.2 / 12.5 | +0.31, +0.08 | mass, power (met) | - |
| f04 | REPAIRED | 0 mm | 10.3 / 16.3 | +0.34, +0.10 | none (met) | yes |
| f05 | CANNOT REPAIR | 0 mm | 19.7 / 13.6 | +0.43, +0.35 | mass, power, energy (met) | - |
| f06 | REPAIRED | 0 mm | 23.4 / 12.5 | +0.50, +0.22 | none (met) | yes |
| f07 | REPAIRED (LOOK ADJUSTED) | 0 mm | 9.0 / 12.5 | +0.52, +0.23 | none (met) | yes |
| f08 | REPAIRED | 0 mm | 6.9 / 12.5 | +0.25, +0.04 | none (met) | yes |
| f09 | CANNOT REPAIR | 0 mm | 53.9 / 12.5 | +0.69, +0.38 | mass, power, energy (met) | - |

- **5 of 5 REPAIRED designs stay REPAIRED** (f00, f04, f06, f07, f08). The other five keep their status.
- Limits of this test: I re-placed the CG on the refined designs and re-judged them; I did not re-run
  `refine`, which could end somewhere else with the rule on.
- For f00 the engine's balance does this by moving the wings 23 mm back along the body, so the CAD
  changes. Sliding the battery (part b) keeps the CAD but gives 20.7 % in tier 2, just over the cap.
- The rule cannot be met when the methods differ by more than about 15 points (20 % cap less 5 % floor).
  f00 differs by 15.7 at the worst point and passes only because moving the wings narrows the gap.
- Cost: one extra tier-1 evaluation per judged design, and about two more balances for a design under
  5 %. Not timed inside `refine`. Search is untouched.

**Frozen values** (recomputed, nothing written back; `results/frozen.json`):

| file | rule as an option for verify/refine | rule as the default of `evaluate`, without step 3 |
|---|---|---|
| `golden_main_baseline.json`, 3 reference aircraft | no change | no change |
| same file, f00 | no change | static +0.43 to **-0.03 (fails)**, plus smaller changes in 7 other checks |
| same file, f01 | no change | static +0.424 to +0.443, three smaller changes |
| same file, f02 | no change | body shift 33 mm only; the balance cannot reach 5 % |
| `winners/` | no change | no change (stored designs, never re-balanced) |
| `verified.json` | file untouched, see below | same |

- The prototype has no step 3, so the last column is the worst case. With step 3, golden f00 and f02
  keep their old CG and only f01 moves.
- The golden tests call `evaluate` directly, so an option that is off by default (as `size_spars`
  already is) leaves them alone.
- **`verified.json`:** no test recomputes it. The *unrefined* f00 cannot meet the rule: at 5 % in
  tier 1 it breaks the 20 % cap in tier 2. With step 3 it keeps its old CG and gets the flag. Without
  step 3 a new `verify` would fail it, and it is the first pick in that file. The refined f00 passes.
- That file is already out of date without the rule: today's code gives different failed checks for
  all ten designs. I left it alone.
- Not recomputed: `reference.yaml` outputs. With the rule as an option, `derive` does not use it.

## d. Draft report section
One per design in [`report_sections.md`](report_sections.md): CG range, how far the methods disagree,
and "Glide test before powered flight".
- Aft limit: the lower tier still gives 5 % at the worst flight point.
- Forward limit: where the higher tier reaches 20 %, or further forward to hold the design's own CG
  range or payload travel. Trim and stall were checked in both tiers.
- f00 as delivered is 13 mm behind its aft limit, f01 1 mm. The others are inside.

## Decisions for you
1. Adopt the rule as an option used only by `verify` and `refine`? I recommend yes.
2. When 5 % and the 20 % cap conflict, keep the old CG and flag it (as in step 3), or allow more than
   20 %? I recommend flagging.
3. Add the report section now? It is useful even without the rule.

## Reproduce
From this folder, with `PYTHONPATH` set to `plugin/engine/src`: `python run.py` (about 2 min),
`python frozen.py`, `python render.py`. The rule is prototyped in `common.py` by overriding the balance
target in memory.
