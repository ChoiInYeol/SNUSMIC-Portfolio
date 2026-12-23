"""The funded account's mandate: ids, frozen settings, contributions, and which session each instant belongs to."""
from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo

from verdict.backtest.config import ACCOUNT_COST_PER_SIDE, POSITION_WEIGHT
from verdict.prices.calendars import first_trading_day_of_month, market_open, next_trading_day, previous_trading_day, session_close
from verdict.prices.clock import closed_bar_end

KST = ZoneInfo("Asia/Seoul")
SCHEMA_VERSION = "1.0"
ACCOUNT_ID = "funded-w50-v2"
POLICY_VERSION = "w-open-plan-v1"
PROPOSED_LABEL = "제안값(미확정)"
BACKTEST_LABEL = "백테스트 구간 (simulated)"
LIVE_LABEL = "실전 구간"
CONFIRMED_LABEL = "사용자 확정"
MARKETS = ("KR", "US")
BENCHMARKS = {"KR": "INDEX:KOSPI", "US": "INDEX:SP500"}  # whose bar, with those of the shares, says the session's data is in
CONTRIBUTION_LEAD = dt.timedelta(minutes=30)              # the deposit lands 30 minutes before the KR open
ATR_COLUMN = {20: "atr20", 42: "atr", 63: "atr63"}
RESTATED = {"KR": 0.005, "US": 0.0005}  # a close already written down is restated by more than this only after a split, a rights issue or, in Yahoo's US prices, a dividend
MORE_SHARES = 1.2                       # a smaller restatement leaves the share count alone: what the price lost was paid out

CONFIG = {
    "account_id": ACCOUNT_ID,
    "policy_version": POLICY_VERSION,
    "strategy": "W_allweather_chandelier",
    "initial_capital_krw": 50_000_000,
    "contribution": {"base_krw": 2_000_000, "step_krw": 1_000_000, "step_every_installments": 24},
    # Proposal only. A real genesis takes the rule from `init --contribution-day/--contribution-day-status`.
    "contribution_day": {
        "rule": "first_kr_trading_day_of_month_before_open", "day_of_month": None, "first_installment": "month_after_epoch",
        "holiday": "roll_forward", "status": "proposed_unconfirmed", "label": PROPOSED_LABEL,
        "description": "개시 다음 달부터 매월 첫 KRX 거래일 시가 30분 전(08:30 KST) 입금, 휴장일은 다음 거래일로 순연",
    },
    "atr_period": 42, "atr_mult": 5.75, "max_positions": 30,
    "position_weight": POSITION_WEIGHT, "min_fill_fraction": 0.5, "cost_per_side": ACCOUNT_COST_PER_SIDE,
    "missing_open_retry_sessions": 5,
    "cash_policy": "미투자 잔액은 무이자 원화 현금. W 백테스트의 올웨더 합성지수 파킹은 주문 불가라 적용하지 않음",
}
PARKING_EXCLUSION = {"ticker": "INDEX:AllWeather", "reason_code": "not_orderable",
                     "reason": "올웨더 합성지수는 거래 가능한 상품·시가가 없어 주문 대상이 아님. 미투자 잔액은 무이자 원화 현금으로 보유"}
METHOD = ("W 정책(신규 학회 매수 리포트 → 다음 시가 진입, ATR42×5.75 샹들리에 종가 스탑 → 다음 시가 청산, 최대 30종목, "
          "신규 진입 NAV 5%)을 정수 주식으로 따라가는 납입식 모의 계정. 계획은 시장별 종가·입력 검증 뒤 동결하고 "
          "실제 다음 시가가 기록된 뒤에만 체결한다. 주식 편도 0.3%. 납입은 원금이며 수익률(TWR)에서 제외. 실계좌 주문 아님.")


def contribution_amount(installment: int, config: dict = CONFIG) -> int:
    if installment < 1:
        raise ValueError("installments start at 1")
    c = config["contribution"]
    return c["base_krw"] + c["step_krw"] * ((installment - 1) // c["step_every_installments"])


def principal_after(installments: int, config: dict = CONFIG) -> int:
    """Initial capital plus the first `installments` contributions (no return, no cost)."""
    return config["initial_capital_krw"] + sum(contribution_amount(n, config) for n in range(1, installments + 1))


def contribution_day_rule(choice: str, status: str, first_installment: str = "month_after_epoch") -> dict:
    """`first-trading-day` or a calendar day 1..28 (rolled forward to a KRX trading day); proposed or confirmed.

    `first_installment`: "month_after_epoch" (installment 1 in the month after the schedule anchor) or
    "anchor_month" (installment 1 in the anchor's own month, e.g. the 2023-07 backtest start).
    """
    if first_installment not in ("month_after_epoch", "anchor_month"):
        raise ValueError("first installment must be 'month_after_epoch' or 'anchor_month'")
    if status not in ("proposed", "confirmed"):
        raise ValueError("contribution-day status must be 'proposed' or 'confirmed'")
    if choice == "first-trading-day":
        rule, day, text = "first_kr_trading_day_of_month_before_open", None, "매월 첫 KRX 거래일"
    elif choice.isdigit() and 1 <= int(choice) <= 28:
        rule, day, text = "kr_trading_day_on_or_after_day_of_month_before_open", int(choice), f"매월 {int(choice)}일(휴장 시 다음 KRX 거래일)"
    else:
        raise ValueError("contribution day must be 'first-trading-day' or a day of month 1..28")
    start = "개시 다음 달부터" if first_installment == "month_after_epoch" else "시작 월부터"
    return {"rule": rule, "day_of_month": day, "first_installment": first_installment, "holiday": "roll_forward",
            "status": "proposed_unconfirmed" if status == "proposed" else "user_confirmed",
            "label": PROPOSED_LABEL if status == "proposed" else CONFIRMED_LABEL,
            "description": f"{start} {text} 시가 30분 전(08:30 KST) 입금, 휴장일은 다음 거래일로 순연"}


def contribution_date(installment: int, anchor: dt.date, config: dict = CONFIG) -> dt.date:
    """Installment date counted from the schedule anchor (the epoch, or the backtest start for a seeded account)."""
    offset = installment - (1 if config["contribution_day"]["first_installment"] == "anchor_month" else 0)
    month = anchor.month - 1 + offset
    year, month = anchor.year + month // 12, month % 12 + 1
    day = config["contribution_day"]["day_of_month"]
    if day is None:
        return first_trading_day_of_month(year, month, "KR")
    return next_trading_day(dt.date(year, month, day) - dt.timedelta(days=1), "KR")


def schedule_anchor(genesis: dict) -> dt.date:
    return dt.date.fromisoformat(genesis.get("schedule_anchor") or parse_instant(genesis["epoch_at"]).astimezone(KST).date().isoformat())


def first_installment(genesis: dict) -> int:
    """Seeded accounts continue the backtest's installment numbering."""
    return (genesis.get("seed") or {}).get("installments_applied", 0) + 1


def contribution_effective(c: dict) -> dt.datetime:
    scheduled = market_open(dt.date.fromisoformat(c["scheduled_date"]), "KR") - CONTRIBUTION_LEAD
    return max(scheduled, dt.datetime.fromisoformat(c["recorded_at"]))


# ── instruments and calendars ───────────────────────────────────────────────

def instrument(ticker: str, market: str) -> tuple[dict | None, str | None]:
    """Tradable instrument for the follow-along list (integer shares), or None with a reason."""
    if ticker.startswith("INDEX:") or ":" in ticker:
        return None, "지수·합성 상품은 주문 불가"
    if market == "KR" and re.fullmatch(r"\d{6}", ticker):
        return {"symbol": f"KRX:{ticker}", "venue": "KRX", "currency": "KRW", "lot": 1}, None
    if market == "US" and re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", ticker):
        return {"symbol": f"US:{ticker}", "venue": "NYSE/NASDAQ", "currency": "USD", "lot": 1}, None
    return None, f"{market} 거래 가능 종목 코드 형식이 아님"


def close_at(day: dt.date, market: str) -> dt.datetime:
    return session_close(day, market).astimezone(dt.timezone.utc)


def expected_session(market: str, now: dt.datetime) -> dt.date:
    """Latest session whose bar is complete at `now` under this market's own cutoff, hours and holidays.

    prices/clock.py applies the regular cutoff (KR 15:45, US 16:15 NY) and any later special close (KRX CSAT day).
    """
    return previous_trading_day(closed_bar_end(market, now=now), market, inclusive=True)


def price_text(value: float, market: str) -> str:
    return f"${value:,.2f}" if market == "US" else f"{value:,.0f}원"


def parse_instant(value: str) -> dt.datetime:
    instant = dt.datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError(f"timestamp requires a timezone: {value}")
    return instant
