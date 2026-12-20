# P5: validation against real aircraft

Reproduce (about 1 min): from `plugin/engine`, `PY -m aeroforge validate tests/fixtures/benchmarks`.
Sources, and which values are published or assumed, are in each
`plugin/engine/tests/fixtures/benchmarks/<name>/spec.yaml`. A blank means nothing was found.

## Read this first

- **P5 gate passed (user, 2026-12-20):** the error table is accepted. No blanket correction factor is
  applied; all three are reported only. Missing mass is modelled as itemized lines instead.
- **The mass target is only partly met.** Within 15 % of the published mass: Apprentice, Bix3 and
  Radian. **Not met: X8 (-42 %) and Ultra Stick (-34 %; -14 % against the maker's 1.5 kg).**
- `refine` on the ten `p1_ref` finalists with the new mass model: **5 of 10 repaired**, against 7 of 10
  before the new lines (4 workers, idle machine). f01, f02 and f03 are blocked by power, f05 by mass,
  f09 by energy. That count depended on machine load through the 420 s
  wall-clock budget per finalist (corrected: the 40 s per-candidate limit was already CPU time).
  P3b removed the dependence; see the CHANGELOG.
- The new lines are assumed values **calibrated** to five aircraft, not validated.
- The engine is still **optimistic** on mass, cruise power, endurance and static margin.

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

## Predicted vs published (mass model before P5)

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

## Missing masses: itemized lines (`missing_mass.py`, own-mass basis only)

| line | value (`constants.yaml`, all assumed) |
|---|---|
| glue, tape, hatches, reinforcement | 50 % of skin + spar + body mass |
| wiring, connectors, switches | 20 % of motor, ESC, battery, avionics and servo mass |
| control linkages and hinges | 15 g per servo |
| landing gear | 13 % of the other masses (without payload), wheeled designs only |

The first three sit at the top of what seemed plausible, because every prediction was low. Gear is
keyed on wheels (`recovery`), not on the layout name: the engine calls all four tailed benchmarks
`conventional` and only two have wheels. No `p1_ref` finalist has wheels.

| aircraft | published kg | before kg (error) | glue | wiring | linkages | gear | after kg (error) |
|---|---|---|---|---|---|---|---|
| Apprentice | 1.39 | 0.85 (-39 %) | 0.15 | 0.11 | 0.08 | 0.11 | **1.29 (-7 %)** |
| Bix3 | 1.20 | 0.72 (-40 %) | 0.13 | 0.09 | 0.08 | - | **1.02 (-15 %)** |
| Radian | 0.83 | 0.66 (-20 %) | 0.16 | 0.07 | 0.05 | - | **0.93 (+12 %)** |
| X8 | 3.36 (maker 2.5-3.0) | 1.49 (-56 %) | 0.23 | 0.20 | 0.03 | - | 1.95 (**-42 %**) |
| Ultra Stick | 1.96 (maker 1.5) | 0.85 (-57 %) | 0.14 | 0.11 | 0.08 | 0.11 | 1.28 (**-34 %**) |

**Why two miss.** Both published masses are instrumented research aircraft. The X8 would need 1.4 kg
more from 0.46 kg of structure and 2 servos; no plausible share reaches that without pushing the
Radian far outside 15 %. No sourced instrumentation mass was available to enter as payload.

The search, `derive`, balance and the baseline basis do not carry these lines, so derived MTOW,
decoded designs and frozen files are unchanged.

**Where the added mass sits (assumed):** at the aft CG of the component list, so the aft CG that the
balance sets and the static check reads does not move, and the CG range only narrows. Placing it
there was necessary: at the full-load CG it pulled the aft CG forward and put six reference designs
above the static band. A real airframe's glue and gear may sit elsewhere.

The lines apply to `check`/`refine` on the own
basis, the wind tunnel, the report's mass table and `validate`.

## Correction factors (report only, not applied)

| quantity | real / predicted | n |
|---|---|---|
| mass, before the itemized lines | 1.78 | 5 |
| mass, left over after them | 1.24 | 5 |
| stall speed | 1.16 | 1 (Ultra Stick) |
| cruise power | 1.79 | 1 (X8) |

`validate` recomputes these. An endurance factor (0.33) would count the power error twice, and the
published endurances are not level-cruise figures.

**To calibrate (user build):** weigh one foam-board airframe and log its cruise power (battery
voltage x current in level flight, with airspeed).

## Errors over 50 %: causes

**Mass (before: X8 -56 %, Ultra Stick -57 %).** The component list had no landing gear, wiring,
linkages, hatches, reinforcement or glue (now added, above). What remains on those two is research
instrumentation and airframe mass the model does not reach: the X8's empty airframe is listed at
0.88 kg in a third-party assembly manual, against 0.46 kg of skin, spar and body. The pack is at
180 Wh/kg, which is high for a LiPo.

**Endurance (+91 to +376 %).** Two causes. (1) Power is under-predicted (next item); at the X8's power
ratio the Ultra Stick error would fall to +6 %. (2) The published figures are not level cruise: even the
X8's *measured* 129 W gives 41 min from the maker's pack against the 25 min claimed, and the
Apprentice figure is a trainer flown with mixed, mostly high, throttle at a speed nobody publishes.

**Cruise power (X8 -44 %, under 50 % but the basis of the reported ratio).** Either drag or propulsive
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
files predate the new mass lines (static margin at a given CG does not depend on mass):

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
and the finalists far below it: the finalists carry much more wing than their 18 m/s cruise needs.
The X8, Bix3 and Ultra Stick rows use published speeds; Radian and Apprentice speeds are assumed.
There is also a separate engine bias in the *level* of L/D (X8: about 9 implied by flight power
against 16-17 predicted).

## P3 follow-up proposal (not implemented): cruise near best-L/D lift

Once a finalist passes every required check, let `refine` shrink the wing (limits: every required
check, the present time budget) and raise cruise CL toward the best-L/D CL. With the new mass model
at 18 m/s; "floor" is the smallest area that still meets stall and hand launch:

| finalist | area now m2 | floor m2 | CL now | CL at floor | best-L/D CL | share of best | speed for 0.9 x best m/s |
|---|---|---|---|---|---|---|---|
| f00 | 0.81 | 0.41 | 0.12 | 0.25 | 0.37 | 66 % | 15.5 |
| f01 | 0.88 | 0.48 | 0.12 | 0.22 | 0.30 | 75 % | 16.4 |
| f02 | 0.85 | 0.44 | 0.14 | 0.27 | 0.37 | 72 % | 16.1 |
| f03 | 0.91 | 0.52 | 0.13 | 0.23 | 0.27 | 85 % | 17.5 |
| f04 | 0.59 | 0.27 | 0.15 | 0.32 | 0.53 | 60 % | 14.7 |
| f05 | 0.91 | 0.41 | 0.13 | 0.29 | 0.50 | 58 % | 14.4 |
| f06 | 0.58 | 0.29 | 0.15 | 0.31 | 0.49 | 63 % | 15.0 |
| f07 | 0.72 | 0.33 | 0.12 | 0.25 | 0.40 | 64 % | 15.1 |
| f08 | 0.77 | 0.36 | 0.13 | 0.27 | 0.44 | 62 % | 14.9 |

Stall and hand launch bind on all nine: **area can drop 43-55 %, which about doubles cruise CL, but
reaches only 58-85 % of best-L/D CL.** The rest needs a lower cruise speed (your brief value) or more
CLmax. Weight, CLmax and best CL are held fixed here (a smaller wing weighs a little less). f09 has
no tunnel result.

## What else the model change affects

- The wind tunnel flies at the own mass, so new runs are heavier than those accepted at the P4 gate.
- `report.md`'s mass table shows the new lines, and its own mass is higher.

## Remaining known biases

1. Mass still reads low on the two instrumented aircraft, and the new shares are calibrated on five
   moulded-foam or balsa airframes. Foam-board designs are untested.
2. Cruise power, stall speed and endurance are uncorrected: power about 44 % low on the X8, stall
   14 % low on the Ultra Stick.
3. `derive`, the search and balance do not carry the new lines, so batteries and wings are sized for
   a lighter aircraft than `check --mass-basis own` then judges. The added mass has an assumed
   position (above), so its effect on balance is not modelled.
4. Power, energy and mass are not in the passable bar; a "passable" design can still miss endurance.
5. Static margin reads high against flight on two of two checkable aircraft.
6. Stall counts the tail in the lifting area and uses clmax of NACA 4-digit sections with a fixed
   0.9 three-dimensional factor; reflex sections cannot be represented.
7. The engine's own checks on the real aircraft, as modelled: static margin outside the band on
   four of five, structure failing on X8, Bix3 and Radian, trim failing on Radian. These aircraft
   fly. Spar sizes and tails are assumed, and the structure check gives foam skin no load path.
8. Avionics are a fixed 0.15 kg, several times a hobby receiver's mass.
9. Propulsive efficiency (0.65 x 0.85 x 0.95) is assumed and unvalidated.
