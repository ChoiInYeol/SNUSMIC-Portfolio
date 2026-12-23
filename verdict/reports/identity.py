"""Which company a report is about: name, code and market from the title, a cover table or an exchange line."""
from __future__ import annotations

import re
from pathlib import Path

from verdict.reports.text import clean_name, compact_line

TITLE_WITH_CODE_RE = re.compile(r"^\s*#*\s*\|?\s*(?P<name>[^|#\n]*?)\s*\((?P<inside>[^)]{2,80})\)", re.I)
CODE_ONLY_HEADING_RE = re.compile(r"^\s*#*\s*\(?\s*(?P<code>\d{6})\s*\)?\s*$")
US_EXCHANGE_RE = re.compile(r"\b(NASDAQ|NYSE|AMEX|NSDQ)\b", re.I)
US_TICKER_AFTER_EXCHANGE_RE = re.compile(r"\b(?:NASDAQ|NYSE|AMEX|NSDQ)\s*:?\s*([A-Z][A-Z0-9.\-]{0,7})\b", re.I)
US_TICKER_BEFORE_EXCHANGE_RE = re.compile(r"\b([A-Z][A-Z0-9.\-]{0,7})\s*:?\s*(?:NASDAQ|NYSE|AMEX|NSDQ)\b", re.I)

# Non-KR/US exchange suffixes in ticker strings — e.g. 4751.T (Tokyo), 00700.HK, 600519.SS
FOREIGN_EXCHANGE_SUFFIX_RE = re.compile(r"\.(T|HK|SS|SZ|TYO|L|PA|F|AX|TO|V)$", re.I)

# 국내 코드 + 거래소 표기: (089970,KQ) (007810, KOSPI) (047050.KS) (187790) (KQ.237690)
KR_CODE_EXCHANGE_RE = re.compile(r"^(\d{6})\s*[,:.]?\s*(KS|KQ|KOSPI|KOSDAQ|코스피|코스닥|KRX)?$", re.I)
KR_EXCHANGE_CODE_RE = re.compile(r"^(KS|KQ|KOSPI|KOSDAQ|코스피|코스닥|KRX)\s*[.,:]?\s*(\d{6})$", re.I)
# 괄호 안 단독 미국 티커: (GLW) (TSLA)
BARE_US_TICKER_RE = re.compile(r"^([A-Z]{1,5})$")

# 등급 접두사: "BUY [매수] 루트로닉"  "STRONG BUY 삼성"
COMPANY_RATING_PREFIX_RE = re.compile(
    r"^(?:strong\s+buy|buy|sell|hold|neutral|overweight|underweight|매수|매도|중립|보유|강력\s*매수|적극\s*매수)"
    r"(?:\s*[\[\(][^\]\)]*[\]\)])?\s+",
    re.I,
)
# 대회/기수 접두사: "[2025-1 SOKHA 우승]" "[Top-pick]"
COMPANY_BRACKET_PREFIX_RE = re.compile(r"^\[[^\]]{0,60}\]\s*")
# 회사명이 TOC artifact인지 판단: "- 2.1.3" 로 시작하거나 전체가 숫자/점/공백
COMPANY_TOC_ARTIFACT_RE = re.compile(r"^[-*•\s]*\d+[\d.\s]*$|[-*•]\s*\d+\.")
# Line-level TOC pattern: a line that starts with a list marker followed by numbering
# e.g. "- 2.1.3 [STRONG BUY] OCI홀딩스(010060, KS) 55p"
LINE_TOC_RE = re.compile(r"^\s*[-*•]\s+\d+[\d.]*\s")
# Figure/table captions: "그림1.지구저궤도(LEO) ..." or "Figure 3. ..."
LINE_FIGURE_CAPTION_RE = re.compile(r"^(?:그림|표|Fig(?:ure)?|Table)\s*\d+[\d.]*", re.I)


def _strip_company_prefixes(name: str) -> str:
    """BUY/[award] 등 회사명에 붙은 접두사를 제거한다."""
    original = name
    # 대괄호 접두사 반복 제거
    for _ in range(3):
        cleaned = COMPANY_BRACKET_PREFIX_RE.sub("", name).strip()
        if cleaned == name:
            break
        name = cleaned
    # 등급 접두사
    name = COMPANY_RATING_PREFIX_RE.sub("", name).strip()
    # 대괄호 접두사 다시 (등급 제거 후 남은 경우)
    for _ in range(3):
        cleaned = COMPANY_BRACKET_PREFIX_RE.sub("", name).strip()
        if cleaned == name:
            break
        name = cleaned
    return name if name else original


def _is_toc_artifact(name: str) -> bool:
    """TOC 목록 마커/번호 패턴이면 True."""
    return bool(COMPANY_TOC_ARTIFACT_RE.search(name))


KR_EXCHANGE_NAMES = {"KQ": "KOSDAQ", "KOSDAQ": "KOSDAQ", "코스닥": "KOSDAQ", "KS": "KOSPI", "KOSPI": "KOSPI", "코스피": "KOSPI"}


def parse_market_from_inside(inside: str) -> tuple[str | None, str | None, str | None]:
    inside = inside.strip()
    km = KR_CODE_EXCHANGE_RE.match(inside)
    if km:
        exchange = KR_EXCHANGE_NAMES.get((km.group(2) or "").upper(), "KRX")
        return "KR", km.group(1), exchange
    km = KR_EXCHANGE_CODE_RE.match(inside)
    if km:
        exchange = KR_EXCHANGE_NAMES.get(km.group(1).upper(), "KRX")
        return "KR", km.group(2), exchange

    if US_EXCHANGE_RE.search(inside):
        exchange_match = US_EXCHANGE_RE.search(inside)
        exchange = exchange_match.group(1).upper().replace("NSDQ", "NASDAQ") if exchange_match else "US"
        m = US_TICKER_AFTER_EXCHANGE_RE.search(inside) or US_TICKER_BEFORE_EXCHANGE_RE.search(inside)
        if m:
            return "US", m.group(1).upper().replace(".", "-"), exchange

    # Non-KR/US foreign exchange suffix: 4751.T, 00700.HK, 600519.SS etc.
    # Return sentinel "FOREIGN" so callers can skip further fallback matching.
    fm = FOREIGN_EXCHANGE_SUFFIX_RE.search(inside)
    if fm:
        return "FOREIGN", None, None

    return None, None, None


# 흔한 약어가 미국 티커로 오인되는 것 방지 (bare ticker 2차 패스에서만 사용)
NON_TICKER_ACRONYMS = {
    "AI", "IT", "IR", "PR", "PER", "PBR", "ROE", "ROA", "EPS", "DPS", "BPS", "EV", "EBIT", "CAGR",
    "CEO", "CFO", "CTO", "OLED", "LCD", "CPU", "GPU", "HBM", "DRAM", "NAND", "ETF", "LNG", "LPG",
    "US", "USA", "KR", "QoQ", "YOY", "YoY", "MOM", "DC", "RND", "ESG", "IPO", "MOU", "B2B", "B2C",
    "FDA", "EU", "UN", "GDP", "CPI", "PMI", "M&A", "REIT", "SCR", "STF", "EDS", "LTA", "AM", "TP",
    # 재무 약어 — 리포트 표/섹션 헤더에서 티커로 오인식되는 케이스
    "TTM", "MRQ", "DCF", "LCOE", "MRO", "ROIC", "EBITDA", "OPM", "ATH", "NPM", "GPM",
}


def infer_company_before(lines: list[str], idx: int, path: Path) -> str | None:
    for j in range(idx - 1, max(-1, idx - 8), -1):
        candidate = clean_name(lines[j])
        if not candidate:
            continue
        if "Equity Investment Research" in candidate:
            continue
        if re.search(r"\d{4}\s*년|\d{4}-\d{2}-\d{2}", candidate):
            continue
        if candidate.lower() in {"rating", "buy", "sell", "hold"}:
            continue
        return candidate
    stem = path.stem
    name = re.sub(r"^\d{4}-\d{2}-\d{2}_equity-research-", "", stem)
    name = re.sub(r"-\d+$", "", name).replace("-", " ").strip()
    return name or None


def parse_identity(path: Path, lines: list[str]) -> tuple[str | None, str | None, str | None, str | None]:
    head_text = "\n".join(lines[:200])[:4000]
    has_usd_marks = bool(re.search(r"[$]|USD|NASDAQ|NYSE|AMEX", head_text, re.I))

    # Prefer explicit header/table identity near the front page.
    for idx, line in enumerate(lines[:140]):
        cl = compact_line(line)
        # Skip TOC list entries: "- 2.1.3 [STRONG BUY] OCI홀딩스(010060, KS) 55p"
        if LINE_TOC_RE.match(cl):
            continue
        # Skip figure/table captions: "그림1.지구저궤도(LEO) 우주발사단가..."
        if LINE_FIGURE_CAPTION_RE.match(cl):
            continue
        m = TITLE_WITH_CODE_RE.search(cl)
        if not m:
            continue
        inside = m.group("inside").strip()
        market, ticker, exchange = parse_market_from_inside(inside)
        if market == "FOREIGN":
            # Foreign listing (e.g. 4751.T Tokyo) — not KR/US coverage; return with null ticker
            name = clean_name(m.group("name"))
            if name:
                name = _strip_company_prefixes(name)
                name = clean_name(name)
            return "FOREIGN", None, None, name
        if not market and has_usd_marks:
            # "|Corning (GLW) ...|" 같은 단독 영문 티커 — 달러 표기가 있는 문서에서만 인정
            um = BARE_US_TICKER_RE.match(inside)
            if um and um.group(1).upper() not in NON_TICKER_ACRONYMS and clean_name(m.group("name")):
                market, ticker, exchange = "US", um.group(1).upper(), "US"
        if not market:
            continue
        name = clean_name(m.group("name"))
        # Strip rating/bracket prefixes from company name extracted from heading
        if name:
            name = _strip_company_prefixes(name)
            name = clean_name(name)
        # Reject TOC artifacts as company names
        if name and _is_toc_artifact(name):
            name = None
        if not name:
            name = infer_company_before(lines, idx, path)
        return market, ticker, exchange, name

    # Common old layout: company appears in a table row, then a code-only heading follows.
    for idx, line in enumerate(lines[:140]):
        cl = compact_line(line)
        code_match = CODE_ONLY_HEADING_RE.search(cl)
        if code_match:
            code = code_match.group("code")
            return "KR", code, "KRX", infer_company_before(lines, idx, path)

    # Fallback for US table rows or non-heading lines.
    head = "\n".join(compact_line(x) for x in lines[:80])
    m = re.search(r"([A-Za-z][A-Za-z0-9 &.,'\-]+?)\s*\((NASDAQ|NYSE|AMEX|NSDQ)\s*:?\s*([A-Z][A-Z0-9.\-]{0,7})\)", head, re.I)
    if m:
        exchange = m.group(2).upper().replace("NSDQ", "NASDAQ")
        return "US", m.group(3).upper().replace(".", "-"), exchange, clean_name(m.group(1))

    # 파일명(수집된 게시물 제목) fallback — YIG처럼 제목에 "회사명 (089970,KQ)"가 있는 경우
    stem = compact_line(path.stem)
    sm = TITLE_WITH_CODE_RE.search(stem)
    if sm:
        market, ticker, exchange = parse_market_from_inside(sm.group("inside").strip())
        if market:
            raw_name = re.sub(r"^(?:undated|\d{4}-\d{2}-\d{2})_", "", sm.group("name") or "")
            name = clean_name(raw_name)
            if name:
                name = _strip_company_prefixes(name)
                name = clean_name(name)
            return market, ticker, exchange, name

    return None, None, None, None


def parse_table_identity(path: Path, lines: list[str]) -> tuple[str | None, str | None, str | None, str | None]:
    """Read GFM cells as header candidates without treating bare price cells as tickers."""
    if re.search(r"\b(?:Industry\s+In[ -]?depth|Sector\s+(?:Report|Analysis))\b", "\n".join(lines[:40]), re.I):
        return None, None, None, None
    expanded = []
    for line in lines[:200]:
        cells = [re.sub(r"<[^>]+>", "", part).strip() for cell in re.split(r"(?<!\\)\|", line)
                 for part in re.split(r"<br\s*/?>", cell, flags=re.I)] if "|" in line else []
        candidates = [(cell, TITLE_WITH_CODE_RE.search(compact_line(cell))) for cell in cells]
        candidates = [(cell, match) for cell, match in candidates if match]
        # A named company wins over an unlabelled stray code in the same table row.
        candidates.sort(key=lambda item: bool(clean_name(item[1].group("name"))), reverse=True)
        expanded.extend(cell for cell, _ in candidates)
        for cell in cells:
            # Older covers have a clipped opening parenthesis before a code and industry.
            clipped = re.match(r"^(\d{6})\)\s+[가-힣 ]+업\b", cell)
            if clipped:
                expanded.append(f"({clipped[1]})")
        expanded.append(line)
    identity = parse_identity(path, expanded)
    if identity[0]:
        if identity[3] in {"Initial Coverage", "Company Analysis Report", "Research Report"}:
            company = re.sub(r"^\d{4}-\d{2}-\d{2}_(?:Equity Research,\s*|equity-research-)", "", path.stem, flags=re.I)
            if company != path.stem:
                return *identity[:3], clean_name(company)
        return identity
    labelled = re.search(r"\b(?:Ticker|Stock\s+Code|종목코드|VOERA)\s*[:：]?\s*(\d{6})\b",
                         "\n".join(expanded[:80]), re.I)
    if labelled:
        return "KR", labelled[1], "KRX", None
    # Collection titles can contain a competition/year bracket before the company code.
    for match in re.finditer(r"(?P<name>[^()]+)\((?P<inside>[^)]{2,80})\)", path.stem):
        market, ticker, exchange = parse_market_from_inside(match["inside"])
        if market:
            name = re.sub(r"^(?:undated|\d{4}-\d{2}-\d{2})_", "", match["name"])
            return market, ticker, exchange, clean_name(_strip_company_prefixes(name))
    return identity
