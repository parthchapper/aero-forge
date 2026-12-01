# aero-forge: the system as built (main at v1.0.0 + U10, tip 6981c48)

Read from the code, not the plans. Paths are under `plugin/engine/src/aeroforge/` unless noted. PY = `~/.aero-forge/venv/{Scripts/python.exe|bin/python}`. Everything is relative to the repo, so the folder can be copied to another machine; re-run `python plugin/scripts/setup_env.py --dev` there (it builds `~/.aero-forge/venv`).

## Pipeline (one CLI command per stage; stages talk through files in `designs/<id>/`)
| # | stage | modules, main functions | in -> out | time |
|---|---|---|---|---|
| 1 | brief | `brief.py` `load_brief`, `resolve`; `physics_cli.validate_cmd`; hook `plugin/hooks/validate_brief.py` | brief.yaml -> checked Brief | ~2 s |
| 2 | controls | `controls.py` (101 rows from `data/controls.yaml`), `resolve.py` `resolve_controls`, `bounds.py`, `conflicts.py`, `alienness.py`, `plan_cli.py` | brief -> `Bounds` + knobs (user > brief > alienness > randomness > default) | `plan` incl. 20 decodes: ~40-60 s |
| 3 | derive / feasibility | `derive.py` `derive` (Aitken-accelerated MTOW/battery closure on the `conventional` baseline, `_iterate`), `mission_checks.py` | brief -> requirements.json (MTOW, S_min, battery Wh, P1-P6 points, baseline L/D); `InfeasibleError` = exit 1 | tens of s |
| 4 | genome / decode | `genetable.py` (102 genes, `data/genes.yaml`), `genome.py` `decode`, `planform.py`, `layout.py`, `shapes.py`, `facets.py` + `facet_*.py`, `coarse*.py`, `finish.py`, `repair.py`, `project.py` | genome -> frozen pydantic `Design` | smooth ~0.1 s; faceted ~2-3 s (72 % planarisation) |
| 5 | checks | `prepare.py` `prepare`/`prepare_tier2` (balance: body shift, fin scale, incidence; memoised), `mass.py`, `aero.py` (tier 1 AeroBuildup), `tier2.py` (VLM + stall order), `trim.py`, `downwash.py`, `checks.py` `evaluate`/`_report` | Design -> `CheckReport` | tier 1 ~1.7 s cold per candidate; tier 2 not logged separately |
| 6 | search | `search.py` `search` (pyribs CVT archive, 300 cells, 3 emitters, batch 96), `qualifies`, `select`; `search_cli.py` `run_search`; `candidate.py` `evaluate_candidate`; `descriptor.py` (25-D v2), `style.py` + `style_terms.py`; `filters.py`, `funnel.py` | finalists.json (10), history.jsonl | budget 4,000 (about 40 min est.); 700 evals = 7.5 min; 16 spawn workers; `candidate_timeout_s` 120 |
| 7 | verify | `search_cli.run_verify` -> `candidate.verify_candidate` (tier 2 per finalist) | verified.json, `finalists/<id>/{check.json,design.yaml}` | minutes (workers) |
| 8 | looks / critic | `mission_fit.py` (rule 1-5 + reasons), `critique.py`, `plugin/agents/visual-critic.md` (3 views per finalist), `plan_cli check-critique` | critique.json (pick, fit, `least_torpedo`) | ~1 min |
| 9 | deliver | `deliver_cli.build_cmd` (`geom.build_parts` CadQuery, `mesh.tessellate`, `internals.py`/`hardpoints.py`), `render.py`, `panels.py` `write_panels`, `report.py`, `viewer.py`, `flyable.py` (LOOKS-ONLY banner) | parts/*.step, assembly.step/.glb, views/*.png, panels/panels.csv+svg, report.md, viewer.html | U10 `go` total (780 evals, verify, 3 builds, critic): 1,040 s |

Search filters: `bomb_cap` 0.45 on `body_top_share` (rejects before any check, penalised in the objective), `exclude_layouts`, `min_conventional_distance`, `surfaces_allowed`, `tip_joins_allowed`, novelty band (distance to `reference.yaml` + history, in d_min), style floor 0.6. Finalists = passable AND styled AND in band, spread >= d_min; ranked by 0.5 style + 0.5 mission fit. The dial pulls float genes only.

## Checks (`checks.py`, bands in `data/checks.yaml`; pass = margin >= 0)
Mass basis: **everything aerodynamic uses baseline MTOW as weight**: `aero.py:96` (`weight_n = req.mtow_kg * g`) feeds `trim.py:109,115,194`, `aero.py:271,292` and `checks.py:190`; installed power is `req.mtow_kg` x 150 W/kg (`mass.py` `installed_power_w`). Only `check_mass` (`checks.py:165-171`) and the CG (`mass.cg_range`) use the design's own component masses.
| check | tests | threshold | weight |
|---|---|---|---|
| stall `:92` | Vs <= stall_max; launch >= 1.2 Vs | hand stall_max 10 m/s, launch 11 m/s | MTOW |
| trim `:110` | every flown point trims | deflection <= 15 deg, CL <= 0.85 CLmax | MTOW |
| static `:131` | aft-CG static margin | band 0.05-0.20 MAC, target 0.125 (aft CG only) | own CG |
| lateral `:139` | Cn_beta, Cl_beta | Cn_beta >= 0.01 (scale 0.05) | MTOW |
| stall_order `:154` (tier 2) | foremost surface stalls first; peak cl/clmax inboard | <= 70 % semi-span; not on the bar | MTOW |
| mass `:165` | component sum <= MTOW (<= mass_max) | closure >= 0 | **own mass** |
| power `:182` | P_req <= 0.8 P_avail; static T/W | 0.8 x 0.65 x installed; T/W >= 0.5 hand | MTOW |
| energy `:199` | usable 80 % of battery vs need at P2 (loiter) or P3 (range) | >= need; sized at loiter speed, not cruise | MTOW |
| structure `:217` | spar stress at P5/P6, tip deflection | SF 1.5; <= 10 % span | MTOW lift |
| efficiency `:238` | cruise L/D | >= 0.8 x baseline L/D | MTOW |
| fit `:250` | invariants 5-7, prop shaft clearance | >= 0 | geometry |
| payload_view, stowage (`mission_checks.py`) | only when set | join the bar for that run | geometry |
Passable bar = `passable_checks` (static, trim, lateral, stall, structure, fit) + mission checks. mass, power, energy, efficiency, stall_order are not on it; `verify` accepts up to `accept_other_failures_max(r)` of the rest (7 at r 0.5). Failing mass/power/efficiency => report.md and viewer.html carry LOOKS-ONLY.

## Commands
CLI `PY -m aeroforge <cmd>` (exit 0 ok, 1 check failed, 2 bad input, 3 environment; stdout is a JSON summary): `validate`, `controls [--group] [--brief]`, `plan BRIEF [--decode N --seed S]`, `derive`, `search D [--seed --randomness --budget --workers --history]`, `verify D`, `build D [--full] [--finalist F]`, `render D`, `report D`, `check D --tier`, `check-critique D --ids`, `gallery --n --seed [--pin G=L] [--top-by-style]`, `tune-style`, `demo --runs N`. Skill (`plugin/skills/forge/SKILL.md`, guide `controls-guide.md`): `/aero-forge:forge setup | new <mission> | dry <mission> | controls [group] | status | refresh`. `new` = brief + `plan` table -> user says go -> derive -> search (bg) -> verify (bg) -> build+render top 3 -> critic -> report.

## Data files
`data/`: `genes.yaml` (102 genes), `constants.yaml` (all tunables with a source note, `knob_*` rows with r0/r1), `checks.yaml`, `style.yaml` (weights, assumed), `controls.yaml` (101), `layouts.yaml`, `families.yaml`, `reference.yaml` (44 reference designs), `mission_fit.yaml`, `requirements_{stub,small_boxes}.yaml`. State: `~/.aero-forge/` (venv, `history.jsonl`, gate galleries); per design `designs/<id>/`. Fixtures: `tests/fixtures/` (`brief_sample.yaml`, `brief_dash_{80,500}ms.yaml`, `baseline_0.3/`, `baseline_pre_step10/`, `baseline_u2/`, `winners/`, `missions/`, `critique_u7.json`).

## Where a refine stage and a wind tunnel would plug in
- **Refine (post-search)**: new step between `search_cli.run_search` (writes finalists.json) and `search_cli.run_verify` (line 332; reads `finalists[*].genome`, `pool.map(verify_candidate, ...)`). Per-finalist hook: `candidate.verify_candidate` (`candidate.py:177`, returns Candidate + Design). It can reuse `search.search`'s emitters on the 10 genomes and must re-evaluate with `checks.evaluate`.
- **Wind tunnel / CFD**: (a) swap or add a solver in `tier2.tier2` (`tier2.py:202`, returns `AeroResult`, consumed by `checks._report`); (b) add a check function to the `CHECKS` tuple (`checks.py:255`) so it appears in report.md; (c) a standalone post-verify stage on `finalists/<id>/design.yaml` before `deliver_cli.build_cmd` (`deliver_cli.py:169`) or `report_cmd` (`:290`).
- Weight fix belongs at `aero.py:96` (`flight_state`).

## Wind-tunnel / CFD code in git history
None. `git log --all -S` for cfd / openfoam / wind tunnel / xfoil / openvsp finds only commit `c2d8c71` (U0), which copies SPEC.md/SPEC_v3.md where they are listed as out of scope ("OpenVSP, CFD, FEA"). The only solvers are AeroSandbox AeroBuildup (tier 1), VLM (tier 2, `tier2.py`) and NeuralFoil sections.

## Known issues (top 10; CHANGELOG + `Fix/design_eval_coastline.md`)
1. Flight checks use baseline MTOW, not the design's mass (`aero.py:96`): f04 fails mass by 31 % yet passes stall/power/energy.
2. Mass is not on the passable bar and is not a search driver: all 10 coastline finalists fail mass (-8 % to -116 %); wing_area_scale 1-3 hits the span cap while MTOW is closed at S_min.
3. Mass model is inconsistent: faceted wing skins 0.6 kg/m2 vs panel spec 0.8 kg/m2 (4 mm x 200 kg/m3), both 3-5x real foam board; fixed 16 mm spar on every surface.
4. Energy is sized at the loiter speed, not the brief's cruise speed (about 2x the energy at 16 m/s).
5. `stall_order` and static margin are not on the bar; static is checked at the aft CG only; the LOOKS-ONLY banner omits stall_order.
6. Faceted search is slow: decode ~2 s (72 % planarisation); body-size prior leaves 57 % of evaluations over the bomb cap.
7. Alienness dial pulls float genes only, so dial 0 is not conventional.
8. Cut list: 7 of 10 sheets oversize for 1200x800 mm stock, 4 mm slivers, smooth bodies get no panels.
9. Faceted wings use the smooth parent section's clmax (optimistic); style weights and many constants are ASSUMED (no 1.0 marks); U7 marks round inconclusive.
10. Flat-panel upsweep drop 8 % (target 5 %); U2 internals misfit and U3b body creases under 15 deg 26.5 % logged and open; `plan`/`dry` cannot predict mass failure; `setup` takes about 7 min.
