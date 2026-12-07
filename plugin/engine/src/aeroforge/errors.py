"""Exception types shared by the command line."""


class InputError(ValueError):
    """A command-line input file is unusable; reported as JSON with exit code 2."""


class SpecError(InputError):
    """A design.yaml or requirements.json is unusable."""


class GeometryError(RuntimeError):
    """A part could not be built as one valid solid."""

    def __init__(self, part: str, reason: str) -> None:
        super().__init__(f"{part}: {reason}")
        self.part = part
        self.reason = reason


class MeshError(RuntimeError):
    """A part could not be tessellated to a mesh matching its solid."""
