# 판결 아카이브 (Verdict Archive)

> **모든 리포트는, 결국 시장의 판결을 받는다.**

[![Daily Refresh](https://github.com/ChoiInYeol/SNUSMIC-Portfolio/actions/workflows/refresh-daily.yml/badge.svg)](https://github.com/ChoiInYeol/SNUSMIC-Portfolio/actions/workflows/refresh-daily.yml)

여섯 대학 투자학회(서울대 SMIC, 연세대 YIG, 성균관대 STAR, 고려대 KUVIC, 이화여대 EIA, 홍익대 VOERA)가 공개한 리서치 리포트 PDF를 전사·파싱해 목표가와 투자의견을 뽑고, 발간 이후의 실제 주가로 채점하는 아카이브다. 같은 리포트를 진입 신호로 쓰는 전략 26종의 백테스트와 일일 신호도 함께 싣는다.

**Live: [verdict-archive.vercel.app](https://verdict-archive.vercel.app)** — 건수와 수익률은 매일 바뀌므로 이 문서에 적지 않는다. 현재 값은 사이트와 [`data/gold/ops/health.json`](data/gold/ops/health.json)에 있다.

![홈](docs/screenshots/home.png)
*스크린샷은 과거 시점의 화면이다. 숫자는 현재와 다르다.*

## 읽는 법과 한계

투자 권유가 아니다. 백테스트는 과거 데이터 시뮬레이션이다.

- **채점 대상**: 여섯 학회를 나란히 비교할 수 있는 2019년 7월 이후 매수 의견. 그 전의 SMIC 단독 리포트는 보관만 한다.
- **발간일**: 리포트 표지 날짜와 사이트 업로드일 중 늦은 날을 쓴다. 실제 최초 공개 시각은 검증하지 못했다.
- **시세**: 국내는 `pykrx`(수정주가, 배당 미반영), 미국은 `yfinance`(배당 포함 수정주가)다. 리포트 채점의 벤치마크는 가격지수라서 시장 간 수익률과 알파는 같은 기준이 아니다. 전략의 적립식 비교는 배당을 재투자한 지수(KODEX 코스피TR, S&P500 TR, NASDAQ TR)와 한다.
- **샤프**: 유휴 현금에 주는 수익률(연 3%)을 뺀 초과수익으로 계산한다.
- **전략 선정**: 인샘플(2020-01~2023-12) 샤프가 가장 높은 적격 전략이 헤드라인이 된다. 후보 간 차이는 0.01 수준이라 데이터가 정정되면 헤드라인이 바뀔 수 있고, 파이프라인은 어느 쪽이 뽑혀도 그대로 게시한다. 일부 파라미터(D+ 계열의 ATR 기간·배수)는 인샘플에서 Optuna로 탐색한 값이다.
- **자동 파싱**: 목표가·의견 추출에는 오류가 있다. 신뢰도가 낮은 건은 QA 플래그를 달고, 사람이 확인한 교정만 `data/silver/reference/corrections.json`으로 반영한다.

확인된 결함과 아직 고치지 않은 항목은 [`docs/AUDIT-2026-12.md`](docs/AUDIT-2026-12.md)에 우선순위와 함께 적었다.

## 구조

런타임 데이터베이스는 없다. Python 파이프라인이 버전 관리되는 파일을 쓰고, Next.js가 그것을 정적 사이트로 만든다.

```mermaid
flowchart LR
    A[학회 사이트 PDF] --> B[수집 · kordoc 전사]
    B --> C[파싱 · 시세 결합 · 채점]
    P[pykrx · yfinance] --> C
    C --> D[전략 백테스트 · 선정]
    D --> E[정적 JSON · API v2]
    E --> F[Next.js 정적 사이트 · Vercel]
    D --> G[Telegram 포트폴리오 · 주문 계획]
```

| 무엇 | 어디 |
|---|---|
| 파이프라인 (Python 3.12, `uv`) | `scripts/` |
| 데이터 (bronze 원천 / silver 정제 / gold 집계) | `data/`, 경로 정의는 `scripts/lake.py` |
| 웹이 읽는 산출물 | `src/data/*.json`, `public/api/v2/**`, `public/research/**` |
| 웹 (Next.js 16, React 19, Tailwind v4, shadcn/ui) | `src/` |
| 자동화 | `.github/workflows/refresh-daily.yml` |

노드별 생산자·소비자·복구 방법과 다이어그램은 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)에 있다.

## 로컬 실행

```bash
npm install && npm run dev                      # http://localhost:3000 — 커밋된 산출물로 바로 뜬다

uv sync
uv run pytest                                   # 파이프라인·회계 테스트
node --test tests/*.test.cjs                    # 스키마·API 계약 테스트
```

파이프라인을 직접 돌리려면 `.env`에 `KRX_ID`, `KRX_PW`(KRX 데이터 포털 계정)가 필요하다. 국내 시세와 지수를 받는 `pykrx`가 로그인을 요구한다.

```bash
uv run python scripts/collect_smic.py                         # 수집 (학회별 collect_*.py, 요청 간 2.5초 지연)
npm ci --prefix tools/kordoc && uv run python scripts/transcribe_pdfs.py
uv run python scripts/build_report_performance.py             # 파싱 + 시세 + 채점 (첫 실행은 약 20분)
uv run python scripts/export_stock_charts.py
uv run python scripts/backtest_momentum.py                    # 전략 백테스트 (약 10분)
uv run python scripts/export_signals_api.py && uv run python scripts/build_forward_record.py
uv run python scripts/export_api_v2.py && uv run python scripts/build_stats.py
npm run build                                                 # 생성 JSON을 zod로 검증한 뒤 빌드
```

전체 순서는 `refresh-daily.yml`의 스텝과 같다.

## 자동 갱신

`refresh-daily`가 평일 장 마감 후 위 순서를 실행하고 결과를 `main`에 커밋하면 Vercel이 배포한다. 시작은 Vercel Cron이 18:30 KST 무렵에 걸고, GitHub의 예약 실행(몇 시간씩 늦게 시작한다)은 예비로 남아 있다. 기준일이 5일 넘게 지나면 사이트 모든 페이지 상단에 경고가 뜬다.

운영 절차, Secrets, 장애 대응은 [`docs/OPS.md`](docs/OPS.md).

## API

정적 JSON REST API를 `/api/v2/`로 제공한다(CORS 허용, 명세 [`/api/v2/openapi.json`](https://verdict-archive.vercel.app/api/v2/openapi.json), 문서 [`docs/API.md`](docs/API.md)). `/api/v1/`은 동결된 구버전이다.

```bash
curl https://verdict-archive.vercel.app/api/v2/signals/latest
```

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 구조, 데이터 계보, 배치 순서, 장애 전파 |
| [`docs/AUDIT-2026-12.md`](docs/AUDIT-2026-12.md) | 2026-12 전체 감사: 발견 항목과 상태 |
| [`docs/OPS.md`](docs/OPS.md) | 워크플로, 게시 전 관문, 장애 대응 |
| [`docs/DATA-LAYERS.md`](docs/DATA-LAYERS.md) | bronze/silver/gold 레이아웃 |
| [`docs/API.md`](docs/API.md) | API v2 계약 |
| [`docs/PORTFOLIO.md`](docs/PORTFOLIO.md), [`docs/FUNDED-ACCOUNT.md`](docs/FUNDED-ACCOUNT.md) | 모델 포트폴리오, 펀디드 계좌 |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | 변경 이력 |

수집 원칙: 각 PDF는 한 번만 내려받아 SHA256 manifest로 관리하고, 공개 게시물만 수집한다.

이전 버전(리서치 워크스테이션)은 `legacy` 브랜치에 있다.
