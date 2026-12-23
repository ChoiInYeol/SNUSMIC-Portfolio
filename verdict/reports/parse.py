"""One transcript to one ParsedReport, and all of them through a cache of what was read before."""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import re
import sys
from dataclasses import asdict
from pathlib import Path

from verdict import lake
from verdict.files import replace_atomic
from verdict.reports.dates import SMIC_BULK_IMPORT_DATES, parse_date, resolve_report_date, voera_bracket_date
from verdict.reports.extract import extract
from verdict.reports.identity import parse_identity, parse_table_identity
from verdict.reports.legacy import parse_prices
from verdict.reports.model import ParsedReport, compute_issues
from verdict.reports.printed import parse_rating
from verdict.reports.text import clean_name, strip_missing_images

UNRATED_OPINION_RE = re.compile(r"^\s*#*\s*(?:N\s*/?\s*R|Not\s+Rated|투자의견\s*없음)(?:\s*[\[(].*)?\s*$", re.I)

# collect/transcribe.py 헤더: kordoc이 OCR을 적용한 페이지가 있으면 ocr_pages가 비어 있지 않다
KORDOC_OCR_HEADER_RE = re.compile(r"^<!-- kordoc \S+ ocr_pages=\d")


def _parse_one(job: tuple[Path, str, dict | None]) -> ParsedReport:
    return parse_report(*job)


# Every module a transcript passes through here (tests/test_performance_cache.py checks the list): a change to one parses all again.
PARSER_SOURCES = ("parse.py", "dates.py", "extract.py", "identity.py", "legacy.py", "model.py", "printed.py", "text.py")


def parse_all(md_paths: list[tuple[Path, str]], hints: dict[str, dict], workers: int = 4) -> list[ParsedReport]:
    """parse_report over every transcript. It is a pure function of the file path, its text, the school and
    the hint, so a result is kept per (those, parser source) and only new or changed transcripts are parsed:
    across processes when there are many (a full parse took 10s serially)."""
    jobs = [(path, school, hints.get(path.stem)) for path, school in md_paths]
    code = hashlib.sha256(b"".join(Path(__file__).with_name(name).read_bytes() for name in PARSER_SOURCES)).hexdigest()
    cache_path = lake.GOLD_CACHE / "parsed_reports.pkl"
    cache: dict[tuple, dict] = {}
    try:
        with open(cache_path, "rb") as fh:
            stored_code, stored = pickle.load(fh)
        if stored_code == code:
            cache = stored
    except (OSError, pickle.UnpicklingError, EOFError, ValueError):
        pass
    keys = [(path.as_posix(), school, json.dumps(hint, sort_keys=True, ensure_ascii=False),
             hashlib.sha256(path.read_bytes()).hexdigest()) for path, school, hint in jobs]
    missing = [i for i, key in enumerate(keys) if key not in cache]
    todo = [jobs[i] for i in missing]
    if len(todo) < 200 or workers < 2:
        fresh = [_parse_one(job) for job in todo]
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(min(workers, os.cpu_count() or 1)) as pool:
            fresh = list(pool.map(_parse_one, todo, chunksize=max(1, len(todo) // (workers * 8))))
    for i, report in zip(missing, fresh):
        cache[keys[i]] = asdict(report)
    if missing or len(cache) != len(keys):
        try:
            replace_atomic(cache_path, lambda fh: pickle.dump((code, {k: cache[k] for k in keys}), fh.buffer,
                                                              protocol=pickle.HIGHEST_PROTOCOL))
        except OSError as exc:
            print(f"WARNING: parse cache not written: {type(exc).__name__}", file=sys.stderr)
    print(f"parsed {len(missing)} new or changed transcripts, {len(keys) - len(missing)} from cache", flush=True)
    return [ParsedReport(**cache[key]) for key in keys]  # fresh objects: main() edits them in place


def parse_report(path: Path, school: str = "smic", hint: dict | None = None, *, extractor: str = "candidate") -> ParsedReport:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if extractor == "candidate":
        text = strip_missing_images(text)
    lines = [line.rstrip("\n") for line in text.splitlines()]
    ocr_recovered = bool(KORDOC_OCR_HEADER_RE.match(text)) or "<!-- ocr_fallback -->" in text[:200]
    report_date, filename_date, authored_date = resolve_report_date(path, lines, school, hint)
    market, ticker, exchange, company = (parse_table_identity(path, lines) if extractor == "candidate"
                                         else parse_identity(path, lines))
    if extractor not in {"candidate", "legacy"}:
        raise ValueError(f"unknown extractor: {extractor}")
    # Identity/date resolution and downstream QA stay shared. Keep the old extractor only
    # as an explicit evaluation baseline; a missing candidate rating may use its regex.
    result = extract(text, market) if extractor == "candidate" else None
    explicitly_unrated = extractor == "candidate" and any(UNRATED_OPINION_RE.fullmatch(line) for line in lines[:80])
    rating = None if explicitly_unrated else (result.rating if result else None) or parse_rating(lines)
    # For foreign-exchange listings prices are in non-KRW/USD units — don't parse them
    if market == "FOREIGN":
        target = target_raw = current = current_raw = upside = None
    elif result is not None:
        target, target_raw, current, current_raw, upside = (
            result.target, result.target_raw, result.current, result.current_raw, result.upside)
    else:
        target, target_raw, current, current_raw, upside = parse_prices(lines, market)

    qa_flags: list[str] = []
    if ocr_recovered:
        qa_flags.append("ocr_fallback")
        # OCR 숫자 오인식 가드: 명시된 상승여력과 (목표/현재-1)이 크게 어긋나면 가격을 신뢰하지 않는다
        if target is not None and current is not None and upside is not None:
            implied = (target / current - 1) * 100
            if abs(implied - upside) > 15:
                qa_flags.append("ocr_inconsistent_prices")
                target = target_raw = current = current_raw = None
    # voera 파일명 브라켓 날짜 추정 → qa_flag
    if school == "voera" and report_date and not (hint or {}).get("published_hint"):
        _, content_only_date = parse_date(path, lines)
        if not content_only_date:  # content_date가 없었을 때만 bracket으로 들어온 것
            bracket = voera_bracket_date(path.stem)
            if bracket and bracket == report_date:
                qa_flags.append("report_date_estimated")
    # smic bulk-date 복구 → qa_flag
    if school == "smic" and filename_date in SMIC_BULK_IMPORT_DATES and report_date and report_date not in SMIC_BULK_IMPORT_DATES:
        qa_flags.append("report_date_from_filename")
    # date_cover_only: 업로드일 불명 → 표지 날짜만 사용 (PIT 주의)
    hint_date = (hint or {}).get("published_hint")
    has_upload_date = bool(hint_date or (filename_date and school not in ("voera",) and filename_date not in SMIC_BULK_IMPORT_DATES))
    if authored_date and not has_upload_date:
        qa_flags.append("date_cover_only")

    if company and len(company) > 40:
        company = None  # OCR 덩어리 등 비정상 회사명 → 파일명/힌트 폴백으로
    if not company:
        # STAR 등: 표지가 전사에서 소실돼도 파일명에 회사명이 남는다
        sm = re.search(r"_(?:STAR|SMIC|YIG|KUVIC|EWHA|VOERA)_(.+)$", path.stem, re.I)
        if sm:
            company = clean_name(sm.group(1))
    if not company and hint:
        company = clean_name(hint.get("company_hint") or None)

    # ── Ewha: ticker hint from title "(010950)" ───────────────────────────────
    if school == "ewha" and hint:
        if not ticker:
            ticker_hint = hint.get("ticker_hint")
            if ticker_hint and re.fullmatch(r"\d{6}", ticker_hint):
                ticker = ticker_hint
                market = market or "KR"
                exchange = exchange or "KRX"

    # ── Voera: rating + TP hints from title bracket ───────────────────────────
    if school == "voera" and hint:
        if not rating and not explicitly_unrated:
            rating_hint = hint.get("rating_hint")
            if rating_hint:
                rating = rating_hint.capitalize()
        if target is None:
            tp_raw = hint.get("tp_hint")
            if tp_raw:
                try:
                    target = float(tp_raw.replace(",", ""))
                    target_raw = f"{tp_raw}원"
                except ValueError:
                    pass

    parsed = ParsedReport(
        source_file=path.as_posix(),
        school=school,
        report_type="company",  # 티커 복구 이후 main()에서 확정
        ocr_recovered=ocr_recovered,
        report_date=report_date,
        authored_date=authored_date,
        filename_date=filename_date,
        market=market,
        company=company,
        ticker=ticker,
        exchange=exchange,
        rating=rating,
        target_price=target,
        target_price_raw=target_raw,
        report_current_price=current,
        report_current_price_raw=current_raw,
        stated_upside_pct=upside,
        parse_issue=None,
        qa_flags=";".join(qa_flags) if qa_flags else None,
    )
    compute_issues(parsed)
    return parsed


def load_hints() -> dict[str, dict]:
    """수집 매니페스트의 메타데이터를 (파일 stem → 항목)으로 인덱싱."""
    manifest_path = lake.BRONZE_REPORT_MANIFEST
    hints: dict[str, dict] = {}
    if manifest_path.exists():
        for entry in json.loads(manifest_path.read_text(encoding="utf-8")):
            if entry.get("file"):
                hints[Path(entry["file"]).stem] = entry
    return hints
