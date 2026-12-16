"""Allow running repolens via `python -m repolens`."""

from __future__ import annotations

import sys

from repolens.cli import main

if __name__ == "__main__":
    sys.exit(main())
