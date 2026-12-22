# p6-cfd trial: protocol (written before the first run, 2026-12-22)

One time-boxed OpenFOAM trial on the p1_ref pick f00 (half model, symmetry plane at y = 0). No second
round of tuning.

- Solver: OpenFOAM v2606 (apt `openfoam2606`) in WSL2 Ubuntu, simpleFoam, k-omega SST,
  nutUSpaldingWallFunction / omegaWallFunction, 14.4 m/s, rho 1.225, nu 1.46e-5 (assumed). Re on the
  reference chord 0.155 m = 1.5e5.
- Reference: forceCoeffs with Aref = S_ref / 2 = 0.15189 m2 (half model), lRef 0.155 m,
  magUInf 14.4, rhoInf 1.225; freestream U (cos a, 0, sin a), liftDir (-sin a, 0, cos a), dragDir
  (cos a, 0, sin a), a = 5.099 deg (the cruise frame) and 2.0 deg.
- Time box: 60 min from blockMesh to the last iteration at alpha 5.099 (timing.log). If over, the
  surface level goes 4 -> 3 once, then the result stands whatever it is. Alpha 2.0 reuses the mesh and
  starts from the 5.099 solution.
- **Converged** = residuals fell by at least 3 orders (p, Ux, Uy, Uz, k, omega) and CL and CD change by
  less than 1 % over the last 300 iterations.
- **Lift slope pass** = (CL(5.099) - CL(2.0)) / 3.099 within 20 % of the VLM's 0.0704 per deg
  (0.0563 to 0.0845); the VLM CL are 0.2962 and 0.0781.
- **Tip vortex pass** = one compact streamwise-vorticity core of the right sign at the wing tip in the
  wake plane one reference chord behind the tip trailing edge (peak at least 3 times the 95th
  percentile of |omega| elsewhere in the plane, peak within 0.1 m of the tip's y). The mirrored core
  in the picture is the symmetry condition, not a second observation: omega_x flips sign under
  y -> -y.
- Pass = converged AND slope within 20 % AND the vortex core. Pass: export Cp, streamlines and the
  slice to the viewer as a "CFD" toggle. Fail: report why and stop.

# Diagnosis of the f00 disagreement (2026-12-22, 18:16 AST onwards)

Question: which of OpenFOAM and the VLM is right on lift and on stability. Diagnosis only: no engine
change, no tuning to make them agree. Limits: 60 min per run, 4 h in total (deadline 22:16 AST).
Each step's criteria are committed before the step runs.

## Step 1: geometry, no CFD (criteria written before the comparison)
Three geometries of f00: the build's CAD (STEP parts / the STL that was meshed), the CFD mesh's
snapped wall patch (case a51), and the VLM model (`blended_wings(d)` of the same design.yaml).
Compared at spanwise stations on the wing and tail. A **mismatch** is any of:
- chord differs by more than 1 % (CFD wall patch: 2 %);
- leading or trailing edge position differs by more than 1.5 mm in x or z (wall patch: 2.5 mm, one
  surface cell);
- incidence + twist differs by more than 0.2 deg; mean-line camber by more than 0.2 % of chord;
- thickness / chord differs by more than 0.5 % of chord from the design's t/c;
- tip span position differs by more than 2 mm;
- reference area, reference chord or moment point differ from the tunnel file by more than 0.1 %;
  moment point against the design's aft CG by more than 0.5 mm.
Every mismatch is listed, including ones by construction (body sheet, parts left out).
Also the VLM's own sensitivity (script only): spanwise x chordwise resolution doubled and quadrupled,
and the wake aligned with the freestream if the library allows. The VLM counts as **resolution
independent** if the lift slope moves less than 5 % and the neutral point less than 5 % of the chord.

### Step 1 result and the corrected STL (added after step 1 ran, before any new CFD)
Exact CAD against VLM: no mismatch beyond the limits except one tail-tip angle (0.23 deg). **The STL
that was meshed for the trial is not the CAD** (make_stl.py, 0.1 mm tessellation: long sliver
triangles across each panel; thickness, camber and local angle wrong between sections), and the
mesh reproduced it. So the trial's viscous result belongs to a distorted shape. Consequences, fixed
now:
- A corrected STL is made with the same procedure and a finer tessellation (make_stl_fixed.py). It
  is **accepted** if it is watertight and, at all 12 stations, t/c and the mean line are within
  0.2 % of chord and the angle within 0.2 deg of the exact CAD (B-rep).
- The mesh settings, domain and solver settings stay those of the trial.
- The trial's case is kept untouched; runs on the old STL are labelled "old STL".

## Step 2: validate the CFD setup on a NACA 0012 wing (criteria written before the run)
Rectangular half wing, NACA 0012 (the engine's outline generator), square tip, chord 0.155 m (the
reference chord), aspect ratio 7.374 (surface0's), so half span 0.5715 m. Root LE at x = 0.25 m,
z = 0. Same speed, air, background cell, refinement levels, shells, wake and tip boxes, domain box
and solver settings as the trial; STL meshed with an absolute 0.05 mm. Alpha 5 deg, 16 ranks, 600
iterations. Aref = half span x chord = 0.08858 m2, lRef = 0.155 m, moments about the quarter chord.
References: VLM (same library, resolution converged) and Prandtl lifting line (section slope 2 pi).
- **Converged**: CL and CD change less than 1 % over the last 300 iterations.
- **Pass**: CL within 15 % of the VLM **and** of lifting line. Also recorded: CD against induced
  drag plus a flat-plate estimate, y+, cell count.
- Fail: setup suspect. Check domain size, mesh and wall treatment, fix, re-run **once**. If it
  passes only after a mesh fix, the f00 runs of the trial come from an unvalidated setup and f00 is
  rerun with the fixed settings. If it still fails, step 3 is skipped.
