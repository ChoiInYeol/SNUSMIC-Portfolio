"""Values people checked by hand, and one row where two files hold the same report."""
from __future__ import annotations

import json
from pathlib import Path

from verdict import lake
from verdict.reports.model import ParsedReport, add_qa_flag


def load_corrections() -> dict[str, dict]:
    """사람이 검증한 교정값 (source_name → 필드 오버라이드). 재파싱해도 유지된다."""
    path = lake.SILVER_CORRECTIONS
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def apply_corrections(parsed: list[ParsedReport], corrections: dict[str, dict]) -> None:
    for r in parsed:
        fix = corrections.get(Path(r.source_file).name)
        if not fix:
            continue
        for field, value in fix.items():
            if field.startswith("_") or not hasattr(r, field):
                continue
            setattr(r, field, value)
        r.parse_issue = None if not fix.get("_keep_issue") else r.parse_issue
        # Mark records whose target_price was manually set so unit-correction pass skips them.
        if "target_price" in fix:
            add_qa_flag(r, "target_manually_corrected")


def quality_score(r: ParsedReport) -> int:
    return sum((r.target_price is not None, r.parse_issue is None, r.company is not None, r.report_current_price is not None))


def dedup_reports(parsed: list[ParsedReport]) -> list[ParsedReport]:
    """One row per report. A re-upload repeats school, ticker and cover date (authored_date) under a later
    upload date, so the cover date is the key when present. The better-parsed copy wins; on a tie, the
    earlier upload, which is when the report first became available."""
    best: dict[tuple[str, str, str], ParsedReport] = {}
    unkeyed: list[ParsedReport] = []
    order: list[tuple[str, str, str]] = []
    for r in parsed:
        if not r.ticker or not r.report_date:
            unkeyed.append(r)
            continue
        key = (r.school, r.ticker, r.authored_date or r.report_date)
        if key not in best:
            best[key] = r
            order.append(key)
        elif (-quality_score(r), r.report_date) < (-quality_score(best[key]), best[key].report_date):
            best[key] = r
    return [best[k] for k in order] + unkeyed
