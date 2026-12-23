"""Printed prices against the market's: onto today's split basis, and a flag on targets nobody can have meant."""
from __future__ import annotations

import datetime as dt

import pandas as pd

from verdict.prices import marcap
from verdict.reports.dates import date_from_string
from verdict.reports.model import ParsedReport, add_qa_flag, classify_rating, compute_issues
from verdict.reports.printed import PRICE_TOKEN_RE, parse_price_value, value_from_price_token


def apply_market_prices_to_parsed(parsed: list[ParsedReport], price_cache: dict[tuple[str, str], pd.DataFrame]) -> None:
    """발간가를 시세 창고 기반으로 재계산한다.

    report_current_price = 발간 유효일 당일 또는 그 이전의 마지막 종가.
    텍스트 파싱값은 report_current_price_raw에 보존.
    stated_upside_pct도 시세 기반 발간가로 재계산한다.
    """
    for r in parsed:
        if not r.ticker or not r.market or r.market not in {"KR", "US"}:
            continue
        effective_date = date_from_string(r.report_date) or date_from_string(r.filename_date)
        if effective_date is None:
            continue
        prices = price_cache.get((r.market, r.ticker))
        if prices is None or prices.empty:
            continue
        prices_sorted = prices.sort_index()
        # Last available close ON OR BEFORE effective date
        on_or_before = prices_sorted[prices_sorted.index <= pd.Timestamp(effective_date)]
        if on_or_before.empty:
            continue
        market_price = float(on_or_before.iloc[-1]["close"])
        r.report_current_price = market_price
        # Recompute stated_upside_pct from market-based 발간가
        if r.target_price is not None and market_price > 0:
            r.stated_upside_pct = round((r.target_price / market_price - 1) * 100, 4)


MAX_QUOTE_GAP_DAYS = 14
PRINTED_PRICE_TOLERANCE = 0.12  # a cover quotes a close from a few days before its date
PRINTED_PRICE_MISMATCH = 0.30   # beyond this the ticker, the date or a printed number was misread


def document_price(r: ParsedReport) -> float | None:
    """The current price printed in the report, in the prices of its day."""
    token = PRICE_TOKEN_RE.search(r.report_current_price_raw or "")
    if not token:
        return None
    value, _ = value_from_price_token(token, r.market)
    return value if value and value > 0 else None


def _close_by(closes: pd.Series, day: dt.date | None) -> float | None:
    """The last close on or before `day`, unless trading had stopped long before."""
    if day is None:
        return None
    held = closes[:pd.Timestamp(day)]
    return None if held.empty or (pd.Timestamp(day) - held.index[-1]).days > MAX_QUOTE_GAP_DAYS else float(held.iloc[-1])


def price_basis(r: ParsedReport, prices: pd.DataFrame) -> float:
    """What to multiply a printed price by to compare it with today's split-adjusted prices.

    The printed prices belong to the cover date, which can be months before the upload. For Korean shares the
    ratio is exact: adjusted close over unadjusted close of that day. US prices are stored adjusted only, so the
    printed current price stands in, and only when it fits neither the cover date nor the upload date: a price
    that simply moved between the two is not a split.
    """
    closes = prices["close"].sort_index()
    cover, upload = date_from_string(r.authored_date) or date_from_string(r.report_date), date_from_string(r.report_date)
    printed = document_price(r)
    near = lambda price: printed is not None and price is not None and abs(printed / price - 1) <= PRINTED_PRICE_TOLERANCE  # noqa: E731
    if r.market == "KR" and cover:
        raw = marcap.closes(r.ticker)
        days = raw.index.intersection(closes.index)
        adjusted, unadjusted = _close_by(closes[days], cover), _close_by(raw[days], cover)
        if adjusted and unadjusted:
            if near(adjusted) and not near(unadjusted):
                return 1.0  # printed after the event, or already on today's basis
            return adjusted / unadjusted if abs(adjusted / unadjusted - 1) > 0.005 else 1.0
    if printed is None or r.target_price is None or not 0.3 <= r.target_price / printed <= 4.0:
        return 1.0
    ratios = [price / printed for day in (cover, upload) if (price := _close_by(closes, day))]
    if not ratios or any(0.67 < ratio < 1.5 for ratio in ratios):
        return 1.0
    return ratios[0]


def rescale_targets(parsed: list[ParsedReport], price_cache: dict[tuple[str, str], pd.DataFrame]) -> dict[str, float]:
    """Move printed targets onto the adjusted price basis. Returns the ratio used per source file.

    target_price_raw keeps the printed string.
    """
    basis: dict[str, float] = {}
    for r in parsed:
        prices = price_cache.get((r.market or "", r.ticker or ""))
        if prices is None or prices.empty or not r.report_date:
            continue
        ratio = basis[r.source_file] = price_basis(r, prices)
        printed, closes = document_price(r), prices["close"].sort_index()
        quoted = [price for day in (r.authored_date, r.report_date) if (price := _close_by(closes, date_from_string(day)))]
        if printed and quoted and all(abs(printed * ratio / price - 1) > PRINTED_PRICE_MISMATCH for price in quoted):
            add_qa_flag(r, "printed_price_mismatch")
        if r.target_price is None or ratio == 1.0:
            continue
        r.target_price = round(r.target_price * ratio, 4)
        if r.report_current_price:
            r.stated_upside_pct = round((r.target_price / r.report_current_price - 1) * 100, 4)
        add_qa_flag(r, "target_split_adjusted")
    return basis


def apply_target_sanity(parsed: list[ParsedReport], basis: dict[str, float] | None = None) -> None:
    """Buy 등급 레코드의 목표가 정합성을 검증하고 의심 레코드를 플래그한다.

    1. target_price <= report_current_price (시세 기반): 상승 여력 없음 → 스왑 시도
       - report_current_price_raw 값이 target_price보다 크고
         그 raw 값이 market 발간가의 ±15% 이내이면 → 파싱 스왑 오류: 값 교환
       - 그렇지 않으면 → target_price를 null, qa_flag 'target_price_suspect' 추가
    2. 스왑/null 처리 후 compute_issues 재계산
    3. If the printed current price is missing or implausible (upside outside [0.7, 4.0]) and the
       market-based upside > 300%: flag target_price_suspect, null hit fields.

    Targets are on the adjusted basis already (rescale_targets); `basis` brings printed prices onto it.
    """
    basis = basis or {}
    for r in parsed:
        if classify_rating(r.rating) != "buy":
            continue
        if r.target_price is None or r.report_current_price is None:
            continue
        market_price = r.report_current_price  # 시세 기반 발간가
        if r.target_price > market_price:
            continue  # 정상: 목표가 > 발간가
        # Suspicious: target <= market price on a Buy
        raw_current_val = document_price(r)
        if raw_current_val is not None:
            raw_current_val *= basis.get(r.source_file, 1.0)
        swapped = False
        if raw_current_val is not None and raw_current_val > r.target_price:
            # Swap heuristic: swapped "current" must be within ±15% of market price
            if market_price > 0 and abs(raw_current_val / market_price - 1) <= 0.15:
                # Swap: the text "current" was actually the target, and vice versa.
                # Capture originals before mutation.
                old_target_raw = r.target_price_raw
                old_current_raw = r.report_current_price_raw
                r.target_price = raw_current_val
                r.target_price_raw = old_current_raw  # old parsed-current string becomes target raw
                r.report_current_price_raw = old_target_raw or ""  # old target string becomes current raw
                # report_current_price stays as market-derived value (already set)
                r.stated_upside_pct = round((r.target_price / market_price - 1) * 100, 4) if market_price > 0 else None
                add_qa_flag(r, "target_swapped_from_raw")
                swapped = True
        if not swapped:
            r.target_price = None
            r.target_price_raw = None
            r.stated_upside_pct = None
            add_qa_flag(r, "target_price_suspect")
        compute_issues(r)

    for r in parsed:
        if classify_rating(r.rating) != "buy":
            continue
        if r.target_price is None or r.report_current_price is None:
            continue
        if "target_manually_corrected" in (r.qa_flags or ""):
            continue
        market_price = r.report_current_price
        if market_price <= 0:
            continue
        market_upside = r.target_price / market_price - 1.0  # fractional
        printed = document_price(r)
        if printed is not None:
            printed *= basis.get(r.source_file, 1.0)
            if 0.7 <= r.target_price / printed <= 4.0 and 0.67 < market_price / printed < 1.5:
                continue  # the report's own numbers agree with each other and with the market

        if market_upside <= 3.0:
            continue  # the upside is believable

        # Reach here when the printed price is missing or its upside is implausible,
        # yet market-based upside > 300% → cannot trust this target.
        if "target_price_suspect" not in (r.qa_flags or ""):
            add_qa_flag(r, "target_price_suspect")
        r.target_price = None
        r.target_price_raw = None
        r.stated_upside_pct = None
        compute_issues(r)

    # ── Unit-magnitude correction pass ──────────────────────────────────────
    # Buy records where target/발간가 > 6 — try ÷10 / ÷100 / ×1000 unit hypotheses.
    # Apply only when exactly one correction lands in the sane ratio window [1.05, 3.0].
    # IMPORTANT: use the document-stated current price (from raw text), not the yfinance
    # split-adjusted market price, to avoid false corrections on old split-heavy stocks (e.g. TSLA).
    for r in parsed:
        if classify_rating(r.rating) != "buy":
            continue
        if r.target_price is None:
            continue
        # Never touch records whose target_price was set by a manual correction.
        if "target_manually_corrected" in (r.qa_flags or ""):
            continue
        # Only apply unit correction when there is evidence of a parsing/OCR issue.
        # Without this guard, extreme-bull-case targets (e.g. 1400% upside) are wrongly halved.
        qa = r.qa_flags or ""
        has_issue_signal = "target_price_suspect" in qa or "ocr_fallback" in qa or "ocr_inconsistent" in qa
        if not has_issue_signal:
            continue
        # Prefer the raw document price over the yfinance-overwritten report_current_price.
        doc_price = parse_price_value(r.report_current_price_raw, r.market) if r.report_current_price_raw else None
        if doc_price is None or doc_price <= 0:
            continue
        doc_price *= basis.get(r.source_file, 1.0)
        market_price = doc_price
        ratio = r.target_price / market_price
        if ratio <= 6:
            continue  # already sane
        candidates: list[tuple[float, str]] = []
        for factor, label in ((0.1, "div10"), (0.01, "div100"), (1000.0, "mul1000")):
            adjusted = r.target_price * factor
            adj_ratio = adjusted / market_price
            if 1.05 <= adj_ratio <= 3.0:
                candidates.append((adjusted, label))
        if len(candidates) == 1:
            r.target_price = round(candidates[0][0], 2)
            r.stated_upside_pct = round((r.target_price / market_price - 1) * 100, 4)
            add_qa_flag(r, "target_unit_corrected")
            # Remove suspect flag if it was set
            flags = set((r.qa_flags or "").split(";")) - {"", "target_price_suspect"}
            r.qa_flags = ";".join(sorted(flags)) or None
            compute_issues(r)
