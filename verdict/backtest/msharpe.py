"""S_msharpe: once a month, the weights with the best past Sharpe ratio among shares with a recent report."""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import pickle
from importlib.metadata import version

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs, fx
from verdict.backtest.accounting import close_trade, get_quote, liquidate_unquoted
from verdict.backtest.config import CASH_YIELD_DAILY, START_CAPITAL
from verdict.backtest.frames import frame_dates, has_day, price_at
from verdict.backtest.metrics import compute_result

S_WEIGHTS_CACHE_PATH = lake.GOLD_CACHE / "s_weights_cache.pkl"
# Bump when _msharpe_weights logic changes
S_WEIGHTS_CODE_TAG = "s_v2-monthly-inputs"


def code_fingerprint() -> str:
    """What a cached monthly weight depends on besides its returns matrix (whose hash keys each month):
    the optimiser's code, its bounds and the numerical libraries. Editing anything else in the engine no
    longer recomputes every month (48s)."""
    import inspect
    h = hashlib.sha256(S_WEIGHTS_CODE_TAG.encode())
    h.update(inspect.getsource(_msharpe_weights).encode())
    h.update(repr((S_MAX_WEIGHT, S_SHRINK_LAMBDA)).encode())
    for package in ("numpy", "pandas", "scipy", "scikit-learn"):
        h.update(f"{package}:{version(package)}".encode())
    return h.hexdigest()


def saved_weights(fresh: bool = False) -> dict:
    """The weights of the months solved before. They are a pure function of a month's return matrix and are found by its
    hash. Empty when the optimiser has changed since."""
    if not fresh and S_WEIGHTS_CACHE_PATH.exists():
        try:
            with open(S_WEIGHTS_CACHE_PATH, "rb") as fh:
                code, stored = pickle.load(fh)
            if code == code_fingerprint():
                return stored.get("msharpe", {})
        except Exception:
            pass
    return {}


def save_weights(weights: dict) -> None:
    try:
        S_WEIGHTS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(S_WEIGHTS_CACHE_PATH, "wb") as fh:
            pickle.dump((code_fingerprint(), {"msharpe": weights}), fh, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception as e:
        print(f"  WARNING: S-weights cache write failed: {e}", flush=True)


# ──────────────────────────────────────────────────────────────────────────────
# Strategy S: 포트폴리오 최적화 (월간 리밸런스)
#
# 유니버스: 18개월 유효 활성 종목 (buy report within 18mo).
# 가격 데이터: trailing 252d daily returns (점-in-time).
# S_msharpe — max-Sharpe: mean-variance, LedoitWolf 수축
#   (sklearn if available, else λ=0.3 diagonal shrinkage), long-only w≤15%
#
# 월 리밸런스: 월말 종가로 가중치 계산, 다음 거래일 시가 체결.
# 비용: 실제로 산 금액과 판 금액에 costs.py의 비용.
# ──────────────────────────────────────────────────────────────────────────────

S_UNIVERSE_MONTHS   = 18
S_LOOKBACK_DAYS     = 252
S_MIN_STOCKS        = 3      # minimum stocks to run optimisation
S_MAX_WEIGHT        = 0.15   # max weight per stock
S_SHRINK_LAMBDA     = 0.3    # simple shrinkage fallback


def _msharpe_weights(ret_df: pd.DataFrame) -> dict[str, float]:
    """
    Maximum Sharpe weights via mean-variance optimisation.
    Covariance: LedoitWolf (sklearn) or simple shrinkage (λ=0.3).
    Long-only, w ≤ 15%, solved with scipy.optimize.minimize.
    """
    import numpy as np
    from scipy.optimize import minimize

    tickers = list(ret_df.columns)
    n = len(tickers)
    mu = ret_df.mean().values * 252  # annualised

    try:
        from sklearn.covariance import LedoitWolf  # type: ignore
        lw = LedoitWolf().fit(ret_df.values)
        cov = lw.covariance_ * 252
    except Exception:
        raw_cov = ret_df.cov().values * 252
        cov = (1 - S_SHRINK_LAMBDA) * raw_cov + S_SHRINK_LAMBDA * np.diag(np.diag(raw_cov))

    w0 = np.ones(n) / n
    bounds = [(0.0, S_MAX_WEIGHT)] * n
    constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}]

    def neg_sharpe(w: "np.ndarray") -> float:
        port_ret = float(w @ mu)
        port_var = float(w @ cov @ w)
        if port_var <= 0:
            return 1e9
        return -port_ret / (port_var ** 0.5)

    try:
        res = minimize(neg_sharpe, w0, method="SLSQP", bounds=bounds, constraints=constraints,
                       options={"maxiter": 500, "ftol": 1e-9})
        if res.success:
            w_opt = np.maximum(res.x, 0.0)
            total = w_opt.sum()
            if total > 0:
                w_opt /= total
                return {t: float(w_opt[i]) for i, t in enumerate(tickers)}
    except Exception:
        pass
    return {t: 1.0 / n for t in tickers}


def _month_returns_reference(prices: dict[str, pd.DataFrame], tickers: list[str],
                             lookback_start: dt.date, day_ts: pd.Timestamp) -> pd.DataFrame:
    """A month's return matrix built ticker by ticker: the definition _ReturnPanel.month reproduces."""
    ret_cols: dict[str, pd.Series] = {}
    for ticker in tickers:
        df = prices[ticker]
        sub = df.loc[(df.index >= pd.Timestamp(lookback_start)) & (df.index <= day_ts), "close"]
        if len(sub) >= 30:
            ret_cols[ticker] = sub.pct_change().dropna()
    return pd.DataFrame(ret_cols).dropna(how="any")


class _ReturnPanel:
    """Every ticker's own close-to-close returns in one matrix, cut per month-end.

    month() equals _month_returns_reference (same columns, dates and float64 values, so the weight-cache
    hash is unchanged): a ticker's first bar inside the window has no return, and only dates on which every
    selected ticker has one are kept. A missing close would let pct_change's padding reach across the
    window's start, so a panel with one falls back to the reference construction.
    """

    def __init__(self, prices: dict[str, pd.DataFrame], tickers: list[str]) -> None:
        self.prices = prices
        self.exact = not any(prices[t]["close"].isna().any() for t in tickers)
        self.bars = {t: prices[t].index.values.view("i8") for t in tickers}
        self.days = np.unique(np.concatenate(list(self.bars.values()))) if tickers else np.array([], "i8")
        self.col = {t: j for j, t in enumerate(tickers)}
        self.ret = np.full((len(self.days), len(tickers)), np.nan)
        if self.exact:
            for t, j in self.col.items():
                self.ret[np.searchsorted(self.days, self.bars[t]), j] = prices[t]["close"].pct_change().to_numpy()

    def month(self, tickers: list[str], lookback_start: dt.date, day_ts: pd.Timestamp) -> pd.DataFrame:
        if not self.exact:
            return _month_returns_reference(self.prices, tickers, lookback_start, day_ts)
        lo, hi = pd.Timestamp(lookback_start).value, day_ts.value
        r0, r1 = np.searchsorted(self.days, lo, "left"), np.searchsorted(self.days, hi, "right")
        cols, firsts = [], []
        for t in tickers:
            bars = self.bars[t]
            a, b = np.searchsorted(bars, lo, "left"), np.searchsorted(bars, hi, "right")
            if b - a >= 30:
                cols.append(t)
                firsts.append(np.searchsorted(self.days, bars[a]) - r0)
        if not cols:
            return pd.DataFrame()
        block = self.ret[r0:r1][:, [self.col[t] for t in cols]]
        block[firsts, np.arange(len(cols))] = np.nan
        keep = ~np.isnan(block).any(axis=1)
        return pd.DataFrame(block[keep], index=pd.DatetimeIndex(self.days[r0:r1][keep]), columns=cols)


def run_portfolio_opt(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    variant: str = "msharpe",
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
    weight_schedule: dict[dt.date, dict[str, float]] | None = None,
    weights_memo: dict[str, dict[str, float] | None] | None = None,
) -> dict:
    """
    S 포트폴리오 최적화 (월간 리밸런스): max-Sharpe 가중치.
    유니버스: 18개월 내 buy report 종목.
    Trailing 252d 일별 수익률로 가중치 계산.
    월말 신호 → 다음 거래일 시가 체결.
    비용: 실제로 산 금액과 판 금액에 costs.py의 비용.

    weights_memo (perf cache): {month_end_iso:input_hash → filtered target_weights | None}.
    가중치는 그 달 수익률 행렬의 순수 함수 — 같은 행렬이면 캐시 재생이 재계산과 결과 동일.
    None = 해당 월말에 가중치 미산출(유니버스 부족/실패) 기록.
    weight_schedule: {월말일 → {티커: 비중}}을 주면 최적화 대신 그 비중으로 같은 체결 규칙을 돈다
    (체결·환산 회계를 고정 비중으로 검증하는 테스트용).
    """
    # 의존성 누락은 즉시 크게 실패 (과거 버그: scipy 미설치 시 월별 except가 ImportError를 삼켜
    # NAV 1.0 평탄·거래 0건의 "유령 전략"이 조용히 출력되었다). 찾기만 하고 불러오지는 않는다: 캐시된 달은
    # 최적화를 돌리지 않으므로 0.5s 걸리는 import를 아낀다.
    import importlib.util
    try:
        found = importlib.util.find_spec("scipy.optimize") is not None
    except ImportError:
        found = False
    if not found:
        raise RuntimeError(f"S({variant}) 전략은 scipy가 필요합니다: scipy.optimize 없음")

    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}   # ticker -> {shares, entry_price, cost, last_close, entry_date, ...}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []

    # Build per-ticker valid date ranges
    ticker_valid: dict[str, list[tuple[dt.date, dt.date]]] = {}
    for rdate, ticker, source, n_clubs in reports:
        expire = rdate + dt.timedelta(days=int(S_UNIVERSE_MONTHS * 30.44))
        ticker_valid.setdefault(ticker, []).append((rdate, expire))

    # Calendar helpers
    cal_s = pd.Series(calendar)
    month_ends: set[dt.date] = set(
        cal_s.groupby(cal_s.apply(lambda d: (d.year, d.month))).last().values
    )
    # Rebalance on the month's first day on which every market in the universe trades. The union
    # calendar's first day is often a KRX (or NYSE) holiday, and names without a bar that day were
    # simply left out of that month's book (17 of 84 months for KR names).
    sessions = [{d for t, f in prices.items() if (t.isdigit()) == is_kr for d in frame_dates(f)}
                for is_kr in (True, False)]
    sessions = [days for days in sessions if days]
    common = [d for d in calendar if all(d in days for days in sessions)] or list(calendar)
    common_s = pd.Series(common)
    month_firsts: set[dt.date] = set(
        common_s.groupby(common_s.apply(lambda d: (d.year, d.month))).first().values
    )

    # Target weights queue: computed at month-end, applied at the next rebalance day's open
    target_weights: dict[str, float] = {}   # ticker -> weight (from last month-end)
    panel = _ReturnPanel(prices, [t for t in ticker_valid if t in prices])

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades)

        # Month-first: execute rebalance
        if day in month_firsts and target_weights:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            if nav_now <= 0:
                nav_now = float(START_CAPITAL)

            new_positions: dict[str, dict] = {}
            new_cash = 0.0
            total_turnover = 0.0

            # Close positions not in new targets (or weight drops to 0)
            for ticker, pos in list(positions.items()):
                new_w = target_weights.get(ticker, 0.0)
                if new_w == 0.0:
                    q = get_quote(prices, ticker, day)
                    exit_price = float(q["open"]) if (q is not None and float(q["open"]) > 0) else pos["last_close"]
                    _fx_s = fx.rate(pos.get("market", "KR"), day)
                    proceeds = pos["shares"] * exit_price * _fx_s * (1 - costs.current().sell)
                    new_cash += proceeds
                    total_turnover += pos["shares"] * exit_price * _fx_s / nav_now
                    trades.append(close_trade(ticker, pos, day, exit_price, "s_rebalance_exit",
                                              ticker_reports, record_full_trades, None))

            cash_after_close = cash + new_cash

            # Open / resize positions
            for ticker, w in target_weights.items():
                if w <= 0:
                    continue
                target_value = nav_now * w
                cur_pos = positions.get(ticker)
                # v20 FX fix: cur_value must be in KRW like target_value/nav_now.
                # 누락 시(v19 회귀) US 보유 포지션 가치가 ~1/1400로 과소평가되어
                # delta_value ≈ 전체 목표금액 → 매월 현금에서 목표금액을 재차 차감하면서
                # 기존 보유분 가치는 증발 → NAV가 0으로 수렴 (S 3종·V 패밀리 MDD −100%의 근본 원인).
                _cur_fx = fx.rate(cur_pos.get("market", "KR"), day) if cur_pos else 1.0
                cur_value = cur_pos["shares"] * cur_pos["last_close"] * _cur_fx if cur_pos else 0.0

                df = prices.get(ticker)
                if df is None or not has_day(df, day_ts):
                    if cur_pos:
                        new_positions[ticker] = cur_pos
                    continue

                trade_price = price_at(df, day_ts, "open")
                if trade_price <= 0:
                    if cur_pos:
                        new_positions[ticker] = cur_pos
                    continue

                delta_value = target_value - cur_value
                turnover_frac = abs(delta_value) / nav_now
                total_turnover += turnover_frac

                if cur_pos:
                    # v20: delta-only resize — 비용은 실제 체결된 델타에만 부과하고,
                    # 현금이 모자라면 그만큼만 산다 (현금 없이 주식이 생기는 유령 매수 금지).
                    fx_t = fx.rate(cur_pos.get("market", "KR"), day)
                    if delta_value < 0:
                        sell_value = min(-delta_value, cur_pos["shares"] * trade_price * fx_t)
                        sell_shares = sell_value / (trade_price * fx_t) if trade_price * fx_t > 0 else 0.0
                        if sell_shares > 0 and cur_pos["shares"] > 0:
                            proceeds = sell_shares * trade_price * fx_t * (1 - costs.current().sell)
                            cash_after_close += proceeds
                            trades.append(close_trade(ticker, cur_pos, day, trade_price,
                                                      "s_rebalance_trim",
                                                      ticker_reports, record_full_trades, None,
                                                      shares_override=sell_shares,
                                                      cost_override=cur_pos["cost"] * (sell_shares / cur_pos["shares"])))
                        new_shares = cur_pos["shares"] - sell_shares
                        _rem_frac = (new_shares / cur_pos["shares"]) if cur_pos["shares"] > 0 else 0.0
                        new_cost = cur_pos["cost"] * _rem_frac
                    else:
                        add_budget = min(delta_value, cash_after_close)
                        if add_budget < 0:
                            add_budget = 0.0
                        cash_after_close -= add_budget
                        add_shares = add_budget * (1 - costs.current().buy) / (trade_price * fx_t)
                        new_shares = cur_pos["shares"] + add_shares
                        new_cost = cur_pos["cost"] + add_budget
                    if new_shares <= 0:
                        continue
                    new_positions[ticker] = {
                        "resized": True,
                        "shares": new_shares,
                        "entry_price": cur_pos["entry_price"],
                        "entry_date": cur_pos["entry_date"],
                        "cost": new_cost,
                        "last_close": trade_price,
                        "fx": fx_t,
                        "source": cur_pos["source"],
                        "n_clubs": cur_pos["n_clubs"],
                        "display_name": cur_pos["display_name"],
                        "market": cur_pos["market"],
                        "target_price": cur_pos.get("target_price"),
                        "entry_reason": f"{variant} 월간 리밸런스 — 목표비중 {w * 100:.1f}% 재조정 보유",
                    }
                else:
                    buy_budget = min(target_value, cash_after_close)
                    if buy_budget < target_value * 0.5:
                        continue
                    cash_after_close -= buy_budget
                    dn = ticker
                    mkt = "KR"
                    if ticker_reports:
                        tr_l = ticker_reports.get(ticker, [])
                        past = [r for r in tr_l if r["report_date"] <= day]
                        if past:
                            dn = past[-1]["display_name"]
                            mkt = past[0].get("market", "KR")
                    act_shares = buy_budget * (1 - costs.current().buy) / (trade_price * fx.rate(mkt, day))
                    new_positions[ticker] = {
                        "shares": act_shares,
                        "entry_price": trade_price,
                        "entry_date": day,
                        "cost": buy_budget,
                        "last_close": trade_price,
                        "fx": fx.rate(mkt, day),
                        "source": "",
                        "n_clubs": 1,
                        "display_name": dn,
                        "market": mkt,
                        "target_price": None,
                        "entry_reason": f"{variant} 월간 리밸런스 — 목표비중 {w * 100:.1f}% 신규 편입 (18개월 유효 리포트 유니버스)",
                    }

            positions = new_positions
            cash = cash_after_close
            target_weights = {}

        # Update last_close
        for ticker, pos in positions.items():
            df = prices.get(ticker)
            if df is not None and has_day(df, day_ts):
                pos["last_close"] = price_at(df, day_ts, "close")
                pos["fx"] = fx.rate(pos.get("market", "KR"), day)

        # Month-end: compute new target weights (point-in-time signal)
        if day in month_ends and weight_schedule is not None:
            sched_w = weight_schedule.get(day)
            if sched_w:
                target_weights = {t: v for t, v in sched_w.items() if v > 0.001}
        elif day in month_ends:
            lookback_start = day - dt.timedelta(days=S_LOOKBACK_DAYS + 30)
            eligible = [ticker for ticker, ranges in ticker_valid.items()
                        if any(start <= day <= end for start, end in ranges)
                        and ticker in prices and has_day(prices[ticker], day_ts)]
            ret_df = panel.month(eligible, lookback_start, day_ts)
            # Hash exactly what the optimiser sees, preserving column order.
            # New OOS bars leave historical months intact; historical corrections invalidate them.
            digest = hashlib.sha256(f"{variant}|{S_WEIGHTS_CODE_TAG}|{list(ret_df.columns)}".encode())
            digest.update(ret_df.index.values.tobytes())
            digest.update(np.ascontiguousarray(ret_df.to_numpy()).tobytes())
            mkey = f"{day.isoformat()}:{digest.hexdigest()}"
            if weights_memo is not None and mkey in weights_memo:
                computed = weights_memo[mkey]
            else:
                computed = None
                if len(ret_df) >= 20 and len(ret_df.columns) >= S_MIN_STOCKS:
                    try:
                        w_dict = _msharpe_weights(ret_df)
                        computed = {t: v for t, v in w_dict.items() if v > 0.001}
                    except Exception as e:
                        print(f"  S({variant}) weight computation failed on {day}: {e}", flush=True)
                if weights_memo is not None:
                    weights_memo[mkey] = computed
            if computed is not None:
                target_weights = dict(computed)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    # Force-close at end
    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                  ticker_reports, record_full_trades, None))

    # v15 sanity guard: a portfolio-opt run that never traded is a wiring bug, not a result
    if not trades:
        raise RuntimeError(
            f"S({variant}) 백테스트가 거래 0건으로 종료 — 가중치 계산이 매월 실패했을 가능성. "
            "로그의 'weight computation failed' 메시지를 확인하세요."
        )

    # v20 zero-NAV ghost guard: long-only(개별 비중 ≤15%, 무차입) 포트폴리오의 NAV는
    # 0 근처로 떨어질 수 없다 — 도달했다면 수익률이 아니라 회계 버그다
    # (예: v19 FX 누락 회귀 → S 3종 MDD −100% 유령). NaN NAV도 동일하게 즉시 실패.
    _nav_vals = [v for _, v in nav_series]
    if any((not math.isfinite(v)) or v <= 0 for v in _nav_vals):
        raise RuntimeError(
            f"S({variant}) NAV가 NaN/0 이하에 도달 — long-only 무차입 구조에서 불가능. "
            "리밸런스 회계(FX 환산·현금 차감)를 점검하세요."
        )
    _min_nav = min(_nav_vals)
    if _min_nav < START_CAPITAL * 0.02:
        raise RuntimeError(
            f"S({variant}) NAV 최저점이 시작자본의 {_min_nav / START_CAPITAL * 100:.2f}%까지 붕괴 — "
            "개별 비중 캡 15% long-only에서 −98%는 시장 손실이 아니라 회계 버그 신호입니다."
        )

    return compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)
