"""P2 frozen-value snapshot and diff (Fix/plan2.md P2, first build item).

snapshot OUT.json: every value a frozen test compares (reference and random20 decodes under the
baseline_0.3 and baseline_pre_step10 requirements, the stub / sample / winners / p1 requirements,
the winners' genomes decoded) plus tier-1 check margins of the 44 references (sample brief) and of
the 10 p1_ref finalists at both mass bases, and the p1_ref pick's mass items.
diff BEFORE.json AFTER.json OUT.md: old, new and % change per changed number, grouped by section.

Run from plugin/engine with the engine venv python: python ../../Fix/p2_frozen.py snapshot X.json
"""

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from aeroforge.brief import brief_requirements, load_brief
from aeroforge.checks import evaluate
from aeroforge.derive import derive
from aeroforge.genetable import gene_table
from aeroforge.genome import decode
from aeroforge.mass import mass_items
from aeroforge.models import Requirements
from aeroforge.prepare import prepare
from aeroforge.reference import encode, reference_genome, reference_names
from aeroforge.resolve import bounds_of

FIX = Path("tests/fixtures")
TOL_REL = 1e-9


def _json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _decodes(folder: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label in ("sample", "stub"):
        raw = _json(FIX / folder / f"requirements_{label}.json")
        if "lifting_area_m2" in raw:  # pre-step-10 key, migrated as test_baseline_step10 does
            raw["lifting_area_min_m2"] = raw.pop("lifting_area_m2")
        req = Requirements.model_validate(raw)
        out[label] = {
            n: decode(reference_genome(n), req).model_dump(mode="json") for n in reference_names()
        }
    names = [g.name for g in gene_table()]
    req = brief_requirements("stub")
    rand = []
    for physical in _json(FIX / folder / "random20_stub.json")["physical"]:
        genome = encode({})
        for k, name in enumerate(names):
            if name in physical:
                genome[k] = physical[name]
        rand.append(decode(genome, req).model_dump(mode="json"))
    out["random20"] = rand
    return out


def _report(genome: np.ndarray, brief: Any, req: Requirements, basis: str) -> dict[str, Any]:
    try:
        _, r = evaluate(genome, brief, req, 1, basis)  # type: ignore[arg-type]
    except Exception as e:  # noqa: BLE001 - a snapshot records failures as values
        return {"error": f"{type(e).__name__}: {e}"}
    return {c.id: {"margin": c.margin, "passed": c.passed} for c in r.checks}


def _p1() -> dict[str, Any]:
    p1 = FIX / "p1_ref"
    brief = load_brief(p1 / "brief.yaml")
    req = Requirements.model_validate_json((p1 / "requirements.json").read_text("utf-8"))
    finalists = _json(p1 / "finalists.json")["finalists"]
    pick_id = _json(p1 / "verified.json")["order"][0]
    out: dict[str, Any] = {"requirements_rederived": derive(brief).model_dump(mode="json")}
    for basis in ("baseline", "own"):
        out[f"checks_{basis}"] = {
            f["id"]: _report(np.array(f["genome"], float), brief, req, basis) for f in finalists
        }
    pick = np.array(next(f["genome"] for f in finalists if f["id"] == pick_id), float)
    d = prepare(pick, req, brief.payload_mass_kg, bounds_of(brief)).design
    out["pick_id"] = pick_id
    out["pick_mass_items_kg"] = {
        it.name: it.mass_kg for it in mass_items(d, req, brief.payload_mass_kg)
    }
    return out


def snapshot() -> dict[str, Any]:
    """Every frozen and reference value the P2 refreeze can move."""
    sample = load_brief(FIX / "brief_sample.yaml")
    sample_req = derive(sample)
    win = FIX / "winners"
    win_req = Requirements.model_validate_json((win / "requirements.json").read_text("utf-8"))
    winners = sorted(win.glob("winner_*.json"))
    return {
        "requirements": {
            "stub": brief_requirements("stub").model_dump(mode="json"),
            "sample": sample_req.model_dump(mode="json"),
            "winners_rederived": derive(load_brief(win / "brief.yaml")).model_dump(mode="json"),
        },
        "baseline_0.3": _decodes("baseline_0.3"),
        "baseline_pre_step10": _decodes("baseline_pre_step10"),
        "winners_decoded": {
            w.stem: decode(np.array(_json(w)["genome"], float), win_req).model_dump(mode="json")
            for w in winners
        },
        "reference_checks_sample": {
            n: _report(reference_genome(n), sample, sample_req, "baseline") for n in reference_names()
        },
        "p1_ref": _p1(),
    }


def _flat(x: Any, path: str, out: dict[str, Any]) -> None:
    if isinstance(x, dict):
        for k, v in x.items():
            _flat(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _flat(v, f"{path}[{i}]", out)
    else:
        out[path] = x


def _changed(a: Any, b: Any) -> bool:
    if isinstance(a, float | int) and isinstance(b, float | int) and not isinstance(a, bool):
        return abs(a - b) > TOL_REL * max(abs(a), abs(b), 1e-12)
    return a != b


def diff_md(before: dict[str, Any], after: dict[str, Any]) -> str:
    """Markdown table of every changed value, one section per top-level group."""
    fa: dict[str, Any] = {}
    fb: dict[str, Any] = {}
    _flat(before, "", fa)
    _flat(after, "", fb)
    lines = ["# P2 frozen-value diff", ""]
    for group in before:
        keys = sorted(k for k in fa.keys() | fb.keys() if k.startswith(f"{group}."))
        rows = [k for k in keys if _changed(fa.get(k), fb.get(k))]
        lines += [f"## {group}: {len(rows)} of {len(keys)} values changed", ""]
        if rows:
            lines += ["| value | old | new | % change |", "|---|---|---|---|"]
        for k in rows:
            a, b = fa.get(k), fb.get(k)
            pct = ""
            if isinstance(a, float | int) and isinstance(b, float | int) and a:
                pct = f"{100 * (b - a) / abs(a):+.1f}"
            lines.append(f"| {k[len(group) + 1 :]} | {a} | {b} | {pct} |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    """CLI: snapshot OUT | diff BEFORE AFTER OUT."""
    cmd, *args = sys.argv[1:]
    if cmd == "snapshot":
        Path(args[0]).write_text(json.dumps(snapshot(), indent=1, sort_keys=True), "utf-8")
    elif cmd == "diff":
        md = diff_md(_json(Path(args[0])), _json(Path(args[1])))
        Path(args[2]).write_text(md, "utf-8")
    else:
        raise SystemExit("usage: p2_frozen.py snapshot OUT | diff BEFORE AFTER OUT")


if __name__ == "__main__":
    main()
