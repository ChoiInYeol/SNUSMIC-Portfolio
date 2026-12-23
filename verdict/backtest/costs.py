"""Trading costs of every backtest engine, in one place.

Selling pays the Korean securities transaction tax. Both directions pay slippage and commission, which nobody
can know exactly: published figures use the higher value in FRICTIONS, and the lab's own screen shows both.
The tax is charged on US shares too: they have none, but a Korean account pays for the currency exchange.
Index parking is an ETF trade: no tax. The paper account froze its own costs when it opened (portfolio/account/rules.py).
"""
from __future__ import annotations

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
