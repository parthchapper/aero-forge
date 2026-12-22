# User gates waiting for review

Steps P6-P12 ran unattended (2026-12-21). Each step was merged when its numeric targets were met
or close; the user gates below were not waited for. Review them in any order. Commands run from
`plugin/engine` with the venv's Python (`PY`); `D` is a design folder.

## P6: Wind tunnel tab (plan2 P6 gate): PASSED by the user, 2026-12-22

Look at: the pick's `viewer.html`, tab **Wind tunnel**.

- Make one on your machine from the committed reference (no search):
  `PY -m aeroforge refine D`, `verify D`, `tunnel D --finalist F`, `build D --full`, `render D`,
  `report D` with D holding `brief.yaml` (= `tests/fixtures/missions/p1_coastline.yaml`) and
  `finalists.json`, `requirements.json`, `verified.json` from `tests/fixtures/p1_ref/`.
- Pass if: red (net suction on the upper side) on the wings, CL rising as the alpha slider moves
  up, the streamlines turning round the tips, and the limitations note visible.
- Known: three.js loads from cdn.jsdelivr.net, so the page needs a network connection (plan2 said
  offline; not changed, see CHANGELOG P6).
