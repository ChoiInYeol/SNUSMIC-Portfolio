"""Price batch, last step: bring the index series up to date and leave every derived price frame ready.

The research steps after the batch (scoring, backtest, robustness, statistics) only read what is stored:
the indices are current through today's closed bar, so their loaders download nothing, and every ticker's
parsed frame (with the backtest's indicator columns) is already cached for the file the batch left.
"""
from __future__ import annotations

import json

from verdict import lake
from verdict.backtest import frames
from verdict.files import replace_atomic
from verdict.prices import marcap
from verdict.prices.indices import (
    load_gld, load_kosdaq, load_kosdaq150_fund, load_kospi, load_kospi_total_return, load_nasdaq, load_nasdaq100, load_nasdaq_total_return,
    load_sp500, load_sp500_total_return, load_usdkrw,
)
from verdict.prices.store import flush_bronze, read_price_csv, save_price_frames

INDEX_LOADERS = (load_kospi, load_kosdaq, load_sp500, load_nasdaq100, load_nasdaq, load_gld,
                 load_kospi_total_return, load_sp500_total_return,
                 load_nasdaq_total_return, load_kosdaq150_fund, load_usdkrw)


def main() -> int:
    for load in INDEX_LOADERS:
        load()
    ready = 0
    for path in sorted(lake.SILVER_PRICES.glob("*.csv")):
        read_price_csv(path)
        market, _, ticker = path.stem.partition("_")
        if market in {"KR", "US"} and frames.load_prices(ticker, market) is not None:
            ready += 1
    save_price_frames()
    # The page models are made from tracked files alone, so the board of each code leaves the price lake here.
    replace_atomic(lake.SILVER_BOARDS, lambda fh: json.dump(marcap.boards(), fh, indent=0, sort_keys=True))
    print(f"price frames ready: {ready} tickers, {len(INDEX_LOADERS)} indices current")
    return 0


if __name__ == "__main__":
    status = main()
    flush_bronze()
    raise SystemExit(status)
