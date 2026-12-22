"""Part 2c: would any frozen value move under the proposed rule? Recomputes, writes nothing back.

usage: python frozen.py     writes results/frozen.json
"""

import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from aeroforge.brief import load_brief
from aeroforge.mass import BASIS_BASELINE
from aeroforge.models import Requirements
from aeroforge.reference import reference_genome

import common


def _golden() -> dict:
    return json.loads((common.P1 / "golden_main_baseline.json").read_text("utf-8"))


def _diff(a: dict, b: dict) -> dict:
    """Check margins and body shift that differ by more than 1e-3."""
    am, bm = ({c["id"]: c["margin"] for c in r["checks"]} for r in (a, b))
    out = {
        k: [round(am[k], 4), round(bm.get(k, float("nan")), 4)]
        for k in am
        if not abs(am[k] - bm.get(k, 9e9)) <= 1e-3
    }
    if abs(a["body_shift_m"] - b["body_shift_m"]) > 1e-4:
        out["body_shift_m"] = [round(a["body_shift_m"], 4), round(b["body_shift_m"], 4)]
    return out


def golden_entry(key: tuple[str, str]) -> dict:
    """One golden tier-2 entry: does it reproduce, and does the rule move it?"""
    group, name = key
    g = _golden()
    if group == "tier2":
        brief = load_brief(common.FIXTURES / "brief_sample.yaml")
        req, genome = Requirements.model_validate(g["req"]), reference_genome(name)
    else:
        brief = common.p1_brief()
        req = Requirements.model_validate_json((common.P1 / "requirements.json").read_text("utf-8"))
        rows = json.loads((common.P1 / "finalists.json").read_text("utf-8"))["finalists"]
        genome = np.array(next(r["genome"] for r in rows if r["id"] == name))
    _, plain = common.judge(genome, brief, req, BASIS_BASELINE, size=False)
    _, ruled, info = common.apply_rule(genome, brief, req, BASIS_BASELINE, size=False)
    now, new = plain.model_dump(mode="json"), ruled.model_dump(mode="json")
    return {
        "entry": f"golden {group}/{name}",
        "stored_vs_now": _diff(g[group][name], now),
        "now_vs_rule": _diff(now, new),
        "sm1": info["history"][0]["sm1"],
        "sm2": info["history"][0]["sm2"],
        "rule_stop": info["stop"],
    }


def verified_entry(fid: str) -> dict:
    """One p1_ref/verified.json row (`verify` on the unrefined genome, baseline basis)."""
    brief = common.p1_brief()
    req = Requirements.model_validate_json((common.P1 / "requirements.json").read_text("utf-8"))
    rows = json.loads((common.P1 / "finalists.json").read_text("utf-8"))["finalists"]
    genome = np.array(next(r["genome"] for r in rows if r["id"] == fid))
    stored = next(
        r
        for r in json.loads((common.P1 / "verified.json").read_text("utf-8"))["finalists"]
        if r["id"] == fid
    )
    _, plain = common.judge(genome, brief, req, BASIS_BASELINE)
    _, ruled, info = common.apply_rule(genome, brief, req, BASIS_BASELINE)
    failed = lambda r: [c.id for c in r.checks if not c.passed]  # noqa: E731
    return {
        "entry": f"verified {fid}",
        "stored": stored["failed"],
        "now": failed(plain),
        "rule": failed(ruled),
        "passable": [stored["passable"], plain.passable, ruled.passable],
        "sm1": info["history"][0]["sm1"],
        "sm2": info["history"][0]["sm2"],
        "rule_moves_cg": len(info["history"]) > 1,
        "rule_stop": info["stop"],
    }


if __name__ == "__main__":
    g = _golden()
    keys = [(group, n) for group in ("tier2", "p1_tier2") for n in g[group]]
    with ProcessPoolExecutor(max_workers=5) as pool:
        out = {
            "golden": list(pool.map(golden_entry, keys)),
            "verified": list(pool.map(verified_entry, [f"f{i:02d}" for i in range(10)])),
        }
    common.RESULTS.mkdir(exist_ok=True)
    (common.RESULTS / "frozen.json").write_text(json.dumps(out, indent=1, default=float), "utf-8")
    for rows in out.values():
        for r in rows:
            print(json.dumps(r, default=float))
