"""The base of the frozen models, and the bought parts of a drone (plan 4 T6)."""

from pydantic import BaseModel, ConfigDict, PositiveFloat

Vec3 = tuple[float, float, float]


class Frozen(BaseModel):
    """Base for immutable, strict models."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def drop_unset(model: BaseModel, out: dict, names: tuple[str, ...]) -> dict:
    """The serialised model without those of the named fields that are None."""
    return {k: v for k, v in out.items() if k not in names or getattr(model, k) is not None}


class Stock(Frozen):
    """The bought parts of a finished drone (plan 4 T6), each a name in data/parts.yaml. A part
    without a name stays as the engine calculated it."""

    needs_wh: PositiveFloat  # the battery refine asked for
    battery: str | None = None
    packs: int = 1  # equal packs side by side
    battery_kg: PositiveFloat | None = None
    battery_box_m: Vec3 | None = None
    motor: str | None = None
    motor_kg: PositiveFloat | None = None
    motors_w: PositiveFloat | None = None  # shaft power of all motors together
    esc: str | None = None
    esc_kg: PositiveFloat | None = None
    servo: str | None = None
    servo_kg: PositiveFloat | None = None
    servo_tray_m: Vec3 | None = None  # the tray and the firewall follow the bought part
    motor_can_m: tuple[PositiveFloat, PositiveFloat] | None = None  # length, diameter with room
