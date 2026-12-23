"""A re-uploaded report is scored once, from its first upload."""

from types import SimpleNamespace

from verdict.reports.corrections import dedup_reports


def report(report_date, authored_date, *, ticker="131970", target=235100.0, school="star"):
    return SimpleNamespace(school=school, ticker=ticker, report_date=report_date, authored_date=authored_date,
                           target_price=target, parse_issue=None, company="두산테스나", report_current_price=100.0)


def test_reupload_with_the_same_cover_date_keeps_the_first_upload():
    first, again = report("2026-06-12", "2026-05-14"), report("2026-06-13", "2026-05-14")
    assert dedup_reports([again, first]) == [first]


def test_a_better_parsed_copy_wins_over_an_earlier_one():
    first, better = report("2026-05-02", "2026-05-02", target=None), report("2026-05-07", "2026-05-02")
    assert dedup_reports([first, better]) == [better]


def test_a_new_report_on_the_same_stock_is_kept():
    may, later = report("2025-05-27", "2025-05-27"), report("2025-05-30", "2025-05-30", target=93300.0)
    assert dedup_reports([may, later]) == [may, later]
