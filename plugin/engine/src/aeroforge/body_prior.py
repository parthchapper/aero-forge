"""Search prior on body size (U9): the first batch's random genomes draw a slimmer body and a
larger wing than uniform, because uniform draws put about two thirds of all designs over the bomb
cap on small-wing briefs. Applied only where the search draws its starting genomes, so
`random_genomes`, the gallery and the calibrated tests keep the uniform table. Pure."""

import numpy as np

from aeroforge.constants import number
from aeroforge.genetable import gene_table


def slimmed(genomes: np.ndarray) -> np.ndarray:
    """genomes with body_width_ratio squeezed into its lower share and wing_area_scale into its
    upper share (constants prior_body_width_share, prior_wing_area_floor); other genes untouched."""
    names = [g.name for g in gene_table()]
    out = genomes.copy()
    w, a = names.index("body_width_ratio"), names.index("wing_area_scale")
    out[:, w] = out[:, w] * number("prior_body_width_share")
    floor = number("prior_wing_area_floor")
    out[:, a] = floor + (1.0 - floor) * out[:, a]
    return out
