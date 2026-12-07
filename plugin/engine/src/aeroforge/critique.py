"""critique.json of the visual critic v2 (SPEC §7): validated at the boundary, so a score without
named reasons never reaches report.md. It ranks looks only; it cannot change a check or the cap."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from aeroforge.constants import load_table
from aeroforge.errors import InputError

SCORE_MIN, SCORE_MAX = 1, 5
BROKEN_DEFECTS = 1  # a design scoring this on defects looks broken, whatever else it does


class CritiqueError(InputError):
    """critique.json is unreadable or breaks the schema."""


class Scored(BaseModel):
    """One 1-5 score and the sentence that justifies it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    score: int = Field(ge=SCORE_MIN, le=SCORE_MAX)
    why: str

    @field_validator("why")
    @classmethod
    def _named(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("a score needs a reason")
        return v


class Fit(Scored):
    """Fit to the mission: the score plus the named traits it rests on, e.g. 'long endurance ->
    high aspect wing: good'."""

    reasons: tuple[str, ...]

    @field_validator("reasons")
    @classmethod
    def _some(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if not v or any(not r.strip() for r in v):
            raise ValueError("fit needs at least one named reason, none empty")
        return v


class Looks(BaseModel):
    """Critic scores of one finalist."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    coherence: Scored
    proportion: Scored
    strangeness: Scored
    defects: Scored
    fit: Fit


class Critique(BaseModel):
    """Critic output: the pick among the verified finalists, the one that looks least like a
    torpedo with wings, and every finalist's scores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pick: str
    reason: str
    mission: str
    alienness: float | None = Field(default=None, ge=0.0, le=1.0)
    # the brief's own `critic_strangeness_weight` control (user, U8): replaces c(alienness)
    strangeness_weight: float | None = Field(default=None, ge=0.0)
    least_torpedo: str
    scores: dict[str, Looks]

    @model_validator(mode="after")
    def _ids_known(self) -> "Critique":
        for name, fid in (("pick", self.pick), ("least_torpedo", self.least_torpedo)):
            if fid not in self.scores:
                raise ValueError(f"{name} {fid!r} has no scores")
        best = best_id(self)
        if self.pick != best:
            raise ValueError(f"pick {self.pick!r} is not the top total: the scores give {best!r}")
        return self


def strangeness_weight(alienness: float | None) -> float:
    """c(alienness): strangeness counts little for a dial near 0 and fully (or more) near 1;
    1.0 (neutral) when the brief has no dial."""
    row = load_table("constants")["critic_strangeness_weight"]
    if alienness is None:
        return float(row["value"])
    return float(row["a0"]) + (float(row["a1"]) - float(row["a0"])) * alienness


def best_id(c: "Critique") -> str:
    """Finalist with the highest pick total; ties go to the higher defects score, then the
    earlier id in the file."""
    w = (
        c.strangeness_weight
        if c.strangeness_weight is not None
        else strangeness_weight(c.alienness)
    )
    ids = list(c.scores)
    return max(
        ids, key=lambda i: (pick_total(c.scores[i], w), c.scores[i].defects.score, -ids.index(i))
    )


def load_critique(path: Path) -> Critique:
    """Validated critique.json."""
    try:
        return Critique.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError) as exc:
        raise CritiqueError(f"{path}: {exc}") from exc


def pick_total(looks: Looks, strangeness_weight: float) -> float:
    """Pick score: coherence + proportion + c(alienness) x strangeness + defects + fit; a broken
    design (defects 1) is capped at its defects score, so nothing else can carry it."""
    if looks.defects.score <= BROKEN_DEFECTS:
        return float(looks.defects.score)
    return (
        looks.coherence.score
        + looks.proportion.score
        + strangeness_weight * looks.strangeness.score
        + looks.defects.score
        + looks.fit.score
    )
