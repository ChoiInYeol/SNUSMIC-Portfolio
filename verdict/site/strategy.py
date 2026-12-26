"""nav.json: the daily line of each strategy beside the indices, and the costs they pay."""
from __future__ import annotations

from verdict.backtest import costs
from verdict.site.catalog import BENCHMARKS, STRATEGIES
from verdict.site.page import num


def build_nav(nav: dict) -> dict:
    """Every line stands at 100 the day before the first session."""
    unknown = nav["strategies"].keys() - STRATEGIES.keys() | nav["benchmarks"].keys() - BENCHMARKS.keys()
    if unknown:
        raise ValueError(f"lines without a name in site/catalog.py: {sorted(unknown)}")
    return {"as_of": nav["dates"][-1], "dates": nav["dates"],
            "lines": [{"key": key, "name": names[key], "kind": kind, "values": values}
                      for kind, names, group in (("strategy", STRATEGIES, nav["strategies"]), ("index", BENCHMARKS, nav["benchmarks"])) for key, values in group.items()],
            "costs": {"sell_tax_pct": num(100 * costs.SELL_TAX), "friction_pct": num(100 * costs.BASE.buy)}}
