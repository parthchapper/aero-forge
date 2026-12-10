"""tunnel/<finalist>.md (P4): the tunnel file in words, for the gate and (P7) report.md."""

from __future__ import annotations

from aeroforge.tunnel_model import GapRow, TunnelResult


def _num(v: float) -> str:
    """A table number: four significant figures."""
    return f"{v:.4g}"


def _row(r: GapRow) -> str:
    """One comparison table line; a gap over the flag limit is bold."""

    def gap(pct: float, flagged: bool) -> str:
        return f"**{pct:.0f} %**" if flagged else f"{pct:.0f} %"

    def opt(v: float | None) -> str:
        return "-" if v is None else _num(v)

    return (
        f"| {r.quantity} ({r.unit}) | {_num(r.tunnel)} | {opt(r.tunnel_without_body)} | "
        f"{_num(r.tier1)} | {opt(r.tier1_without_body)} | "
        f"{gap(r.gap_tier1_pct, r.flagged_tier1)} | {_num(r.tier2)} | "
        f"{opt(r.tier2_without_body)} | {gap(r.gap_tier2_pct, r.flagged_tier2)} |"
    )


def _reasons(rows: tuple[GapRow, ...]) -> list[str]:
    """One line per flagged gap with its reason."""
    out = []
    for r in rows:
        for tier, flagged, pct, why in (
            (1, r.flagged_tier1, r.gap_tier1_pct, r.reason_tier1),
            (2, r.flagged_tier2, r.gap_tier2_pct, r.reason_tier2),
        ):
            if flagged:
                out.append(f"- {r.quantity}, tier {tier} ({pct:.0f} %): {why}")
    return out or ["- no gap over the flag limit"]


def tunnel_md(r: TunnelResult) -> str:
    """The tunnel file as markdown: numbers, comparison table, reasons, limitations."""
    d, p, f = r.derived, r.design_point, r.flow
    lines = [
        f"# Wind tunnel: {r.design} / {r.finalist}",
        "",
        f"Flown at {f.speed_ms:.1f} m/s, own mass ({f.weight_n:.2f} N), moments about the aft CG "
        f"(x = {f.moment_ref_m[0]:.3f} m), controls undeflected.",
        "",
        "## Numbers",
        "",
        f"- lift slope {d.cl_alpha_per_rad:.3f} per rad, "
        f"zero-lift alpha {d.alpha_zero_lift_deg:.2f} deg",
        f"- neutral point x = {d.neutral_point_x_m:.3f} m, static margin {d.static_margin:.3f} MAC",
        f"- best L/D {d.best_l_over_d:.1f} at {d.best_l_over_d_alpha_deg:.0f} deg",
        f"- cruise lift CL {p.cl_required:.4f} needs alpha {p.alpha_deg:.2f} deg: CD {p.cd:.5f} "
        f"(induced {p.cd_induced:.5f} + parasite {p.cd_parasite:.5f}), L/D {p.l_over_d:.2f}",
        "",
        "## Bodies",
        "",
        *(f"- {b.name}: {b.treatment}. {b.why}" for b in r.bodies),
        "",
        "## Comparison with the engine",
        "",
        "| quantity | tunnel | no body | tier 1 | no fuselage | gap | tier 2 | no fuselage | gap |",
        "|---|---|---|---|---|---|---|---|---|",
        *(_row(row) for row in r.comparison),
        "",
        "Gaps are a percentage of the engine's value; bold = over the flag limit. `no body` is the "
        "tunnel without the blended chord, `no fuselage` the engine tier without its AeroBuildup "
        "fuselage (both only where the design has a body).",
        "",
        "### Reasons for the flagged gaps",
        "",
        *_reasons(r.comparison),
        "",
        "## Limitations",
        "",
        *(f"- {t}" for t in r.limitations),
        "",
    ]
    return "\n".join(lines)
