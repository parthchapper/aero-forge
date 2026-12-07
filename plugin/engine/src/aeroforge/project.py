"""Project a full-range genome into the control bounds (U5): search seeds are reference genomes,
which must start inside the run's bounds so the first batch keeps their character."""

import numpy as np

from aeroforge.bounds import Bounds
from aeroforge.genetable import gene_table


def project(genome: np.ndarray, bounds: Bounds | None) -> np.ndarray:
    """Genome whose bounded decode reads each gene as the full-range genome does, held inside
    the bounds: a float value is clipped into its range, a label outside the allowed ones becomes
    the first allowed label. Layout presets still apply on decode."""
    if bounds is None:
        return np.asarray(genome, dtype=float).copy()
    out = np.asarray(genome, dtype=float).copy()
    for i, gene in enumerate(gene_table()):
        u = out[i]
        if gene.kind == "choice":
            allowed = bounds.pick.get(gene.name)
            if allowed is None:
                continue
            label = gene.choices[min(int(u * len(gene.choices)), len(gene.choices) - 1)]
            idx = allowed.index(label) if label in allowed else 0
            out[i] = (idx + 0.5) / len(allowed)
        elif gene.name in bounds.num:
            lo, hi = bounds.num[gene.name]
            value = float(np.clip(gene.lo + u * (gene.hi - gene.lo), lo, hi))
            out[i] = 0.5 if hi == lo else (value - lo) / (hi - lo)
    return out
