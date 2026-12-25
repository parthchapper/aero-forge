"""How many evaluations refine may spend on one finalist."""

from dataclasses import dataclass

from aeroforge.constants import number


@dataclass(frozen=True)
class RefineLimits:
    """The most evaluations one finalist may use: on the sizes, on small shape changes, and on the
    wing shrink toward the best cruise. None takes the yaml value (refine_max_decodes,
    refine_shape_decodes, refine_cruise_decodes)."""

    decodes: int | None = None
    shape_decodes: int | None = None
    cruise_decodes: int | None = None

    def resolved(self) -> tuple[int, int, int]:
        """The three limits, with the yaml value where none is set."""
        keys = ("refine_max_decodes", "refine_shape_decodes", "refine_cruise_decodes")
        own = (self.decodes, self.shape_decodes, self.cruise_decodes)
        size, shape, cruise = (
            int(number(k)) if v is None else v for k, v in zip(keys, own, strict=True)
        )
        return size, shape, cruise


YAML_LIMITS = RefineLimits()
