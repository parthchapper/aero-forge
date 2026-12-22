"""Turn results/*.json into the tables of stability.md and the draft report.md sections (part 2d).

usage: python render.py     writes results/tables.md and report_sections.md
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLOOR, CAP = 0.05, 0.20  # the engine's static margin band


def pct(x: float) -> str:
    return f"{100 * x:.1f}"


def limits(r: dict) -> dict:
    """CG limits (x, m) of the design as refined, at the worst flown point.

    Aft: the lower method at 5 %. Forward: where the higher method reaches 20 %, or further forward
    to hold the design's own CG range or its payload travel, never past the trim/stall limit."""
    b, lim = r["base"], r["limits"]
    c, x = b["c_ref"], b["cg_aft_x"]
    sms = [*b["tier1"].values(), *b["tier2"].values()]
    aft = x + (min(sms) - FLOOR) * c
    cap = x + (max(sms) - CAP) * c
    own = min(b["cg_fwd_x"], aft - (x - b["cg_fwd_x"]))  # room for the payload travel
    fwd = max(min(cap, own), lim["fwd_limit_x"] or -9.0)
    return {"aft": aft, "fwd": fwd, "cap": cap}


def margins3(r: dict) -> list[float]:
    """Cruise static margins at the design's aft CG: tier 1, tier 2 and, unless refused, tunnel."""
    s = [r["base"]["tier1"]["P3"], r["base"]["tier2"]["P3"], r["tunnel"]["sm"]]
    return [v for v in s if v is not None]


def table_a(rows: list[dict]) -> str:
    out = [
        "| design | status | tier 1 cruise | tier 2 cruise | VLM tunnel | spread | tier 1 worst "
        "point | tier 2 worst point | neutral points, mm behind nose (T1 / T2 / tunnel) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        b, c, n = r["base"], r["base"]["c_ref"], r["nose_x"]
        s = margins3(r)
        nps = [b["cg_aft_x"] + v * c - n for v in s]
        out.append(
            f"| {r['id']} | {r['status']} | {pct(s[0])} | {pct(s[1])} | "
            f"{pct(s[2]) if len(s) > 2 else 'refused'} | "
            f"{pct(max(s) - min(s))} | {pct(min(b['tier1'].values()))} | "
            f"{pct(min(b['tier2'].values()))} | {' / '.join(f'{1000 * v:.0f}' for v in nps)} |"
        )
    return "\n".join(out)


def table_b(f00: dict) -> str:
    out = [
        "| CG moved forward | tier | static margin (min to max) | static | trim | stall | "
        "stall order | power | largest elevator | elevator at launch |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in f00["shifts"]:
        for t in ("tier1", "tier2"):
            v, m = s[t], s[t]["margins"]
            order = f"{m['stall_order']:+.2f}" if "stall_order" in m else "n/a"
            out.append(
                f"| {s['shift_mm']:.0f} mm | {t[-1]} | {pct(v['static'][0])} to "
                f"{pct(v['static'][1])} % | {m['static']:+.2f} | {m['trim']:+.2f} | "
                f"{m['stall']:+.2f} | {order} | {m['power']:+.2f} | "
                f"{v['max_deflection_deg']:.1f} deg | {v['launch_deflection_deg']:+.1f} deg |"
            )
    return "\n".join(out)


def table_c(rows: list[dict]) -> str:
    out = [
        "| design | status now | CG moves forward of the wings by | tier 1 / tier 2 after | "
        "trim, stall (lower tier) | fails after | stays REPAIRED |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        q, b = r["rule"], r["base"]
        last = q["history"][-1]
        moved = 1000 * (last["sm2"] - q["history"][0]["sm2"]) * b["c_ref"]
        keep = "-" if not r["was_repaired"] else ("yes" if not q["failed"] else "NO")
        trim = min(q["margins"]["trim"], q["tier1_trim"])
        stall = min(q["margins"]["stall"], q["tier1_stall"])
        out.append(
            f"| {r['id']} | {r['status']} | {moved:.0f} mm | "
            f"{pct(last['sm1'])} / {pct(last['sm2'])} | {trim:+.2f}, {stall:+.2f} | "
            f"{', '.join(q['failed']) or 'none'} ({q['stop']}) | {keep} |"
        )
    return "\n".join(out)


def section(r: dict) -> str:
    """Draft `report.md` section of one design."""
    b, lim, n = r["base"], limits(r), r["nose_x"]
    mm = lambda x: f"{1000 * (x - n):.0f}"  # noqa: E731
    names = ("tier 1 (AeroBuildup)", "tier 2 (VLM)", "wind tunnel (VLM)")
    s = dict(zip(names, margins3(r), strict=False))
    spread = max(s.values()) - min(s.values())
    lines = [f"## Balance and stability: {r['id']}", ""]
    if not r["was_repaired"]:
        lines += [
            f"This design is **{r['status']}**: it fails other checks, so do not build it "
            "from this section alone.",
            "",
        ]
    at = r["limits"]["at_aft_limit"]
    if min(at.values()) < 0:
        lines.append("- **CG range to use: none passes.** Trim or stall fails at the aft limit.")
    else:
        lines.append(
            f"- **CG range to use: {mm(lim['fwd'])} to {mm(lim['aft'])} mm behind the "
            "nose, in every loading** (payload in and out). At the aft end the lower method "
            "still gives 5 %. Trim and stall pass throughout, in both tiers."
        )
    if lim["cap"] > lim["fwd"] + 5e-4:
        where = (
            "over this whole range"
            if lim["cap"] >= lim["aft"]
            else (f"ahead of {mm(lim['cap'])} mm")
        )
        lines.append(
            f"- Nose-heavy {where}: the higher method reads more than 20 %, the top of the "
            "engine's band. That is stable, with a slower response to the elevator."
        )
    own = f"{mm(b['cg_fwd_x'])} to {mm(b['cg_aft_x'])} mm"
    over = 1000 * (b["cg_aft_x"] - lim["aft"])
    where = (
        f"its aft end is **{over:.0f} mm behind the aft limit: move the battery forward**"
        if over > 0.5
        else "its aft end is inside the aft limit"
    )
    lines.append(f"- The design as delivered balances at {own}; {where}.")
    lines += [
        "- How far the methods disagree (static margin at cruise, aft CG): "
        + ", ".join(f"{k} {pct(v)} %" for k, v in s.items())
        + f". Spread {pct(spread)} % of the mean chord, or {1000 * spread * b['c_ref']:.0f} mm of "
        "CG position. Tier 2 and the tunnel are the same kind of method, so their agreement is not "
        "a second opinion."
        + (
            ""
            if r["tunnel"]["sm"] is not None
            else f" The wind tunnel gave no figure: it refused this design "
            f"({r['tunnel']['refused']})."
        ),
        "- **Glide test before powered flight.** None of these figures has been measured. Start at "
        "the forward end and move the CG back in small steps.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    rows = [json.loads(p.read_text("utf-8")) for p in sorted((HERE / "results").glob("f??.json"))]
    f00 = next(r for r in rows if r["id"] == "f00")
    tables = "\n\n".join(["### a", table_a(rows), "### b", table_b(f00), "### c", table_c(rows)])
    (HERE / "results/tables.md").write_text(tables + "\n", "utf-8", newline="\n")
    head = (
        "# Draft `report.md` sections (part 2d)\n\nRendered by `render.py` for the designs as "
        "refined, before any CG rule. Not wired into the engine.\n\n"
    )
    text = head + "\n".join(section(r) for r in rows)
    (HERE / "report_sections.md").write_text(text, "utf-8", newline="\n")
    print(tables)


if __name__ == "__main__":
    main()
