"""Ratings and prices as they are printed, turned into values."""
from __future__ import annotations

import re

from verdict.reports.text import compact_line

RATING_RE = re.compile(r"\b(Strong\s+Buy|Buy|Sell|Hold|Neutral|Outperform|Underperform|Overweight|Underweight)\b|(강력\s*매수|적극\s*매수|매수|매도|중립|보유)", re.I)

KOREAN_RATINGS = {"강력매수": "Buy", "적극매수": "Buy", "매수": "Buy", "매도": "Sell", "중립": "Neutral", "보유": "Hold"}
PRICE_TOKEN_RE = re.compile(
    r"(?P<prefix>[$₩])?\s*(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?:[~\-–]\s*(?P<prefix2>[$₩])?\s*(?P<b>\d[\d,]*(?:\.\d+)?))?\s*(?P<suffix>원|엔|달러|USD|KRW|[$₩])?",
    re.I,
)


def normalize_rating(m: re.Match[str]) -> str:
    if m.group(1):
        return m.group(1).title()
    korean = re.sub(r"\s+", "", m.group(2))
    return KOREAN_RATINGS.get(korean, korean)


def parse_rating(lines: list[str]) -> str | None:
    for idx, line in enumerate(lines[:160]):
        if "Rating" in line or "투자의견" in line.replace(" ", ""):
            window = " ".join(compact_line(x) for x in lines[idx : idx + 8])
            m = RATING_RE.search(window)
            if m:
                return normalize_rating(m)
    head = " ".join(compact_line(x) for x in lines[:120])
    m = RATING_RE.search(head)
    return normalize_rating(m) if m else None


def number_to_float(value: str, market: str | None = None) -> float:
    normalized = value.replace(",", "")
    if market == "KR" and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):
        normalized = value.replace(".", "")
    return float(normalized)


def value_from_price_token(token: re.Match[str], market: str | None = None) -> tuple[float, str]:
    raw = token.group(0).strip()
    a = number_to_float(token.group("a"), market)
    b = number_to_float(token.group("b"), market) if token.group("b") else None
    return ((a + b) / 2 if b is not None else a), raw


def parse_price_value(raw: str, market: str | None) -> float | None:
    tm = PRICE_TOKEN_RE.search(raw)
    if not tm:
        return None
    value, _ = value_from_price_token(tm, market)
    return value
