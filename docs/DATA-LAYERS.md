# 데이터

경로는 모두 `verdict/lake.py`가 정하고, 코드는 그 상수를 쓴다. 각 파일을 누가 쓰고 읽는지는 상수 이름으로 찾으면 나온다.

| 층 | 무엇 | 규칙 |
|---|---|---|
| **bronze** | 받은 그대로의 원천. 받은 시각, 출처, 버전을 함께 적는다 | 추가만 한다. 틀린 값은 silver에서 고친다 |
| **silver** | 검증하고 모양을 맞춘 것 | 쓰기 전에 검사하고, 걸린 행은 따로 모은다. 조용히 버리지 않는다 |
| **gold** | 목적별 결과: 채점, 백테스트, 신호, 계좌, 순위 | silver와 다른 gold만 읽는다 |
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
  portfolio/funded-w50-v2/             모의 계좌의 관측과 주문 계획 (FUNDED-ACCOUNT.md)
data/silver/
  reports/markdown/{school}/*.md       전사본
  reports/parsed.csv, parse_issues.csv 리포트마다 한 행, 읽다가 생긴 문제
  reports/first_seen.json              리포트를 처음 받은 날
  prices/{KR|US|IDX}_{코드}.csv *      일봉
  reference/corrections.json           사람이 원문과 대조한 교정
  reference/kr_boards.json             코스피인지 코스닥인지. 시세 배치가 쓰고 export가 읽는다
  reference/kr_name_ticker.json        종목명으로 찾은 코드
  reference/report_sectors.json        신호 연구에 쓰는 리포트 종목의 업종
  _rejects/{코드}.jsonl *              검사에 걸린 시세 행과 이유
data/gold/
  reports/performance.csv, .json       리포트마다 한 행의 성적. stats.json은 발간 시점의 특징과 1년 뒤 성과
  strategy/backtest.json, nav.json     전략 전체의 결과, 전략과 지수의 일별 값. trades/, robustness.json, benchmarks.csv
  strategy/forward-record.json         공개한 신호의 그 뒤 성적
  signals/{날짜}.json                  그날 공개한 신호. 다시 쓰지 않는다
  portfolio/sota.json, funded.json     모델 포트폴리오, 모의 계좌
  portfolio/ideas.json, ideas/{날짜}   매수 후보와 그날의 기록. 날짜 파일은 다시 쓰지 않는다
  market/rs.json, history.json         종목과 업종의 RS와 순위, 3년의 주별 이력
  market/strengths.json                다른 종목의 RS를 매길 때 견주는 값
  market/index_trend.json              코스피 200과 코스닥 150의 추세와 종목
  market/tests.json, parameters.json   규칙 실험과 설정 격자
  market/factory.json, report_*.json   전략 파일의 판정, 리포트 신호 연구 (ALPHA-FACTORY.md)
  ops/health.json                      상태 검사의 기준값
  _cache/ *                            백테스트 단계와 시세 프레임의 사본
apps/web/data/
  universe, stocks, rs-history         화면에 있는 2,272종목, RS가 있는 2,005종목, 그 1년 이력
  market, sectors                      RS와 단계가 있는 업종 116개, 그 3년 이력
  calendar                             두 거래소의 휴장일과 특별 거래 시간. 브라우저의 시계가 읽는다
  reports, clubs, stats                리포트, 학회, 특징
  strategy, nav, trend                 전략, 일별 값, 지수 추세
  ideas                                매수 후보
  lab, overfit, factory, growth        실험 화면
apps/web/public/data/ *                브라우저가 한 번에 받는 목록. 빌드 직전에 scripts/publish-data.ts가 만든다
cache/marcap/ *                        2026-12-11까지의 국내 시세. 다시 받을 수 없다 (OPS.md)
cache/naver/ *                         비공개 naver-stock 자료 (아래)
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
- **지수**: 읽는 곳은 `verdict/prices/indices.py` 하나다. Yahoo의 이력에 없거나 틀린 코스피와 코스닥 종가는 그 파일의 `KRX_CLOSES`로 바로잡는다. 마지막 거래일이 10일 넘게 오래되면 백테스트가 실패한다. 오래된 지수로 성적을 내지 않는다. 배당락이 있으면 수정주가 전체를 다시 받는다.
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

`cache/naver/`는 비공개 저장소 `naver-stock`의 릴리스를 받은 것이다. 국내와 미국 약 2,000종목의 5분봉, 2016년부터의 일봉, 업종, 재무, 지수 구성종목이 있다.
`uv run va market`이 새 자료를 받아 계산하고 페이지 자료를 다시 쓴다. `uv run va screen`은 이 컴퓨터에서만 열리는 화면을 만든다.

- **싣는 것**: 계산한 순위와 백분위, 5종목 이상의 평균과 중앙값만 `data/gold/market`에 쓴다. 가격, 거래량, 재무 수치는 `data/`와 `apps/web/data`에 쓰지 않는다.
  저녁 갱신에서 원자료를 읽는 것은 `market` 단계와, 구성종목의 이름을 묻는 시세 배치뿐이다(테스트가 확인한다).
- **언제**: naver-stock은 그날 자료를 20:49~01:50에 싣고 `refresh-market`이 밤에 확인한다. 받지 못한 날은 마지막 값이 남고, 2거래일 이상 밀리면 텔레그램으로 알린다.
- **지수 목록은 저녁에 판단한다**: 코스피 200과 코스닥 150 구성종목의 그날 종가는 저녁 시세 배치가 Yahoo에서 받아 전날까지의 일봉에 잇는다.
- **지수 구성종목**: 분기 말 목록(코스피 200은 2007년, 코스닥 150은 2015년부터)과 2026-12-16부터의 일별 ETF 구성종목이다. 지수 값에는 ETF의 분배금을 재투자한다.
- **생존 편향**: 국내는 상장폐지 종목까지 있고, 폐지되면 마지막 종가에 판 것으로 본다. 미국은 과거 주식 수가 없어 지금 큰 회사만으로 계산하므로 실제보다 높다. 국내에서 같은 지름길을 쓰면
  RS 상위의 연 -23%가 +14%로 바뀐다. 업종은 지금의 분류뿐이다.
- **틀린 날**: 분할이 빠졌거나 다른 회사의 값이 섞인 날은 `verdict/market/breaks.json`에 적고 읽을 때 바로잡는다. 미국 전 종목은 Yahoo와, 국내 481종목은 silver와 대조했다.
- **5분봉**: 국내 2026-12-09, 미국 2026-11-16부터 있다. 그 전은 구할 수 없다.
- 백테스트는 긴 일봉이 새로 온 밤에 다시 돈다. 직접 돌리려면 `uv run va market --backtest`. 큰 표는 parquet로 두고 필요한 열만 읽는다.
