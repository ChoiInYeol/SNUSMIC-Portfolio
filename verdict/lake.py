"""Medallion data-lake layout — the single source of truth for pipeline paths.

Bronze (raw)   : source bytes as collected, append-only, with collected_at / source / version.
Silver (clean) : validated, de-duplicated, schema-standardised derivations of bronze.
Gold           : purpose-built outputs (scores, backtest, signals, accounts, ops).
Serving        : apps/web/data, page-shaped JSON written only by site/export.py from gold.

See docs/DATA-LAYERS.md. Scripts must import paths from here instead of spelling literals,
so a layout change is a one-file change.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# ── Bronze: raw, append-only ────────────────────────────────────────────────
BRONZE = DATA / "bronze"
BRONZE_REPORTS = BRONZE / "reports"
BRONZE_FUNDED = BRONZE / "portfolio" / "funded-w50-v2"   # genesis, contributions, sessions, signals, order plans
BRONZE_PDFS = BRONZE_REPORTS / "pdfs"                    # {school}/{stem}.pdf (git-ignored, re-downloadable)
BRONZE_REPORT_MANIFEST = BRONZE_REPORTS / "manifest.json"  # one row per download: url, sha256, downloaded_at
BRONZE_KUVIC_ITEMS = BRONZE_REPORTS / "kuvic_items.json"
BRONZE_PRICES = BRONZE / "prices"                        # {vendor}/ingest_date=YYYY-MM-DD/{run_id}.csv.gz (git-ignored)
BRONZE_PRICE_LOG = BRONZE_PRICES / "_ingest.jsonl"       # one line per raw price fetch
BRONZE_REFERENCE = BRONZE / "reference"
BRONZE_KRX_NAMES = BRONZE_REFERENCE / "krx_names.json"   # official names fetched from pykrx until 2026-12 (kept)
BRONZE_KRX_NAME_OBSERVATIONS = BRONZE_REFERENCE / "krx_name_observations.jsonl"  # append-only new lookups
BRONZE_BENCHMARK_TOP10 = BRONZE / "benchmarks" / "top10"  # {region}/{YYYY-MM}.json month-end members, append-only

# ── Silver: cleaned, standardised ───────────────────────────────────────────
SILVER = DATA / "silver"
SILVER_REPORTS = SILVER / "reports"
SILVER_FUNDED_LEDGER = SILVER / "portfolio" / "funded-w50-v2-ledger.json"
SILVER_FUNDED_BACKTEST = SILVER / "portfolio" / "funded-w50-v2-backtest.json"  # portfolio/account/backtest.py (seed of the live genesis)
SILVER_MARKDOWN = SILVER_REPORTS / "markdown"            # kordoc transcripts, {school}/{stem}.md
SILVER_REPORT_PARSED = SILVER_REPORTS / "parsed.csv"
SILVER_REPORT_ISSUES = SILVER_REPORTS / "parse_issues.csv"
SILVER_REFERENCE = SILVER / "reference"
SILVER_NAME_TICKER = SILVER_REFERENCE / "kr_name_ticker.json"
SILVER_CORRECTIONS = SILVER_REFERENCE / "corrections.json"  # curated manual corrections
SILVER_BOARDS = SILVER_REFERENCE / "kr_boards.json"         # KOSPI or KOSDAQ per code (prices/warm.py), for Yahoo's symbols
SILVER_PRICES = SILVER / "prices"                        # {MARKET}_{ticker}.csv, IDX_{name}.csv (git-ignored)

# ── Gold: purpose-built outputs of the pipeline (everything the web, Telegram and accounts read) ──
GOLD = DATA / "gold"
GOLD_REPORTS = GOLD / "reports"
GOLD_REPORT_PERFORMANCE = GOLD_REPORTS / "performance.csv"     # one row per report, scored
GOLD_REPORT_DATASET = GOLD_REPORTS / "performance.json"        # same rows plus summaries (reports/build.py)
GOLD_REPORT_STATS = GOLD_REPORTS / "stats.json"                # reports/stats.py
GOLD_STRATEGY = GOLD / "strategy"
GOLD_BACKTEST = GOLD_STRATEGY / "backtest.json"                # backtest/run.py: every strategy, headline, signals
GOLD_NAV = GOLD_STRATEGY / "nav.json"                          # backtest/run.py: daily value of each strategy and index
GOLD_STRATEGY_TRADES = GOLD_STRATEGY / "trades"                # {strategy_key}.csv
GOLD_ROBUSTNESS = GOLD_STRATEGY / "robustness.json"            # backtest/robustness.py
GOLD_FORWARD_RECORD = GOLD_STRATEGY / "forward-record.json"    # portfolio/forward.py
GOLD_BENCHMARKS = GOLD_STRATEGY / "benchmarks.csv"             # prices/benchmarks.py: indices and top-10 baskets to compare with
GOLD_SIGNALS = GOLD / "signals"                                # {YYYY-MM-DD}.json append-only, latest.json
GOLD_SOTA_PORTFOLIO = GOLD / "portfolio" / "sota.json"         # headline holdings/fills (web and Telegram)
GOLD_IDEAS = GOLD / "portfolio" / "ideas.json"                 # what to buy at the next open (portfolio/ideas.py)
GOLD_IDEAS_LOG = GOLD / "portfolio" / "ideas"                  # {as_of}.json append-only: each day's recommended lists
GOLD_FUNDED_ACCOUNT = GOLD / "portfolio" / "funded.json"       # funded account and order plans
GOLD_MARKET = GOLD / "market"                                  # market/publish.py: RS, industries, RS backtests
GOLD_MARKET_RS = GOLD_MARKET / "rs.json"
GOLD_MARKET_HISTORY = GOLD_MARKET / "history.json"             # market/history.py: weekly industries and share ranks
GOLD_MARKET_TESTS = GOLD_MARKET / "tests.json"
GOLD_MARKET_STRENGTHS = GOLD_MARKET / "strengths.json"         # every share's strength per market, to rank others by
GOLD_INDEX_TREND = GOLD_MARKET / "index_trend.json"           # KOSPI 200 / KOSDAQ 150: up or not, and the shares
GOLD_FACTORY = GOLD_MARKET / "factory.json"                   # factory/command.py: every strategy file's verdict
GOLD_REPORT_PATTERNS = GOLD_MARKET / "report_patterns.json"  # reports/patterns.py: the year after each report, by broad group
GOLD_REPORT_SIGNALS = GOLD_MARKET / "report_signals.json"    # factory/command.py sweep: every way to combine report signals
GOLD_REPORT_GROWTH = GOLD_MARKET / "report_growth.json"      # factory/command.py grow: each version of the grown strategy
GOLD_REPORT_TRIALS = GOLD_MARKET / "report_trials.jsonl"     # append-only: every idea ever tried on it, passed or not
GOLD_REPORT_GRAPH = GOLD_MARKET / "report_graph.json"        # factory/command.py graph: the settings most others climb through
GOLD_PARAMETERS = GOLD_MARKET / "parameters.json"
GOLD_HEALTH = GOLD / "ops" / "health.json"
MARCAP_CACHE = ROOT / "cache" / "marcap"  # marcap-{year}.parquet through 2026-12-11, not downloadable again; listing/{date}.csv (git-ignored)
NAVER_CACHE = ROOT / "cache" / "naver"    # naver-stock's database, private (git-ignored); verdict/market/naver.py
GOLD_CACHE = GOLD / "_cache"                                   # deterministic backtest stage caches (git-ignored)

# ── Serving: page models for the website, written only by verdict/site/export.py ──
WEB_DATA = ROOT / "apps" / "web" / "data"

SILVER_REPORT_FIRST_SEEN = SILVER_REPORTS / "first_seen.json"  # first time each report appeared in the manifest
SILVER_REJECTS = SILVER / "_rejects"                           # {symbol}.jsonl: price rows that failed validation (git-ignored)


def rel(path: Path) -> str:
    """Repo-relative POSIX path string, the form stored inside artifacts."""
    return Path(path).resolve().relative_to(ROOT).as_posix()


# Pre-medallion locations. Bronze rows (manifest `file`) and older artifacts (`source_file`) keep
# these strings because bronze is never rewritten; resolve them through `current_rel`.
LEGACY_PREFIXES: dict[str, Path] = {
    "data/pdfs/": BRONZE_PDFS,
    "data/markdown/": SILVER_MARKDOWN,
    "data/prices/": SILVER_PRICES,
}


def current_rel(path_str: str) -> str:
    """Map a legacy `data/...` path string to its medallion location; other paths pass through."""
    s = path_str.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    for old, new in LEGACY_PREFIXES.items():
        if s.startswith(old):
            return f"{rel(new)}/{s[len(old):]}"
    return s


def resolve_data_path(path_str: str) -> Path:
    """Absolute path for a repo-relative path string, legacy or current."""
    return ROOT / current_rel(path_str)
