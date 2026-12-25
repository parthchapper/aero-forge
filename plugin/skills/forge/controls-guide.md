# Mission to controls (the procedure behind `/forge new`, `/forge team`, `/forge dry`, `/forge controls`)

PY and the engine-call rules are in SKILL.md. Read this file once per run.

## A. Turn the mission into `D/brief.yaml`
1. **Required fields** (ranks 1–6): `payload_mass_kg`, `payload_box_m`, `span_max_m`, `cruise_speed_ms`, one of `endurance_min` / `range_km`, `launch`. Take what the sentence states; ask only for what is missing, all in one AskUserQuestion call. Mark every value the user gave as `# asked: <what>`.
2. **Controls.** Look the sentence up in the cue table below. Set a control only when the words match its cue or the user named it. Anything not matched stays at its default: never add a control "to be safe".
   - **At most 15** controls in total (each line of `controls:` plus each optional brief field you set), unless the user named more themselves. If more match, keep the lowest ranks (biggest effect) and say what you dropped.
   - **Ranges by default** (`[lo, hi]` inside the control's range); an exact value only when the user stated a number.
   - **Tag every line** `# from: "<the user's words>"`.
   - **Brief fields** (`alienness`, `randomness`, `seed`, `launch`, `recovery`, `dash_speed_ms`, `stall_max_ms`, `cruise_speed_tolerance`, `n_limit`, `gust_ms`, `altitude_m`, `mass_max_kg`, `efficiency_floor`) go at the top level of the brief. Every other control goes under `controls:`.
   - Quote `"on"` / `"off"` values. Never invent a `seed`.
3. **Alienness.** "alien", "weird", "never seen", "unlike anything" with no number: ask once for `alienness` (0.5 bold, 0.8 strange, 1.0 alien). With a number or a clear degree ("strangest thing that flies" = 1.0), set it without asking. Limit to tell the user if they want the opposite: the dial pulls float genes only, so `alienness: 0` is *less far from* a conventional aircraft, not a conventional one. For that, set `layout: conventional` and `body_style: smooth`.
4. Need a control that is not in the cue table? `PY -m aeroforge controls --group <mission|search|body|wing|layout|pods>` lists the group with `meaning`, `effect` and `cues`; `PY -m aeroforge controls` lists all.

## B. Check before anything runs
5. Write the brief (a hook validates it on write; fix and rewrite on a complaint).
6. `PY -m aeroforge plan D/brief.yaml --decode 0` (about 20 s; writes nothing). Read the JSON:
   - exit 2 → `error` names the conflicting controls. Show that line, propose the fix, ask once.
   - exit 1 (`feasible: false`) → the mission as stated cannot be built: `check` and `reason` say why (for example power at a 500 m/s dash, or a wing too big for the stowage box). Show that reason **before** any search, with one concrete fix (a lower dash speed, a bigger box, a catapult launch). Do not search until the user changes the mission or says to go on anyway.
   - `over_limit`, or names in `untagged` → fix the brief first.
   - `warnings` not empty (feasible but risky: for example the dash power needs several times the installed power) → show each warning in full, with its needed power and its 2-3 fixes, **above the table** and again in the go question. The user may still say go; the delivered design is then labelled LOOKS-ONLY if it fails mass, power or efficiency.
   - `derive_notes` / `span_max_m` below the brief's: say it (the stowage box lowers the span limit).
7. Show the user the table (one AskUserQuestion call, at most 4 questions): columns **control | value or range | words it came from**, then the mission figures (MTOW, span limit, any note), then **expected run time**: `time_estimate.total_min` with its `source` (measured on this machine, or assumed when no run is recorded yet) and the slowest stages. When `total_min` is over `target_min`, add that `--budget <budget_for_target>` would fit it; the user chooses. One option is always **go**; the others are "edit a control" and "change the mission". An edit is another round of steps 5–6, then ask again. Nothing runs until the user says go.

## C. Modes
- `new`: A, B, then the run in SKILL.md.
- `dry`: A, B with no question, then `PY -m aeroforge plan D/brief.yaml` (decodes 20 genomes inside the controls' bounds, no search). Reply with the table, the feasibility verdict, and `dry_run` (decoded of genomes, body styles, top notes). Stop.
- `controls [group]`: `PY -m aeroforge controls [--group G]`. Print rank order (rank = how much the control changes the drone): **rank | control | range | default | wired in | meaning**. `wired_in` is the step that made it work ("0.3" = it existed before the 1.0 upgrade); "not yet (U7)" means the control is accepted but has no effect. Add the alienness limit from A3. Default controls to show: the group if one is given, else all 101 (say how many).

## D. A team (`/forge team`)
D1. **Types.** Give each kind of drone a short name (`carrier`, `mini`, `mapper`; a-z, 0-9, `-`, `_`). The same drone several times is **one** type with copies, never several types. At most 6 types. When one drone could do it all, say so: `team-plan` answers that in `plain_test`.
D2. **Briefs.** For each type write `T/<type>/brief.yaml` by part A (at most 15 controls each). Leave `endurance_min` and `range_km` out unless the user gave one: the job sets them. A mini takes `launch` and `cruise_speed_ms` from its carrier. Mission words about one drone ("the minis look strange") go into that type only.
D3. **`T/team.yaml`**, written before the briefs (a hook checks every file as it is written):
```yaml
mission: "Patrol 10 km of coast with one carrier and two small camera drones on its wings"
job: {kind: route, length_km: 10, revisit_min: 60}   # one of the four kinds below
types:
  carrier: {copies: auto, propellers: 4, carries: {mini: 2}}
  mini: {alienness: 0.8, does: take the close photos}
```
| the mission says | job |
|---|---|
| patrol, follow a coast, road or pipeline | `kind: route`, `length_km`, `revisit_min`, `closed: true` for a loop |
| map, survey or search an area | `kind: area`, `area_km2`, `strip_m` (what the camera sees across), `time_limit_min` |
| visit, inspect or photograph places | `kind: points`, `count`, `spacing_km`, `minutes_each`, `time_limit_min` |
| always one in the air, relay, watch | `kind: always_on`, `distance_km`, `turnaround_min` |

   Ask only for job numbers the mission lacks, together with the missing brief fields, in one AskUserQuestion call.
   - `copies`: a number the user gave, else `auto` (what the job needs). A mini fills its carriers: leave it out.
   - `carries: {mini: 1}` or `{mini: 2}` for "mothership", "carrier", "docks", "on its wings"; `side: left` or `right` for a single mini; `air_docking: false` when they only leave and never come back.
   - `propellers`: only when the user gives a number. A carrier's counts **all while docked** (2 to 5); any other type has 1 to 3.
   - `does`: what the minis are for, in a few words that follow "The minis" (`take the close photos`). It is in the first line of the team's report. `job_min`: a mini's own job; `landing_km`: a landing place nearer than the base. `controls`, `alienness` and `seed` here win over the type's brief.
D4. **Check and show.** `PY -m aeroforge team-plan T` (writes nothing; exit 2 = give `message` and `fix`; exit 1 = a type cannot be done: show its reason and one fix, before any design). Show its `table` as it is, the `plain_test` line, the reason in `counts` for every `auto`, each type's `notes`, and the controls of each type with the words they came from. Time: `expected_min` for everything as usual, or the user's limit as `--minutes`. When `plain_test` says the job needs only one type, put that in the question. One question for the whole team: **go**, "edit", "one drone instead", "change the mission".
D5. **Changing one drone afterwards.** Everything else stays.
   - Another finalist: `PY -m aeroforge team-pick T mini=f03`, then `team-finish T`.
   - A new design ("make the minis stranger"): change that type in `T/team.yaml` (`alienness` up by 0.2, at most 1.0, or its `controls`), run `team-plan T`, say what changes, then `team-run T --only mini` (with `--minutes` when the user has a limit), the critic for that type, `team-finish T`. If the carrier no longer passes with the new mini, `team-finish` names the check: tell the user.

## Cue table (mission words to controls; ranks in the engine table)
| words | controls |
|---|---|
| alien, weird, never seen, unlike anything | `alienness` (ask for a number, A3) |
| stealthy, angular, low-signature | `body_style: faceted`, `edge_alignment: strict`, `airfoil_facets: [3, 5]` |
| flat panels, N panels, cut from board | `body_style: faceted`, `body_panel_count: N` |
| long endurance, loiter, hours | `wing_area_scale: [1.5, 3]`, `s0_aspect_ratio: [10, 20]` |
| fast, dash, sprint | `fam_sweep_deg: [30, 55]`, `wing_area_scale: [1, 1.3]`, `dash_speed_ms` if a number is given |
| camera, survey, mapping, inspect, look ahead | `payload_view: down` (forward or side if the sentence says so) |
| fits in a car, backpack, case | `stowage_box_m` (ask the size) |
| hand launch, throw | `launch: hand` |
| rough field, grass landing | `recovery: skid`, `belly_flat_frac: [0.5, 1]` |
| windy, coast, gusty | `gust_ms` raised, `n_limit` raised |
| quiet | `prop_direction: pusher`, `prop_z_frac: [0.3, 0.8]` |
| flat, wide, lifting body | `body_width_ratio: [1.5, 2]`, `roof_pitch_deg: [10, 25]` |
| no tail, tailless | `layout: flying_wing`, `fin_policy: none` |
| no body, all wing | `body_on: "off"`, `box_layout: wing_root` |
| many wings, stacked wings | `surfaces_allowed: [3, 4]` |

## Worked examples
1. "map farmland for 2 hours with a 0.5 kg camera looking down, fit in my car boot, about 40 flat panels, look alien": `alienness: 0.9`; under `controls:` `payload_view: down`, `stowage_box_m`, `body_style: faceted`, `body_panel_count: 40`, `wing_area_scale: [1.5, 3]`, `s0_aspect_ratio: [10, 20]`. The box (1.0 m) is shorter than the span limit, so the box wins: say so. With a hand launch and 2 hours `plan` may report this infeasible (stall: the 1.0 m span holds too little wing): show the reason and offer a bigger box, a catapult launch or a shorter endurance.
2. "dash at 60 m/s, angular like a stealth jet, no vertical tail": `dash_speed_ms: 60`, `body_style: faceted`, `edge_alignment: strict`, `airfoil_facets: [3, 5]`, `fin_policy: none`, `fam_sweep_deg: [30, 55]`, `wing_area_scale: [1, 1.3]` (the "dash" cue), `alienness` asked.
3. "carry 2 kg 50 km and be the strangest thing that still flies": `payload_mass_kg: 2`, `range_km: 50`, `alienness: 1.0`, nothing else.
