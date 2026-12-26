"""Pipeline health check — 데이터 파이프라인 헬스 체크 & Telegram 운영 알림.

매일 CI 마지막에 실행한다. 파이프라인 산출물의 핵심 카운트를 집계해
직전 실행(data/gold/ops/health.json, 커밋됨)과 비교하고, 이상 징후가 있으면
Telegram으로 운영 알림을 보낸다. "조용한 데이터 부패" 방지가 목적:
수집기가 죽어도, 파서가 빈 줄만 뱉어도, CI는 green이기 때문이다.

점검 항목:
  * 카운트 감소 — manifest PDF / 전사 markdown / 파싱 행 / 성과 행이 줄면
    데이터 손실 (append-only 파이프라인에서 감소는 버그).
  * 파싱 이슈 급증 (경고, 비차단) — data/silver/reports/parse_issues.csv +15행 이상이면 소스 포맷 변경 의심.
  * 전략 신선도 — 보유 종목과 일별 평가액이 완료 거래일 기준으로 2세션 넘게 밀리면 갱신 실패.
  * 전략별 리밸런싱 (경고, 비차단) — 리밸런싱일의 종가가 나왔는데 판단하지 못했거나, 보유 종목의 시세가 없거나 늦음.
  * 시장 자료 (경고, 비차단) — RS와 업종 자료가 2세션 이상 밀리면 토큰 만료나 적재 실패, 업종 ETF 순위가 밀리면 Yahoo 시세 실패.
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
from verdict.factory.followed import FOLLOWED
from verdict.prices.calendars import is_trading_day, previous_trading_day
from verdict.prices.clock import closed_bar_end
from verdict.site.catalog import STRATEGIES

HEALTH_PATH = lake.GOLD_HEALTH
MANIFEST_PATH = lake.BRONZE_REPORT_MANIFEST
MARKDOWN_DIR = lake.SILVER_MARKDOWN
IDEAS_PATH = lake.GOLD_IDEAS
NAV_PATH = lake.GOLD_NAV
REPORT_STATS_PATH = lake.GOLD_REPORT_STATS
REPORT_PERFORMANCE_PATH = lake.GOLD_REPORT_DATASET

PARSE_ISSUE_SPIKE = 15   # 직전 대비 이 행수 이상 증가하면 경고
RECENT_REPORT_DAYS = 14   # how long a new report with a doubtful price stays in the message
LEAST_HELD = 80          # %: a share without a price is left out of the holdings; more missing than this, and than one share, is a failure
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


def _strategy_issues(ideas: object, nav: object) -> list[str]:
    """What each strategy holds must be a whole portfolio of today's, and the daily lines must end on the same day."""
    followed = ideas.get("strategies") if isinstance(ideas, dict) else None
    if not isinstance(followed, dict) or followed.keys() != {one.key for one in FOLLOWED} or not all(isinstance(own, dict) and isinstance(own.get("items"), list) for own in followed.values()):
        return ["ideas.json must hold the items of every followed strategy"]
    issues = []
    for key, own in {"ideas": ideas, **followed}.items():
        try:
            if dt.date.fromisoformat(own["as_of"]) > dt.date.today():
                issues.append(f"{key} as_of is in the future")
        except (KeyError, TypeError, ValueError):
            issues.append(f"{key} as_of is not ISO date")
    for key, own in followed.items():
        weights = [item.get("weight_pct") if isinstance(item, dict) else None for item in own["items"]]
        if not weights or any(not isinstance(w, (int, float)) or w <= 0 for w in weights):
            issues.append(f"{key} items need a positive weight")
        elif not min(LEAST_HELD, 100 - max(weights) - 0.5) <= sum(weights) <= 100.5:
            issues.append(f"{key} items add up to {sum(weights):.1f}%, not a whole portfolio")
    lines = {**nav.get("strategies", {}), **nav.get("benchmarks", {})} if isinstance(nav, dict) else {}
    if not lines or not nav.get("strategies") or any(len(values) != len(nav["dates"]) for values in lines.values()):
        issues.append("nav.json needs a value of every line on every day")
    elif nav["dates"][-1] != ideas.get("as_of"):
        issues.append(f"nav.json ends on {nav['dates'][-1]}, the holdings are of {ideas.get('as_of')}")
    return issues


def _shape_issues() -> list[str]:
    issues = _strategy_issues(_load_strict(IDEAS_PATH), _load_strict(NAV_PATH))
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
    The newest bar of any one share said all was well while the rest were a day behind. Only shares with a report count:
    an index member that is not strong any more is no longer asked for, and its file stays behind."""
    out: dict[str, str | None] = {}
    for market, shares in _reported().items():
        days = [d for share in shares if (f := lake.SILVER_PRICES / f"{market}_{share}.csv").exists() and (d := _last_line_date(f))]
        traded = sorted(d for d in days if d >= (dt.date.fromisoformat(max(days)) - dt.timedelta(days=14)).isoformat())
        out[market] = traded[len(traded) // 2] if traded else None
    return out


def _reported() -> dict[str, set[str]]:
    try:
        with lake.GOLD_REPORT_PERFORMANCE.open(encoding="utf-8-sig", newline="") as handle:
            rows = [(row["market"], row["ticker"]) for row in csv.DictReader(handle)]
    except (OSError, csv.Error, KeyError):
        rows = []
    return {market: {ticker for of, ticker in rows if of == market} for market in ("KR", "US")}


def late_prices(newest: dict[str, str | None], ideas: dict) -> list[str]:
    """What a strategy holds or would buy whose last price is older than its market's: its size would be wrong."""
    rows = [i for own in ideas["strategies"].values() for i in (*own["items"], *own["waiting"])]
    return list(dict.fromkeys(f"{i['name']} {i['quote_date']}" for i in rows if i["quote_date"] < (newest.get(i["market"]) or "")))


def without_price(ideas: dict) -> list[str]:
    """The strategies of whose money a part is missing from the list: a share they hold had no price at all."""
    return [f"{STRATEGIES[key]} {held:g}%" for key, own in ideas["strategies"].items() if (held := round(sum(i["weight_pct"] for i in own["items"]), 1)) < 99]


def undecided(ideas: dict, now: dt.datetime) -> list[str]:
    """The strategies whose deciding close is in without a decision. Each goes by the market of its shares."""
    return [f"{STRATEGIES[one.key]} {day}" for one in FOLLOWED if dt.date.fromisoformat(day := ideas["strategies"][one.key]["next"]) <= closed_bar_end(one.markets[0], now=now)]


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
    metrics["aux_json_invalid"] = [] if _strict_json(REPORT_STATS_PATH) else [REPORT_STATS_PATH.name]
    metrics["shape_issues"] = _shape_issues()
    # Collectors are non-fatal; the workflow passes the names that failed so they still reach Telegram.
    metrics["source_status_failures"] = sorted(n for n in os.environ.get("FAILED_COLLECTORS", "").split() if n)

    ideas = _load_strict(IDEAS_PATH) or {}
    metrics["strategy_as_of"] = ideas.get("as_of")
    try:
        metrics["late_prices"], metrics["without_price"] = late_prices(metrics["latest_bar"], ideas), without_price(ideas)
        metrics["undecided"] = undecided(ideas, dt.datetime.now(dt.timezone.utc))
    except (KeyError, TypeError, ValueError):
        metrics["late_prices"] = metrics["without_price"] = metrics["undecided"] = None
    try:
        metrics["market_as_of"] = json.loads(lake.GOLD_MARKET_RS.read_text(encoding="utf-8"))["as_of"]
    except Exception:
        metrics["market_as_of"] = None
    try:
        metrics["sector_funds_as_of"] = {market: own["as_of"] for market, own in json.loads(lake.GOLD_SECTOR_FUNDS.read_text(encoding="utf-8")).items()}
    except Exception:
        metrics["sector_funds_as_of"] = None
    try:  # the next close the index rule decides on
        metrics["trend_due"] = min(i["next"] for i in json.loads(lake.GOLD_INDEX_TREND.read_text(encoding="utf-8"))["indexes"].values())
    except Exception:
        metrics["trend_due"] = None
    return metrics


# 카운트 감소가 곧 데이터 손실인 append-only 지표들
_MONOTONIC = ("manifest_pdfs", "transcripts_md", "parsed_rows", "performance_rows")

_LABELS = {
    "manifest_pdfs": "수집 PDF(manifest)",
    "transcripts_md": "전사 markdown",
    "parsed_rows": "파싱 행",
    "parse_issue_rows": "파싱 이슈 행",
    "performance_rows": "분류된 리포트 행",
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

    if not metrics.get("report_performance_json_valid"):
        issues.append("report-performance.json invalid JSON or non-finite value")
    if metrics.get("shape_issues"):
        issues.extend(metrics["shape_issues"])
    if metrics.get("aux_json_invalid"):
        issues.append("auxiliary JSON invalid: " + ",".join(metrics["aux_json_invalid"]))

    as_of = metrics.get("strategy_as_of")
    if as_of:
        try:
            missed = missed_sessions(as_of, ("KR", "US"), instant)
            if missed > MAX_MISSED_SESSIONS:
                issues.append(f"전략 자료가 완료 거래일 {missed}세션 이상 누락 (as_of {as_of})")
        except (TypeError, ValueError) as exc:
            issues.append(f"전략 자료의 신선도 판정 불가: {as_of!r}: {exc}")
    else:
        issues.append("전략 자료의 as_of 없음, ideas.json 점검 필요")

    # The as_of of ideas.json is the newest day of either market, so one stalled feed hid behind the other.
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
    for key, name, look in (("market_as_of", "RS와 업종 자료", "NAVER_STOCK_TOKEN과 naver-stock 실행 확인"), ("sector_funds_as_of", "업종 ETF 순위", "저녁 갱신 로그의 'sector fund' 확인")):
        for market, last in (metrics.get(key) or {}).items():
            if (behind := missed_sessions(last, (market,), instant)) >= MARKET_LATE:
                notes.append(f"{'한국' if market == 'KR' else '미국'} {name} {behind}거래일 지연 (마지막 {last}), {look}")
    waits = [*(metrics.get("undecided") or []), *([f"지수 추세 {due}"] if (due := metrics.get("trend_due")) and dt.date.fromisoformat(due) <= closed_bar_end("KR", now=instant) else [])]
    if waits:
        notes.append(f"리밸런싱일이 지났는데 아직 리밸런싱하지 않음: {', '.join(waits)}. 저녁 갱신 로그의 'nothing is decided'와 NAVER_STOCK_TOKEN 확인")
    if metrics.get("without_price"):
        notes.append("보유 종목 일부의 시세가 없어 목록에서 빠짐, 남은 비중: " + ", ".join(metrics["without_price"]))
    if metrics.get("late_prices"):
        notes.append("전략 종목의 시세 누락, 이전 종가로 수량 계산: " + ", ".join(metrics["late_prices"]))
    if metrics.get("doubtful_reports"):
        notes.append("현재가가 시세와 다른 새 리포트, 확인 필요: "
                     + ", ".join(metrics["doubtful_reports"]))
    if metrics.get("source_status_failures"):
        notes.append("수집 실패: " + ",".join(metrics["source_status_failures"]))
    if prev:
        cur_iss, old_iss = metrics.get("parse_issue_rows"), prev.get("parse_issue_rows")
        if cur_iss is not None and old_iss is not None and cur_iss - old_iss >= PARSE_ISSUE_SPIKE:
            notes.append(f"파싱 이슈 급증: {old_iss} → {cur_iss} (+{cur_iss - old_iss}) — 소스 포맷 변경 의심")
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
