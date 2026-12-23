"""`va account`: start the funded account, replay or check its records, cancel a plan (docs/FUNDED-ACCOUNT.md).

    uv run va account                 # replay the recorded files into silver and gold
    uv run va account --check         # replay in memory and compare with what is committed
    uv run va account cancel --market KR --day 2026-10-20 --reason "..."
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from verdict.portfolio.account.capture import init
from verdict.portfolio.account.plans import cancel_plan, uncancel_plan
from verdict.portfolio.account.replay import write
from verdict.portfolio.account.rules import MARKETS


def main() -> int:
    parser = argparse.ArgumentParser(prog="va account", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command")
    start = sub.add_parser("init", help="start the account (writes the append-only genesis; no defaults)")
    start.add_argument("--epoch", required=True, help="timezone-aware ISO instant within the last 24 hours")
    start.add_argument("--contribution-day", required=True, help="'first-trading-day' or a day of month 1..28")
    start.add_argument("--contribution-day-status", required=True, choices=("proposed", "confirmed"),
                       help="'proposed' keeps the 제안값(미확정) label everywhere")
    start.add_argument("--seed-backtest", type=Path, help="start the live segment from this backtest artifact's end state")
    sub.add_parser("write", help="replay Bronze into the Silver ledger and Gold artifact")
    sub.add_parser("check", help="fail if the Silver/Gold artifacts drift from a Bronze replay")
    for name, about in (("cancel", "explicitly cancel a frozen plan before its open"),
                        ("uncancel", "explicitly reactivate a cancelled plan before its open")):
        change = sub.add_parser(name, help=about)
        change.add_argument("--market", choices=MARKETS, required=True)
        change.add_argument("--day", required=True)
        change.add_argument("--reason", required=True)
    parser.add_argument("--check", action="store_true", help="alias of the check command")
    args = parser.parse_args()
    if args.check or args.command == "check":
        write(check=True)
        return 0
    if args.command == "init":
        init(epoch=dt.datetime.fromisoformat(args.epoch), contribution_day=args.contribution_day,
             status=args.contribution_day_status, seed_path=args.seed_backtest)
    elif args.command in ("cancel", "uncancel"):
        change_plan = cancel_plan if args.command == "cancel" else uncancel_plan
        change_plan(args.market, args.day, args.reason, dt.datetime.now(dt.timezone.utc))
    write()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
