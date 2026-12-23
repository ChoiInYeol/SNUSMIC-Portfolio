"""Today's signals of the headline strategy: what it holds, what is near its stop, what it buys at the next open."""
from __future__ import annotations

import datetime as dt

import pandas as pd

from verdict.backtest.accounting import round_to_tick
from verdict.backtest.config import MAX_POSITIONS
from verdict.backtest.frames import asof_value
from verdict.backtest.metrics import compute_extension
from verdict.prices.calendars import next_trading_day


def next_open(market: str, as_of: dt.date, prices: dict[str, pd.DataFrame], markets: dict[str, str]) -> dt.date:
    """The market's first session without a bar yet. On a Korean evening that is tonight in New York and tomorrow in Seoul."""
    seen = [frame.index[frame.index <= pd.Timestamp(as_of)] for ticker, frame in prices.items() if markets.get(ticker) == market]
    last = max((days[-1].date() for days in seen if len(days)), default=as_of)
    return next_trading_day(last, market)


def compute_today_signals(
    perf: pd.DataFrame,
    prices: dict[str, pd.DataFrame],
    ticker_reports: dict[str, list[dict]],
    calendar: list[dt.date],
    headline_open_positions: dict,   # raw open_positions dict from the headline run
    headline_label: str,
    reports: list[tuple[dt.date, str, str, int]],
    kospi: pd.Series | None = None,
    regime_aware: bool = False,
    max_positions: int = MAX_POSITIONS,
) -> dict:
    """
    오늘의 신호 — "SOTA 전략이 지금 규칙대로 굴러간다면 일어날 매매" (v15 재정의).

      - 매수 임박(imminent_buys): 최근 5거래일 내 발간된 buy 리포트 중
        아직 미보유인 종목 — 익일 시가 진입이 지금 대기 중인 신호.
        슬롯 여유(slots.available)와 함께 보고.
      - 매도 임박(approaching_stop): 트레일링 스탑 3% 이내 포지션
        + 현재가가 이미 스탑 아래인 포지션(stop_hit=True → 다음 시가 청산).
      - 보유 중(open_positions): 현 포지션 + 스탑 레벨 + 과열계수.
      - 레짐(regime): T- 헤드라인일 때 KOSPI vs 200MA 상태.
        OFF = 유휴 현금 파킹 수익 0% (현금 보유). 진입 자체는 차단하지 않음 — 정직하게 명시.
      - watching(대기)은 카운트만 — 리포트 흐름이지 전략의 임박 신호가 아님.
    """
    as_of = calendar[-1] if calendar else dt.date.today()
    as_of_ts = pd.Timestamp(as_of)
    IMMINENT_BUY_TRADING_DAYS = 5    # 매수 임박: 최근 5거래일 내 리포트
    APPROACHING_STOP_PCT = 0.03      # 3% distance-to-stop threshold

    is_chandelier_family = "chandelier" in headline_label.lower() or "regime" in headline_label.lower()

    open_positions: list[dict] = []
    approaching_stop: list[dict] = []   # 매도 임박 (within 3% of stop, incl. stop hit)
    imminent_buys: list[dict] = []

    # ── 레짐 상태 (T- 계열: KOSPI < 200MA → 파킹 수익 0%) ───────────────────
    regime: dict | None = None
    if kospi is not None:
        kospi_close = asof_value(kospi, as_of)
        kospi_ma200 = asof_value(kospi.rolling(200, min_periods=100).mean(), as_of)
        if kospi_close > 0 and kospi_ma200 > 0:
            state = "ON" if kospi_close >= kospi_ma200 else "OFF"
            if regime_aware:
                note = (
                    "레짐 ON — 유휴 현금이 KOSPI 익스포저로 작동 중."
                    if state == "ON" else
                    "레짐 OFF — KOSPI < 200MA. 유휴 현금은 파킹 대신 현금 이자 연 3% 일복리 (v18). "
                    "신규 진입 규칙 자체는 유지됩니다."
                )
            else:
                note = "레짐 필터 없는 전략 — 참고용 KOSPI 200MA 상태."
            regime = {
                "applies": regime_aware,
                "state": state,
                "kospi_close": round(kospi_close, 2),
                "kospi_ma200": round(kospi_ma200, 2),
                "note": note,
            }

    # ── 보유 중: from headline open_positions dict ──────────────────────────
    already_in: set[str] = set()
    for ticker, pos in (headline_open_positions or {}).items():
        already_in.add(ticker)
        current_price = None
        df = prices.get(ticker)
        if df is not None:
            cv = df["close"].asof(as_of_ts)
            if pd.notna(cv):
                current_price = float(cv)

        entry_price = float(pos.get("entry_price", 0))
        unrealized_pct = round((current_price / entry_price - 1) * 100, 2) if current_price and entry_price else None
        stop_level = pos.get("stop")
        highest = pos.get("highest", entry_price)
        days_elapsed = (as_of - pos["entry_date"]).days if hasattr(pos.get("entry_date"), "date") else (as_of - dt.date.fromisoformat(str(pos.get("entry_date", as_of)))).days

        dist_to_stop_pct = None
        if stop_level and current_price and current_price > 0:
            dist_to_stop_pct = round((current_price - stop_level) / current_price * 100, 2)

        tr_list = ticker_reports.get(ticker, [])
        past_tr = [r for r in tr_list if r["report_date"] <= as_of]
        trigger_schools = sorted({r["school"] for r in past_tr})
        trigger_reports = [
            {
                "school": r["school"],
                "report_date": r["report_date"].isoformat(),
                "target_price": r["target_price"],
                "stated_upside_pct": r["stated_upside_pct"],
            }
            for r in sorted(past_tr, key=lambda x: x["report_date"], reverse=True)[:5]
        ]

        # Extension gauge (visible regardless of strategy family)
        ext_val = compute_extension(df, as_of) if df is not None else None

        pos_info: dict = {
            "ticker": ticker,
            "market": pos.get("market", "KR"),
            "display_name": pos.get("display_name", ticker),
            "entry_date": pos["entry_date"].isoformat() if hasattr(pos.get("entry_date"), "isoformat") else str(pos.get("entry_date", "")),
            "entry_price": round(entry_price, 4),
            "current_price": round(current_price, 4) if current_price else None,
            "unrealized_pct": unrealized_pct,
            "days_elapsed": days_elapsed,
            "highest_since_entry": round(float(highest), 4) if highest else None,
            "extension": ext_val,   # ATR% multiple from 50-MA (과열 게이지)
            "trigger_schools": trigger_schools,
            "trigger_reports": trigger_reports,
            "entry_reason": pos.get("entry_reason", ""),   # v18: 왜 진입했는가
        }
        if is_chandelier_family:
            # Round stop to exchange tick size (display boundary — conservative floor).
            # dist_to_stop_pct is recomputed from the rounded stop so UI percentages are consistent.
            market_code = pos.get("market", "KR")
            rounded_stop = round_to_tick(float(stop_level), market_code) if stop_level else None
            pos_info["stop_level"] = rounded_stop
            if rounded_stop and current_price and current_price > 0:
                dist_to_stop_pct = round((current_price - rounded_stop) / current_price * 100, 2)
            pos_info["dist_to_stop_pct"] = dist_to_stop_pct
            pos_info["stop_hit"] = bool(dist_to_stop_pct is not None and dist_to_stop_pct <= 0)

        open_positions.append(pos_info)

        # 매도 임박: within 3% of stop (스탑 터치 포함 — dist ≤ 0)
        if is_chandelier_family and dist_to_stop_pct is not None and dist_to_stop_pct <= APPROACHING_STOP_PCT * 100:
            approaching_stop.append(pos_info)

    open_positions.sort(key=lambda x: (x.get("dist_to_stop_pct") or 999))
    slots_available = max(0, max_positions - len(open_positions))

    # ── 매수 임박: 최근 5거래일 내 발간 buy 리포트, 미보유 ───────────────────
    recent_days = calendar[-IMMINENT_BUY_TRADING_DAYS:] if len(calendar) >= IMMINENT_BUY_TRADING_DAYS else calendar
    imminent_cutoff = recent_days[0] if recent_days else as_of
    recent_by_ticker: dict[str, list[dict]] = {}
    for rdate, ticker, source, n_clubs in reports:
        if imminent_cutoff <= rdate <= as_of and ticker not in already_in:
            tr_list = ticker_reports.get(ticker, [])
            match = next((r for r in tr_list if r["report_date"] == rdate), None)
            if match is not None:
                bucket = recent_by_ticker.setdefault(ticker, [])
                if not any(r["report_date"] == rdate for r in bucket):
                    bucket.append(match)

    markets = {ticker: rows[0].get("market", "KR") for ticker, rows in ticker_reports.items() if rows}
    opens = {market: next_open(market, as_of, prices, markets) for market in ("KR", "US")}
    for ticker, recent_reports in recent_by_ticker.items():
        # The share's own market decides, as in build_pending_entries: a US report of Monday is bought on Tuesday night,
        # so it is no order yet on Monday evening and still one on Tuesday evening.
        market = markets[ticker]
        recent_reports = [r for r in recent_reports if next_trading_day(r["report_date"], market) <= opens[market]]
        if not recent_reports:
            continue
        latest = max(recent_reports, key=lambda x: x["report_date"])
        latest_rdate = latest["report_date"]
        entry_day = next_trading_day(latest_rdate, market)
        entry_pending = entry_day == opens[market]
        entry_basis_date = None if entry_pending else entry_day
        entry_basis_price = None
        if entry_basis_date and ticker in prices:
            df = prices[ticker]
            ts = pd.Timestamp(entry_basis_date)
            if ts in df.index:
                entry_basis_price = float(df.loc[ts]["open"])

        # v18: 매수 사유 텍스트 — 헤드라인(샹들리에 패밀리) 진입 규칙 그대로
        _trigger_txt = ", ".join(
            f"{r['school']} {r['report_date'].isoformat()}"
            for r in sorted(recent_reports, key=lambda x: x["report_date"], reverse=True)
        )
        imminent_buys.append({
            "ticker": ticker,
            "market": market,
            "display_name": latest["display_name"],
            "n_schools": len({r["school"] for r in recent_reports}),
            "entry_basis_date": entry_basis_date.isoformat() if entry_basis_date else None,
            "entry_basis_price": round(entry_basis_price, 4) if entry_basis_price else None,
            "entry_pending": entry_pending,   # True = 익일 시가 진입이 아직 미래
            "entry_reason": f"학회 매수리포트 발간 → 익일 시가 진입 (트리거: {_trigger_txt})",
            "trigger_schools": sorted({r["school"] for r in recent_reports}),
            "trigger_reports": [
                {
                    "school": r["school"],
                    "report_date": r["report_date"].isoformat(),
                    "target_price": r["target_price"],
                    "stated_upside_pct": r["stated_upside_pct"],
                }
                for r in sorted(recent_reports, key=lambda x: x["report_date"], reverse=True)
            ],
        })

    imminent_buys.sort(key=lambda x: x["entry_basis_date"] or "9999", reverse=True)

    # ── 대기(watching) 카운트만: 유효 리포트 보유 종목 중 미보유 ─────────────
    # 목록은 전략의 "임박 신호"가 아니라 리포트 흐름 — 아카이브로 안내.
    watching_count = 0
    for ticker in set(ticker_reports.keys()) & set(prices.keys()):
        if ticker in already_in:
            continue
        if any(r["report_date"] <= as_of for r in ticker_reports.get(ticker, [])):
            watching_count += 1

    return {
        "as_of": as_of.isoformat(),
        "headline_strategy": headline_label,
        "disclaimer": "백테스트 규칙의 기계적 적용이며 투자 권유가 아닙니다. 과거 데이터 기반 시뮬레이션으로 미래 수익을 보장하지 않습니다.",
        "regime": regime,
        "slots": {
            "max_positions": max_positions,
            "open": len(open_positions),
            "available": slots_available,
        },
        "open_positions": open_positions,
        "approaching_stop": approaching_stop,
        "imminent_buys": imminent_buys,
        "watching_count": watching_count,
        "counts": {
            "open": len(open_positions),
            "approaching_stop": len(approaching_stop),
            "imminent_buys": len(imminent_buys),
            "watching": watching_count,
        },
    }
