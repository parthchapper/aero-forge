"""Import a slow third-party module on first attribute access, so light commands start fast."""

import importlib
from types import ModuleType


class LazyModule:
    """Stands in for a module; the real import happens on the first attribute read."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._module: ModuleType | None = None

    def __getattr__(self, attr: str) -> object:
        """Resolve attr on the real module, importing it once."""
        if self._module is None:
            self._module = importlib.import_module(self._name)
        return getattr(self._module, attr)


spatial = LazyModule("scipy.spatial")  # scipy loads on first use (0.7 s)
