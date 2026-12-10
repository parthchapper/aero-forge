# P4 gate: wind tunnel comparison (p1_ref)

Read the f00 comparison table. Pass = every gap over 20% has a stated, believable reason. f01 and f03 follow for context.

# Wind tunnel: p1_ref / f00

Flown at 18.0 m/s, own mass (12.49 N), moments about the aft CG (x = 0.660 m), controls undeflected.

## Numbers

- lift slope 3.903 per rad, zero-lift alpha 0.56 deg
- neutral point x = 0.690 m, static margin 0.117 MAC
- best L/D 15.7 at 6 deg
- cruise lift CL 0.0774 needs alpha 1.69 deg: CD 0.01203 (induced 0.00047 + parasite 0.01157), L/D 6.43

## Bodies

- body0: blended_into_wings. flat-panel body: blended into the wings as a flat sheet

## Comparison with the engine

| quantity | tunnel | no body | tier 1 | no fuselage | gap | tier 2 | no fuselage | gap |
|---|---|---|---|---|---|---|---|---|
| cl_alpha (1/rad) | 3.903 | 3.814 | 4.295 | 4.284 | 9 % | 3.864 | 3.853 | 1 % |
| static_margin (MAC) | 0.1168 | 0.1642 | -0.02629 | -0.003627 | **544 %** | 0.1313 | 0.1569 | 11 % |
| cd_cruise (-) | 0.01203 | 0.01201 | 0.01286 | 0.01059 | 6 % | 0.0127 | 0.01042 | 5 % |
| l_over_d_cruise (-) | 6.434 | 6.447 | 6.02 | 7.309 | 7 % | 6.099 | 7.435 | 5 % |

Gaps are a percentage of the engine's value; bold = over the flag limit. `no body` is the tunnel without the blended chord, `no fuselage` the engine tier without its AeroBuildup fuselage (both only where the design has a body).

### Reasons for the flagged gaps

- static_margin, tier 1 (544 %): measured: tier 2 (VLM, as the tunnel) agrees with the tunnel within 11%; tier 1 is the AeroBuildup estimate

## Limitations

- inviscid vortex lattice of thin lifting surfaces: no body thickness, no separation, no stall (valid only well below stall; sweep -4 to 14 deg)
- drag = VLM induced drag + the engine's parasite estimate (AeroBuildup profile drag and the facet drag of flat-panel bodies), two columns in the sweep
- body0: flat-panel body: blended into the wings as a flat sheet
- controls undeflected and the aircraft untrimmed: moments are about the aft CG
- delta_cp is the pressure difference across the lifting sheet (lower minus upper), not a Cp per side
- velocity field: finite vortex core of 12.7 mm (a single radius, 5 % of the reference chord); the loads use none
- reference area is the engine's lifting area; the blended body's extra lift counts against it

# Wind tunnel: p1_ref / f01

Flown at 18.0 m/s, own mass (14.96 N), moments about the aft CG (x = 0.792 m), controls undeflected.

## Numbers

- lift slope 3.204 per rad, zero-lift alpha 0.61 deg
- neutral point x = 0.833 m, static margin 0.148 MAC
- best L/D 13.0 at 6 deg
- cruise lift CL 0.0859 needs alpha 2.17 deg: CD 0.01454 (induced 0.00068 + parasite 0.01387), L/D 5.91

## Bodies

- body0: blended_into_wings. flat-panel body: blended into the wings as a flat sheet

## Comparison with the engine

| quantity | tunnel | no body | tier 1 | no fuselage | gap | tier 2 | no fuselage | gap |
|---|---|---|---|---|---|---|---|---|
| cl_alpha (1/rad) | 3.204 | 3.181 | 3.376 | 3.367 | 5 % | 3.205 | 3.196 | 0 % |
| static_margin (MAC) | 0.1484 | 0.1432 | 0.05197 | 0.07683 | **186 %** | 0.1115 | 0.1379 | **33 %** |
| cd_cruise (-) | 0.01454 | 0.01454 | 0.01537 | 0.01335 | 5 % | 0.01506 | 0.01303 | 3 % |
| l_over_d_cruise (-) | 5.909 | 5.909 | 5.592 | 6.434 | 6 % | 5.707 | 6.594 | 4 % |

Gaps are a percentage of the engine's value; bold = over the flag limit. `no body` is the tunnel without the blended chord, `no fuselage` the engine tier without its AeroBuildup fuselage (both only where the design has a body).

### Reasons for the flagged gaps

- static_margin, tier 1 (186 %): measured: on the wings alone the tunnel (0.1432) and tier 2 (0.1379) agree within 4%, both being VLM; tier 1 is the AeroBuildup estimate
- static_margin, tier 2 (33 %): measured: tier 2 adds an AeroBuildup fuselage that the tunnel's thin sheet does not model; tier 2 without it gives 0.1379 (8% from the tunnel)

## Limitations

- inviscid vortex lattice of thin lifting surfaces: no body thickness, no separation, no stall (valid only well below stall; sweep -4 to 14 deg)
- drag = VLM induced drag + the engine's parasite estimate (AeroBuildup profile drag and the facet drag of flat-panel bodies), two columns in the sweep
- body0: flat-panel body: blended into the wings as a flat sheet
- controls undeflected and the aircraft untrimmed: moments are about the aft CG
- delta_cp is the pressure difference across the lifting sheet (lower minus upper), not a Cp per side
- velocity field: finite vortex core of 13.8 mm (a single radius, 5 % of the reference chord); the loads use none
- reference area is the engine's lifting area; the blended body's extra lift counts against it

# Wind tunnel: p1_ref / f03

Flown at 18.0 m/s, own mass (15.05 N), moments about the aft CG (x = 0.776 m), controls undeflected.

## Numbers

- lift slope 2.738 per rad, zero-lift alpha 0.31 deg
- neutral point x = 0.823 m, static margin 0.147 MAC
- best L/D 12.3 at 6 deg
- cruise lift CL 0.0832 needs alpha 2.08 deg: CD 0.01405 (induced 0.00066 + parasite 0.01339), L/D 5.92

## Bodies

- body0: blended_into_wings. flat-panel body: blended into the wings as a flat sheet

## Comparison with the engine

| quantity | tunnel | no body | tier 1 | no fuselage | gap | tier 2 | no fuselage | gap |
|---|---|---|---|---|---|---|---|---|
| cl_alpha (1/rad) | 2.738 | 2.699 | 3.026 | 3.021 | 10 % | 2.714 | 2.709 | 1 % |
| static_margin (MAC) | 0.1469 | 0.1454 | 0.1346 | 0.1478 | 9 % | 0.1249 | 0.1397 | 18 % |
| cd_cruise (-) | 0.01405 | 0.01406 | 0.01455 | 0.01323 | 3 % | 0.01428 | 0.01294 | 2 % |
| l_over_d_cruise (-) | 5.922 | 5.918 | 5.717 | 6.289 | 4 % | 5.828 | 6.428 | 2 % |

Gaps are a percentage of the engine's value; bold = over the flag limit. `no body` is the tunnel without the blended chord, `no fuselage` the engine tier without its AeroBuildup fuselage (both only where the design has a body).

### Reasons for the flagged gaps

- no gap over the flag limit

## Limitations

- inviscid vortex lattice of thin lifting surfaces: no body thickness, no separation, no stall (valid only well below stall; sweep -4 to 14 deg)
- drag = VLM induced drag + the engine's parasite estimate (AeroBuildup profile drag and the facet drag of flat-panel bodies), two columns in the sweep
- body0: flat-panel body: blended into the wings as a flat sheet
- controls undeflected and the aircraft untrimmed: moments are about the aft CG
- delta_cp is the pressure difference across the lifting sheet (lower minus upper), not a Cp per side
- velocity field: finite vortex core of 15.9 mm (a single radius, 5 % of the reference chord); the loads use none
- reference area is the engine's lifting area; the blended body's extra lift counts against it

