# 데이터

경로는 모두 `verdict/lake.py`가 정하고, 코드는 그 상수를 쓴다. 각 파일을 누가 쓰고 읽는지는 상수 이름으로 찾으면 나온다.

| 층 | 무엇 | 규칙 |
|---|---|---|
| **bronze** | 받은 그대로의 원천. 받은 시각, 출처, 버전을 함께 적는다 | 추가만 한다. 틀린 값은 silver에서 고친다 |
| **silver** | 검증하고 모양을 맞춘 것 | 쓰기 전에 검사하고, 걸린 행은 따로 모은다. 조용히 버리지 않는다 |
| **gold** | 목적별 결과: 채점, 전략의 판단과 일별 값, 순위 | silver와 다른 gold만 읽는다 |
| **화면** | `apps/web/data/*.json`, 페이지에 맞춘 자료 | `verdict/site/`만 쓴다. git에 있는 파일만으로 만들어진다 |

## 디렉터리

`*`는 git에 없는 것. 시세와 `_cache`는 GitHub Actions 캐시에만 있고 다시 만들 수 있다([OPS.md](OPS.md#시세와-캐시)).

```
data/bronze/
  reports/pdfs/{school}/*.pdf *        받은 PDF
  reports/manifest.json                받은 파일마다 한 행: 주소, sha256, 크기, 받은 시각, 오류
  reports/kuvic_items.json             KUVIC 글 목록
  prices/{vendor}/ingest_date=…/*.gz * 시세 응답 원본. yfinance_hours는 빈 일봉을 시간봉으로 만든 날
  prices/_ingest.jsonl *               조회마다 한 줄
  reference/krx_names.json             공식 종목명. 새로 조회한 것은 krx_name_observations.jsonl
  benchmarks/top10/{kr|us}/{월}.json   월말 시가총액 상위 15종목. 그 달에 한 번 정한다
  portfolio/funded-w50-v{1,2}/         닫은 모의 계좌의 관측과 주문 계획. 아무도 읽지 않는다 (STRATEGY.md)
data/silver/
  reports/markdown/{school}/*.md       전사본
  reports/parsed.csv, parse_issues.csv 리포트마다 한 행, 읽다가 생긴 문제
  reports/first_seen.json              리포트를 처음 받은 날
  prices/{KR|US|IDX}_{코드}.csv *      일봉. 지수(IDX)는 종가만, 벤치마크로 쓰는 QQQ, SPY, KODEX 코스피TR은 시가도 있다
  reference/corrections.json           사람이 원문과 대조한 교정
  reference/kr_boards.json             코스피인지 코스닥인지. 시세 배치가 쓰고 export가 읽는다
  reference/kr_name_ticker.json        종목명으로 찾은 코드
  reference/report_sectors.json        신호 연구에 쓰는 리포트 종목의 업종
  reference/us_index_members.json      S&P 500과 나스닥 100에 언제 들어오고 나갔는지. 남이 만든 목록이라 라이선스를 함께 적었다
  _rejects/{코드}.jsonl *              검사에 걸린 시세 행과 이유
data/gold/
  reports/performance.csv, .json       리포트마다 한 행의 성적. stats.json은 발간 시점의 특징과 1년 뒤 성과
  strategy/nav.json, benchmarks.csv    두 전략과 지수의 일별 값
  strategy/backtest.json, backtest-top3.json  2020년부터의 백테스트와 마지막 1년의 판단. 전략을 더할 때 한 번만 만든다 (STRATEGY.md)
  signals/{날짜}.json                  2026-12-24까지 공개한 예전 전략의 신호. 다시 쓰지 않는다
  portfolio/ideas.json                 두 전략이 지금 보유할 것과 사고팔 것, 편입하고 편출한 종목의 수익률
  portfolio/ideas/{날짜}, ideas/top3/{날짜}  그날의 판단(듀얼 모멘텀, 상위 3종목). 다시 쓰지 않고, 같은 종가로 다시 판단하면 {날짜}_2에 쓴다
  market/rs.json, history.json         종목과 업종의 RS와 순위, 3년의 주별 이력
  market/strengths.json                다른 종목의 RS를 매길 때 견주는 값
  market/index_trend.json              코스피 200과 코스닥 150의 추세와 종목
  market/sector_funds.json             업종마다 ETF 하나씩(국내 28개, 미국 27개)의 RS 순위, 수익률, 마지막 종가
  market/tests.json, parameters.json   규칙 실험과 설정 격자
  market/factory_years.json            해마다 다시 고른 조건의 성적, 전략 파일마다의 성적 (ALPHA-FACTORY.md)
  market/report_trials.jsonl           2026-12-23까지 시험한 가설의 기록. 닫혔고 지우지 않는다
  ops/health.json                      상태 검사의 기준값
  _cache/ *                            시세 프레임의 사본
apps/web/data/
  universe, stocks, rs-history         화면에 있는 종목과 ETF 2,332개, RS가 있는 2,010종목, 그 1년 이력
  market, sectors                      RS와 단계가 있는 업종 116개와 업종 ETF 순위, 업종의 3년 이력
  calendar                             두 거래소의 휴장일과 특별 거래 시간. 브라우저의 시계가 읽는다
  reports, clubs, stats                리포트, 학회, 특징
  ideas, nav                           두 전략의 보유와 판단, 일별 값
  trend                                지수 추세
  lab, overfit, factory, growth        실험 화면
apps/web/public/data/ *                브라우저가 한 번에 받는 목록. 빌드 직전에 scripts/publish-data.ts가 만든다
cache/marcap/ *                        2026-12-11까지의 국내 시세. 다시 받을 수 없다 (OPS.md)
cache/naver/ *                         비공개 naver-stock 자료 (아래)
cache/us-members/ *                    naver-stock에 없는 미국 구성 종목의 일봉 (아래)
cache/research/ *                      연구가 만든 표와 목록 (va research)
```

## 리포트

PDF는 한 번만 받는다. manifest에 체크섬이 있고 지금 버전의 전사본이 있으면 PDF가 없어도 다시 받지 않는다. 버전이 다르거나 전사본이 없으면 다시 받는다.
목록은 새 글이 없는 첫 쪽에서 멈추고, `full=true`는 모든 쪽을 확인한다. 목록을 읽지 못하면 그 학회의 수집이 실패로 끝난다.

예전 행의 `data/pdfs/…`, `data/markdown/…`은 옛 경로다. bronze는 다시 쓰지 않으므로 읽는 쪽이 `lake.resolve_data_path()`로 바꾼다.

## 시세

- **끝난 거래일만**: 장이 끝나고 15분이 지나야 그날을 쓴다(국내 15:45, 미국 현지 16:15). 조기 폐장일도 같은 시각까지 기다린다. 과거 날짜로 돌리면 그 뒤의 시세는 읽지 않는다.
- **출처**: Yahoo에 묻는 곳은 `verdict/prices/yahoo.py` 하나다. 늘 마지막 7일을 다시 받아 바뀐 값을 고친다. 빈 일봉은 시간봉으로 만들어 두고 공식 일봉이 나오면 바꾼다.
  둘 다 못 받은 날은 비워 두고 다음에 채운다. 배당이나 분할로 이력을 다시 받을 때 답에 없는 날은 저장된 값을 새 기준으로 옮겨 남긴다.
- **국내 수정주가**: Yahoo의 가격에 KRX 기준가를 붙여 KRX와 같은 방식으로 수정한다(배당 제외). 거래량은 주가 × 거래량이 실제 거래된 금액과 같도록 적는다. 배치가 종목마다 이 관계를 확인하고,
  어긋나면 보관 파일로 전체를 다시 쓴다.
- **지수**: 읽는 곳은 `verdict/prices/indices.py` 하나다. Yahoo의 이력에 없거나 틀린 코스피와 코스닥 종가는 그 파일의 `KRX_CLOSES`로 바로잡는다. 마지막 거래일이 10일 넘게 오래되면 갱신이 실패한다. 오래된 지수로 성적을 내지 않는다. 배당락이 있으면 수정주가 전체를 다시 받는다.
- **bronze가 먼저**: silver를 쓰기 전에 원본부터 디스크에 쓴다. 파일은 완전하거나 없거나 둘 중 하나이고, 여러 프로세스가 동시에 써도 줄이 섞이지 않는다.

| 검사 | 걸리면 |
|---|---|
| 날짜가 겹치지 않고 늘어난다, `close` 열이 있다 | 쓰지 않고 실패한다 |
| 종가가 있고 0보다 크다 | 그 행만 `_rejects/`로 옮기고 경고한다 |
| 고가 ≥ 시가·종가, 저가 ≤ 시가·종가. 0.5%까지는 반올림으로 본다. 거래정지일은 빼고 본다 | 같다 |

```bash
uv run python -m verdict.prices.rebuild                       # bronze를 처음부터 다시 돌려 silver를 만든다
uv run python -m verdict.prices.rebuild --symbols KR_005930   # 일부만
uv run python -m verdict.prices.rebuild --out-dir cache/check # 다른 곳에 만들어 비교
```

같은 날짜를 여러 번 받았으면 나중에 받은 값이 이긴다. 2026-11 이전의 bronze 시세는 캐시가 지워져 남아 있지 않다.

## 시장 자료 (비공개)

`cache/naver/`는 비공개 저장소 `naver-stock`의 릴리스를 받은 것이다. 국내와 미국 약 2,000종목의 2016년부터의 일봉, 업종, 재무, 지수 구성종목을 읽는다.
`uv run va market`이 새 자료를 받아 계산하고 페이지 자료를 다시 쓴다.

- **싣는 것**: 계산한 순위와 백분위, 5종목 이상의 평균과 중앙값만 `data/gold/market`에 쓴다. 가격, 거래량, 재무 수치는 `data/`와 `apps/web/data`에 쓰지 않는다.
  저녁 갱신에서 원자료를 읽는 것은 `market` 단계와, 구성종목의 이름을 묻는 시세 배치뿐이다(테스트가 확인한다).
- **언제**: naver-stock은 그날 자료를 20:49~01:50에 싣고 `refresh-market`이 밤에 확인한다. 받지 못한 날은 마지막 값이 남고, 2거래일 이상 밀리면 텔레그램으로 알린다.
- **지수 목록은 저녁에 판단한다**: 코스피 200과 코스닥 150 구성종목의 그날 종가는 저녁 시세 배치가 Yahoo에서 받아 전날까지의 일봉에 잇는다.
- **지수 구성 종목**: 국내는 분기 말 목록(코스피 200은 2007년, 코스닥 150은 2015년부터)과 2026-12-16부터의 일별 ETF 구성 종목이다. 그 전에는 6월 중순에 빠진 종목도 6월 말까지 구성 종목으로 친다.
  미국은 아래에 따로 적었다. 지수 값에는 ETF의 분배금을 재투자한다.
- **생존 편향**: 국내는 상장폐지 종목까지 있고, 폐지되면 마지막 종가에 판 것으로 본다. 미국은 과거 주식 수가 없어 지금 큰 회사만으로 계산하므로 실제보다 높다. 국내에서 같은 지름길을 쓰면
  RS 상위의 연 -23%가 +14%로 바뀐다. 업종은 지금의 분류뿐이다.
- **틀린 날**: 분할이 빠졌거나 다른 회사의 값이 섞인 날은 `verdict/market/breaks.json`에 적고 읽을 때 바로잡는다. 미국 전 종목은 Yahoo와, 국내 481종목은 silver와 대조했다.
- 백테스트는 긴 일봉이 새로 온 밤에 다시 돈다. 직접 돌리려면 `uv run va market --backtest`. 큰 표는 parquet로 두고 필요한 열만 읽는다.

## 업종 ETF

`/market`의 업종 ETF 순위는 저녁 시세 배치의 마지막 단계 `sector-funds`(`verdict/market/sector_funds.py`)가 만든다. ETF 55개의 종가는 Yahoo에서 받는다. 네이버의 ETF 시세는 싣지 않는다.

- **ETF 목록**: `verdict/site/catalog.py`의 `SECTOR_FUNDS`. 2026-12-25에 그 업종만 담는 ETF 중 순자산이 가장 큰 것을 골랐다. 레버리지, 인버스, 커버드콜, 채권을 섞은 것과 상장한 지 1년이 안 된 것은 뺐다.
  네이버의 국내 ETF 목록(1,206개)과 미국 ETF 목록(큰 것부터 700개)에서 골랐고, 이름만으로 알 수 없는 것은 구성 종목을 보고 업종을 정했다. RISE 네트워크인프라는 72%가 삼성전자, 삼성전기, SK하이닉스, LG이노텍이라 통신장비로 넣지 않았다.
- **시세**: 상장일부터의 종가가 `silver/prices/IDX_{코드}.csv`에 쌓인다. 분배금을 다시 투자한 값이다. 처음에는 전체를, 그다음부터는 새 날짜만 받는다(55개에 약 17초).
- **순위**: 전략과 같은 점수(3, 6, 9, 12개월 수익률의 40, 20, 20, 20%)로 매긴다. RS는 그 점수가 같은 시장의 종목들 사이에서 몇 번째인지다. 종목들의 점수는 비공개 자료로 계산해 둔 `market/strengths.json`이고, 저녁에는 하루 전 값이다.
- **받지 못하면**: ETF 하나가 5거래일 넘게 시세가 없으면 순위에서 빠진다. 한 시장에서 80%를 채우지 못하면 마지막 순위가 남고, 2거래일 이상 밀리면 텔레그램으로 알린다. 저녁 갱신은 멈추지 않는다.

## 매수 후보의 과거 (비공개)

듀얼 모멘텀이 살 수 있는 종목은 그날의 S&P 500, 나스닥 100, 코스피 200, 코스닥 150 구성 종목과 학회 리포트 종목이고, 상위 3종목은 그중 미국 두 지수의 구성 종목만 산다.
백테스트는 이 목록을 2008년부터 날짜별로 되살린 `POOL`을 읽는다. 상위 3종목은 그 가운데 미국 종목만 뉴욕의 거래일로 읽는다.
`uv run va factory build POOL`이 20초쯤 걸려 `cache/factory/`에 만든다(`verdict/factory/panel.py`).

- **미국 종목은 2017년부터**: 시세가 2016년에 시작하고 점수를 내려면 1년 치가 필요하다. 그 전의 후보는 국내 종목뿐이다.
- **미국 구성 종목**: 공개된 목록 두 개를 2026-12-24까지 `us_index_members.json`에 옮겨 적었다. 그 뒤는 naver-stock이 저녁마다 싣는 목록이다.
  회사마다 지금의 종목 코드로 적고, 코드를 다른 회사가 이어받은 날에는 끊었다(FOX는 2019-03-19, IR은 2020-03-03). 구성 종목이 코드를 바꾸면 이 파일에 새 코드를 적는다.
  시세가 없는 구성 종목이 있으면 `POOL`을 만들 때 경고가 나온다.
- **시세의 기준은 하나다**: 분할만 반영하고 배당은 반영하지 않는다. 종목끼리 견주는 전략이라 기준이 섞이면 순위가 틀어진다. 국내는 보관 파일과 저녁 시세, 미국은 naver-stock의 일봉이다.
  naver-stock에 없거나 중간부터 있는 108종목은 Yahoo에 한 번 물어 `cache/us-members/`에 두었다. 지워지면 `uv run python -m verdict.market.us_members`로 다시 받는다.
  주가의 10%가 넘는 배당은 합병 대가로 보고 반영한다. 지수에 없는 미국 리포트 종목 21개만 배당까지 반영된 저녁 시세를 쓴다.
- **시세가 없는 회사**: 인수되거나 파산한 회사와 종목 코드를 다른 회사가 쓰는 회사는 시세를 구할 수 없어 후보에서 빠진다. 2017년부터 구성 종목이었던 745개 종목 중 109개다.
  MKTX와 OGN은 지금도 거래되지만 Yahoo가 시세를 주지 않아 함께 빠졌다.
  대부분 인수된 회사라서 성과가 실제보다 좋게 나왔는지 나쁘게 나왔는지는 알 수 없다. 파산한 회사가 빠진 만큼은 좋게 나온다.

| 연도 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| 시세가 없는 미국 구성 종목 | 16% | 13% | 11% | 9% | 8% | 7% | 5% | 4% | 3% | 1% |
