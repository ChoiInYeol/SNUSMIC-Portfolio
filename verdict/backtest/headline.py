"""Which strategy the site leads with: the one in place, until another is clearly better in sample."""
from __future__ import annotations

import math

HEADLINE, LEAD = "W_allweather_chandelier", 0.05


def headline_rank(item: tuple[str, dict]) -> tuple[float, str]:
    """Deterministic IS-only headline rank; OOS flips cannot alter selection."""
    key, result = item
    value = result.get("in_sample", {}).get("sharpe")
    score = float(value) if value is not None and math.isfinite(float(value)) else float("-inf")
    return score, key


def choose_headline(results: dict[str, dict]) -> str:
    """HEADLINE stays until another's in-sample Sharpe is LEAD higher: two that are level would trade places from day to day,
    and with them the whole model portfolio."""
    best, result = max(results.items(), key=headline_rank)
    if HEADLINE not in results or best == HEADLINE:
        return best
    return best if headline_rank((best, result))[0] >= headline_rank((HEADLINE, results[HEADLINE]))[0] + LEAD else HEADLINE
