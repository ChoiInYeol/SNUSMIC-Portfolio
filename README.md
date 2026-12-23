# 판결 아카이브 (Verdict Archive)

> **모든 리포트는, 결국 시장의 판결을 받는다.**

[![Daily Refresh](https://github.com/ChoiInYeol/verdict-archive/actions/workflows/refresh-daily.yml/badge.svg)](https://github.com/ChoiInYeol/verdict-archive/actions/workflows/refresh-daily.yml)

여섯 대학 투자학회(서울대 SMIC, 연세대 YIG, 성균관대 STAR, 고려대 KUVIC, 이화여대 EIA, 홍익대 VOERA)가 공개한 리서치 리포트에서 목표가와 투자의견을 뽑아, 발간 뒤의 실제 주가로 채점한다. 같은 리포트를 신호로 쓰는 전략과 지수가 추세장일 때만 개별 종목을 사는 전략을 백테스트하고, 매일 저녁 매수 후보를 싣는다.

**사이트: [verdict-archive.vercel.app](https://verdict-archive.vercel.app)** · 건수와 수익률은 매일 바뀌므로 여기 적지 않는다.

| 화면 | 볼 수 있는 것 |
|---|---|
| 오늘, 매수 후보, 보유 | 다음 시가에 살 종목과 주수, 손절가까지 남은 거리, 현재가로 본 모의 계좌 |
| 종목 | 국내·미국 2,272종목의 캔들 차트, 그 위에 찍은 리포트와 목표가, RS, 밸류에이션 순위 |
| 시장과 업종 | 업종 116개의 단계와 RS, 3년 흐름, 업종 안의 종목, 조건 검색 |
| 전략, 연구실 | 전략별 자산 곡선과 낙폭, 과최적화 검사, 규칙 실험 |
| 리포트, 학회, 통계 | 리포트 전체의 판결, 발간 뒤 초과수익, 학회별 성적 |

## 읽는 법과 한계

투자 권유가 아니다. 백테스트는 과거 데이터로 한 모의실험이다.

- **채점 대상**: 여섯 학회를 나란히 비교할 수 있는 2019년 7월 이후 매수 의견. 그 전의 SMIC 단독 리포트는 보관만 한다.
- **발간일**: 표지 날짜와 업로드 날짜 중 늦은 날을 쓴다. 실제로 처음 공개된 시각은 알 수 없다.
- **채점에 쓰는 시세**: 국내는 정규장 종가를 KRX와 같은 방식으로 수정한 값(배당 제외), 미국은 배당을 포함한 수정주가다. 비교 지수는 가격지수라서 두 시장의 초과수익은 같은 기준이 아니다. 전략 비교는 모두 배당을 재투자한 값이다.
- **화면의 현재가와 종목 차트**: 요청할 때 Yahoo에서 받는다. 미국은 실시간, 국내는 약 20분 늦다. 공식 API가 아니어서 막히면 게시된 종가만 보인다.
- **시장과 업종**: 비공개로 모은 네이버 증권 자료에서 계산한 순위, 백분위, 평균만 싣는다. 원래 수치는 싣지 않는다. 과거의 업종 흐름도 지금의 분류로 계산한다.
- **생존 편향**: 미국 종목은 지금 큰 회사만 있어 과거 성적이 실제보다 좋게 나온다.
- **자동 추출**: 목표가와 의견은 자동으로 읽으므로 오류가 있다. 사람이 원문과 대조한 교정은 `data/silver/reference/corrections.json`에 있다.
- **모의 계좌**: 대표 전략을 따르는 납입식 계좌다([docs/FUNDED-ACCOUNT.md](docs/FUNDED-ACCOUNT.md)). 2026-12-22부터 실제 시세로 기록하고 그 전은 백테스트다.

그 밖의 알려진 한계는 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#알려진-한계)에 있다.

## 구조

데이터베이스 서버가 없다. GitHub Actions가 파이썬 패키지 `verdict`로 파일을 만들어 커밋하고, Next.js가 그 파일로 사이트를 만든다.

| 무엇 | 어디 |
|---|---|
| 파이프라인 (Python 3.12, `uv`) | `verdict/`, 명령은 `uv run va` |
| 새 전략을 적는 파일 | `strategies/*.toml` |
| 데이터 (bronze 원천, silver 정제, gold 집계) | `data/` |
| 화면이 읽는 자료 | `apps/web/data/*.json` |
| 웹 (Next.js 16, React 19, Tailwind v4) | `apps/web`, 컴포넌트와 테마는 `packages/ui` |
| 자동화 | `.github/workflows/`, 예약은 `apps/web/vercel.json` |

## 실행

```bash
npm install && npm run dev        # http://localhost:3000. 커밋된 데이터로 바로 뜬다

uv sync
uv run va check                   # pytest, 웹 테스트, lint, 타입, 빌드를 동시에
uv run va steps                   # 저녁 갱신의 단계
uv run va refresh --from backtest # 저장된 시세로 백테스트부터 다시
```

계정이나 키는 필요 없다. 다만 2026-12-11까지의 국내 시세 아카이브(`cache/marcap/`, 약 400MB)는 원본이 삭제돼 비공개 백업에서 복원해야 처음부터 계산할 수 있다([docs/OPS.md](docs/OPS.md)).

## 문서

| 문서 | 내용 |
|---|---|
| [ARCHITECTURE](docs/ARCHITECTURE.md) | 무엇을 바꾸려면 어디를 고치나, 하루의 흐름, 되풀이된 문제, 한계 |
| [OPS](docs/OPS.md) | 예약, 배포, 비밀 값, 장애 대응 |
| [DATA-LAYERS](docs/DATA-LAYERS.md) | 데이터 배치 |
| [ALPHA-FACTORY](docs/ALPHA-FACTORY.md) | 전략 파일 쓰는 법과 실험 결과 |
| [PORTFOLIO](docs/PORTFOLIO.md), [FUNDED-ACCOUNT](docs/FUNDED-ACCOUNT.md), [TELEGRAM-COMMANDS](docs/TELEGRAM-COMMANDS.md) | 모델 포트폴리오, 모의 계좌, 봇 |
| [CHANGELOG](docs/CHANGELOG.md) | 변경 이력 |

각 PDF는 한 번만 내려받고 공개된 게시물만 모은다.
