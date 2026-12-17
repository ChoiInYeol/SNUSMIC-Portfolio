# -*- coding: utf-8 -*-
"""Trading costs of every backtest engine, in one place.

Selling pays the Korean securities transaction tax. Both directions pay slippage and commission, which nobody
can know exactly, so every result is computed for each value in FRICTIONS; the published figures use the higher.
The tax is charged on US shares too: they have none, but a Korean account pays for the currency exchange.
Index parking is an ETF trade: no tax. Accounts that froze their costs when they opened pass their own with `using`.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

SELL_TAX = 0.002
FRICTIONS = (0.0005, 0.001)  # slippage + commission, each way


@dataclass(frozen=True)
class Costs:
    buy: float
    sell: float
    park: float


def case(friction: float) -> Costs:
    return Costs(buy=friction, sell=friction + SELL_TAX, park=friction)


BASE = case(max(FRICTIONS))
_current = BASE


def current() -> Costs:
    return _current


@contextmanager
def using(costs: Costs) -> Iterator[None]:
    global _current
    before, _current = _current, costs
    try:
        yield
    finally:
        _current = before
