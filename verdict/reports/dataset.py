"""The scored reports as files: a CSV for the analyses, a JSON for the site, with links to each source."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Iterable
from urllib.parse import quote

from verdict import lake
from verdict.reports.model import PerformanceRow
from verdict.reports.score import performance_bucket


def round_floats(row: dict[str, object]) -> dict[str, object]:
    out = {}
    for key, value in row.items():
        if isinstance(value, float):
            if math.isnan(value):
                out[key] = None
            else:
                out[key] = round(value, 6)
        else:
            out[key] = value
    return out


def write_csv(path: Path, rows: Iterable[object]) -> None:
    dict_rows = [round_floats(asdict(row)) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not dict_rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict_rows[0].keys()))
        writer.writeheader()
        writer.writerows(dict_rows)


def summarize(rows: list[dict], group: str) -> dict:
    # Only modern-era buy-class records count in headline stats (archive era excluded for fairness)
    modern_buy_rows = [r for r in rows if r.get("rating_class") == "buy" and r.get("era") == "modern"]
    priced = [r for r in modern_buy_rows if r["return_latest_pct"] is not None]
    returns = sorted(r["return_latest_pct"] for r in priced)
    mid = len(returns) // 2
    median = None if not returns else returns[mid] if len(returns) % 2 else (returns[mid - 1] + returns[mid]) / 2
    return {
        "group": group,
        "reports": len(modern_buy_rows),
        "priced_reports": len(priced),
        "with_target": sum(1 for r in modern_buy_rows if r["target_price"] is not None),
        "up_latest": sum(1 for r in priced if r["return_latest_pct"] > 0),
        "down_latest": sum(1 for r in priced if r["return_latest_pct"] < 0),
        "target_hit": sum(1 for r in modern_buy_rows if r["target_hit_until_latest"]),
        "avg_return_latest_pct": round(sum(returns) / len(returns), 6) if returns else None,
        "median_return_latest_pct": round(median, 6) if median is not None else None,
    }


GITHUB_RAW_BASE = "https://github.com/ChoiInYeol/SNUSMIC-Portfolio/blob/main"


def _url_encode_path(path_str: str) -> str:
    """URL-encode each path segment (preserves /, handles Korean chars, spaces, parens, commas)."""
    return "/".join(quote(seg, safe="") for seg in path_str.replace("\\", "/").split("/"))


def _build_sha_url_index(hints: dict[str, dict]) -> dict[str, str]:
    """manifest 항목의 sha256 → page_url 역인덱스를 한 번만 구성한다."""
    index: dict[str, str] = {}
    for entry in hints.values():
        sha = entry.get("sha256")
        url = entry.get("page_url")
        if sha and url:
            index[sha] = url
    return index


def _sha256_of_pdf(md_path: str) -> str | None:
    """마크다운 경로에서 대응 PDF 경로를 유추하고 SHA256을 계산한다.

    {silver markdown}/{school}/stem.md → {bronze pdfs}/{school}/stem.pdf (또는 {bronze pdfs}/stem.pdf).
    구 경로(data/markdown/...)도 "markdown" 세그먼트 기준이라 그대로 동작한다.
    파일이 없거나 0바이트면 None을 반환한다.
    """
    p = Path(md_path)
    # 마크다운 경로에서 school 추론
    parts = p.parts
    # ..., "markdown", [school,] "stem.md"
    try:
        md_idx = parts.index("markdown")
    except ValueError:
        return None
    pdf_root = lake.BRONZE_PDFS
    stem = p.stem
    # school subdir 경로 먼저
    if md_idx + 2 < len(parts) - 1:
        school = parts[md_idx + 1]
        candidate = pdf_root / school / f"{stem}.pdf"
        if candidate.exists() and candidate.stat().st_size > 0:
            return hashlib.sha256(candidate.read_bytes()).hexdigest()
    # root-level pdfs/
    candidate_root = pdf_root / f"{stem}.pdf"
    if candidate_root.exists() and candidate_root.stat().st_size > 0:
        return hashlib.sha256(candidate_root.read_bytes()).hexdigest()
    return None


def build_source_urls(source_file: str, hints: dict[str, dict], sha_url_index: dict[str, str] | None = None) -> tuple[str | None, str | None]:
    """(source_md_url, source_pdf_url) for a given source_file path string.

    source_md_url  — GitHub blob URL to the markdown file.
    source_pdf_url — post/detail PAGE URL from manifest (page_url field).
                     Direct PDF download URLs are intentionally NOT stored here.
                     None if no page_url is available for this record.

    sha_url_index: 미리 구성한 sha256→page_url 역인덱스 (stem 미일치 sha256_dedup 케이스).
    """
    # Normalise to forward-slash relative path from repo root
    rel = lake.current_rel(source_file)  # e.g. "data/silver/reports/markdown/yig/2025-11-10_피에스케이.md"
    md_url = f"{GITHUB_RAW_BASE}/{_url_encode_path(rel)}"

    stem = Path(source_file).stem
    hint = hints.get(stem)
    # Use the post/detail page URL, not the direct PDF download URL.
    page_url: str | None = hint.get("page_url") if hint else None

    # Fallback: SHA-based lookup for sha256_dedup entries whose stem differs from MD stem
    if page_url is None and sha_url_index:
        sha = _sha256_of_pdf(source_file)
        if sha:
            page_url = sha_url_index.get(sha)

    return md_url, page_url


def write_web_json(path: Path, rows: list[PerformanceRow], as_of: dt.date, excluded_sector_count: int, hints: dict[str, dict] | None = None) -> None:
    _hints = hints or {}
    sha_url_index = _build_sha_url_index(_hints)
    records = []
    for row in rows:
        record = round_floats(asdict(row))
        record["source_name"] = Path(str(record["source_file"])).name
        record["performance_bucket"] = performance_bucket(record["return_latest_pct"])  # type: ignore[arg-type]
        record["bucket_peak"] = performance_bucket(record["peak_return_24m_pct"])  # type: ignore[arg-type]
        md_url, pdf_url = build_source_urls(str(record["source_file"]), _hints, sha_url_index)
        record["source_md_url"] = md_url
        record["source_pdf_url"] = pdf_url
        records.append(record)

    groups: list[tuple[str, list[dict]]] = [("ALL", records)]
    for field in ("school", "market", "rating"):
        values = sorted({str(r[field]) for r in records})
        groups += [(f"{field}={v}", [r for r in records if str(r[field]) == v]) for v in values]

    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "as_of": as_of.isoformat(),
        "excluded_sector_count": excluded_sector_count,
        "records": records,
        "summary": [summarize(rows_, group) for group, rows_ in groups],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
