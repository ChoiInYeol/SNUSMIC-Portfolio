"""When a report came out: from its file name, its club's page and its cover, in the order each club can be trusted."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from verdict.reports.model import ParsedReport, add_qa_flag

KOREAN_DATE_RE = re.compile(r"(20\d{2})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일")
FILENAME_DATE_RE = re.compile(r"(20\d{2})-(\d{2})-(\d{2})")
DOTTED_DATE_RE = re.compile(r"(?<![\d,.])(20\d{2})\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{1,2})(?![\d.])")
SHORT_DOTTED_DATE_RE = re.compile(r"(?<![\d,.])(2\d)\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})(?![\d.])")
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
ENGLISH_DATE_RE = re.compile(
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{1,2}),\s*(20\d{2})\b",
    re.I,
)

YIG_PUBLISHED_RE = re.compile(r"발간일\s*(\d{6})")
YIG_REVISION_DAYS = 31

# Voera 파일명 브라켓 날짜: "[2025.10]" → 2025-10 / "[2026]" → 2026-01
VOERA_BRACKET_DATE_RE = re.compile(r"^\[(\d{4})[. ]?(\d{2})?\]")
# SMIC bulk-import 날짜 복구: pdf_url 내 YYMMDD 접두사 (e.g. "070525_")
SMIC_PDF_DATE_PREFIX_RE = re.compile(r"/(\d{6})_")


def parse_date(path: Path, lines: list[str]) -> tuple[str | None, str | None]:
    """(본문에서 찾은 발간일 | None, 파일명 날짜 | None)을 반환한다."""
    filename_date = None
    fm = FILENAME_DATE_RE.search(path.name)
    if fm:
        filename_date = f"{fm.group(1)}-{fm.group(2)}-{fm.group(3)}"

    head = "\n".join(lines[:120])
    km = KOREAN_DATE_RE.search(head)
    if km:
        return f"{int(km.group(1)):04d}-{int(km.group(2)):02d}-{int(km.group(3)):02d}", filename_date
    em = ENGLISH_DATE_RE.search(head)
    if em:
        month = MONTHS[em.group(1)[:3].lower()]
        return f"{int(em.group(3)):04d}-{month:02d}-{int(em.group(2)):02d}", filename_date

    def valid(y: int, m: int, d: int) -> str | None:
        try:
            return dt.date(y, m, d).isoformat()
        except ValueError:
            return None

    dm = DOTTED_DATE_RE.search(head)
    if dm:
        iso = valid(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
        if iso:
            return iso, filename_date
    sm = SHORT_DOTTED_DATE_RE.search(head)
    if sm:
        iso = valid(2000 + int(sm.group(1)), int(sm.group(2)), int(sm.group(3)))
        if iso:
            return iso, filename_date
    return None, filename_date


def yig_published_from_stem(stem: str) -> str | None:
    """YIG 파일명/제목의 '발간일 230916' 표기 → 2023-09-16."""
    m = YIG_PUBLISHED_RE.search(stem)
    if not m:
        return None
    raw = m.group(1)
    yy, mm, dd = int(raw[:2]), int(raw[2:4]), int(raw[4:6])
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return None
    return f"20{yy:02d}-{mm:02d}-{dd:02d}"


def voera_bracket_date(stem: str) -> str | None:
    """Voera 파일명 브라켓 '[2025.10]' → 2025-10-01 (추정일, qa_flag 필요).

    undated_ 접두사를 제거한 뒤 적용한다.
    """
    clean = stem.removeprefix("undated_").strip()
    m = VOERA_BRACKET_DATE_RE.match(clean)
    if not m:
        return None
    yr = int(m.group(1))
    mo = int(m.group(2)) if m.group(2) else 1
    if not (2010 <= yr <= 2050 and 1 <= mo <= 12):
        return None
    try:
        return dt.date(yr, mo, 1).isoformat()
    except ValueError:
        return None


def _smic_pdf_prefix_date(hint: dict | None) -> str | None:
    """SMIC bulk-import 레코드: pdf_url 내 YYMMDD 접두사로 실제 발간일 복구.

    예: ".../070525_..." → 2007-05-25
    반환값이 None이면 복구 불가.
    """
    if not hint:
        return None
    pdf_url = hint.get("pdf_url") or ""
    m = SMIC_PDF_DATE_PREFIX_RE.search(pdf_url)
    if not m:
        return None
    raw = m.group(1)  # YYMMDD
    yy, mm, dd = int(raw[:2]), int(raw[2:4]), int(raw[4:6])
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return None
    # 두 자리 연도: 00-29 → 2000s, 30-99 → 1900s (but we expect 07-11 = 2007-2011)
    year = 2000 + yy if yy < 30 else 1900 + yy
    try:
        return dt.date(year, mm, dd).isoformat()
    except ValueError:
        return None


def resolve_report_date(path: Path, lines: list[str], school: str, hint: dict | None) -> tuple[str | None, str | None, str | None]:
    """공개일(public_date), 파일명 날짜, 작성일(authored_date)을 반환한다.

    반환: (report_date, filename_date, authored_date)
      report_date   = public_date = max(cover_date, upload_date)  ← PIT 기준
      authored_date = 문서 표지의 작성일(cover date) — 투명성 목적으로 별도 보존
      filename_date = 파일명에서 추출한 날짜

    PIT 원칙: 정보는 업로드일에 공개된다. 표지 날짜(cover_date)가 업로드일보다
    늦을 수 있으므로 max(cover_date, upload_date)를 공개일로 사용한다.
    업로드일을 알 수 없을 때는 표지 날짜만 사용하고 qa_flag 'date_cover_only'를 붙인다.

    추가:
    - voera: 수집 힌트 없으면 파일명 브라켓 날짜 시도 (추정일)
    - smic: filename_date가 bulk-import 아티팩트(2013-09-18)면 pdf_url 접두사로 복구
    """
    content_date, filename_date = parse_date(path, lines)

    # authored_date = 문서 표지에서 직접 파싱한 날짜
    authored_date: str | None = content_date

    # YIG titles state the publication date; the first date in the body is often a statistic's or a quote's.
    # A body date a little later than the title is a revision: readers had that version no earlier.
    titled, body = date_from_string(yig_published_from_stem(path.stem)), date_from_string(authored_date)
    if titled and not (body and 0 < (body - titled).days <= YIG_REVISION_DAYS):
        authored_date = titled.isoformat()

    # SMIC bulk-import 아티팩트: filename_date == "2013-09-18"이면 pdf_url 접두사로 복구
    if school == "smic" and filename_date in SMIC_BULK_IMPORT_DATES:
        recovered = _smic_pdf_prefix_date(hint)
        if recovered:
            # pdf_url 접두사가 실제 발간일에 가장 가까운 날짜. authored_date(표지)가 없으면 채운다.
            authored_date = authored_date or recovered
            # public_date = max(cover, pdf_prefix) — cover가 하루 늦을 수 있음
            cover_d2 = date_from_string(authored_date)
            recovered_d = date_from_string(recovered)
            if cover_d2 and recovered_d:
                public_date2 = max(cover_d2, recovered_d).isoformat()
            else:
                public_date2 = authored_date or recovered
            return public_date2, filename_date, authored_date

    # 업로드/공개 날짜 후보: hint의 published_hint 또는 파일명 날짜
    hint_date = (hint or {}).get("published_hint")
    # YIG: hint_date / filename_date 는 일괄 재업로드일이라 PIT 기준으로 무의미.
    #       발간일(authored_date)을 그대로 public_date로 사용한다.
    # voera: 수집 힌트가 없으면 파일명 브라켓 날짜를 업로드일로 쓰지 않음.
    # 나머지 학교: hint_date(수집 메타) 또는 filename_date가 업로드일.
    if school == "yig":
        upload_date: str | None = None  # 일괄 재업로드일은 무시
    elif school == "voera":
        upload_date = hint_date  # voera는 hint_date만 업로드일로 인정
    else:
        upload_date = hint_date or filename_date

    # 업로드일을 알 수 없고 본문 날짜도 없는 특수 케이스 처리
    if upload_date is None and authored_date is None:
        if school == "voera":
            bracket = voera_bracket_date(path.stem)
            if bracket:
                return bracket, filename_date, None
        return None, filename_date, None

    # public_date = max(authored_date, upload_date) — 둘 다 있을 때
    cover_d = date_from_string(authored_date)
    upload_d = date_from_string(upload_date)

    if cover_d is not None and upload_d is not None:
        public_date = max(cover_d, upload_d).isoformat()
    elif cover_d is not None:
        # 업로드일 미확인 → 표지 날짜를 public_date로 사용, 플래그는 parse_report에서 추가
        public_date = cover_d.isoformat()
    else:
        # 표지 날짜 없음 → upload_date를 public_date로 사용
        public_date = upload_date  # upload_d could be None only if upload_date is invalid iso

    return public_date, filename_date, authored_date


def date_from_string(value: str | None) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        # 구형 리포트의 표지 날짜 오인식(월/일 뒤바뀜 등)은 일/월 스왑을 시도하고, 그래도 안 되면 버린다
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
        if m:
            year, mon, day = (int(x) for x in m.groups())
            if mon > 12 >= day >= 1:
                try:
                    return dt.date(year, day, mon)
                except ValueError:
                    return None
        return None


SMIC_BULK_IMPORT_DATES = ("2013-09-18", "2013-09-19")  # site migration upload dates, not publication dates

# voera/ewha는 2015년 이전 창립 불가능. 그 이전 날짜는 OCR 오인식(설립일 등)
SCHOOL_MIN_DATE: dict[str, dt.date] = {
    "voera": dt.date(2015, 1, 1),
    "ewha": dt.date(2015, 1, 1),
}
GLOBAL_MIN_DATE = dt.date(2000, 1, 1)


def guard_implausible_dates(parsed: list[ParsedReport], as_of: dt.date) -> None:
    """발간일이 불가능한 범위에 있으면 null 처리 + qa_flag를 추가한다.

    - voera/ewha: 2015-01-01 이전 → impossible
    - 모든 학교: 2000-01-01 이전 → impossible
    - 모든 학교: as_of + 30d 이후 → impossible (미래 날짜)
    """
    future_limit = as_of + dt.timedelta(days=30)
    for r in parsed:
        d = date_from_string(r.report_date)
        if d is None:
            continue
        school_min = SCHOOL_MIN_DATE.get(r.school, GLOBAL_MIN_DATE)
        if d < school_min or d < GLOBAL_MIN_DATE or d > future_limit:
            r.report_date = None
            add_qa_flag(r, "report_date_implausible")
