# Diagnosis: OpenFOAM against VLM on f00 (2026-12-22, branch p6-cfd)

> Copied to main from branch `p6-cfd` (736caaa), which is parked and not merged. The scripts, protocol,
> trial report and results named below are only on that branch.

## Answer
- **Lift: trust the VLM over this CFD.** The CFD setup fails on a wing with a known answer (NACA 0012:
  37 to 40 % low). The VLM agrees with lifting line there within 5 %. The VLM has no viscous loss, so
  this does not validate it on f00.
- **Stability: neither is established.** The trial's "12 % unstable" is withdrawn: it came from a
  wrong mesh and a misplaced symmetry plane. That does not make f00 stable. Static margin by source
  (MAC): VLM tunnel 0.161, tier 2 (the check) 0.125, **tier 1 -0.008**, corrected CFD about 0.00
  (unvalidated).
- **Faceted shape: not the cause of the lift gap.** Wings and tail are smooth NACA sections, the
  unfaceted NACA test shows the same deficit, and the trial had essentially no separation. The
  faceted body's effect on the neutral point was not tested.

**Before anyone flies f00:** do not rely on the 0.125 margin. Tier 1 puts the neutral point at
x = 0.403 m and the corrected CFD at 0.405 m; the delivered aft CG (0.4046 m, 0.314 m behind the
body's nose) is at or just behind it. A 5 to 12.5 % margin on the more forward of the two needs the
CG **9 to 21 mm further forward, 0.293 to 0.305 m behind the nose**. Trim and stall there were not
checked, and the far end is ahead of the design's own forward CG (0.301 m behind the nose). Confirm
by glide test.

## The trial's CFD was broken in two places (its scripts, not the engine)
1. **Symmetry plane on the floor.** `make_case.py` had two faces swapped: `symmetryPlane` was at
   z = -1.2 m and y = 0 was open far field. The half wing's root was open and the floor blocked the
   inclined inflow. Fixed in place (reproduce the trial at a99f543).
2. **The mesh was not the CAD.** `make_stl.py` exports through `cq.exporters.export`, which meshes
   with `relative=True`, so "0.1 mm" was relative to edge length. Slivers ran across whole panels:
   maximum thickness down to 9.15 % of chord (design 11.44), mean line off by up to 1.7 % of chord,
   local angle by up to 0.86 deg. `diag/make_stl_fixed.py` meshes with an absolute 0.05 mm and is
   within 0.05 % (thickness), 0.19 % (mean line) and 0.01 deg of the CAD.

## Step 1: geometry (no CFD)
Exact CAD (STEP B-rep) against the VLM at 12 spanwise cuts (`results/diag/geometry_table.txt`):
- Chord within 0.5 %, LE and TE within 0.6 mm, camber zero in both. One angle over the 0.2 deg
  limit: tail at y = 0.44 m, -2.24 deg (CAD) against -2.01 (VLM).
- Reference area 0.3038 m2 (front + rear projected), chord 0.155 m (front wing MAC), moment point =
  aft CG (0.4046, 0, 0.0148 m). The CFD used the same, with half the area.
- Mismatches by construction: the VLM has no thickness; it replaces the faceted body by flat chord
  added to both wings (+0.033 m2, not in the reference area). The propeller is in neither; the fin
  is in both.
- The CFD surface followed its STL (angle within 0.01 deg): the fault was the STL.
- The engine's own GLB is **not** affected the same way: thickness within 0.19 % of chord, angle
  within 0.02 deg, mean line within 0.46 %. Fine for viewing, coarser than the 0.2 % used here.

VLM sensitivity (`vlm_sens.json`, `vlm_aligned_wake.txt`):
- Resolution 4x6 (engine), 8x12, 16x18: slope 0.0704, 0.0692, 0.0681 per deg; neutral point 428, 425,
  421 mm; dCm/dalpha -0.0108, -0.0092, -0.0074. Within my 5 % limits but **not converged**. Without
  the body sheet the neutral point stays at 430 to 432 mm, so the drift comes from the sheet.
- With the wake aligned to the wind, the trailing vortices pass through the rear wing and the results
  do not converge (neutral point 260 to 1330 mm, some runs blow up). Wake position is **untested**.

## Step 2: NACA 0012 half wing, aspect ratio 7.37, alpha 5 deg: FAIL, twice
| | CL | against VLM 0.394 | against lifting line 0.415 |
|---|---|---|---|
| run 1 (trial's patches) | 0.188 | -52 % | -55 % |
| run 2 (patches fixed) | 0.250 | -37 % | -40 % |

- **Domain:** the patch error above, fixed. Size unchanged (16 chords behind, 7.7 above and below);
  blockage is not expected to explain 37 %, not tested.
- **Mesh:** 1.32 M cells, checks pass. 2.5 mm surface cells against a leading-edge radius of about
  2.5 mm and a 0.4 mm trailing edge. **Leading suspect, untested:** the loading reverses aft of about
  0.7 chord and the two sides do not meet at the trailing edge (Cp +0.03 upper, -0.16 lower).
- **Wall treatment:** wall functions, no prism layers, y+ 1 to 129 (mean 49). Not tested.

One re-run was allowed and is used.

## Step 3: Euler: skipped (step 2 failed)
The Euler run on the trial's mesh could not have settled anything anyway: that mesh carries the
misplaced symmetry plane.

## f00 rerun on the fixed case (run C, my addition, registered before it ran; unvalidated)
Fixed STL and patches, otherwise the trial's settings, 1.61 M cells, one skewness check fails (3
faces), as in the trial. Means of the last 300 iterations (`forces.txt`):

| | CL 5.1 deg | CL 2 deg | slope /deg | dCm/dalpha /deg | neutral point |
|---|---|---|---|---|---|
| VLM (tunnel, ten alphas; two give 0.428) | 0.296 | 0.078 | 0.0704 | -0.0108 | 0.430 m |
| A: trial | 0.145 | 0.024 | 0.039 | +0.0048 | 0.386 m |
| C: fixed | 0.224 | 0.072 | 0.049 | -0.0002 (-0.0010 to +0.0006) | 0.405 m |

- **dCm/dalpha:** neutral. Neither registered reading applies: one iteration gives +0.0003, another
  -0.0003. I switched to the 300-iteration mean after seeing the two signs disagree.
- **Lift against the NACA's 0.63 of VLM:** slope 0.70 (within the registered 10 points), CL at
  5.1 deg 0.76 (outside). The slope is the fairer one (the NACA's CL is zero at 0 deg). Either way f00
  loses no more than the plain wing.

## Step 4: wall shear and separation
| | front wing, upper | rear wing, upper | body | where |
|---|---|---|---|---|
| A, 5.1 deg | 0.2 % of area | 0.2 % | 0.1 % | no strip mostly reversed |
| A, 2 deg | 0 | 0 | 0.1 % | |
| C, 5.1 deg | 2.8 % | 0 | 0.3 % | 3 of 25 front strips, from x/c 0.24 to 0.30, largest at the wing-body junction |
| C, 2 deg | 0 | 0 | 0.1 % | |

- Separation starts at neither the leading edge nor the panel creases. The wings have no creases.
- The registered crease test is met on the body at 5.1 deg (72 % in A and 54 % in C of separated
  area lies within 5 mm of a crease, which holds 21 % of the area), on 0.1 to 0.3 % of the body:
  negligible.
- Maps: `results/diag/A_trial_separation.png`, `C_fixed_separation.png`.

## Step 5: where the neutral points differ (post hoc, `np_parts.txt`)
Front = wing plus the body ahead of x = 0.68 m, rear = the rest, to match the VLM's two surfaces:

| | front slope, acts at | rear slope, acts at | rear / front |
|---|---|---|---|
| VLM | 0.0448 at 0.178 m | 0.0255 at 0.868 m | 0.57 |
| C | 0.0329 at 0.174 m (73 % of VLM) | 0.0166 at 0.860 m (65 %) | 0.50 |
| A | 0.0270 at 0.170 m (60 %) | 0.0120 at 0.870 m (47 %) | 0.45 |

About three quarters of C's 25 mm shift of the neutral point comes from the rear keeping less of its
slope than the front (19 mm), and a quarter from the two acting further forward (front 4 mm, rear
8 mm; 5 mm). The neutral point reaches the CG at a rear/front ratio of 0.49 with the VLM's arms and
0.51 with C's. These C and A figures come from the skin at one iteration (500 for C at 5.1 deg,
which oscillates), not the 300-iteration mean. A setup that loses 37 % on a plain wing cannot
resolve an 8-point difference between two surfaces.

The VLM's side is not secure either (`downwash.json`, post hoc): it puts a downwash gradient of 0.25
on the rear wing, against 0.37 for the far wake of this front wing (an upper-end figure, since the
rear wing sits above that wake). **A 16 % relative loss of rear lift slope removes the VLM's whole
margin.** It also assumes no viscous loss on either surface. Tier 1, with its own downwash model,
already says the margin is zero.

## Which engine checks rest on this
If the margin is wrong, these are affected (none changed):
- **balance** (`balance.py`, `prepare.py`), the important one: it places every design's CG 0.125 MAC
  ahead of the neutral point. Search does this with tier 1; tier 2 (verify, refine) re-balances on
  the VLM's neutral point, which for f00 is about 21 mm (0.13 MAC) behind tier 1's.
- **static** (`check_static`) and **trim** (`check_trim`); through the trimmed loading also
  `stall_order` and `power`.
Layouts with one surface behind another (tandem, canard, tail) are exposed.

## Proposed fix (not implemented)
1. Get a NACA case that passes (prism layers, resolved trailing edge).
2. Then rerun f00 at three or more alphas. A glide test with the CG forward is the other referee.
3. Only then change the engine. Until then, at most: flag in `report.md` a design whose tiers
   disagree on static margin by more than 0.05 MAC (assumed limit). No search slowdown, no frozen
   value touched. Do not retune the margin target to this CFD.

## Corrections to the trial's `report.md`
- "I found no set-up slip" was wrong (two, above). Its numbers, screenshots and tip-vortex "pass"
  come from that setup.
- The neutral point was 19 mm ahead of the reference point (44 mm ahead of the VLM's), not 44 mm
  ahead of the reference point.
- "Lift is about half in every solver" is not evidence: the OpenFOAM half was these errors and the
  mesh. The LBM's shortfall comes from separate code, at low Reynolds number, and stays unexplained.

## Reproduce
`diag/`: `geometry.py`, `vlm_sens.py`, `downwash_check.py` (step 1 and post hoc), `naca.py` (step 2),
`make_stl_fixed.py`, `check_stl.py`, `chain_f00.sh` (run C), `extract_skin.sh`, `analyze.py`,
`forces.py`, `np_parts.py` (steps 4 and 5). Set `PYTHONPATH` to this repo's `plugin/engine/src` (the
shared venv imports another clone). Cases are in WSL under `~/p6diag`; the trial's `~/p6cfd` is
untouched. Criteria: `PROTOCOL.md`, committed before each step, with one exception: the limits for
accepting the fixed STL were written before it was made but committed together with its result
(ec32002). About 2 h of the 4 h; every run under 60 min.

**Inputs:** `results/diag/inputs/` holds f00's `design.yaml`, `brief.yaml`, `requirements.json` and
the tunnel run's `flow` block. Copy that folder somewhere and run `python -m aeroforge build <copy>`
to regenerate `parts/`; the STL made from them passes `check_stl.py` with the same numbers as the one
run C used (checked). The skin files and OpenFOAM cases are not in the repo: the skins were in a
temporary scratchpad and the cases are in WSL, so steps 4 and 5 need a re-export with
`extract_skin.sh` or a new run.
