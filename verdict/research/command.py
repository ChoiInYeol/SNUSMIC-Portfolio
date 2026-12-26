"""Experiments beside the followed strategy. They read what the site reads, as it was on the plan's last day, and write only to cache/research, which git ignores.

    uv run va research plan                  # what was fixed beforehand, and the data now
    uv run va research fetch                 # official filings, interest rates and long market records, once (some minutes); kept in cache/research/sources
    uv run va research input templates DIR   # empty files for forecasts and results, a made-up example and how to fill them in
    uv run va research input check FILE ...  # what of such files can be used, and why the rest cannot
    uv run va research earnings              # more money in held shares whose profit rose, against the same tilt drawn by lot
    uv run va research earnings FILE ...     # the same with forecasts, from files that `input check` accepts
    uv run va research funding               # the strategy and the Nasdaq 100 on borrowed money
    uv run va research goal                  # the chance to reach a sum, and what is left when luck is bad
    uv run va research compare               # both studies together: tilt, mix, loan and costs one after the other
    uv run va research turns                 # the growth, the rate and the month at which a loan stops paying

Results and how to read them: docs/RESEARCH.md. The conditions: verdict/research/manifest.toml.
"""
from __future__ import annotations

import contextlib
import importlib
import sys

DO = {"plan": "manifest", "fetch": "sources", "input": "earnings", "earnings": "tilt", "funding": "funding", "goal": "goal", "compare": "compare", "turns": "turns"}


def main() -> int:
    asked = sys.argv[1:]
    if not asked or asked[0] not in DO:
        print(__doc__)
        return 0 if asked[:1] in ([], ["--help"], ["-h"]) else 2
    from verdict.research import rates
    with contextlib.nullcontext() if asked[0] == "fetch" else rates.as_stored():  # an index read here must not bring the lake up to today
        return importlib.import_module(f"verdict.research.{DO[asked[0]]}").main(asked[1:])


if __name__ == "__main__":
    raise SystemExit(main())
