"""Requested refresh replies and best-effort alerts for any failed refresh run."""
from __future__ import annotations

import json
import os
import re

from verdict import lake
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
        close = json.loads(lake.GOLD_IDEAS.read_text(encoding="utf-8"))["as_of"].replace("-", ".")
        chunks = [f"✅ 갱신을 마쳤습니다. {close} 종가 기준입니다."]
    else:
        what = "갱신이 취소됐습니다" if result == "cancelled" else "갱신에 실패했습니다"
        step = os.environ.get("FAILED_STEP", "").strip()[:120]
        where = f"\n멈춘 단계: {step}" if step else ""
        chunks = [f"⚠️ {what}. 사이트에는 지난 자료가 그대로 있습니다.{where}\n{url}"]
    if not request_id and not (os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip()):
        print(f"::warning::Refresh {result}; Telegram secrets not configured. {url}")
        return 0
    scope = f"refresh:{request_id}" if request_id else f"refresh-run:{run_id}"
    receipt_id = request_id or f"run-{run_id}"
    return deliver(chunks, scope=scope, receipt=lake.ROOT / "artifacts" / "telegram" / f"refresh-{receipt_id}.json")


if __name__ == "__main__":
    raise SystemExit(main())
