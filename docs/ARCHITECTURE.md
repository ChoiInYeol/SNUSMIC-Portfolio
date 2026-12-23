# 아키텍처와 데이터 계보

2026-12 재구축 이후의 구조다. 런타임 데이터베이스는 없다. 데이터는 `data/`(bronze·silver·gold) 아래 버전 관리되는 파일이고,
웹사이트는 그중 `export_web.py`가 만든 페이지 모델만 읽는다.

## 1. 전체 구조

```mermaid
flowchart LR
    subgraph ext[외부 소스]
        clubs[6개 학회 사이트]
        naver[fdr_krx_data_cache<br/>KR 기준가·종목명·주식수]
        yf[yfinance<br/>KR·US·환율·지수]
    end
    subgraph gha[GitHub Actions · refresh-daily]
        collect[수집기 5개] --> transcribe[kordoc 전사]
        transcribe --> perf[build_report_performance.py<br/>파싱 · 시세 결합 · 채점]
        perf --> bt[backtest_momentum.py<br/>채택 전략 · 선정 · 모델 장부]
        bt --> gold[snapshot_signals · forward_record<br/>robustness · stats]
        gold --> export[export_web.py<br/>apps/web/data]
        export --> health[pipeline_health.py]
        health --> build[npm run build<br/>zod 검증]
        build --> commit[봇 커밋 → main]
    end
    clubs --> collect
    naver --> perf
    yf --> perf
    yf --> bt
    commit --> vercel[Vercel · apps/web]
    commit -.성공 시.-> orders[funded-orders → Telegram]
```

## 2. 데이터 계보

```mermaid
flowchart TD
    pdf[bronze/reports/pdfs · manifest.json] -->|transcribe_pdfs.py| md[silver/reports/markdown]
    md -->|build_report_performance.py| parsed[silver/reports/parsed.csv]
    corr[silver/reference/corrections.json] --> parsed
    px[silver/prices/*.csv<br/>git 제외 · Actions 캐시] --> perf
    parsed --> perf[gold/reports/performance.json · .csv]
    perf -->|backtest_momentum.py| bt[gold/strategy/backtest.json · trades/*.csv]
    px --> bt
    bt -->|sota_portfolio.py| sota[gold/portfolio/sota.json]
    bt -->|funded_account.py| acct[bronze/portfolio 관측 → gold/portfolio/funded.json]
    bt -->|snapshot_signals.py| sig[gold/signals/날짜.json · latest.json]
    sig -->|build_forward_record.py| fwd[gold/strategy/forward-record.json]
    bt -->|build_strategy_robustness.py| rob[gold/strategy/robustness.json]
    perf -->|build_stats.py| stats[gold/reports/stats.json]
    perf & bt & sota & fwd & rob & stats -->|export_web.py| web[apps/web/data/*.json]
    ns[비공개 naver-stock 릴리스<br/>db · history · index] -->|naver_data.py| mk[gold/market/*.json]
    mk -->|build_ideas.py| ideas[gold/portfolio/ideas.json]
    toml[strategies/*.toml] -->|factory/live.py, track.py| ideas
    toml -->|index_trend.follow| mk
    mk & ideas --> web
```

| 파일 | 정본 여부 | 복구 |
|---|---|---|
| `data/bronze/reports/manifest.json` | 정본(수집 이력) | `refresh-daily`를 `full=true`로 실행 |
| `data/silver/reports/markdown/**` | 정본(전사) | PDF에서 재전사 |
| `data/silver/reference/corrections.json` | 정본(사람이 검증한 교정) | git 이력 |
| `data/silver/prices/*.csv` | **캐시**(벤더가 정본) | 캐시 삭제 후 재실행(전량 재조회 약 20분) |
| `data/bronze/portfolio/**` | **정본**(전진 관측, 재현 불가) | 없음. 삭제 금지 |
| `data/gold/signals/{날짜}.json` | 정본(그날 공개한 신호) | 없음. 삭제 금지, 다시 쓰지 않음 |
| 그 밖의 gold, `apps/web/data` | 파생 | 스크립트 재실행 |

## 3. 일일 배치 순서

`refresh-daily.yml`의 스텝 순서가 의존 순서다.

1. 캐시 복원(시세, 연구, Playwright Chromium) → uv
2. 수집 6갈래 동시(실패는 경고) → `transcribe_pdfs.py`(새 PDF가 있는 날만 kordoc 설치)
3. **시세 배치**(`va.py refresh --from benchmarks --to price-frames`): 시세를 받는 단계는 여기뿐이다. `build_benchmarks.py`(적립식 비교 지수, 월말 상위 10 구성)
   → `build_report_performance.py --fetch-prices-only`(지수·리포트 종목) → `warm_prices.py`(백테스트 지수 최신화, 파생 가격 프레임 준비)
4. 분석(`va.py refresh --from reports --to health --send`, 한 프로세스): 저장된 시세만 읽는다. `build_report_performance.py --cached-prices-only`(채점) → `build_report_first_seen.py`
   → `backtest_momentum.py`: `backtest.json`을 먼저 쓰고 `sota_portfolio.write`(모델 장부) → `funded_account.capture`(납입식 계좌 관측)를 부른다.
   장부나 계좌가 실패하면 어제 파일이 남고 `export_web`이 장부를 stale로 표시하며 헬스가 경고한다. 게시는 멈추지 않는다.
5. `build_strategy_robustness.py` → `snapshot_signals.py` → `build_forward_record.py` → `build_stats.py` → `export_web.py`
6. `pipeline_health.py`(차단) → 빌드(차단) → 커밋·배포·푸시 → 캐시 저장(`if: always()`)

## 4. 웹

- 모노레포: npm workspaces + turbo. `apps/web`(Next.js 16 App Router), `packages/ui`(shadcn, ui-sdk 기반 컴포넌트와 테마 토큰).
- 페이지: `/` 오늘(대표 리포트 전략의 매매와 보유, 새 리포트, 전략 성과, 지수 추세), `/ideas` 매수 후보, `/portfolio` 보유(모델 포트폴리오, 모의 계좌, 공개 신호 성적), `/strategy` 전략 비교, `/strategy/trend` 지수 추세 전략, `/strategy/growth` 리포트 전략 가계도, `/lab` 실험, `/lab/factory` 알파 팩토리, `/market` 업종과 종목 RS, `/reports` 리포트 성적표, `/clubs`, `/clubs/[club]`, `/stats`. 메뉴는 앞의 넷과 시장, 리포트이고 `/strategy/trend`, `/strategy/growth`, `/lab`은 전략, `/clubs`와 `/stats`는 리포트에서 들어간다. 모두 정적이다.
- 데이터 경계: `apps/web/lib/data.ts`(server-only)가 `apps/web/data/*.json`을 `lib/schemas.ts`의 zod로 파싱한다. 형식이 틀리면 빌드가 실패한다.
- 요청 핸들러: `/api/cron/[job]`(Vercel Cron → `refresh`는 `refresh-daily`, `stops`는 `stop-watch` dispatch), `/api/telegram/webhook`(조회 명령, 표 이미지).
