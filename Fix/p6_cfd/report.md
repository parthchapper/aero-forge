# p6-cfd trial: OpenFOAM on the p1_ref pick f00 (2026-12-22)

**Result: fail.** Converged forces and a clear tip-vortex core, but the lift slope is 45 % below the
VLM's, far outside the 20 % band. Per the rules of the trial nothing was exported to the viewer and
there was no second round. The protocol is in `PROTOCOL.md` (written before the first run).

## Setup (as run)
- OpenFOAM v2606 (apt `openfoam2606`) in WSL2 Ubuntu on this PC (22 threads, 15 GB), 16 MPI ranks.
- Half model of f00 from the build's STEP parts (body, both wings, both tail halves, fin; **propeller
  left out**), fused and cut at y = -2 mm (`make_stl.py`): watertight, 60,900 triangles.
- Domain x -0.8..2.8 m, y 0..1.5 m, z -1.2..1.2 m (half span 0.564 m, chord 0.155 m); symmetry plane
  at y = 0; one far-field patch with freestreamVelocity / freestreamPressure. 40 mm background
  cells, surface level 4 (2.5 mm cells), feature edges level 5, 6 mm and 30 mm distance shells, a
  level-2 wake box and a level-3 tip box. No prism layers (y+ 30 to 100 from surface cells instead).
- simpleFoam, k-omega SST, nutUSpaldingWallFunction, omegaWallFunction, SIMPLEC, linearUpwind;
  14.4 m/s, rho 1.225, nu 1.46e-5 (assumed; Re on the chord 1.5e5), turbulence intensity 0.5 %,
  nut/nu 10. Freestream tilted by alpha in the body frame: U (cos a, 0, sin a) (same as the VLM
  frames). forceCoeffs: Aref = S_ref / 2 = 0.15189 m2, lRef 0.155, magUInf 14.4, rhoInf 1.225,
  CofR from the tunnel file.

## Numbers
| | alpha 5.099 | alpha 2.0 |
|---|---|---|
| cells | 1,616,674 (same mesh) | same |
| meshing (blockMesh to snapped mesh) | 203 s | reused |
| solver, 16 ranks | 600 iterations, 1,426 s (2.4 s each) | 500 iterations, about 1,000 s |
| y+ on the airplane (min / mean / max) | 1.16 / 38.6 / 124 | 1.12 / 39.9 / 128 |
| CL (CFD) | **0.1445** | **0.0235** |
| CL (VLM, cruise frame / 2 deg) | 0.2962 | 0.0781 |
| CD (CFD) | 0.0310 | 0.0252 |
| CL change over the last 300 iterations | 0.001 % | 0.04 % |
| final initial residuals Ux / Uy / Uz / p / k / omega | 8e-6 / 1e-5 / 1e-5 / 8e-7 / 4e-5 / 4e-5 | 6e-6 / 2e-5 / 1e-5 / 7e-7 / 4e-5 / 4e-5 |

- Time box: about 3.4 min of meshing plus 24 min of solving at alpha 5.099, about 28 min of compute;
  the elapsed time from the first blockMesh to the end of the solver was about 33 min, because
  three set-up errors cost restarts (MPI needed `--use-hwthread-cpus`; the fields lacked
  processor-patch entries; `restore0Dir` is not in this install). `reconstructPar` does not work on
  a mesh made by `snappyHexMesh -parallel` (no addressing), so everything was post-processed in
  parallel. No coarsening was needed.
- Mesh quality: max non-orthogonality 64.9, max skewness 7.5 (5 faces over the limit 4; one of the
  checkMesh checks fails). Not fixed: the run was stable.
- **Converged**: forces yes (flat to 1e-5 relative); residuals dropped 4.4 to 6.1 orders for p, U, k,
  but only 1.9 orders for omega, which starts at 3e-3 (its final value 4e-5 is as small as k's). By
  the protocol's wording ("every residual 3 orders") omega is a miss; I take the forces as the
  working criterion, as the user's pass rule says "converged forces".
- **Lift slope**: (0.1445 - 0.0235) / 3.099 = **0.0390 per deg**, against 0.0704 (VLM): -44.5 %.
  Pass band 0.056 to 0.084. **Fail.**
- **Tip vortex: pass.** Wake plane 1 chord (0.155 m) behind the outer wing tip's trailing edge,
  normal to the freestream: one compact core of omega_s c / U = +3.9 at y = 0.558 m (tip 0.562 m),
  vorticity outboard of the fuselage everywhere else below 1; peak / 95th percentile = 340. At
  alpha 2 the core is 1.1 (same place), as expected from the lower lift. The mirror half in
  `cfd_alpha5_wake_slice.png` is the symmetry plane, not a second observation.

## Why it fails, and what is not known
- The CFD lift is not lower because of a set-up slip that I could find: Aref is the half area, the
  directions match the VLM frames (alpha 2 and 5.1 both ordered correctly, CL zero at about 1.4 deg
  against the VLM's 0.9 deg), the domain is 2.7 half spans wide, and forces are flat.
- The lift is about half in **every** solver run this session: LBM at Re 87 (0.166 at 5.1), LBM at
  Re 20,000 (0.071), this OpenFOAM run (0.144). Only the VLM says 0.296. The areas match (CAD wing
  upper-surface area 0.173 m2 + the body sheet 0.033 against the VLM wing's 0.199; tail 0.132
  against 0.144).
- Front / rear of the centre of reference (the same split applied to the VLM panels): CL front /
  rear = 0.1242 / -0.1007 (2 deg) and 0.1996 / -0.0551 (5.1 deg) in the CFD; 0.0666 / 0.0114 and
  0.2023 / 0.0920 in the VLM. Both parts have a CFD slope of about 55 % of the VLM's, so the
  shortfall is not located in one part by this split.
- Candidate causes, **none tested**: (1) viscous effects at Re 1.5e5 on thick sections with a wall
  function (separation near the trailing edge, laminar bubbles) that an inviscid thin-sheet model
  cannot see; (2) the VLM's blended flat body sheet and thin sheets overstating lift on this
  swept-forward planform; (3) the 2.5 mm surface cells under-resolving the leading edges. An
  Euler (inviscid) run on the same mesh would separate (1) from (2) and (3); it was not run because
  the trial allows no second round.
- Limits of this trial: one mesh (no mesh study), wall functions at Re 1.5e5, steady RANS (no
  shedding), propeller and internals left out, nu assumed.

## Reproduce
`make_stl.py <design> half.stl`, `make_case.py <tunnel/f00.json> half.stl <case> <alpha> 4 16`,
copy the case into the WSL home, `run_case.sh <case> 16 <iterations>`, `post.py <case> <alpha>`.
Notes: run `mpirun` with `--use-hwthread-cpus`; field files need a `"proc.*"` entry; the final
write is at the last multiple of 250, so the "latest time" of the 600-iteration run is 500;
`post.py` reads the sampled surfaces from `postProcessing/sampleSurfaces/<time>/`.
