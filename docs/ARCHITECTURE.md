# 아키텍처와 데이터 계보

2026-12-13 감사에서 **실행되는 코드**를 따라가며 작성했다. 런타임 데이터베이스는 없다. "DB"는 `data/`(bronze·silver·gold)와 `src/data/`, `public/` 아래의 버전 관리되는 파일이다.
존재하지 않는 계층(ORM, 트랜잭션, 서버 측 캐시)은 적지 않았다.

## 1. 전체 구조

```mermaid
flowchart LR
    subgraph ext[외부 소스]
        clubs[6개 학회 사이트]
        naver[pykrx · Naver fchart<br/>KR 수정주가]
        krx[KRX 포털<br/>KOSPI·KOSDAQ 지수]
        yf[yfinance<br/>US·환율·^KS11·^GSPC·GLD]
    end
    subgraph gha[GitHub Actions · refresh-daily]
        collect[수집기 5개] --> transcribe[kordoc 전사]
        transcribe --> perf[build_report_performance.py<br/>파싱 · 시세 결합 · 채점]
        perf --> bt[backtest_momentum.py<br/>26개 전략 · 선정]
        bt --> export[export_* · build_*<br/>정적 산출물]
        export --> health[pipeline_health.py]
        health --> build[npm run build<br/>zod 검증]
        build --> commit[봇 커밋 → main]
    end
    clubs --> collect
    naver --> perf
    krx --> perf
    yf --> perf
    yf --> bt
    commit --> vercel[Vercel 정적 배포]
    vercel --> web[Next.js 페이지 · /api/v2]
    commit -.성공 시.-> orders[funded-orders → Telegram]
    main[(main 브랜치)] -.매일.-> pf[portfolio-daily → Telegram]
```

## 2. 데이터 계보 (노드 = 파일, 엣지 = 쓰는 스크립트)

```mermaid
flowchart TD
    pdf[bronze/reports/pdfs · manifest.json] -->|transcribe_pdfs.py| md[silver/reports/markdown]
    md -->|build_report_performance.py · report_extract.py| parsed[silver/reports/parsed.csv · parse_issues.csv]
    corr[silver/reference/corrections.json<br/>사람이 검증한 교정] --> parsed
    px[silver/prices/*.csv<br/>git 제외 · Actions 캐시] --> perfcsv
    parsed -->|evaluate_report| perfcsv[gold/reports/performance.csv<br/>src/data/report-performance.json]
    perfcsv -->|backtest_momentum.py| sbt[src/data/strategy-backtest.json<br/>public/strategy-trades-*.csv]
    px --> sbt
    sbt -->|sota_portfolio.py| sota[gold/portfolio/sota.json]
    sbt -->|paper_portfolio.py · funded_account.py| acct[bronze/portfolio 관측 → public/research/portfolio.json · funded-account.json]
    sbt -->|export_signals_api.py| v1[public/api/v1/signals/*]
    v1 -->|build_forward_record.py| fwd[src/data/forward-record.json]
    v1 -->|export_api_v2.py| v2[public/api/v2/**]
    sota --> v2
    fwd --> v2
    perfcsv -->|build_stats.py| stats[src/data/stats.json]
    px -->|export_stock_charts.py| charts[public/api/v2/instruments/*/prices.json]
    md -->|build_fulltext_index.py · build_search_index.py| search[public/research/fulltext · search.json]
```

### 노드 명세

| 노드 | 종류 | 생산자 | 소비자 | 키 | 정본 여부 | 검증 | 복구 |
|---|---|---|---|---|---|---|---|
| `data/bronze/reports/manifest.json` | JSON | 수집기 5개 | `transcribe_pdfs.py`, `build_report_first_seen.py` | 학회 + 파일 | 정본(수집 이력) | health: PDF 수 감소 금지 | `refresh-daily`를 `full=true`로 실행 |
| `data/silver/reports/markdown/**` | Markdown | `transcribe_pdfs.py` | 파서, 전문 색인 | 학회 + 파일명 | 정본(전사) | `test_pipeline_extraction.py` 라벨 224건 정확도 | PDF에서 재전사 |
| `data/silver/reference/corrections.json` | JSON | 사람 | 파서 | 소스 파일 | 정본(수동 교정) | — | git 이력 |
| `data/silver/prices/*.csv` | CSV | `fetch_prices_cached`, `backtest/warehouse.py` | 채점, 백테스트, 차트 | 날짜 | **캐시**(벤더가 정본) | `lake_prices.validate_prices`, 재기준 감지 | 캐시 삭제 후 재실행(전량 재조회 약 20분) |
| `data/gold/reports/performance.csv` | CSV | `build_report_performance.py` | 백테스트, 통계, 펀디드 계좌 | 소스 파일 | 파생 | health: 행 수 감소 금지 | 재실행 |
| `src/data/strategy-backtest.json` | JSON 15MB | `backtest_momentum.py` | `/strategy`, 모든 export | — | 파생 | health: JSON 유효성·신선도 | 재실행 |
| `data/gold/portfolio/sota.json` | JSON | `sota_portfolio.py` | `/portfolio`, Telegram, v2 | — | 파생 | `sota_portfolio.validate` 회계 항등식 | 재실행 |
| `data/bronze/portfolio/**` | JSON | `paper_execution.py`, `funded_account.py` | 페이퍼·펀디드 원장 재생 | 관측일 | **정본**(전진 관측, 재현 불가) | 재생 시 불변식 | 없음 — 삭제 금지 |
| `public/api/v1/signals/{date}.json` | JSON | `export_signals_api.py` | v2 신호 이력, 전진 기록, health | 날짜 | 정본(일자별 신호 스냅샷) | `check-build-inputs.cjs` | 없음 — 삭제 금지 |
| `public/api/v2/**` | JSON | `export_api_v2.py`, `export_stock_charts.py` | 페이지, 외부 API 소비자 | URI | 파생 | zod + OpenAPI 테스트 | 재실행 |

## 3. 일일 배치 순서

`refresh-daily.yml`의 스텝 순서가 곧 의존 순서다. 암묵적 순서 의존이 두 곳 있다.

1. 캐시 복원(시세, 연구) → uv → Playwright(실패해도 계속)
2. 수집기 5개(실패는 경고, 이름을 `FAILED_COLLECTORS`로 전달)
3. `transcribe_pdfs.py` → `build_report_performance.py`(3회 재시도) → 검색·전문 색인 → `export_stock_charts.py`
4. `backtest_momentum.py` — 내부에서 `sota_portfolio.write` → JSON 기록 → `paper_portfolio.capture`(페이퍼·펀디드 관측) 순으로 호출한다. **앞의 것이 예외를 내면 뒤의 것이 전부 막힌다.**
5. `build_strategy_robustness.py` → `export_signals_api.py` → `build_forward_record.py` → `export_api_v2.py` → `build_stats.py`. **v2 export는 v1 신호 스냅샷과 전진 기록을 입력으로 쓴다.**
6. `pipeline_health.py`(차단) → `schema_metadata.py`, `build_catalog.py` → `npm run build`(차단) → 커밋·푸시 → 캐시 저장(`if: always()`)

## 4. 워크플로 의존 관계

```mermaid
flowchart TD
    vcron[Vercel Cron 평일 09:30 UTC<br/>/api/cron/refresh] --> daily[refresh-daily]
    cron[GitHub cron 예비<br/>실제 시작은 수 시간 뒤] --> daily
    manual[수동 · Telegram webhook dispatch] --> daily
    daily -->|성공| push[봇 커밋 push] --> vercel[Vercel 배포]
    daily -->|실패·취소| alert[telegram-result → Telegram]
    daily -->|workflow_run 성공일 때만| orders[funded-orders → Telegram 주문 계획]
    cron2[cron 매일 11:00 UTC] --> pf[portfolio-daily → Telegram 포트폴리오]
    human[사람의 push · PR] --> tests[tests.yml] 
    human --> vercel
```

봇 커밋은 `GITHUB_TOKEN`으로 올라가므로 `tests.yml`을 트리거하지 않는다. 그래서 `refresh-daily` 안에서 `npm run build`가 게시 전 검증을 맡는다.

## 5. 장애가 번지는 경로

| 멈추는 곳 | 영향 | 지금의 방어 |
|---|---|---|
| 러너 이미지·Playwright·CDN | 수집만 영향. 시세는 계속 | 러너 `ubuntu-24.04` 고정, Playwright 설치 `continue-on-error` |
| 수집기 1개 | 그 학회 신규 리포트만 누락 | 경고 + health Telegram 경고 |
| KRX 로그인 | KR 시세·지수 전부 | 60초 간격 3회 재시도. 이후는 실행 실패 |
| `build_report_performance.py` | 채점·백테스트·모든 export | 실행 실패 → `telegram-result` |
| `backtest_momentum.py` 안의 계좌 장부 예외 | 사이트 시세·신호 전체(감사 항목 OPS-4, 미해결) | 없음 |
| 7일 넘는 장애 | Actions 캐시(시세 레이크) 축출 → 전량 재조회 | 캐시 복원을 첫 스텝으로 옮겨 실패 실행도 캐시를 건드림 |
| 실행은 성공했는데 시세가 안 움직임 | 묵은 값 게시 | health 신선도(2세션), 사이트 전역 노후 배너(5일). 시장별 검사는 미해결(OPS-6) |

## 6. 프런트엔드가 읽는 것

| 페이지 | 입력 | 검증 |
|---|---|---|
| `/`, `/clubs/*`, `/stocks/[ticker]`, 헤더 기준일, 노후 배너 | `src/data/report-performance.json` | zod(`report-model.ts`) |
| `/today`, `/today/[date]` | `public/api/v2/signals/*` | zod(`api-v2.ts`) |
| `/strategy` | `src/data/strategy-backtest.json`(서버에서만 import) + v2 전략·리비전 | 원본은 `as` 캐스트(FE-5, 미해결) |
| `/portfolio`, `/portfolio/paper`, `/portfolio/funded` | `gold/portfolio/sota.json`, `public/research/portfolio.json`, `funded-account.json` | zod |
| `/stats` | `src/data/stats.json` | 없음(FE-4, 미해결) |
| `/track` | `src/data/forward-record.json` | 없음(FE-3, 미해결) |
| `/search`, 명령 팔레트 | `public/research/fulltext/**`, `search.json` | manifest만 |
| 종목 차트 | `public/api/v2/instruments/*/prices.json`(클라이언트 fetch) | zod |

감사 항목 ID는 [AUDIT-2026-12.md](AUDIT-2026-12.md)를 가리킨다.
