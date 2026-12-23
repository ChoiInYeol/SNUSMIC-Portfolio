"""Requested refresh replies and best-effort alerts for any failed refresh run."""
from __future__ import annotations

import json
import os
import re

from verdict import lake
from verdict.portfolio.book import validate
from verdict.telegram.delivery import deliver


def main():
    request_id = os.environ.get("TELEGRAM_REQUEST_ID", "")
    if request_id and not re.fullmatch(r"\d{1,30}", request_id):
        raise ValueError("invalid Telegram request id")
    result = os.environ.get("REFRESH_RESULT", "")
    if result not in ("success", "failure", "cancelled", "skipped"):
        raise ValueError("invalid refresh result")
    if result == "skipped" or (not request_id and result == "success"):
        return 0  # Only requested refreshes get a completion reply; a skipped fallback run says nothing.
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = os.environ["GITHUB_RUN_ID"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository) or not run_id.isdigit():
        raise ValueError("invalid workflow identity")
    url = f"https://github.com/{repository}/actions/runs/{run_id}"
    if result == "success":
        doc = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
        model = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
        validate(doc, model)
        chunks = [f"✅ 갱신 완료, {doc['as_of']} 종가 기준"]
    else:
        status = "취소" if result == "cancelled" else "실패"
        step = os.environ.get("FAILED_STEP", "").strip()[:120]
        where = f"\n실패 단계: {step}" if step else ""
        chunks = [f"⚠️ 갱신 {status}, 이전 자료 유지{where}\n{url}"]
    if not request_id and not (os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip()):
        print(f"::warning::Refresh {result}; Telegram secrets not configured. {url}")
        return 0
    scope = f"refresh:{request_id}" if request_id else f"refresh-run:{run_id}"
    receipt_id = request_id or f"run-{run_id}"
    return deliver(chunks, scope=scope, receipt=lake.ROOT / "artifacts" / "telegram" / f"refresh-{receipt_id}.json")


if __name__ == "__main__":
    raise SystemExit(main())
