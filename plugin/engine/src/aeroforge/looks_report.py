"""report.md section on looks: the style score, the rule-based mission fit with its named reasons,
and the visual critic's scores for this finalist when critique.json has them (SPEC §7)."""

from aeroforge.critique import Critique
from aeroforge.mission_fit import mission_fit
from aeroforge.models import Brief, Design
from aeroforge.style import features, packaged_model, score

CRITIC_SCORES = ("coherence", "proportion", "strangeness", "defects")


def _critic_rows(c: Critique, finalist: str) -> list[str]:
    """The visual critic's scores and fit reasons for one finalist."""
    looks = c.scores.get(finalist)
    if looks is None:
        return [f"- visual critic: no scores for {finalist} in critique.json"]
    parts = ", ".join(f"{n} {getattr(looks, n).score}" for n in CRITIC_SCORES)
    rows = [
        f"- visual critic (mission: {c.mission}): {parts}, fit {looks.fit.score}/5"
        f" ({looks.fit.why})",
        *[f"  - fit reason: {r}" for r in looks.fit.reasons],
    ]
    if c.least_torpedo == finalist:
        rows.append("- the critic named this the finalist least like a torpedo with wings")
    return rows


def looks_rows(b: Brief, d: Design, finalist: str, critique: Critique | None) -> list[str]:
    """Markdown rows of the looks section."""
    fit = mission_fit(b, d)
    rows = [
        f"- style score {score(features(d), packaged_model()):.3f} (ranks designs; it never"
        " overrides the bomb cap or a check)",
        f"- mission fit {fit.score:.1f}/5 (rule-based, from the brief):",
        *[f"  - {r.text}" for r in fit.reasons],
    ]
    return rows + (_critic_rows(critique, finalist) if critique is not None else [])
