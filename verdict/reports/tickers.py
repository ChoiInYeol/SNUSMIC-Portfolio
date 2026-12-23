"""Codes for Korean reports that print only a company name, and the exchange's own name for every code."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time

from verdict import lake
from verdict.files import append_block
from verdict.prices import marcap
from verdict.reports.model import ParsedReport, compute_issues

# 상장폐지로 시세 복구가 불가능해 데이터셋에서 제외하는 US 티커 (2026-06 기준).
# 재상장/시세 복구 시 여기서 제거할 것. 건별 교정은 corrections.json이 정위치.
EXCLUDED_DELISTED_TICKERS = {"VTNR", "NETI"}

# Companies the autocomplete no longer finds under the name the report used: renamed, or delisted after a
# merger (the archive keeps the delisted code's history, and scoring stops at its last close).
KR_RENAMED = {
    "브랜드엑스코퍼레이션": ("337930", "KOSDAQ"),  # now 젝시믹스
    "동화약품공업": ("000020", "KOSPI"),          # now 동화약품
    "HD현대건설기계": ("267270", "KOSPI"),        # now HD건설기계
    "HD현대미포": ("010620", "KOSPI"),           # merged into HD현대중공업, delisted 2025-12
}


def resolve_missing_tickers(parsed: list[ParsedReport]) -> None:
    """티커 미식별 + 회사명 보유 레코드를 네이버 증권 자동완성으로 복구한다.

    결과는 data/silver/reference/kr_name_ticker.json에 캐시되어 조회는 이름당 1회만 발생한다.
    이름이 정확히 일치할 때만 채택한다.
    """
    cache_path = lake.SILVER_NAME_TICKER
    cache: dict[str, dict | None] = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    session = None
    changed = False
    for r in parsed:
        if r.ticker or not r.company or r.market == "US":
            continue
        name = re.sub(r"\s+", "", r.company)
        if not (2 <= len(name) <= 20):
            continue
        if name in KR_RENAMED:
            code, market = KR_RENAMED[name]
            cache[name], changed = {"code": code, "market": market}, changed or cache.get(name, {}) != {"code": code, "market": market}
        if name not in cache:
            import requests

            session = session or requests.Session()
            session.headers.setdefault("User-Agent", "Mozilla/5.0")
            items: list[dict] = []
            try:
                resp = session.get("https://ac.stock.naver.com/ac", params={"q": name, "target": "stock"}, timeout=15)
                items = resp.json().get("items", [])
            except Exception as exc:  # noqa: BLE001 - 조회 실패는 캐시에 남기지 않고 다음 실행에서 재시도
                print(f"  ticker lookup failed for {name}: {exc}", file=sys.stderr)
                continue
            hit = next(
                # A report may print the code where the name goes ("000720"); accept that too.
                (i for i in items if name in (i.get("name", "").replace(" ", ""), i.get("code")) and re.fullmatch(r"\d{6}", i.get("code", ""))),
                None,
            )
            cache[name] = {"code": hit["code"], "market": hit.get("typeCode")} if hit else None
            changed = True
            time.sleep(1.0)
        info = cache.get(name)
        if info:
            r.ticker = info["code"]
            r.market = "KR"
            r.exchange = info.get("market") or "KRX"
            compute_issues(r)
    if changed:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


def canonicalize_kr_names(parsed: list[ParsedReport], *, lookup: bool = True) -> None:
    """KR 6자리 티커 보유 레코드의 회사명을 거래소 종목명으로 교정한다.

    기존 Bronze 종목명 스냅샷은 보존하고, 새 이름은 관측 로그에 추가한다 (없는 티커만).
    이름은 marcap.names(최신 KRX 종목 목록, 없으면 보관 아카이브)의 종목명이다. 올해 거래가 없으면(상장폐지) 기존 이름을 유지한다.
    US 레코드는 건드리지 않는다. lookup=False는 아카이브를 읽지 않고 기록된 이름만 쓴다: 시세 배치가 같은 날
    먼저 돌며 새 티커의 이름을 기록해 두므로 결과가 같다.
    """
    cache_path = lake.BRONZE_KRX_NAMES
    cache: dict[str, str] = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    observations = lake.BRONZE_KRX_NAME_OBSERVATIONS
    if observations.exists():
        for line in observations.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["schema_version"] != "1.0":
                raise ValueError("unsupported KRX name observation schema")
            cache[row["ticker"]] = row["name"]
    listed: dict[str, str] | None = None
    for r in parsed:
        if r.market != "KR" or not r.ticker or not re.fullmatch(r"\d{6}", r.ticker):
            continue
        if r.ticker not in cache and lookup:
            if listed is None:
                listed = marcap.names(dt.date.today())
            official = listed.get(r.ticker)
            if official is None:
                continue  # not traded this year: keep the report's own name
            observation = {"schema_version": "1.0", "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                           "source": "FinanceData/fdr_krx_data_cache", "library_version": marcap.LISTING_URL,
                           "ticker": r.ticker, "name": official}
            append_block(observations, (json.dumps(observation, ensure_ascii=False) + "\n").encode("utf-8"))
            cache[r.ticker] = official
        official_name = cache.get(r.ticker, "")
        if official_name:
            r.company = official_name
            compute_issues(r)
