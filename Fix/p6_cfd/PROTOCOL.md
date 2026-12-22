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
