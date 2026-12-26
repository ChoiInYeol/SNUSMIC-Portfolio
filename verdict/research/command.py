"""Studies beside the followed strategies. They write only to cache/research, which git ignores, and need the private price archives of this PC.

    uv run va research bold            # what made big money twice, and the chance to reach a sum with each: --start --save --goal (10,000 won) --years
    uv run va research bold today      # what each of these would hold now, for --money
    uv run va research yearend         # small Korean shares that fell most in December, bought when the year's forced sellers are done
    uv run va research yearend list    # the coming list

What came out of these and of the studies that are finished: docs/ALPHA-FACTORY.md.
"""
from __future__ import annotations

import importlib
import sys

DO = ("bold", "yearend")


def main() -> int:
    asked = sys.argv[1:]
    if not asked or asked[0] not in DO:
        print(__doc__)
        return 0 if asked[:1] in ([], ["--help"], ["-h"]) else 2
    return importlib.import_module(f"verdict.research.{asked[0]}").main(asked[1:])


if __name__ == "__main__":
    raise SystemExit(main())
