"""Entry point for `python -m aeroforge`."""

import json
import sys

try:
    from aeroforge.cli import main
except ImportError as exc:  # a missing or broken library: say so in the CLI's own JSON shape
    from aeroforge.plain import SETUP_FIX

    print(
        json.dumps(
            {"error": str(exc), "message": "The engine environment is broken.", "fix": SETUP_FIX}
        )
    )
    sys.exit(3)

raise SystemExit(main())
