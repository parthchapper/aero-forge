# aero-forge Plan 3: printable parts and organic internal structure (P8–P12, release 1.2)

Moved here from `plan2.md` when that plan finished at P7. **Nothing in this plan is merged, and no
step has passed its user gate.** Order: P8 → P9 → P10 → P11 → P12 (tag v1.2.0). A fresh session must be
able to run any step from this file and the repo alone.

## Context (read first, every step)

**What aero-forge is.** A Claude Code plugin (`plugin/`) plus a Python engine
(`plugin/engine/src/aeroforge/`). A mission sentence becomes a brief with up to 15 controls; a search
finds 10 finalists; the engine delivers CAD, a panel cut list, `report.md` and `viewer.html`. Setup,
commands and the module map are in `CLAUDE.md`.

**State at v1.1.0.**
- Flow: search → refine → verify → tunnel (3 shown) → build → render → critic → `build --full` → report.
- `search` judges at the brief's baseline mass (tier 1). `refine` and `verify` judge at the design's
  own mass (tier 2, VLM) and apply the CG rule (`cg_rule.py`): the lower of the tier-1 and tier-2 static
  margins must reach 5 %, unless that breaks another required check.
- One build method exists: foam-board sheet skins with a catalogue carbon spar.
- Known limits: the wind tunnel is VLM; CFD is unvalidated (parked on `p6-cfd`); the stability methods
  disagree; mass was within 15 % on 3 of 5 real aircraft (`Fix/validation.md`); no design has been flown.
  Printed mass has never been compared with a real printed part.

**What `p8-wip` contains** (4080dc0, branched from p7-wip at 8a62e27; 2 commits, code and tests):
- brief fields `build_method` (foam | print | hybrid), `printer`, `hybrid_wings`, `print_materials`, and
  four controls for them (105 in all);
- `materials.yaml`, `printers.yaml`, `part_materials.yaml`: every value is assumed;
- `print_build.py` (one material per part class), `print_mass.py` (shell, assumed 5 % infill, root
  joints, mounts, bumpers; own-mass basis only), `print_report.py` ("Build and materials" section);
- `tests/test_p8_build.py`, 10 tests.

**What `p9-wip` contains** (38dca98, one commit named "WIP recovered", on top of p8-wip):
- `print_orient.py` (up direction and turn on the bed), `print_split.py` (cut planes, dowel holes, spar
  channel), `print_pieces.py` (pieces of a design) and 18 assumed constants;
- **not there:** any test, any CLI command or caller, the STL/STEP export, `manifest.csv`, the glue lap
  geometry (a constant only), the assembly order.

**What is untested.**
- p8-wip has not been run against v1.1.0. It branched before the P6 viewer, the CG rule, the stability
  section and the new default budget were merged, so merge main into it first and run the full standard
  tier. Its byte-identical foam test covers the item list and requirements, not a whole run. Its user
  gate (material assignment and printed mass on the P1 pick) has not been held.
- p9-wip has no tests at all, and nothing has been opened in a slicer.
- P10, P11 and P12 are not started.

**p9's volumes are unreliable: do not use them for mass, print time or filament.** Seen by reading
the code, not measured: `print_split._one()` and `print_pieces.channel_cut()` keep only the largest
solid after a cut and silently drop the others, so material can vanish where a cut plane or the spar
channel leaves several solids; `split()` skips a cut that leaves one side empty without saying so; and
`Printed.dowels` gives every piece the hole count of the whole part. Write the plan's volume test
(pieces = part minus holes, within 1 %) first, and expect it to fail.

**Terms.** *Baseline mass*: `req.mtow_kg` from `derive`. *Own mass*: the sum of the component masses.
*Passable bar*: the checks a finalist must pass. *Frozen values*: `tests/fixtures/baseline_*`, `winners/`
and `reference.yaml` outputs. *Test brief*: `tests/fixtures/missions/p1_coastline.yaml`; gates decode
the finalists in `tests/fixtures/p1_ref/`.

**Rules for every step.**
- Branch `pN-wip` from main (P8 and P9: merge main into the existing branch; no rebase, no force-push).
  Commit after each build item. Log progress in `CHANGELOG.md`.
- Merge and push only after the user's gate passes, then run `/aero-forge:forge refresh`.
- Every Decision has a recommended option. If nobody answers, take it and say so at the top of the
  step's CHANGELOG entry.
- Stop and ask before changing a frozen or reference value, or anything that slows the search.
- Assumed constants go in yaml, marked assumed. No silent dead controls.
- Tests: the step's own tests and the quick tests while building, then one full run in the cloud
  (`run_tests.py --cloud`, see CLAUDE.md), never waited for. Gates never re-run a search.
- `Fix/SYSTEM_BAREBONES.md` and `Fix/plan.md`, named in older text, are not in this repo.

---

Goal: deliver the pick as 3D-printable STL and STEP files split by material, with load-driven organic internal structure in place of the fixed carbon spar. The rules above apply.

**Time budget (hard).** Everything in 1.2 runs on the pick only, never on all finalists, so the search is unchanged. The print-split plus structure generation must add ≤30 min on the measured machine (well under the 5 h ceiling). Any step that measures more stops and reports. Every heavy operation has a resolution knob in yaml, and the default meets the budget.

**Feasibility decisions (made here, so steps don't stall).**
- Organic structure is an implicit (SDF) lattice, graded by load, meshed with marching cubes. Full topology optimisation (SIMP and similar) is out of scope: hours per part.
- Structural verification uses beam theory with lattice properties from the Gibson–Ashby scaling, cross-checked by one small linear FEA per part (scikit-fem, coarse tetra mesh). No nonlinear or buckling FEA (logged as a limitation).
- Structures are produced as STL (mesh). STEP keeps the outer shells, joints and mounts only, because lattices in B-rep are impractically slow and large. This is stated in the manifest.
- New Python deps must be pip-installable on Windows: scikit-image (marching cubes), trimesh plus manifold3d (mesh booleans), scikit-fem. Add them to `setup_env.py`; the 1.1 setup rule applies.

---

## P8: Build method and materials

Read: `mass.py`, `geom.py`, `panels.py`, `deliver_cli.py`, controls.yaml, `Fix/validation.md`.

**Decision A.**
- A1 (recommended): a new brief control `build_method`: foam (1.x behaviour, cut list) | print | hybrid (printed fuselage, joints and mounts; foam or printed wings). Default foam, so nothing changes unless it's asked for.
- A2: print only.

Build:
- `data/materials.yaml` (all `# assumed` until the user confirms):
  - LW-PLA (foamed): density, modulus, strength, print-speed factor.
  - PLA and PETG.
  - CF-nylon (PA-CF) for motor mounts and spar roots.
  - TPU for bumpers and skids.
  - Carbon rod/tube for optional inserts.
- Material assignment rules: skins → LW-PLA; motor mounts, wing roots and servo mounts → PETG or PA-CF; nose and skid bumpers → TPU. User-overridable per part class.
- Printer profile `data/printers.yaml`: bed X/Y/Z (default 256³ mm), nozzle, max wall/skin thickness, minimum feature. A brief control `printer` selects it.
- Mass model for print: shell volume × density per material, plus the lattice (P10, until then an assumed infill fraction). Refine (P3) uses it when `build_method` ≠ foam.

Tests:
- `build_method: foam` gives byte-identical output to main.
- Printed mass of a box body = shell volume × density.
- Every part class gets exactly one material.

**User gate:** `report` on the P1 reference pick with `build_method: print`. The user checks the material assignment and printed mass.

---

## P9: Print splitting and joints

Read: `geom.py` (`build_parts`), `mesh.py`, the P8 printer profile.

Build:
- Split each part that exceeds the bed into sections. Cut planes go at ribs or stations, never through mounts. Use the fewest pieces that fit, with an assumed 5 mm margin. Use CadQuery for the B-rep splits.
- Joints on each cut: alignment dowel holes (for a 3 mm carbon pin or a printed pin) plus a glue lap (assumed 8 mm). Mounts keep bolt holes sized to the hardware list.
- Print orientation per piece: a heuristic that minimises overhang area and keeps the longest dimension in X/Y. Skins are printed vertically for wings (standard LW-PLA wing practice).
- Output layout: `designs/<id>/print/<material>/<part>_<n>.stl` and `.step`, plus `print/manifest.csv` with piece, material, bed fit, orientation, volume, mass, estimated print time (volume ÷ material flow rate, `# assumed`), and joint partners.
- An assembly order list in report.md.

Tests:
- Every piece fits the bed in its chosen orientation.
- STL meshes are watertight (trimesh `is_watertight`) and STEP is valid.
- The volume of the pieces equals the unsplit part, minus the joint holes, within 1%.
- Split time for the pick ≤10 min.

**User gate:** open 3 STL pieces in a slicer (Bambu Studio, PrusaSlicer or Cura). Pass = they import cleanly, sit on the bed in the given orientation, and the dowel holes line up between neighbours.

---

## P10: Organic internal structure

Read: `checks.py` (structure check, P5/P6 loads), `mass.py`, the P9 pieces, the P8 materials.

**Decision A.**
- A1 (recommended): a load-graded gyroid lattice inside each wing, tail and body shell, plus a solid "spine" band where the beam-theory bending stress is highest (the spar replacement, merged into the lattice, not a separate tube).
- A2: a load-path rib network (a Voronoi or truss of struts sized by bending moment). This looks more like bone, but meshing it is more fragile.
- A3: a hybrid of A1 plus an optional carbon rod insert channel when the lattice can't carry the load.

Build:
- Load field: from the structure check's P5/P6 lift distribution (span-wise shear and bending moment), plus the motor-mount and landing loads (`# assumed` g-factors). It gives the required local relative density ρ\*(x).
- Lattice: an SDF gyroid with its thickness graded so the Gibson–Ashby stiffness/strength matches ρ\*(x). Clamp ρ\* between a minimum printable density and solid. Intersect with the inner offset of the shell (wall thickness from P8), then mesh with marching cubes at a voxel size from yaml (default 1.0 mm; coarsen automatically if the time budget would be exceeded, and report it).
- Merge the shell and lattice into one manifold STL per piece (manifold3d). Joints and mounts stay solid.
- Verification:
  1. Beam check with the effective section properties: stress at SF 1.5, tip deflection ≤10% span.
  2. One coarse linear FEA per main load-bearing piece (scikit-fem). Report the max von Mises stress and the deflection, and flag any disagreement with the beam check over 30%.
  If either fails, raise ρ\* locally and repeat (max 3 iterations), or, under A3, add a rod channel.
- The mass model uses the real lattice volume. This replaces the fixed 16 mm spar for `build_method` print/hybrid. The foam method keeps the catalogue spar from P2.
- Reported in report.md: lattice mass per part, min/max density, the FEA vs beam table, voxel size used, and time.

Tests:
- A uniform-density gyroid cube's volume fraction matches the target within 5%.
- Graded density is monotone with the load along the span.
- Output meshes are watertight and printable (min wall ≥ 2× nozzle).
- On a cantilever test beam, scikit-fem deflection is within 15% of the analytic value.
- Structure generation for the pick ≤20 min total (fail the test and report if it's over).

**User gate:** open one wing piece in a slicer in cut/section view. Pass = the lattice is visible and denser near the root, the slicer reports no errors, and report.md shows the structure passing at SF 1.5.

---

## P11: Print view and integration

Read: `viewer.py`, `report.py`, SKILL.md.

Build:
- A "Print" tab in viewer.html: pieces coloured by material, an exploded view with an assembly-order slider, and a section-plane slider showing the internal lattice (decimated mesh, size-capped, `# assumed` 20 MB total viewer).
- `/forge new` with `build_method: print` or `hybrid` runs P9–P10 on the pick after refine/verify/tunnel. The controls table shows the extra time estimate before "go".
- report.md gets a Print section: manifest summary, total print time and filament per material, hardware list (pins, bolts, rods), assembly order, limitations (no buckling FEA, lattice only in STL).

Tests:
- End to end on the test brief with `build_method: print`, and the total added time is measured (≤30 min).
- `build_method: foam` runs are unchanged.

**User gate:** the P1 reference brief with `build_method: print`. Pass = the Print tab works, the manifest makes sense to the user, and the total run time is reported.

---

## P12: Release 1.2

Build: version 1.2.0, README (print workflow, recommended printer and material settings, limitations), CHANGELOG release section.

Tests: one full run in the cloud (`run_tests.py --cloud`) and all 1.2 tests.

**User gate:** a clean-install run (1.0 U10 acceptance method) with `build_method: print`, then print one small wing section to check fit and the lattice in reality. Pass = it prints and the dowels align. Tag `v1.2.0`, then push.
