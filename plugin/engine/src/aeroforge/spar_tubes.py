"""Sized spar tubes in a decoded design (P2): put them in, read them out."""

from aeroforge.models import Design, Spar, SparTube


def with_spar_tubes(d: Design, tubes: tuple[SparTube, ...]) -> Design:
    """d with each named surface's spar replaced by its sized tube (the chord fraction stays).
    Decode's tube is the ceiling: the largest stock tube the section holds, and a trial decode
    (the fin scaling in prepare) can hold a narrower one, so a sized tube that is not narrower
    than decode's is not used. A tube for a surface d does not have is ignored: prepare decodes
    before the fin it may add exists."""
    if not tubes:  # the search: nothing to do on every decode
        return d
    wanted = {t.surface: t for t in tubes}
    surfaces = []
    for s in d.surfaces:
        t = wanted.get(s.name)
        if t is not None and t.od_m < s.spar.od_m:
            spar = Spar(od_m=t.od_m, id_m=t.id_m, chord_frac=s.spar.chord_frac)
            surfaces.append(s.model_copy(update={"spar": spar}))
        else:
            surfaces.append(s)
    return d.model_copy(update={"surfaces": tuple(surfaces)})


def spar_tubes_of(d: Design) -> tuple[SparTube, ...]:
    """The tube of every surface of d, in surface order."""
    return tuple(SparTube(surface=s.name, od_m=s.spar.od_m, id_m=s.spar.id_m) for s in d.surfaces)
