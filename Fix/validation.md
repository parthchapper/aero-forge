# P5: validation against real aircraft

Reproduce (about 1 min): from `plugin/engine`, `PY -m aeroforge validate tests/fixtures/benchmarks`.
Sources, and which values are published or assumed, are in each
`plugin/engine/tests/fixtures/benchmarks/<name>/spec.yaml`. A blank means nothing was found.

## Read this first

- **Accepting these factors undoes the P3 result on the own-mass basis.** `refine` on the ten
  `p1_ref` finalists (4 workers) repairs **7 of 10 without factors and 0 of 10 with them** (3
  partial). What blocks them is power (6) or energy (4). Before refine, `check --mass-basis own`
  goes from 7/10 passable to 6/10 (f01 now fails structure); mass and power failures, which are not
  in the passable bar, go from 4 to 8 of 10; energy fails 10/10 either way.
- The engine is **optimistic**: aircraft come out too light, with too little drag, too much
  endurance and (where it can be checked) more stable than they really are.
- Only the mass factor rests on five aircraft. **Stall and power factors rest on one aircraft each.**
- The factors come from moulded-foam RC aircraft. aero-forge designs are foam board, so the mass
  factor in particular may not transfer. No aero-forge design has been built and weighed.

## Benchmark set

| aircraft | layout | why | weakest input |
|---|---|---|---|
| Skywalker X8 | flying wing | public flight data, incl. battery power | CG position relative to the wing |
| HobbyKing Bix3 (for the plan's Bixler 2) | pusher trainer | published flight identification; Bixler 2 has almost no data | tail size |
| E-flite Ultra Stick 25e (added) | sport tractor | published flight identification, stall speed | tail size |
| ParkZone Radian | 2 m glider | maker's CG, mass, pack | no speeds published |
| E-flite Apprentice S 15e | high-wing trainer | maker's manual | no speeds published |

No maker publishes tail or chord dimensions for these, so each `design.yaml` holds assumed
geometry (listed in its spec). The aero is flown at the published weight and CG; mass is compared
separately, so a mass error does not leak into the aero numbers.

## Predicted vs published (uncorrected)

| aircraft | mass kg | stall m/s | cruise power W | endurance min |
|---|---|---|---|---|
| X8 | 1.49 vs 3.36 (**-56 %**) | 8.3 vs blank | 72 vs 129 (**-44 %**) | 74 vs 25 (**+196 %**) |
| Bix3 | 0.72 vs 1.20 (-40 %) | 6.8 vs blank | 20 vs blank | 59 vs blank |
| Ultra Stick | 0.85 vs 1.96 (**-57 %**) | 8.6 vs 10.0 (-14 %) | 48 vs blank | 33 vs 17.5 (**+91 %**) |
| Radian | 0.66 vs 0.83 (-20 %) | 5.2 vs blank | 7 vs blank | 92 vs blank |
| Apprentice | 0.85 vs 1.39 (-39 %) | 6.8 vs blank | 27 vs blank | 64 vs 13.5 (**+376 %**) |

Value kinds: X8 mass is research; its speed and power are **derived by us** from the public flight
data (mean airspeed; battery V x I fitted to level flight); its endurance is the maker's
"maximum". The 17.5 and 13.5 min endurances are midpoints of published ranges. Bix3 and Ultra Stick
mass and speeds are research. Radian area and mass are reviewer.
Apprentice mass is the maker's, endurance a reviewer's. The Ultra Stick stall speed comes from a
secondary table with no stated method.

No motor-power figure was usable (X8: only a third-party "400-800 W by payload"). The engine sizes
installed power itself (150 W/kg), so motor power is not validated.

## Correction factors (`data/checks.yaml`, own-mass basis only)

| quantity | factor (real / predicted) | n | applied to | after correction |
|---|---|---|---|---|
| mass | **1.78** | 5 | all mass but the payload | X8 -21 %, Ultra Stick -23 %, Bix3 +8 %, Apprentice +9 %, Radian +42 % |
| stall speed | **1.16** | 1 (Ultra Stick) | stall check | 0 % (fitted to the one point) |
| cruise power | **1.79** | 1 (X8) | power and energy checks | 0 % (fitted to the one point) |
| endurance | none | - | follows from power | X8 +66 %, Ultra Stick +6 %, Apprentice +166 % |

A separate endurance factor (the fit would be 0.33) would count the power error twice, and the
published endurances are not level-cruise figures. The search and `derive` use the baseline basis
and are unchanged.

## Errors over 50 %: causes

**Mass (X8 -56 %, Ultra Stick -57 %).** The airframe model is too light. It counts skin at
0.18 kg/m2 (5 mm foam board), spar tubes and a thin body shell: 0.46 kg for the X8, whose empty
airframe is listed at 0.88 kg in a third-party assembly manual. It has no landing gear, wiring,
linkages, hatches, reinforcement or glue. The pack is at 180 Wh/kg, which is high for a LiPo. Part
of the Ultra Stick gap is research avionics: against the maker's 1.5 kg the error is -44 %.

**Endurance (+91 to +376 %).** Two causes. (1) Power is under-predicted (next item); with the power
factor the Ultra Stick error falls to +6 %. (2) The published figures are not level cruise: even the
X8's *measured* 129 W gives 41 min from the maker's pack against the 25 min claimed, and the
Apprentice figure is a trainer flown with mixed, mostly high, throttle at a speed nobody publishes.

**Cruise power (X8 -44 %, under 50 % but the basis of the factor).** Either drag or propulsive
efficiency is optimistic. With the engine's efficiency chain (0.52) the measured 129 W implies
CD about 0.024; the engine predicts 0.014. One data point cannot separate the two.

**Static margin (Bix3: engine tiers +258 and +358 %, tunnel +429 %).** See below. The cause is **not established**: the assumed tail
size alone moves the margin by about ±0.04, and the published values carry wide bands.

## Carry-over 1: which tier matches real static margin?

Static margin at the published CG and cruise speed, every method at the same CG:

| aircraft | derived by us from flight identification | tier 1 | tier 2 | tunnel |
|---|---|---|---|---|
| Bix3 | 0.045 (about 0.01-0.08), half VLM* | 0.206 | 0.161 | 0.238 |
| Ultra Stick | 0.149 (M_w bound 21 %) | 0.187 | 0.235 | 0.283 |
| X8 (CG station assumed) | 0.106 (wind tunnel 0.031) | 0.058 | 0.078 | 0.096 |
| Radian | blank | 0.221 | 0.223 | 0.263 |
| Apprentice | blank | 0.208 | 0.200 | 0.256 |

\* The Bix3 lift slope was fixed at the thesis's own vortex-lattice value, so this reference is
**not independent of a VLM**. The X8 and Ultra Stick ratios are ours, from published coefficients.

`p1_ref` finalists (nine with a tunnel file), same CG for all three; band 0.05 to 0.20. These tunnel
files were made **before** the correction factors (they do not change static margin at a given CG):

| | f00 | f01 | f02 | f03 | f04 | f05 | f06 | f07 | f08 |
|---|---|---|---|---|---|---|---|---|---|
| tier 1 | -0.026 | 0.052 | 0.202 | 0.135 | 0.060 | 0.211 | 0.310 | 0.153 | 0.194 |
| tier 2 | 0.131 | 0.112 | 0.065 | 0.125 | 0.125 | 0.135 | 0.124 | 0.125 | 0.125 |
| tunnel | 0.117 | 0.148 | 0.192 | 0.147 | 0.160 | 0.159 | 0.236 | 0.161 | 0.176 |

**Answer: neither tier is shown to be better.** On the two aircraft with an identified margin and a
known CG, the mean absolute error is 0.100 for tier 1 and 0.101 for tier 2; tier 1 is closer on the
Ultra Stick, tier 2 on the Bix3. All three methods read **more stable than flight** there. The X8
goes the other way, but its CG station relative to the wing is assumed (2 cm moves the margin by
0.056), so it says nothing absolute. Tier 2 differs from the tunnel about as much as tier 1 does
(mean 0.051 vs 0.057 over the finalists).

**Recommendation (your decision, nothing switched):** keep tier 1 in the search. Tier 2 would slow
the search and the benchmarks do not show it is more accurate. The more important finding: a design
the engine calls 0.125 may really be **much less**; on the two checkable aircraft the engine tiers
read 0.04 to 0.16 high, which would leave anywhere from about -0.04 to 0.09. Balance the first flight forward of the engine's
CG, or raise `static_margin_target` (a frozen-value change, so not made).

## Carry-over 2: cruise L/D far below best L/D

| | cruise CL | best-L/D CL | cruise L/D / best L/D |
|---|---|---|---|
| benchmarks (tunnel) | 0.22-0.47 | 0.36-0.67 | **0.88-0.93** |
| `p1_ref` finalists (tunnel) | 0.08-0.11 | 0.27-0.53 | **0.33-0.48** |

**Answer: design sizing, not engine bias.** The same engine puts real aircraft near their best L/D
and the finalists far below it: the finalists carry much more wing than their 18 m/s cruise needs
(area set by the stall and hand-launch limits, light predicted weight). The X8, Bix3 and Ultra
Stick rows use published speeds; Radian and Apprentice speeds are assumed. Two notes: the mass
factor raises finalists' cruise CL by up to 1.78 times (payload is not scaled), which closes part
but not all of the gap; and there is a
separate engine bias in the *level* of L/D (X8: about 9 implied by flight power against 16-17
predicted).

## What else the factors change

- **The P4 wind tunnel now flies the corrected weight** (it uses the own-mass basis). New tunnel
  runs have a higher cruise CL, so different cruise L/D and comparison rows from the ones accepted at
  the P4 gate. Carry-over 2 above uses the earlier files.

## Remaining known biases

1. Mass after correction still spreads from -23 % to +42 %: one factor cannot fit airframes built
   differently. Foam-board designs are untested.
2. Stall and power factors are single points, and each is applied to every layout.
3. `derive`, the search and the baseline basis carry no correction, so batteries and wings are still
   sized with the optimistic numbers. Own-basis energy therefore fails widely.
4. Power, energy and mass are not in the passable bar; a "passable" design can still miss endurance.
5. Static margin reads high against flight on two of two checkable aircraft.
6. Stall counts the tail in the lifting area and uses clmax of NACA 4-digit sections with a fixed
   0.9 three-dimensional factor; reflex sections cannot be represented.
7. The engine's own checks on the real aircraft, as modelled: static margin outside the band on
   four of five, structure failing on X8, Bix3 and Radian, trim failing on Radian. These aircraft
   fly. Spar sizes and tails are assumed, and the structure check gives foam skin no load path.
8. Avionics are a fixed 0.15 kg, several times a hobby receiver's mass.
9. Propulsive efficiency (0.65 x 0.85 x 0.95) is assumed and unvalidated.
10. Spars are still sized at the uncorrected mass but the own-basis structure check loads them at the
    corrected one, so some structure failures come from that mismatch. Spar sizing was left alone: it
    also drives the baseline verify and the frozen `p1_ref/verified.json`.
11. The power factor was fitted at level cruise but multiplies the drag power at every flown point of
    the power check.
