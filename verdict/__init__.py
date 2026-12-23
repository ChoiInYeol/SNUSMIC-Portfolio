"""The pipeline of Verdict Archive: stock reports of student clubs, collected, scored, backtested and published.

One folder per domain: collect, reports, prices, market, backtest, factory, portfolio, site, telegram, ops.
Every path comes from lake.py and every command is `uv run va ...` (cli.py).
"""
import sys

for _stream in (sys.stdout, sys.stderr):  # Korean output on any console, and in the logs of a Windows machine
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
