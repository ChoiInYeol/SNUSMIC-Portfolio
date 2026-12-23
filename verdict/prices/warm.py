"""Price batch, last step: bring the index series up to date and leave every derived price frame ready.

The research steps after the batch (scoring, backtest, robustness, statistics) only read what is stored:
the indices are current through today's closed bar, so their loaders download nothing, and every ticker's
parsed frame (with the backtest's indicator columns) is already cached for the file the batch left.
"""
from __future__ import annotations

from verdict import lake
from verdict.backtest import warehouse
from verdict.prices.store import flush_bronze, read_price_csv, save_price_frames

INDEX_LOADERS = (warehouse.load_kospi, warehouse.load_sp500, warehouse.load_nasdaq, warehouse.load_gld,
                 warehouse.load_kospi_total_return, warehouse.load_sp500_total_return,
                 warehouse.load_nasdaq_total_return, warehouse.load_usdkrw)


def main() -> int:
    for load in INDEX_LOADERS:
        load()
    frames = 0
    for path in sorted(lake.SILVER_PRICES.glob("*.csv")):
        read_price_csv(path)
        market, _, ticker = path.stem.partition("_")
        if market in {"KR", "US"} and warehouse.load_prices(ticker, market) is not None:
            frames += 1
    save_price_frames()
    print(f"price frames ready: {frames} tickers, {len(INDEX_LOADERS)} indices current")
    return 0


if __name__ == "__main__":
    status = main()
    flush_bronze()
    raise SystemExit(status)
