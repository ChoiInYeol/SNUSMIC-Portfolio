# 판결 아카이브 (Verdict Archive)

> **모든 리포트는, 결국 시장의 판결을 받는다.**

[![Daily Refresh](https://github.com/ChoiInYeol/SNUSMIC-Portfolio/actions/workflows/refresh-daily.yml/badge.svg)](https://github.com/ChoiInYeol/SNUSMIC-Portfolio/actions/workflows/refresh-daily.yml)

여섯 대학 투자학회(서울대 SMIC, 연세대 YIG, 성균관대 STAR, 고려대 KUVIC, 이화여대 EIA, 홍익대 VOERA)가 공개한 리서치 리포트 PDF를 전사·파싱해 목표가와 투자의견을 뽑고, 발간 이후의 실제 주가로 채점하는 아카이브다. 같은 리포트를 신호로 쓰는 전략과, 지수가 추세장일 때만 개별 종목을 사는 전략의 백테스트와 매일의 매수 후보도 함께 싣는다.

**Live: [verdict-archive.vercel.app](https://verdict-archive.vercel.app)** — 건수와 수익률은 매일 바뀌므로 이 문서에 적지 않는다. 현재 값은 사이트와 [`data/gold/ops/health.json`](data/gold/ops/health.json)에 있다.

## 읽는 법과 한계

투자 권유가 아니다. 백테스트는 과거 데이터 시뮬레이션이다.

- **채점 대상**: 여섯 학회를 나란히 비교할 수 있는 2019년 7월 이후 매수 의견. 그 전의 SMIC 단독 리포트는 보관만 한다.
- **발간일**: 리포트 표지 날짜와 사이트 업로드일 중 늦은 날을 쓴다. 실제 최초 공개 시각은 검증하지 못했다.
- **시세**: 국내 종목은 정규장 종가를 KRX와 같은 방식(기준가 ÷ 전일 종가)으로 수정한 값(배당 미반영)이다. 2026-12-11까지는 보관 중인 KRX 일별 시세 아카이브(FinanceData/marcap, 원본 삭제됨), 그 뒤는 `yfinance` 시세에 [fdr_krx_data_cache](https://github.com/FinanceData/fdr_krx_data_cache)의 기준가를 쓴다. 국내 지수와 미국은 `yfinance`(미국은 배당 포함 수정주가)다. KRX 약관이 자동 수집을 금지해 파이프라인은 KRX에 묻지 않는다. 과거 지수 구성종목만 회원 계정으로 한 번 받아 비공개로 보관하고, 사이트에는 계산 결과만 싣는다. 리포트 채점의 벤치마크는 가격지수라서 시장 간 수익률과 알파는 같은 기준이 아니다. 전략의 적립식 비교는 배당을 재투자한 ETF(나스닥 100은 QQQ, S&P 500은 SPY, 코스피 200은 KODEX 200)와 미국·한국 시가총액 상위 10종목 동일가중 바스켓(매달 말 그 시점 시가총액으로 교체) 다섯 가지와 한다.
- **샤프**: 유휴 현금에 주는 수익률(연 3%)을 뺀 초과수익으로 계산한다.
- **발간 후 초과수익**: 리포트 화면의 이벤트 스터디는 매수 리포트마다 발간일 다음 첫 종가에 사서 들고 있었을 때의 지수 대비 누적 초과수익이다. 신뢰구간은 같은 종목의 리포트를 한 묶음으로 다시 뽑는 부트스트랩으로 구한다. 사후 분석이라 전략 신호에는 쓰지 않는다.
- **모의 계좌**: 보유 화면의 계좌는 대표 전략을 따르는 납입식 모의 계좌(`docs/FUNDED-ACCOUNT.md`)다. 2026-12-22부터 실제 시세로 기록하고 그 전은 백테스트다.
- **전략 선정**: 전략 페이지는 인샘플(2020-01~2023-12) 샤프 상위 전략을 나란히 보여 주고 모든 전략을 켜고 끄며 비교한다. 모델 포트폴리오만 하나를 따라야 해서 인샘플 샤프가 가장 높은 채택 전략을 쓴다. 후보 간 차이는 0.01 수준이라 데이터가 정정되면 바뀔 수 있다. 일부 파라미터(D+ 계열의 ATR 기간·배수)는 인샘플에서 Optuna로 탐색한 값이다.
- **자동 파싱**: 목표가·의견 추출에는 오류가 있다. 신뢰도가 낮은 건은 QA 플래그를 달고, 사람이 확인한 교정만 `data/silver/reference/corrections.json`으로 반영한다.

확인된 결함과 아직 고치지 않은 항목은 [`docs/AUDIT-2026-12.md`](docs/AUDIT-2026-12.md)에 우선순위와 함께 적었다.

## 구조

런타임 데이터베이스는 없다. Python 파이프라인이 버전 관리되는 파일을 쓰고, Next.js가 그것을 정적 사이트로 만든다.

```mermaid
flowchart LR
    A[학회 사이트 PDF] --> B[수집 · kordoc 전사]
    B --> C[파싱 · 시세 결합 · 채점]
    P[yfinance · KRX 기준가] --> C
    C --> D[전략 백테스트 · 선정]
    D --> E[gold 집계 → export_web.py]
    E --> F[Next.js 정적 사이트 · Vercel]
    D --> G[Telegram 포트폴리오 · 주문 계획]
```

| 무엇 | 어디 |
|---|---|
| 파이프라인 (Python 3.12, `uv`) | `scripts/` |
| 데이터 (bronze 원천 / silver 정제 / gold 집계) | `data/`, 경로 정의는 `scripts/lake.py` |
| 웹이 읽는 페이지 모델 | `apps/web/data/*.json` (`scripts/export_web.py`가 gold에서 만든다) |
| 웹 (Next.js 16, React 19, Tailwind v4) | `apps/web` |
| UI 컴포넌트와 테마 (shadcn, ui-sdk) | `packages/ui` |
| 자동화 | `.github/workflows/refresh-daily.yml` |

노드별 생산자·소비자·복구 방법과 다이어그램은 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)에 있다.

## 로컬 실행

```bash
npm install && npm run dev                      # http://localhost:3000, 커밋된 데이터로 바로 뜬다

uv sync
uv run scripts/va.py check                      # CI와 같은 검사: pytest, 웹 테스트, lint, 타입, 빌드
```

파이프라인을 돌리는 데 계정이나 키는 필요 없다. 단, 2026-12-11까지의 국내 시세 아카이브(`cache/marcap/`, 약 400MB)는 원본이 삭제돼 비공개 백업에서 복원해야 한다([docs/OPS.md](docs/OPS.md)).

```bash
uv run scripts/va.py collect                      # 6개 학회를 동시에 수집 (사이트마다 요청 간 2.5초 지연)
npm ci --prefix tools/kordoc && uv run scripts/va.py transcribe
uv run scripts/va.py refresh                      # 파싱·시세·채점 → 백테스트 → … → export → 헬스 체크
uv run scripts/va.py refresh --from backtest      # 시세는 그대로 두고 백테스트부터
uv run scripts/va.py web                          # export 후 로컬 서버 (http://localhost:3000)
uv run scripts/va.py steps                        # 단계 목록
```

첫 실행의 `reports` 단계는 시세를 처음부터 받아 약 20분, `backtest`는 약 10분 걸린다. 단계 순서는 `refresh-daily.yml`과 같고 `tests/test_va.py`가 둘이 어긋나지 않는지 검사한다.

## 자동 갱신

`refresh-daily`가 평일 장 마감 후 위 순서를 실행하고 결과를 `main`에 커밋하면 Vercel이 배포한다. 시작은 Vercel Cron이 18:30 KST 무렵에 걸고, GitHub의 예약 실행(몇 시간씩 늦게 시작한다)은 예비로 남아 있다.

운영 절차, Secrets, 장애 대응은 [`docs/OPS.md`](docs/OPS.md).

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 구조, 데이터 계보, 배치 순서, 웹 |
| [`docs/AUDIT-2026-12.md`](docs/AUDIT-2026-12.md) | 2026-12 전체 감사: 발견 항목과 상태 |
| [`docs/OPS.md`](docs/OPS.md) | 워크플로, 게시 전 관문, 장애 대응 |
| [`docs/DATA-LAYERS.md`](docs/DATA-LAYERS.md) | bronze/silver/gold 레이아웃 |
| [`docs/PORTFOLIO.md`](docs/PORTFOLIO.md), [`docs/FUNDED-ACCOUNT.md`](docs/FUNDED-ACCOUNT.md), [`docs/TELEGRAM-COMMANDS.md`](docs/TELEGRAM-COMMANDS.md) | 모델 포트폴리오, 펀디드 계좌, 봇 |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | 변경 이력 |

수집 원칙: 각 PDF는 한 번만 내려받아 SHA256 manifest로 관리하고, 공개 게시물만 수집한다.

