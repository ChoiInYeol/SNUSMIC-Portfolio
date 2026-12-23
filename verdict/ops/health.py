"""Pipeline health check — 데이터 파이프라인 헬스 체크 & Telegram 운영 알림.

매일 CI 마지막에 실행한다. 파이프라인 산출물의 핵심 카운트를 집계해
직전 실행(data/gold/ops/health.json, 커밋됨)과 비교하고, 이상 징후가 있으면
Telegram으로 운영 알림을 보낸다. "조용한 데이터 부패" 방지가 목적:
수집기가 죽어도, 파서가 빈 줄만 뱉어도, CI는 green이기 때문이다.

점검 항목:
  * 카운트 감소 — manifest PDF / 전사 markdown / 파싱 행 / 성과 행이 줄면
    데이터 손실 (append-only 파이프라인에서 감소는 버그).
  * 파싱 이슈 급증 (경고, 비차단) — data/silver/reports/parse_issues.csv +15행 이상이면 소스 포맷 변경 의심.
  * 백테스트 신선도 — 시장별 완료 거래일 기준으로 2세션 넘게 누락되면 갱신 실패.
  * 전략 수 변동 (경고, 비차단) — multi_strategy.strategies 수가 바뀌면 의도 여부 확인 필요.
  * 시장 자료 (경고, 비차단) — RS와 업종 자료가 2세션 이상 밀리면 토큰 만료나 적재 실패.
  * 수집기 실패 (경고, 비차단) — 워크플로가 FAILED_COLLECTORS 로 넘긴 학회 이름.

Behavior contract: quality failures return nonzero and block publication; Telegram notification is best-effort and independent. Dry-run is strictly read-only.

Usage:
    uv run va health            # normal CI run
    uv run va health --dry-run  # 전송 없이 리포트만 출력
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import re
import sys
from pathlib import Path

import requests

from verdict import lake
from verdict.prices.calendars import is_trading_day, previous_trading_day
from verdict.prices.clock import closed_bar_end

HEALTH_PATH = lake.GOLD_HEALTH
MANIFEST_PATH = lake.BRONZE_REPORT_MANIFEST
MARKDOWN_DIR = lake.SILVER_MARKDOWN
BACKTEST_PATH = lake.GOLD_BACKTEST
SIGNALS_LATEST = lake.GOLD_SIGNALS / "latest.json"
REPORT_STATS_PATHS = (lake.GOLD_FORWARD_RECORD, lake.GOLD_REPORT_STATS)
REPORT_PERFORMANCE_PATH = lake.GOLD_REPORT_DATASET

PARSE_ISSUE_SPIKE = 15   # 직전 대비 이 행수 이상 증가하면 경고
RECENT_REPORT_DAYS = 14   # how long a new report with a doubtful price stays in the message
MAX_MISSED_SESSIONS = 2  # distinct completed KR/US trading dates, excluding holidays
MARKET_LATE = 2  # sessions the market data may not lag; it lags one every evening, as naver-stock loads later


def _csv_rows(path: Path) -> int | None:
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        return max(len(rows) - 1, 0) if rows else 0
    except (OSError, csv.Error):
        return None


def _finite_tree(value: object) -> bool:
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_finite_tree(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _finite_tree(v) for k, v in value.items())
    return False


def _load_strict(path: Path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if _finite_tree(value) else None
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _strict_json(path: Path) -> bool:
    return _load_strict(path) is not None


def _shape_issues() -> list[str]:
    issues: list[str] = []
    back = _load_strict(BACKTEST_PATH)
    latest = _load_strict(SIGNALS_LATEST)
    multi = back.get("multi_strategy") if isinstance(back, dict) else None
    strategies = multi.get("strategies") if isinstance(multi, dict) else None
    if not isinstance(strategies, list):
        issues.append("backtest schema missing multi_strategy.strategies array")
    else:
        keys = [s.get("key") for s in strategies if isinstance(s, dict)]
        headline = multi.get("headline_key") if isinstance(multi, dict) else None
        if not headline or headline not in keys:
            issues.append("backtest headline_key does not match strategy keys")
    if not isinstance(latest, dict):
        issues.append("signals latest must be an object")
    else:
        if not isinstance(multi, dict) or latest.get("headline_strategy") != multi.get("headline_key"):
            issues.append("signals headline does not match the backtest generation")
        back_signals = back.get("signals") if isinstance(back, dict) else None
        if not isinstance(back_signals, dict) or latest.get("as_of") != back_signals.get("as_of"):
            issues.append("signals as_of does not match the backtest generation")
        try:
            parsed = dt.date.fromisoformat(latest.get("as_of"))
            if parsed > dt.date.today(): issues.append("signals as_of is in the future")
        except (TypeError, ValueError):
            issues.append("signals as_of is not ISO date")
        names = ("open_positions", "buy_signals", "sell_signals")
        arrays = {name: latest.get(name) for name in names}
        for name, value in arrays.items():
            if not isinstance(value, list): issues.append(f"signals {name} must be an array")
        counts = latest.get("counts")
        if not isinstance(counts, dict) or any(type(counts.get(k)) is not int or counts[k] < 0 or (isinstance(arrays[k], list) and counts[k] != len(arrays[k])) for k in names):
            issues.append("signals counts must match nonnegative integer array lengths")
        slots = latest.get("slots")
        slot_names = ("max_positions", "open", "available")
        if (not isinstance(slots, dict)
                or any(type(slots.get(k)) is not int or slots[k] < 0 for k in slot_names)):
            issues.append("signals slots must contain nonnegative integer counters")
        elif (slots["open"] + slots["available"] != slots["max_positions"]
              or not isinstance(arrays["open_positions"], list)
              or slots["open"] != len(arrays["open_positions"])):
            issues.append("signals slots do not match position count or maximum")
    forward = _load_strict(REPORT_STATS_PATHS[0])
    if isinstance(forward, dict):
        entries = forward.get("entries")
        if not isinstance(entries, list): issues.append("forward entries must be an array")
        elif any(not isinstance(e, dict) or not isinstance(e.get("status"), str) or e["status"] not in {"tracking", "pending", "unavailable"} for e in entries):
            issues.append("forward entry has unknown status")
    else:
        issues.append("forward record must be an object")
    reports = _load_strict(REPORT_PERFORMANCE_PATH)
    if not isinstance(reports, dict) or not isinstance(reports.get("records"), list):
        issues.append("report-performance records must be an array")
    else:
        classifications = {
            "school": {"smic", "yig", "star", "kuvic", "ewha", "voera"},
            "rating_class": {"buy", "soft_buy", "sell"},
            "era": {"modern", "archive"},
            "report_type": {"company", "sector"},
        }
        for index, record in enumerate(reports["records"]):
            if not isinstance(record, dict):
                issues.append(f"report {index} must be an object")
                continue
            for field, allowed in classifications.items():
                value = record.get(field)
                if not isinstance(value, str) or value not in allowed:
                    issues.append(f"report {index} has invalid {field}; quarantine before publication")
    return issues


def _last_line_date(path: Path) -> str | None:
    with path.open("rb") as handle:
        handle.seek(0, 2)
        handle.seek(max(0, handle.tell() - 256))
        tail = handle.read().decode("utf-8", "replace").strip().splitlines()
    day = tail[-1].split(",", 1)[0] if tail else ""
    return day if len(day) == 10 and day[4] == "-" else None


def latest_bars() -> dict[str, str | None]:
    """The day that half of each market's traded shares have reached (None where the lake is absent, e.g. locally).
    The newest bar of any one share said all was well while the rest were a day behind."""
    out: dict[str, str | None] = {}
    for market in ("KR", "US"):
        days = [d for f in lake.SILVER_PRICES.glob(f"{market}_*.csv") if (d := _last_line_date(f))]
        traded = sorted(d for d in days if d >= (dt.date.fromisoformat(max(days)) - dt.timedelta(days=14)).isoformat())
        out[market] = traded[len(traded) // 2] if traded else None
    return out


def late_prices(newest: dict[str, str | None], signals: dict, account: dict) -> list[str]:
    """Shares held or about to be bought whose last price is older than their market's: a stop may have been passed unseen."""
    used = {(p["market"], p["ticker"]): p["name"] for p in [*signals["open_positions"], *signals["buy_signals"], *account["positions"]]}
    days = {key: _last_line_date(lake.SILVER_PRICES / f"{key[0]}_{key[1]}.csv") for key in used}
    return [f"{used[key]} {day}" for key, day in days.items() if day and day < (newest.get(key[0]) or "")]


def _priced_rows() -> int | None:
    """Performance rows that actually got a price; failed vendor calls show up here, not in row counts."""
    try:
        with lake.GOLD_REPORT_PERFORMANCE.open(encoding="utf-8-sig", newline="") as handle:
            return sum(1 for row in csv.DictReader(handle) if not (row.get("data_issue") or "").strip())
    except (OSError, csv.Error):
        return None


def _classified_rows() -> int | None:
    """Scored reports plus those set aside as sector reports: correcting a misread ticker moves a report
    between the two and loses nothing."""
    scored, dataset = _csv_rows(lake.GOLD_REPORT_PERFORMANCE), _load_strict(REPORT_PERFORMANCE_PATH)
    return None if scored is None or dataset is None else scored + dataset["excluded_sector_count"]


def _doubtful_reports(today: dt.date) -> list[str]:
    """New reports whose printed price is not the share's price: a misread ticker, date or number."""
    since = (today - dt.timedelta(days=RECENT_REPORT_DAYS)).isoformat()
    try:
        with lake.GOLD_REPORT_PERFORMANCE.open(encoding="utf-8-sig", newline="") as handle:
            return [f"{row['school']} {row['report_date']} {row['display_name']}" for row in csv.DictReader(handle)
                    if "printed_price_mismatch" in row["qa_flags"] and row["report_date"] >= since]
    except (OSError, csv.Error, KeyError):
        return []


def account_behind(account: dict, book: dict) -> bool:
    """Whether the model book is priced on a close the mock account has not recorded. Dates, not run times: a rerun
    between closes has nothing new to record."""
    closes: dict[str, str] = {}
    for p in book["positions"]:
        closes[p["market"]] = max(closes.get(p["market"], ""), p["quote_date"])
    return any(account["marks"].get(market, "") < day for market, day in closes.items())


def collect_metrics() -> dict:
    metrics: dict = {"checked_at": dt.date.today().isoformat()}

    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        metrics["manifest_pdfs"] = len(manifest)
    except Exception:
        metrics["manifest_pdfs"] = None

    metrics["transcripts_md"] = (
        len(list(MARKDOWN_DIR.glob("**/*.md"))) if MARKDOWN_DIR.exists() else None
    )
    metrics["parsed_rows"] = _csv_rows(lake.SILVER_REPORT_PARSED)
    metrics["parse_issue_rows"] = _csv_rows(lake.SILVER_REPORT_ISSUES)
    metrics["performance_rows"] = _classified_rows()
    metrics["priced_rows"] = _priced_rows()
    metrics["doubtful_reports"] = _doubtful_reports(dt.date.today())
    metrics["latest_bar"] = latest_bars()
    metrics["report_performance_json_valid"] = _strict_json(REPORT_PERFORMANCE_PATH)
    metrics["backtest_json_valid"] = _strict_json(BACKTEST_PATH)
    metrics["signals_json_valid"] = _strict_json(SIGNALS_LATEST)
    metrics["aux_json_invalid"] = [p.name for p in REPORT_STATS_PATHS if _load_strict(p) is None]
    metrics["shape_issues"] = _shape_issues()
    # Collectors are non-fatal; the workflow passes the names that failed so they still reach Telegram.
    metrics["source_status_failures"] = sorted(n for n in os.environ.get("FAILED_COLLECTORS", "").split() if n)

    metrics["backtest_as_of"] = None
    metrics["strategy_count"] = None
    try:
        data = json.loads(BACKTEST_PATH.read_text(encoding="utf-8"))
        metrics["backtest_as_of"] = data.get("signals", {}).get("as_of")
        strategies = data.get("multi_strategy", {}).get("strategies")
        if isinstance(strategies, dict):
            metrics["strategy_count"] = len(strategies)
        elif isinstance(strategies, list):
            metrics["strategy_count"] = len(strategies)
    except Exception:
        pass

    metrics["signals_latest_exists"] = SIGNALS_LATEST.exists()
    metrics["late_prices"] = None
    try:
        metrics["late_prices"] = late_prices(metrics["latest_bar"], *(json.loads(path.read_text(encoding="utf-8"))
                                                                      for path in (SIGNALS_LATEST, lake.GOLD_FUNDED_ACCOUNT)))
    except Exception:
        pass
    metrics["accounts_stale"] = None
    try:
        metrics["accounts_stale"] = account_behind(*(json.loads(path.read_text(encoding="utf-8"))
                                                     for path in (lake.GOLD_FUNDED_ACCOUNT, lake.GOLD_SOTA_PORTFOLIO)))
    except Exception:
        pass
    try:
        metrics["market_as_of"] = json.loads(lake.GOLD_MARKET_RS.read_text(encoding="utf-8"))["as_of"]
    except Exception:
        metrics["market_as_of"] = None
    try:  # the month end the index rule decides on
        metrics["trend_due"] = min(i["next"] for i in json.loads(lake.GOLD_INDEX_TREND.read_text(encoding="utf-8"))["indexes"].values())
    except Exception:
        metrics["trend_due"] = None
    metrics["book_stale"] = None
    try:
        book = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
        headline = data["multi_strategy"]["headline_key"]
        metrics["book_stale"] = book["as_of"] != metrics["backtest_as_of"] or book["strategy"] != headline
    except Exception:
        pass
    return metrics


# 카운트 감소가 곧 데이터 손실인 append-only 지표들
_MONOTONIC = ("manifest_pdfs", "transcripts_md", "parsed_rows", "performance_rows")

_LABELS = {
    "manifest_pdfs": "수집 PDF(manifest)",
    "transcripts_md": "전사 markdown",
    "parsed_rows": "파싱 행",
    "parse_issue_rows": "파싱 이슈 행",
    "performance_rows": "분류된 리포트 행",
    "strategy_count": "백테스트 전략 수",
}


def missed_sessions(as_of: str, markets: tuple[str, ...], now: dt.datetime) -> int:
    """Completed trading sessions after `as_of` in any of `markets`, counting at most MAX_MISSED_SESSIONS + 1."""
    caps = {m: previous_trading_day(closed_bar_end(m, now=now), m, inclusive=True) for m in markets}
    day, missed = dt.date.fromisoformat(as_of), 0
    while day < max(caps.values()) and missed <= MAX_MISSED_SESSIONS:
        day += dt.timedelta(days=1)
        if any(day <= cap and is_trading_day(day, market) for market, cap in caps.items()):
            missed += 1
    return missed


PRICED_DROP_BLOCK = 0.02  # losing more than 2% of priced rows at once is a feed failure, not a correction


def diagnose(metrics: dict, prev: dict | None, *, now: dt.datetime | None = None) -> list[str]:
    """이상 징후 목록 (비어 있으면 정상)."""
    issues: list[str] = []
    instant = now or dt.datetime.now(dt.timezone.utc)

    for key in _MONOTONIC:
        if metrics.get(key) is None:
            issues.append(f"{_LABELS[key]} 집계 실패 — 산출물 누락 또는 포맷 변경")

    if not metrics.get("signals_latest_exists"):
        issues.append("signals/latest.json 없음 — signals 단계 실패")
    if not metrics.get("backtest_json_valid"):
        issues.append("backtest.json invalid JSON or non-finite value")
    if not metrics.get("signals_json_valid"):
        issues.append("signals/latest.json invalid JSON or non-finite value")
    if not metrics.get("report_performance_json_valid"):
        issues.append("report-performance.json invalid JSON or non-finite value")
    if metrics.get("shape_issues"):
        issues.extend(metrics["shape_issues"])
    if metrics.get("aux_json_invalid"):
        issues.append("auxiliary JSON invalid: " + ",".join(metrics["aux_json_invalid"]))

    as_of = metrics.get("backtest_as_of")
    if as_of:
        try:
            missed = missed_sessions(as_of, ("KR", "US"), instant)
            if missed > MAX_MISSED_SESSIONS:
                issues.append(f"백테스트 신호가 완료 거래일 {missed}세션 이상 누락 (as_of {as_of})")
        except (TypeError, ValueError) as exc:
            issues.append(f"backtest 신선도 판정 불가: {as_of!r}: {exc}")
    else:
        issues.append("backtest as_of 없음 — backtest.json 점검 필요")

    # The backtest as_of is the newest day of either market, so one stalled feed hid behind the other.
    for market, last in (metrics.get("latest_bar") or {}).items():
        if last and missed_sessions(last, (market,), instant) > MAX_MISSED_SESSIONS:
            issues.append(f"{'한국' if market == 'KR' else '미국'} 시세가 {last} 이후 갱신되지 않음")

    if prev:
        cur, old = metrics.get("priced_rows"), prev.get("priced_rows")
        if cur is not None and old and cur < old * (1 - PRICED_DROP_BLOCK):
            issues.append(f"시세가 붙은 리포트 감소: {old} → {cur} — 시세 조회 실패 의심")
        for key in _MONOTONIC:
            cur, old = metrics.get(key), prev.get(key)
            if cur is not None and old is not None and cur < old:
                issues.append(f"{_LABELS[key]} 감소: {old} → {cur} — append-only 위반(데이터 손실)")

    return issues


def warnings_for(metrics: dict, prev: dict | None, *, now: dt.datetime | None = None) -> list[str]:
    """Worth a look but not a reason to keep stale prices online: reported, never blocking.

    These compare against the last *published* baseline, so blocking on them deadlocks the pipeline
    until someone commits artifacts by hand (e.g. after adding a strategy or a long outage)."""
    notes: list[str] = []
    instant = now or dt.datetime.now(dt.timezone.utc)
    for market, last in (metrics.get("latest_bar") or {}).items():
        if last and (behind := missed_sessions(last, (market,), instant)) and behind <= MAX_MISSED_SESSIONS:
            notes.append(f"{'한국' if market == 'KR' else '미국'} 시세 {behind}거래일 지연 (마지막 {last})")
    for market, last in (metrics.get("market_as_of") or {}).items():
        if (behind := missed_sessions(last, (market,), instant)) >= MARKET_LATE:
            notes.append(f"{'한국' if market == 'KR' else '미국'} RS와 업종 자료 {behind}거래일 지연 (마지막 {last}), NAVER_STOCK_TOKEN과 naver-stock 실행 확인")
    if metrics.get("trend_due") and dt.date.fromisoformat(metrics["trend_due"]) <= closed_bar_end("KR", now=instant):
        notes.append(f"지수 추세 판단일({metrics['trend_due']})의 종가가 판단에 들어가지 않음 (price batch 로그 확인)")
    if metrics.get("book_stale"):
        notes.append("모델 포트폴리오 미갱신, 이전 자료 게시 (backtest 로그 확인)")
    if metrics.get("accounts_stale"):
        notes.append("모의 계좌 미갱신, 오늘 주문 안내 없음 (backtest 로그 확인)")
    if metrics.get("late_prices"):
        notes.append("보유·매수 종목의 시세 누락, 손절 판단이 늦어질 수 있음: " + ", ".join(metrics["late_prices"]))
    if metrics.get("doubtful_reports"):
        notes.append("현재가가 시세와 다른 새 리포트, 확인 필요: "
                     + ", ".join(metrics["doubtful_reports"]))
    if metrics.get("source_status_failures"):
        notes.append("수집 실패: " + ",".join(metrics["source_status_failures"]))
    if prev:
        cur_iss, old_iss = metrics.get("parse_issue_rows"), prev.get("parse_issue_rows")
        if cur_iss is not None and old_iss is not None and cur_iss - old_iss >= PARSE_ISSUE_SPIKE:
            notes.append(f"파싱 이슈 급증: {old_iss} → {cur_iss} (+{cur_iss - old_iss}) — 소스 포맷 변경 의심")
        cur_sc, old_sc = metrics.get("strategy_count"), prev.get("strategy_count")
        if cur_sc is not None and old_sc is not None and cur_sc != old_sc:
            notes.append(f"전략 수 변동: {old_sc} → {cur_sc} — 의도된 변경인지 확인")
    return notes


_MDV2_SPECIALS = re.compile(r"([_*\[\]()~`>#+\-=|{}.!\\])")


def esc(text: object) -> str:
    """Escape every Telegram MarkdownV2 special character in dynamic text."""
    return _MDV2_SPECIALS.sub(r"\\\1", str(text))


def send_message(token: str, chat_id: str, text: str) -> bool:
    resp = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30,
                         json={"chat_id": chat_id, "text": text, "parse_mode": "MarkdownV2",
                               "disable_web_page_preview": True})
    if resp.status_code != 200:
        print(f"ERROR: Telegram API {resp.status_code}: {resp.text[:300]}", file=sys.stderr)
        return False
    return True


def compose_message(metrics: dict, issues: list[str], blocking: bool = True) -> str:
    lines = [f"*{esc('⚠️ 데이터 점검' + (', 게시 중단' if blocking else ''))}*", ""]
    for issue in issues:
        lines.append(esc(f"• {issue}"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="va health", description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="전송 없이 리포트만 출력")
    args = parser.parse_args(argv)

    prev: dict | None = None
    if HEALTH_PATH.exists():
        try:
            prev = json.loads(HEALTH_PATH.read_text(encoding="utf-8"))
        except Exception:
            prev = None

    metrics = collect_metrics()
    issues = diagnose(metrics, prev)
    notes = warnings_for(metrics, prev)

    print("pipeline health:")
    for k, v in metrics.items():
        print(f"  {k}: {v}")

    # Dry-run is strictly read-only; normal runs persist the comparison baseline.
    if not args.dry_run:
        HEALTH_PATH.write_text(
            json.dumps(metrics, ensure_ascii=False, indent=1, allow_nan=False), encoding="utf-8"
        )

    if not issues and not notes:
        print("OK — no anomalies.")
        return 0

    print(f"{len(issues)} issue(s), {len(notes)} warning(s):")
    for line in issues:
        print(f"  ! {line}")
    for line in notes:
        print(f"  ? {line}")
    status = 1 if issues else 0
    message = compose_message(metrics, issues + notes, blocking=bool(issues))

    if args.dry_run:
        print("--- message (MarkdownV2) ---")
        print(message)
        return status

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id:
        send_message(token, chat_id, message)
    else:
        print("TELEGRAM secrets not set — console report only.")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
