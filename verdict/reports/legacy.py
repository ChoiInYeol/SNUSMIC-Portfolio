"""The first price reader, whose patterns are tried in turn until one matches. Kept only as the baseline evaluate.py
measures extract.py against (`parse_report(..., extractor="legacy")`).
"""
from __future__ import annotations

import re

from verdict.reports.printed import PRICE_TOKEN_RE, number_to_float, parse_price_value, value_from_price_token
from verdict.reports.text import compact_line

TARGET_LABEL_RE = re.compile(r"(?:\d{2,4}E?\s*)?(목표\s*주가|목표주가|적정\s*주가|적정주가|Target\s+Price|목표주7[Hh]|목표주7h)", re.I)
CURRENT_LABEL_RE = re.compile(r"(현재\s*주가|현재주가|현재가(?!치)|Current\s+Price)", re.I)
UPSIDE_RE = re.compile(r"(상승\s*여력|하락\s*여력|Upside)\s*[:：]?\s*([+\-]?\d+(?:\.\d+)?)\s*%", re.I)
# SMIC prose layout: "Base Case: 53,000원" / "Bull Case: 54,500원" / "현재주가: X 목표주가: Y 상승여력: Z%"
BASE_BULL_CASE_RE = re.compile(
    r"(?:Base|Bull)\s+Case\s*[:：]\s*(?P<prefix>[$₩])?\s*(?P<val>\d[\d,]*(?:\.\d+)?)\s*(?P<suffix>원|엔|달러|USD|KRW|[$₩])?",
    re.I,
)
# KUVIC OCR header: "목표주가 현재주가 상승여력 ... {N,NNN} {N,NNN} {P}%"
# Matches the floating value block that appears after the header labels on the same merged OCR line.
# The two values immediately precede an optional percent (upside) — we capture them.
KUVIC_PRICE_BLOCK_RE = re.compile(
    r"목표주가\s+현재주가.*?(?P<tp>(?:[$₩])?\s*\d{1,3}(?:[,]\d{3})+(?:\.\d+)?(?:\s*원)?)"
    r"\s+(?P<cp>(?:[$₩])?\s*\d{1,3}(?:[,]\d{3})+(?:\.\d+)?(?:\s*원)?)"
    r"(?:\s+\d+(?:\.\d+)?\s*%)?",
    re.I | re.S,
)

# 라벨 두 개가 먼저 나오고 값 두 개가 뒤따르는 분리형 레이아웃
#   "현재주가: 목표주가:  14,260원 22,240원 56.0%"        (샘씨엔에스)
#   "목표주가(원) 현재주가(원) |46,000 30,200"             (KUVIC 표)
_LABEL_TAIL = r"\s*(?:\([^)]{0,12}\))?\s*[:：]?\s*"
_PAIR_VALUE = r"[$₩]?\s*\d[\d,]*(?:\.\d+)?\s*(?:원|엔|달러|USD|KRW|[$₩])?"
CURRENT_THEN_TARGET_PAIR_RE = re.compile(
    rf"현재\s*주가{_LABEL_TAIL}목표\s*주가{_LABEL_TAIL}\|?\s*(?P<v1>{_PAIR_VALUE})\s+(?P<v2>{_PAIR_VALUE})",
    re.I,
)
TARGET_THEN_CURRENT_PAIR_RE = re.compile(
    rf"목표\s*주가{_LABEL_TAIL}현재\s*주가{_LABEL_TAIL}\|?\s*(?P<v1>{_PAIR_VALUE})\s+(?P<v2>{_PAIR_VALUE})",
    re.I,
)
# VOERA 라벨-블록→값-블록 레이아웃:
#   "현재주가 목표주가 상승여력 19,400 원 30,000 원 54.6 %"
#   표 셀에서 라벨(현재주가 / 목표주가 상승여력)이 먼저 나오고 값(cp / tp upside%)이 뒤따름
VOERA_LABEL_BLOCK_RE = re.compile(
    rf"현재\s*주가\s+목표\s*주가\s+상승\s*여력\s+"
    rf"(?P<cp>{_PAIR_VALUE})\s+"
    rf"(?P<tp>{_PAIR_VALUE})\s+"
    rf"(?P<upside>[+\-]?\d+(?:\.\d+)?)\s*%",
    re.I,
)
# 본문 고신뢰 목표주가 힌트: "목표주가 30,000원, 투자의견 BUY 제시" (모든 학교 공통)
IN_TEXT_TARGET_PRICE_RE = re.compile(
    r"목표\s*주가\s*(?:는|은|을|로|이)?\s*([\d,]+)\s*원.{0,20}?(투자의견|BUY|매수)\s*(제시)?",
    re.I,
)


def token_has_expected_currency(window: str, token: re.Match[str], market: str | None) -> bool:
    suffix = (token.group("suffix") or "").upper()
    prefix = token.group("prefix") or token.group("prefix2") or ""
    post = window[token.end() : token.end() + 10].upper()
    if market == "KR":
        return suffix in {"원", "₩", "KRW"} or prefix == "₩"
    if market == "US":
        return prefix == "$" or suffix in {"$", "USD", "달러"} or "USD" in post
    return True


BAD_UNIT_AFTER_RE = re.compile(r"^\s*(%|배|x\b|X\b|억|조|만|천\b|bn|mn|조원|억원)")


def token_followed_by_pct(window: str, token: re.Match[str]) -> bool:
    return bool(BAD_UNIT_AFTER_RE.match(window[token.end() : token.end() + 4]))


def token_is_plausible_bare_price(token: re.Match[str], market: str | None) -> bool:
    """통화 표기가 아예 없는 KR 보고서(예: '목표주가 46,000 현재주가 30,200')용 완화 판정.

    미국 리포트는 거의 항상 $ 표기가 있으므로 무통화 완화를 적용하지 않는다
    (1.0x, 4.0배 같은 멀티플 오인 방지).
    """
    if market != "KR":
        return False
    raw_number = token.group("a")
    try:
        value = number_to_float(raw_number, market)
    except ValueError:
        return False
    if "," not in raw_number and value == int(value) and 1900 <= value <= 2100:
        return False  # 연도(2026E 등) 오인 방지
    return "," in raw_number or value >= 500


def choose_price_after_label(text: str, label_re: re.Pattern[str], market: str | None, lenient: bool = False) -> tuple[float | None, str | None]:
    """라벨 등장 순서대로 창을 보되, 같은 창 안에서 통화 표기 토큰 → 무통화(완화) 토큰 순으로 고른다.

    뒤쪽 라벨 창의 통화 토큰이 앞쪽 라벨 창의 무통화 정답을 가로채는 것 방지 (STAR 사례).
    """
    matches = list(label_re.finditer(text))
    for lm in matches:
        window = text[lm.end() : lm.end() + 120]
        tokens = [tm for tm in PRICE_TOKEN_RE.finditer(window) if not token_followed_by_pct(window, tm)][:5]
        for tm in tokens:
            # 라벨에서 가까운 순서대로: 통화 표기 토큰 또는 (완화 시) 그럴듯한 무통화 숫자
            if token_has_expected_currency(window, tm, market) or (lenient and token_is_plausible_bare_price(tm, market)):
                return value_from_price_token(tm, market)
    return None, None


def choose_price_before_label(text: str, label_re: re.Pattern[str], market: str | None) -> tuple[float | None, str | None]:
    matches = list(label_re.finditer(text))
    for lm in matches:
        window = text[max(0, lm.start() - 100) : lm.start()]
        tokens = [tm for tm in PRICE_TOKEN_RE.finditer(window) if token_has_expected_currency(window, tm, market)]
        if not tokens:
            continue
        value, raw = value_from_price_token(tokens[-1], market)
        return value, raw
    return None, None


def parse_prices(lines: list[str], market: str | None) -> tuple[float | None, str | None, float | None, str | None, float | None]:
    # Rating box is usually the cleanest source; prepend first-page prose for reports that state target before Rating.
    first_page = " ".join(compact_line(x) for x in lines[:180])
    rating_pos = first_page.lower().find("rating")
    if rating_pos >= 0:
        text = first_page[rating_pos : rating_pos + 900] + " " + first_page[: rating_pos]
    else:
        text = first_page

    target = target_raw = current = current_raw = None

    # 0) 라벨 두 개 + 값 두 개 분리형 레이아웃을 최우선 처리 (라벨-창 방식이 값을 엇갈려 잡는 사례 방지)
    pm = CURRENT_THEN_TARGET_PAIR_RE.search(text)
    if pm:
        current, current_raw = parse_price_value(pm.group("v1"), market), pm.group("v1").strip()
        target, target_raw = parse_price_value(pm.group("v2"), market), pm.group("v2").strip()
    else:
        pm = TARGET_THEN_CURRENT_PAIR_RE.search(text)
        if pm:
            target, target_raw = parse_price_value(pm.group("v1"), market), pm.group("v1").strip()
            current, current_raw = parse_price_value(pm.group("v2"), market), pm.group("v2").strip()

    # 0b) KUVIC OCR header layout fallback: "목표주가 현재주가 상승여력 ... {TP} {CP} {upside}%"
    #     Values appear much later on the merged line — the pair regex can't bridge the gap.
    #     Only fires when pair matching above found nothing AND values are magnitude-plausible.
    if target is None:
        kb = KUVIC_PRICE_BLOCK_RE.search(first_page)
        if kb:
            tp_raw = kb.group("tp").strip()
            cp_raw = kb.group("cp").strip()
            tp_val = parse_price_value(tp_raw, market)
            cp_val = parse_price_value(cp_raw, market)
            # Sanity: tp > cp, ratio in [1.01, 10], and both values >= 1000 for KR (≥ 1¢ for US)
            min_plausible = 1000.0 if market == "KR" else 1.0
            if (
                tp_val is not None and cp_val is not None
                and tp_val > cp_val
                and 1.01 <= tp_val / cp_val <= 10.0
                and tp_val >= min_plausible and cp_val >= min_plausible
            ):
                target, target_raw = tp_val, tp_raw
                current, current_raw = cp_val, cp_raw

    # 0c) VOERA 라벨-블록→값-블록 레이아웃:
    #     "현재주가 목표주가 상승여력 19,400 원 30,000 원 54.6 %"
    #     라벨이 먼저 나오고(현재주가 / 목표주가 상승여력) 값이 나중에 나오므로
    #     라벨-창 방식(step 1)은 현재주가 레이블 근처에서 첫 값(cp)을 목표가로 오인식함.
    #     상승여력도 이 블록에서 직접 추출하여 UPSIDE_RE 미매칭 케이스를 보완한다.
    _voera_upside = None
    if target is None:
        vb = VOERA_LABEL_BLOCK_RE.search(first_page)
        if vb:
            cp_raw_v = vb.group("cp").strip()
            tp_raw_v = vb.group("tp").strip()
            cp_val_v = parse_price_value(cp_raw_v, market)
            tp_val_v = parse_price_value(tp_raw_v, market)
            min_plausible = 1000.0 if market == "KR" else 1.0
            if (
                tp_val_v is not None and cp_val_v is not None
                and tp_val_v > cp_val_v
                and 1.01 <= tp_val_v / cp_val_v <= 10.0
                and tp_val_v >= min_plausible and cp_val_v >= min_plausible
            ):
                target, target_raw = tp_val_v, tp_raw_v
                current, current_raw = cp_val_v, cp_raw_v
                _voera_upside = float(vb.group("upside"))

    # 1) 라벨 뒤 토큰 — 창 안에서 통화 표기 우선, 없으면 그럴듯한 무통화 숫자 (KUVIC/STAR 레이아웃)
    if target is None:
        target, target_raw = choose_price_after_label(text, TARGET_LABEL_RE, market, lenient=True)
    if current is None:
        current, current_raw = choose_price_after_label(text, CURRENT_LABEL_RE, market, lenient=True)

    # 2) Valuation prose often puts the price before "목표 주가/Target Price".
    if target is None:
        target, target_raw = choose_price_before_label(text, TARGET_LABEL_RE, market)

    # 3) SMIC-style prose layout: "Base Case: 53,000원" or "Bull Case: 54,500원"
    #    Used as last-resort when no standard label found — take the first (Base) case as the target.
    if target is None:
        bm = BASE_BULL_CASE_RE.search(first_page)
        if bm:
            raw_str = bm.group(0).strip()
            val = parse_price_value(raw_str, market)
            if val is not None:
                target, target_raw = val, raw_str

    # 3b) 본문 고신뢰 힌트: "목표주가 30,000원, 투자의견 BUY 제시" 패턴 (모든 학교 공통)
    #     VOERA 표지 소제목, 본문 맺음말 등에서 목표주가를 명시적으로 재확인하는 문장.
    #     step 0c가 이미 처리했을 수 있으나, 레이아웃 불일치 시 보조 소스로 작동.
    if target is None:
        itm = IN_TEXT_TARGET_PRICE_RE.search(first_page)
        if itm is None:
            full_prose = " ".join(compact_line(x) for x in lines[:360])
            itm = IN_TEXT_TARGET_PRICE_RE.search(full_prose)
        if itm is not None:
            raw_str = itm.group(1).strip() + "원"
            val = parse_price_value(raw_str, market)
            if val is not None:
                target, target_raw = val, raw_str

    # 4) Extended prose search in the full document (beyond first 180 lines) for documents where
    #    the target price is stated clearly in a later section (e.g. "목표 주가 X원으로 매수").
    if target is None:
        full_text_rest = " ".join(compact_line(x) for x in lines[180:360])
        t2, t2r = choose_price_after_label(full_text_rest, TARGET_LABEL_RE, market, lenient=True)
        if t2 is None:
            t2, t2r = choose_price_before_label(full_text_rest, TARGET_LABEL_RE, market)
        if t2 is not None:
            target, target_raw = t2, t2r

    upside = None
    um = UPSIDE_RE.search(text)
    if um:
        upside = float(um.group(2))
        if um.group(1).replace(" ", "").startswith("하락") and upside > 0:
            upside = -upside
    # 0c 에서 추출한 VOERA 블록 상승여력: UPSIDE_RE가 못 잡은 경우에만 사용
    if upside is None and _voera_upside is not None:
        upside = _voera_upside

    # 정합성 가드: 목표가==현재가인데 상승여력이 0이 아니면 현재가 쪽 오파싱 의심 → 현재가 폐기
    # (분리형 레이아웃은 위의 pair 처리가 이미 해결하므로, 남는 충돌은 현재가 라벨 오매칭이 대부분)
    if target is not None and current is not None and upside is not None and target == current and abs(upside) > 1:
        current = current_raw = None

    # OCR 오인식('28기000원'→'000원'=0.0) 등 비현실 가격 차단
    minimum = 100 if market == "KR" else 0.2
    if target is not None and target < minimum:
        target = target_raw = None
    if current is not None and current < minimum:
        current = current_raw = None
    return target, target_raw, current, current_raw, upside
