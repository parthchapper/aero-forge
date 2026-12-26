"""Simple shapes of the wingtip joint, and the wing round the end of its spar (dock_joint.py)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from aeroforge.constants import number
from aeroforge.models import Surface, Vec3
from aeroforge.wing_points import mid_half, outline, section_frame, spar_path_m

RULES = "dock_joint_rules"
CONE, BOX, BALL = "cone", "box", "ball"
FAR = 1.0


def rule(key: str) -> float:
    """One number of data/dock_joint_rules.yaml."""
    return number(key, RULES)


@dataclass(frozen=True)
class Shape:
    """A cone or cylinder from a to b, a ball at a, or a box: centre a, size b,
    its back end turned up by r1 [rad]. cut: taken away."""

    kind: str
    a: Vec3
    b: Vec3
    r1: float = 0.0
    r2: float = 0.0
    cut: bool = False

    def volume_m3(self) -> float:
        """Its own volume."""
        if self.kind == BOX:
            return float(np.prod(self.b))
        if self.kind == BALL:
            return 4 / 3 * np.pi * self.r1**3
        long = float(np.linalg.norm(np.subtract(self.b, self.a)))
        return np.pi * long * (self.r1**2 + self.r1 * self.r2 + self.r2**2) / 3

    def points(self) -> np.ndarray:
        """Points all over its outside."""
        a, b = np.asarray(self.a, float), np.asarray(self.b, float)
        if self.kind == BOX:
            g = np.array([[i, j, k] for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 1)])
            c, s = np.cos(self.r1), np.sin(self.r1)
            return a + (g / 2 * b) @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        turn = np.linspace(0, 2 * np.pi, 16, endpoint=False)[:, None]
        if self.kind == BALL:
            up = np.linspace(-np.pi / 2, np.pi / 2, 7)
            ring = np.hstack([np.cos(turn), np.sin(turn), 0 * turn])
            return np.vstack([a + self.r1 * (np.cos(t) * ring + [0, 0, np.sin(t)]) for t in up])
        way = (b - a) / np.linalg.norm(b - a)
        side = np.cross(way, [0.0, 0.0, 1.0] if abs(way[2]) < 0.9 else [1.0, 0.0, 0.0])
        side /= np.linalg.norm(side)
        ring = np.cos(turn) * side + np.sin(turn) * np.cross(way, side)
        share = np.linspace(0, 1, 5)
        return np.vstack(
            [a + t * (b - a) + (self.r1 + t * (self.r2 - self.r1)) * ring for t in share]
        )


class Skin:
    """The wing round the end of its spar."""

    def __init__(self, s: Surface) -> None:
        secs = s.sections[: s.n_structural]
        self.path = np.array(spar_path_m(s))
        self.joint, self.xs, self.od, self.id = (
            self.path[-1],
            s.spar.chord_frac,
            s.spar.od_m,
            s.spar.id_m,
        )
        self.y = np.array([c.le_m[1] for c in secs])
        self.chord = np.array([c.chord_m for c in secs])
        self.frames = np.array([section_frame(s, c) for c in secs])
        self.xy = outline(s)
        half = len(self.xy) // 2
        self.upper, self.lower = self.xy[: half + 1][::-1], self.xy[half:]
        self.back = 1.0 - s.control.chord_frac if s.control is not None else 1.0

    def _section(self, y: float) -> tuple[np.ndarray, float]:
        """(leading edge, chord way, thickness way) and the chord at a place along the span."""
        k = int(np.clip(np.searchsorted(self.y, y), 1, len(self.y) - 1))
        t = float(np.clip((y - self.y[k - 1]) / (self.y[k] - self.y[k - 1]), 0.0, 1.0))
        frame = self.frames[k - 1] + t * (self.frames[k] - self.frames[k - 1])
        return frame, float(self.chord[k - 1] + t * (self.chord[k] - self.chord[k - 1]))

    def middle(self, x: float, y: float) -> tuple[float, float]:
        """(height of the middle of the wing, half its thickness) at x behind and y outward."""
        (le, along, up), c = self._section(self.joint[1] + y)
        u = (self.joint[0] + x - le[0]) / (c * along[0])
        ym, half = mid_half(self.xy, float(np.clip(u, 0.0, 1.0)))
        z = (le + c * (u * along + ym * up))[2] - self.joint[2]
        return float(z), half * c

    def room_m(self, *shapes: Shape) -> float:
        """The least room between the shapes and the skin, counting only what is inside the
        wingtip; less than 0 when something sticks out."""
        q = np.vstack([s.points() for s in shapes if not s.cut])
        p = self.joint + q[q[:, 1] <= 1e-6]
        k = np.clip(np.searchsorted(self.y, p[:, 1]), 1, len(self.y) - 1)
        t = np.clip((p[:, 1] - self.y[k - 1]) / (self.y[k] - self.y[k - 1]), 0.0, 1.0)
        c = self.chord[k - 1] + t * (self.chord[k] - self.chord[k - 1])
        frame = self.frames[k - 1] + t[:, None, None] * (self.frames[k] - self.frames[k - 1])
        off = p - frame[:, 0]
        u, v = (np.einsum("ij,ij->i", off, frame[:, i]) / c for i in (1, 2))
        top = np.interp(u, self.upper[:, 0], self.upper[:, 1])
        low = np.interp(u, self.lower[:, 0], self.lower[:, 1])
        return float((c * np.min([top - v, v - low, u, 1.0 - u], axis=0)).min())

    def beside(self, way: float, deep: float) -> float:
        """The nearest place ahead of (-1) or behind (+1) the spar that is clear of its tube from
        the wingtip to this deep: a swept spar takes more room."""
        at, along, _ = self.tube(-deep)
        half = self.od / 2 / max(abs(along[1]), 0.3)
        return way * float(max(0.0, way * at[0]) + half)

    def tube(self, y: float) -> tuple[np.ndarray, np.ndarray, float]:
        """The spar's middle at y, the way it runs inward, and how far it goes on straight."""
        path = self.path - self.joint
        k = int(np.clip(np.searchsorted(path[:, 1], y), 1, len(path) - 1))
        a, b = path[k - 1], path[k]
        at = a + (b - a) * (y - a[1]) / (b[1] - a[1])
        left = float(np.linalg.norm(at - a))
        return at, (a - b) / np.linalg.norm(b - a), left
