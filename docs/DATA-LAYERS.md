# 데이터 레이어 (Bronze / Silver / Gold)

일일 수집은 새 게시물 목록을 확인하되, manifest에 체크섬이 기록되고 현재 kordoc 버전의
비어 있지 않은 전사본이 있는 보고서는 PDF 캐시가 없는 Actions 러너에서도 재다운로드하지 않는다.
버전이 다르거나 전사본이 없으면 복구 다운로드를 수행한다. KUVIC 목록 수집은 다운로드보다 먼저 실행하며,
완료된 첫 페이지에서 종료한다. 수동 전체 스윕(`refresh-daily`의 `full=true`, `--full`)은 모든 목록 페이지를 확인하고 기존 Bronze 항목을 보존한다.

모든 경로는 `verdict/lake.py` 한 곳에서 정의하고, 코드는 `data/...` 문자열 대신 그 상수를 import 한다.
분석 단계는 `data/` 안에만 쓴다. 웹사이트가 읽는 파일은 `verdict/site/export.py` 하나가 gold에서 만들어 `apps/web/data/`에 쓴다.

## 세 레이어

| 레이어 | 정의 | 규칙 |
|---|---|---|
| **Bronze** | API·DB·파일 원천 데이터를 가공 없이 수집·저장. 수집 시각·출처·버전 정보를 보존하고 재처리 가능 | append-only. 덮어쓰기·제자리 수정 금지. 교정은 silver에서(`corrections.json`) |
| **Silver** | Bronze를 검증·정제·중복 제거·스키마 표준화해 정합성·일관성 보장 | 쓰기 전에 검증, 위반 시 실패 또는 격리(조용히 버리지 않음) |
| **Gold** | Silver를 목적에 맞게 집계한 결과: 리포트 성적, 백테스트, 신호 스냅샷, 계좌, 헬스 | silver(와 다른 gold)만 읽는다 |
| **Serving** | `apps/web/data/*.json`: 페이지 하나에 맞춘 모델 | `verdict/site/export.py`만 쓴다. `schema_version`을 갖고 웹 빌드가 zod로 검증한다 |

## 디렉터리

```
data/
  bronze/                                   원천, append-only
    reports/pdfs/{school}/*.pdf             수집 PDF (git 제외, manifest로 재다운로드 가능)
    reports/manifest.json                   다운로드 1건당 1행: url, sha256, size, downloaded_at, error
    reports/kuvic_items.json                KUVIC 목록 원본
    prices/{vendor}/ingest_date=YYYY-MM-DD/{run_id}-{seq}.csv.gz   시세 원본 응답 (git 제외)
    prices/_ingest.jsonl                    조회 1건당 1줄 (git 제외)
    reference/krx_names.json                기존 pykrx 공식 종목명 스냅샷 (보존)
    reference/krx_name_observations.jsonl    새 공식명 조회: 수집 시각·벤더 버전 포함, append-only
    benchmarks/top10/{kr|us}/{YYYY-MM}.json 월말 시가총액 상위 15종목, 그 달 한 번 정해 고정 (verdict/prices/benchmarks.py)
    portfolio/funded-w50-v2/                납입식 모의 계정: genesis·납입·신호·세션·동결 주문 계획 (docs/FUNDED-ACCOUNT.md)
  silver/                                   검증·표준화
    reports/markdown/{school}/*.md          kordoc 전사본
    reports/parsed.csv, parse_issues.csv    리포트 1건당 1행 / 파싱 이슈
    reference/kr_name_ticker.json           이름→티커 (네이버 자동완성 캐시)
    reference/corrections.json              사람이 검증한 교정값
    reference/kr_boards.json                종목코드의 시장(코스피·코스닥). Yahoo 기호를 만드는 데 쓴다 (verdict/prices/warm.py)
    prices/{KR|US|IDX}_{symbol}.csv         정제 OHLCV (git 제외, bronze로 재생성 가능)
    _rejects/{symbol}.jsonl                 검증에 걸린 시세 행 + 사유 (git 제외)
    reports/first_seen.json                 리포트를 처음 확보한 날 (point-in-time 기준)
  gold/                                     목적별 집계
    reports/performance.csv, performance.json   리포트 1건당 1행 성과 (verdict/reports/build.py)
    reports/stats.json                      발간 시점 요인 통계, 발간 후 초과수익 이벤트 스터디 (verdict/reports/stats.py · verdict/reports/event_study.py)
    strategy/benchmarks.csv                 적립식 비교 지수 5개, 일별 총수익 (verdict/prices/benchmarks.py)
    strategy/backtest.json                  전략 전체 결과·대표 전략·오늘 신호 (verdict/backtest/run.py)
    strategy/trades/{key}.csv               전략별 거래 내역
    strategy/robustness.json                대표 전략 견고성 점검 (verdict/backtest/robustness.py)
    strategy/forward-record.json            공개 신호의 전진 채점 (verdict/portfolio/forward.py)
    signals/{YYYY-MM-DD}.json, latest.json  그날의 신호, append-only (verdict/portfolio/signals.py)
    portfolio/sota.json, funded.json   모델 장부·납입식 계좌
    market/index_trend.json                 코스피 200·코스닥 150의 추세 여부와 종목, 매일 저녁 그날 종가로 (verdict/market/publish.py)
    market/rs.json, history.json, strengths.json   종목·업종 RS와 순위, 주별 이력, 다른 종목을 견줄 강도 (밤에 새 자료가 오면)
    market/tests.json                       RS와 지수 추세 백테스트 (긴 일봉이 새로 왔을 때만)
    market/parameters.json                  전략과 슬롯 교체의 파라미터 격자, 과최적화 검사 (va params, 손으로)
    ops/health.json                         파이프라인 헬스 기준값
    _cache/                                 백테스트 단계 캐시·시세 프레임 캐시 (git 제외)
apps/web/data/{reports,clubs,stats,strategy,trend,market,stocks,lab,overfit,ideas}.json   서빙: 페이지 모델 (verdict/site/export.py)
```

## 생산자와 소비자

| 데이터셋 | 생산 | 소비 |
|---|---|---|
| bronze PDF · manifest | `verdict/collect/`의 학회별 모듈, `kuvic_browser.py`(kuvic_items) | `verdict/collect/transcribe.py`, `verdict/reports/build.py`(힌트), `verdict/ops/health.py` |
| bronze 시세 | `prices.store.record_raw_prices` (← `verdict/prices/fetch.py` marcap·yfinance, `verdict/prices/indices.py` yfinance) | `verdict/prices/rebuild.py` |
| bronze krx_names | `verdict/reports/tickers.py` | `verdict/reports/tickers.py` |
| silver markdown | `verdict/collect/transcribe.py` | `verdict/reports/build.py`, `verdict/reports/evaluate.py`, 웹의 전사본 링크(GitHub) |
| silver parsed · issues | `verdict/reports/build.py` | `verdict/ops/health.py` |
| silver reference | `verdict/reports/tickers.py`(name_ticker), 사람(corrections) | `verdict/reports/tickers.py`, `verdict/reports/corrections.py` |
| silver kr_boards | `verdict/prices/warm.py` | `verdict/site/export.py` |
| silver 시세 | `prices.store.write_silver_prices` (← 위 두 수집 경로, `verdict/prices/rebuild.py`) | `verdict/reports/build.py`, 백테스트, `verdict/reports/stats.py`, `verdict/portfolio/forward.py` |
| gold performance | `verdict/reports/build.py` | `verdict/backtest/run.py`, `verdict/reports/stats.py`, `verdict/reports/first_seen.py`, `verdict/site/export.py` |
| gold backtest · trades | `verdict/backtest/run.py` | `verdict/portfolio/signals.py`, `verdict/backtest/robustness.py`, `verdict/portfolio/book.py`, `verdict/portfolio/account/`, Telegram 메시지, `verdict/site/export.py` |
| gold signals | `verdict/portfolio/signals.py` | `verdict/portfolio/forward.py`, `verdict/ops/health.py` |
| gold portfolio | `verdict/portfolio/book.py`, `verdict/portfolio/account/` | `verdict/site/export.py`(sota, funded), Telegram 메시지 |
| gold market | `verdict/market/publish.py` (저녁 갱신의 `market` 단계, 밤의 `va market`) | `verdict/portfolio/ideas.py`, `verdict/site/export.py` |
| gold health | `verdict/ops/health.py` | `verdict/ops/health.py`(직전 실행 비교) |
| 서빙 `apps/web/data` | `verdict/site/export.py` | Next.js 빌드(zod), Telegram 웹훅 |

## 시세: bronze 기록 → silver 표준화

- **완료 일봉**: `prices.clock.closed_bar_end`가 정규장 종료 후 15분(KR 15:45 KST,
  US 16:15 America/New_York; DST 반영)을 기준으로 요청 상한을 정한다. FX는 UTC 하루가
  지난 뒤 사용하며 주말은 제외한다. 조기 폐장일은 정규장 기준 시각까지 보수적으로 대기하고,
  공휴일에는 벤더가 반환하는 실제 거래일을 따른다. 역사적 `as_of`보다 뒤의 캐시는 읽지 않는다.
  정규장 근거: [KRX](https://global.krx.co.kr/contents/GLB/06/0602/0602010201/GLB0602010201T1.jsp),
  [NYSE](https://www.nyse.com/trade/trading-information).
- **벤치마크 갱신**: KOSPI·S&P500·NASDAQ·GLD·USDKRW는 파일 존재 여부만으로 캐시를 신뢰하지 않고
  누락된 꼬리를 조회한다. 갱신 후에도 마지막 거래일이 요청 상한보다 10일 넘게 오래되면 백테스트를
  실패시킨다(긴 연휴 여유 포함). 응답이 비어도 수개월 전 지수로 성과를 게시하지 않는다.
- **bronze**: 벤더 응답 DataFrame을 정제 전 그대로 기록해 `{vendor}/ingest_date=…/{run_id}-{seq:05d}.csv.gz`
  (열: `symbol`, 벤더 원본 열, `fetched_at`)로 쓰고, `_ingest.jsonl` 에 조회마다 `{vendor, symbol,
  request{ticker,start,end,adjusted}, fetched_at(UTC, μs), rows, sha256(원본 csv 바이트), library, library_version, run_id, file}`
  를 append 한다. 추가 네트워크 호출은 없다. vendor: `marcap`(수정 전 행과 그날의 대비, 조회 구간 안에서 수정), `yfinance`, `legacy_import`,
  그리고 2026-12까지의 `pykrx_stock`, `pykrx_index`. marcap 연도 파일은 `cache/marcap/`(git 제외)에 둔다. 원본 저장소가 삭제돼 2026-12-11까지만 있고 다시 받을 수 없다. 그 뒤의
  `marcap` 행은 yfinance 시세에 `fdr_krx_data_cache`의 KRX 기준가를 붙여 같은 형식으로 만든 것이다(`marcap.load_recent`).
  - **bronze 는 silver 보다 뒤처지지 않는다**: `write_silver_prices` 가 쓰기 전에 기록기를 flush 한다(그래서 조회한 종목마다
    작은 gz 파일 하나가 생긴다). SIGTERM 은 실행 중인 코드를 풀고 종료하면서 flush 하고(종료 코드 143), 생산 스크립트
    (`verdict/reports/build.py`, `verdict/backtest/run.py`)는 끝에서 `flush_bronze()` 를 직접 불러 flush 실패가 nonzero 종료가
    되게 한다. atexit flush 는 마지막 안전망일 뿐이다.
  - **원자성·동시성**: gz 는 같은 폴더의 임시 파일에 쓴 뒤 하드링크로 게시한다(완전하거나 없거나, 기존 파일은 절대 덮지 않음).
    flush 가 실패하면 다음 flush 는 새 번호를 쓴다. `_ingest.jsonl`·rejects 는 블록 단위 1회 쓰기를 파일 잠금(POSIX `flock`,
    Windows `msvcrt.locking`) 아래 O_APPEND 로 해서 여러 프로세스가 동시에 써도 줄이 섞이지 않는다.
- **거래량**: silver 의 국내 거래량은 그날의 종가 × 거래량을 수정종가로 나눈 값이라, 분할 앞뒤로 주가 × 거래량이 거래된 금액과 같다. 2026-12-23 전에는 분할 전 거래량을
  수정하지 않았다. 시세 배치가 종목마다 이 관계를 확인하고(`kr_history_differs`), 어긋난 종목은 보관 파일로 전체를 다시 쓴다. 고친 뒤 첫 배치에서 약 310종목이 다시 써진다.
- **silver** (`write_silver_prices`): 인덱스 헤더 `date`(구 파일의 `날짜`/`Date` 도 모든 리더가 `index_col=0` 으로 동일하게 읽음),
  소문자 OHLCV 열 순서, 날짜 중복 제거(마지막 값 유지), 정렬, 검증 후 원자적 쓰기(같은 폴더의 고유 임시 파일 → `os.replace`).

### 검증 규칙

| 규칙 | 위반 시 |
|---|---|
| 날짜 유일·증가, `close` 열 존재 | `SilverValidationError` — 쓰기 중단, 실행 실패 |
| `close` NaN, `close ≤ 0` | 해당 행을 `silver/_rejects/{symbol}.jsonl` 로 격리(`{date, reason, rejected_at, row}`, 같은 날짜·사유는 한 번만) + 경고. 나머지 행으로 갱신은 계속 |
| `high ≥ max(open, close)`, `low ≤ min(open, close)` (허용오차 0.5%, `open/high/low` 가 0인 거래정지 행은 비교 제외) | 같음 (행 격리) |

허용오차 근거 — 2026-10-19 기존 silver 771개 파일 스캔: 허용오차 없이 228개 파일이 OHLC 위반(수정주가 반올림으로 고가가
종가보다 1원 낮은 식, 거래정지일 OHLC=0). 0.01% 99개, 0.1% 19개, 0.5% 2개 파일. 0.5% 기준 남는 위반은 4개 파일 4행
(`IDX_GLD`·`IDX_NASDAQ` 의 2026-06-09 NaN 종가, `US_TOT`·`US_UA` 각 1행)뿐이고 구조적 위반(중복·역순·0 이하 종가)은 0건이라,
행 단위 격리를 택했다. 전체 실패로 두면 이 4개 파일을 다시 쓰는 순간 매일 실행이 멈춘다.

## 연구용: 분봉과 RS (비공개)

`cache/naver/tables.sqlite`(git 제외)는 비공개 저장소 `naver-stock`이 매일 저녁 쌓는 국내·미국 약 2,000종목의 5분봉, RS 점수,
업종 추세다. `uv run va market`이 최신본을 받아(그 저장소를 읽을 수 있는 `gh` 로그인 필요) 게시할 값을 계산하고 페이지 모델을 다시 쓴다.
`uv run va screen`은 받아 둔 자료로 화면 `cache/naver/screen.html`을 만들어 연다. 모델 장부 종목의 RS와 30분봉, 업종 추세, RS 순위, 백테스트가
나온다. 이 화면은 이 컴퓨터에서만 열린다.
코드에서는 `verdict/market/naver.py`의 `minutes`, `long_daily`, `scores`, `industries`와 `screen.py`의 `fill_costs`를 쓴다.

2016년부터의 일봉(`cache/naver/history.sqlite`)이 새로 오면 `verdict/market/backtest.py`도 다시 돈다. 같은 일봉으로 다시 돌리려면 `va market --backtest`를 쓴다. 지수 추세 전략(`verdict/market/index_trend.py`), RS·업종 규칙
8개의 월간 포트폴리오, 학회 리포트의 발간 직전 RS별 1년 초과수익, 추세 템플릿과 RS로 고른 종목을 정해진 슬롯 안에서 갈아타는
시험(`verdict/market/rotation.py`)이다. 대표 전략 선정에는 쓰지 않는다. 슬롯 시험은 48가지 조합을 한꺼번에 돌리므로, 그중 하나를 공개
전략으로 올리려면 나머지 조합도 DSR 시도 수에 넣어야 한다.

- **지수 구성종목**: 국내 규칙은 당시 코스피 200(2007년~)과 코스닥 150(2015년~) 구성종목에서 고른다. 분기 말 목록은 KRX에서 krx-data로 한 번 받아
  naver-stock 릴리스 `index`에 두었고(`cache/naver/index.sqlite`), 2026-12-16부터는 naver-stock이 지수를 담는 ETF의 구성종목을 매일 쌓는다.
  지수 값은 KRX 일별 값에 ETF의 등락을 이어 붙이고, 비교할 때는 ETF의 분배금을 재투자한 값을 쓴다.
- **생존 편향**: 국내 시세는 `cache/marcap`(상장폐지 포함)에 naver-stock 일봉을 잇는다. 상장폐지되면 마지막 종가에 판다. 학회 리포트 종목의 RS는
  당시 시가총액 1,000위 이내와 견준다. 미국은 과거 주식 수 자료가 없어 지금 큰 회사만으로
  계산하므로 실제보다 높다. 국내에서 같은 지름길은 RS 상위의 연 -23%를 +14%로 바꿨다(당시 200위 이내로 좁히면 차이가 거의 없다).
  업종 분류는 지금 상장된 종목만 있어 국내 주도 업종 규칙은 계산하지 않는다.
- **읽는 방식**: 큰 시세표는 열 단위 파일(parquet)로 두고 polars로 필요한 열과 행만 읽는다. 하루씩 도는 슬롯 계산은 numba로 컴파일한다. 바꾸기 전과
  시세는 한 칸도 다르지 않고 결과는 2e-14까지 같다. 국내 자료 조립 54초 → 11초, 슬롯 설정 96가지 18초 → 1초, 전체 백테스트와 설정 43,200가지는 약 5분이다.
- 긴 일봉에는 분할·분사가 반영되지 않은 날과 다른 회사의 시세가 섞여 있었다. 미국 전 종목을 Yahoo와, 국내 481종목을 silver와
  대조해 틀린 날만 `verdict/market/breaks.json`에 적고 읽을 때 바로잡는다.

- **사이트에 싣는 것**: `verdict/market/publish.py`가 계산한 값만 `data/gold/market`에 쓴다. 가격, 거래량, 분봉 같은 네이버 원자료는 `data/`와
  `apps/web/data`에 쓰지 않는다. 저녁 갱신에서 원자료를 읽는 것은 이 단계와, 지수 구성종목의 시세를 받을 때 그 이름을 묻는 시세 배치뿐이다(테스트가 확인한다).
- **언제 새로 쓰나**: naver-stock은 그날 자료를 20:50~02:00에 싣는다. 밤에 `refresh-market`이 새 자료를 보면 `va market`으로 RS와 업종을 다시 쓴다.
  코스피 200과 코스닥 150의 목록은 기다리지 않는다. 저녁 시세 배치가 구성종목의 그날 종가를 받아 전날까지의 네이버 일봉에 이어 붙이고 그날 저녁에 판단한다.
- 자료를 받지 못한 날은 마지막으로 게시한 값이 남고, 두 거래일 넘게 밀리면 상태 점검이 텔레그램으로 알린다.
- 분봉은 국내 2026-12-09, 미국 2026-11-16부터 있다. 그 전 것은 구할 수 없어 매일 쌓이는 만큼만 길어진다.
- 2026-12-17 대조: 국내 분봉을 하루로 합친 시·고·저·종가가 silver와 1,480일 중 1,478일 같다(나머지는 분배금이 조정된 ETF 하나).
  미국은 첫 봉의 시가가 공식 시가와 중앙값 0.07%, 상위 1%에서 1.7% 다르다.

## 재처리

```bash
# bronze 원본을 재생해 silver 시세 재생성 (전체 / 일부 / 다른 폴더에 만들어 비교)
uv run python -m verdict.prices.rebuild
uv run python -m verdict.prices.rebuild --symbols KR_005930 IDX_KOSPI
uv run python -m verdict.prices.rebuild --out-dir cache/silver-rebuild

# 1회성: bronze 이력이 없는 기존 silver 시세를 bronze 에 legacy_import 로 스냅샷 (이미 있으면 거부)
uv run python -m verdict.prices.rebuild --bootstrap-from-silver

# 리포트: bronze PDF → silver 전사 → silver/gold 파싱·성과
uv run va transcribe --jobs 4
uv run python -m verdict.reports.build
```

재생은 종목별로 `fetched_at` 순서(안정 정렬)로 하고 같은 날짜는 나중 조회가 이긴다. 파일 이름은 순서에 쓰지 않는다. 셀은 bronze 에 저장된 텍스트
그대로 써서 숫자 자릿수가 바뀌지 않는다. 2026-10-19 로컬 bootstrap(771개 파일, 19.4 MB gz)을 재생하면 위 4행을 뺀 모든 파일이
기존 silver 와 본문이 바이트 단위로 같았다. `verdict/prices/indices.py` 가 종가만 쓰던 yfinance 지수 파일은 재생 시 벤더가 준 OHLCV
전체가 들어간다(리더는 열 이름으로 고르므로 영향 없음).

## 경로 호환

bronze 는 다시 쓰지 않으므로 manifest 의 `file` 은 구 경로(`data/pdfs/...`)를 그대로 가진다. 정답셋 픽스처의 `source_pdf`,
이전에 생성된 `source_file`(`data/markdown/...`)도 같다. 읽는 쪽은 `lake.current_rel()` / `lake.resolve_data_path()` 로
구 경로와 새 경로를 모두 받는다. 새로 쓰는 행은 새 경로(`data/bronze/reports/pdfs/...`, `data/silver/reports/markdown/...`)다.

## 시세 레이크는 캐시다

`data/bronze/prices`, `data/silver/prices`, `data/gold/_cache`는 git에 없고 GitHub Actions 캐시에만 있다. 캐시는 7일간 접근이 없으면 삭제되며, 2026-11 장애 때 실제로 사라져 그 전의 bronze 조회 원본은 남아 있지 않다. 시세의 정본은 벤더이고 이 디렉터리들은 재생성 가능한 캐시로 취급한다([OPS.md](OPS.md) 참고).
