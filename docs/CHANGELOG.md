# Changelog

판결 아카이브의 릴리스 기록. 최신이 위. 내부 작업 버전(v23 등)은 커밋 메시지의
버전 번호를, 릴리스 버전(v1.3.0 등)은 GitHub Release 태그를 가리킨다.

---

## 2026-12-18 — 시장과 실험 페이지

- **`/market`**: 국내·미국 약 2,000종목의 RS를 업종별로 묶은 지도(가로 지금의 RS, 세로 한 달 새 변화), 업종별 종목 분포, 종목 순위,
  모델 포트폴리오 종목의 위치. 비공개 화면에만 있던 내용이다.
- **`/lab`**: 슬롯 교체 48가지, RS·업종 규칙 8개, 발간 직전 RS별 리포트 성적. 전략 선정에는 쓰지 않는다.
- `va naver --publish`가 계산 결과만 `data/gold/market`에 쓴다. 가격과 분봉은 싣지 않는다. 매일 저절로 갱신되지는 않는다.

## 2026-12-17 — 매매비용 통일, 슬롯 교체 시험

- **비용**: 공개 전략 8개, 파킹, 강건성 시험, RS 시험이 모두 `scripts/backtest/costs.py` 하나를 쓴다. 팔 때 증권거래세 0.2%,
  사고팔 때마다 슬리피지와 수수료 0.1%. 0.05%로 낮춘 연복리를 전략 표에 함께 싣는다. 이전 값은 사고팔 때 각각 0.3%였다.
  미국 주식에는 거래세가 없지만 환전 비용을 대신해 같은 값을 뺀다. 파킹 ETF에는 거래세를 매기지 않는다.
- 진행 중인 두 계좌(`execution-v2`, `funded-w50-v1`)는 개시 때 동결한 0.3%를 그대로 쓴다. 이미 낸 기록이 바뀌지 않게 하기 위해서다.
- 퇴역한 시험의 샤프(`retired_trials.json`)는 이전 비용으로 잰 값이고, D+ 파라미터도 이전 비용에서 고른 값이다. 다시 고르지 않았다.
- `va naver --backtest`: 미너비니 추세 템플릿과 RS로 고른 종목을 정해진 슬롯 안에서 더 강한 종목으로 갈아타는 시험을 추가했다.
  한 종목이 여러 슬롯을 차지할 수 있다. 비공개 화면에만 나온다.

## 2026-12-17 — 연구용 분봉과 RS

- `va naver --backtest`: 2016년부터의 일봉으로 RS·업종 규칙 8개와 리포트의 발간 직전 RS를 시험한다. 결과는 `va naver`가 여는
  비공개 화면에 나온다.
- `va naver`: 비공개 저장소 `naver-stock`의 5분봉, RS 점수, 업종 추세를 `cache/naver`에 받아 모델 장부와 전략 체결가를 본다.
  사이트와 일일 갱신은 이 데이터를 쓰지 않는다([DATA-LAYERS.md](DATA-LAYERS.md)).

## 2026-12-16 — 국내 시세 원본 삭제 대응

- **원인**: 국내 시세 원본 FinanceData/marcap 저장소가 GitHub에서 삭제됐다(2026-12-13~14). 코드가 올해 파일의 404를
  "아직 없는 새해 파일"로 보고 빈 시세로 넘어가, 국내 종가가 12-11에 멈춘 채 네 번 게시됐고 12-16에 헬스 체크가 막았다.
- **수정**: 12-11까지는 보관 중인 파일, 그 뒤는 yfinance 시세에 fdr_krx_data_cache의 KRX 기준가를 붙여 같은 형식으로 쌓는다
  (`cache/marcap/recent.csv`, 처음 받은 값을 바꾸지 않음). 12-14~16 684종목의 종가와 기준가가 KRX 값과 모두 같다.
  국내 종가가 하루 늦던 것도 없어졌다. 5% 넘는 종목을 못 받으면 일부만 섞지 않고 저장된 시세를 유지한다.
- **백업**: 보관 파일을 비공개 저장소(`marcap-backup`)에 올렸다. 복원 방법은 [OPS.md](OPS.md).
- **주문 알림의 거짓 실패**: 전날 저녁에 보낸 국내 계획을 다음 날 오전 실행이 실패로 처리하지 않는다.
- **벤치마크**: 시총 상위 10 지수에서 아직 시세가 오지 않은 날을 전날 값으로 채우지 않고 비운다. 벤치마크와 지수를 국내
  종목 배치보다 먼저 받아 Yahoo 요청 제한에 걸리지 않게 한다.
- **감시**: 한 시장의 시세가 하루라도 밀리면 헬스 체크가 경고한다(전에는 3거래일째 차단될 때까지 조용했다).

## 2026-12-14 — 일일 갱신 가볍게 · 전략 8개로 정리

- **전략 26개 → 8개**: B, C, D, F, P, S_msharpe, D+, W만 남겼다. 은퇴한 18개는 은퇴 시점 일간 샤프를
  `scripts/backtest/retired_trials.json`에 고정해 DSR 시도 수(N=26)와 시도 간 분산에 그대로 넣는다. 헤드라인·지표·신호는
  정리 전과 같다. `/strategy`의 "전체/주요" 전환과 `curated` 필드, 판정 `연구용`·`기각`은 없앴다.
- **D+ 파라미터를 매일 다시 찾지 않는다**: 120회 TPE 탐색은 `backtest_momentum.py --retune`일 때만 돌고 결과를
  `scripts/backtest/chandelier_params.json`(커밋)에 쓴다. 매일 다시 찾을 때마다 max_positions가 20과 30 사이를 오갔다.
- **시세는 배치로**: 시세를 받는 단계를 맨 앞 세 개(`--fetch-prices-only`, `build_benchmarks`, `warm_prices`)로 모았다.
  채점·백테스트·통계는 저장된 시세만 읽는다(`--cached-prices-only`).
- **속도**: 전사본 파싱 결과와 시세 CSV 파싱 결과를 내용 해시로 캐시, 채점을 배열 탐색으로, 수익률 행렬을 한 번만 만들고,
  Playwright Chromium과 Vercel CLI는 캐시, kordoc은 새 PDF가 있는 날만 설치, 분석 단계는 한 프로세스에서(`va refresh`),
  견고성 시나리오는 병렬, 매일 빌드는 타입 검사 생략(코드는 푸시 때 tests.yml이 검사), Node는 러너의 도구 캐시에서
  바로, Next 빌드 캐시는 코드 해시로 키를 잡아 데이터만 바뀐 날 그대로 맞는다(컴파일 8.6s→0.5s), KUVIC 목록은 이미
  전사한 글만 있는 페이지에서 멈춘다. 로컬에서 채점 10s→2s, 백테스트 57s→4s, 통계 3.8s→2s. CI 작업 전체 1,612s→103s
  (시세 배치 35s 포함). 결과는 바뀌지 않았다(아래 하나 제외).
- **통계 로지스틱 회귀 계수 수정**: sklearn lbfgs가 허용오차 1e-4에서 멈춰 상관이 큰 피처의 계수가 최적점에서 최대
  0.013 떨어져 있었다(`mult_52w_low` +0.056 → −0.043 등). 뉴턴법으로 최적점을 정확히 구한다(같은 목적함수, sklearn을
  tol=1e-10으로 돌린 값과 1e-6 이내). AUC 0.595는 같다.

## v2.0.0 (2026-12-13) — 웹사이트 재구축 · 서빙 데이터 정리

- **페이지 네 개만 남김**: `/` 개요, `/clubs`(+ 학회 6곳 상세), `/stats`, `/strategy`. `/today`, `/track`, `/portfolio`,
  `/stocks`, `/search`, `/developers` 등은 삭제했다. 모델 포트폴리오와 전진 기록은 `/strategy`에 합쳤다.
- **공개 REST API 삭제**: `/api/v1`, `/api/v2`, OpenAPI, 메타데이터 서비스(FastAPI), 데이터 카탈로그, 검색 색인.
- **데이터 계층 정리**: `src/data`, `public/**`에 흩어져 있던 산출물을 `data/gold/{reports,strategy,signals,portfolio}`로 옮겼다.
  웹은 `scripts/export_web.py`가 만든 페이지 모델 네 개(`apps/web/data/*.json`)만 읽고, 빌드가 zod로 검증한다.
- **모노레포**: `apps/web`(Next.js 16), `packages/ui`(shadcn · ui-sdk 컴포넌트, 테마). 색: 청록 기본색, 황토 강조,
  상승 빨강·하락 파랑, 색각 이상 검증을 거친 차트 팔레트. 다크 모드 지원.
- 백테스트: S·V 리밸런싱을 두 시장 공통 거래일로, E·K 부분 청산 뒤 원가 계산 수정, 쓰이지 않는 엔진 6개 삭제.
  채점: 무상증자 목표가 보정이 상승여력 관문에 막히던 문제 수정. 헬스: 한 시장 정지와 시세 행 감소를 차단.

## 2026-12-13 — 갱신 장애 복구 · 전체 감사 · 지표 정의 변경

4주간 멈췄던 일일 갱신을 복구하고 전체 감사를 수행했다. 항목별 근거와 상태는 [AUDIT-2026-12.md](AUDIT-2026-12.md).

- 장애 원인 수정: 러너 고정(`ubuntu-24.04`), 캐시 우선 복원, 수집기·Playwright·KRX 로그인 실패 내성.
- 시세: 분할·배당으로 수정주가 기준이 바뀐 종목은 전체 재조회(이어 붙이지 않음).
- 채점: 발간 14일 안에 시세가 없으면 미채점, 아직 지나지 않은 기간의 수익률은 비움.
- 백테스트: 지표 이력을 첫 리포트 400일 전부터 확보(초기 스탑이 −25% 고정으로 대체되던 문제),
  리포트 14일 넘게 지난 진입 폐기, 어느 전략이 헤드라인이 돼도 모델 포트폴리오 생성.
- **지표 정의 변경(수치가 달라진다)**: 샤프는 유휴 현금 수익률(연 3%)을 뺀 초과수익 기준. 적립식 비교의
  KOSPI·S&P500·NASDAQ은 배당 재투자 기준(KODEX 코스피TR, `^SP500TR`, `^XCMP`). 시세가 30일 넘게 끊긴
  보유 종목은 마지막 종가로 청산.
- 예약 실행: Vercel Cron(`/api/cron/refresh`)이 `refresh-daily`를 정시에 시작. GitHub cron은 예비.
- 정리: 중복 워크플로·재검증 관문·골든 스냅샷·Docker·과거 감사 문서 삭제. 사이트 전역 노후 경고 배너.

## 2026-10-21 — 본문 검색 · 납입형 계정 · API 캐시 · 테스트 정리

- 본문 검색 `/search`: Silver Markdown 16.6만 문단의 분할 정적 색인. 관련 종목은 본문 근거에서만
  도출하고 주된 노출/부수적 연관/단순 언급을 구분. 차트 리포트 마커 ↔ 근거 Sheet 양방향,
  현재 관점/당시 수집 관점(first_seen) 전환. 홈 payload 변화 +53B(gzip). [SEARCH.md](SEARCH.md)
- 납입형 모의계정 `funded-w50-v1`: 2023-07-03 5천만원 시작, 매월 첫 KRX 거래일 납입(1~24회 200만원,
  24회마다 +100만원, 사용자 확정). 2023-07~2026-10-21은 공표일 기준 백테스트 구간, 이후는 장 마감 후
  동결한 익일 시가 계획과 실제 시가 체결만 기록하는 실전 구간. 구간별 성과를 분리 표시.
  텔레그램은 Secrets 미등록 시 건너뜀. [FUNDED-ACCOUNT.md](FUNDED-ACCOUNT.md)
- `/portfolio`: 오늘 평가 → 변화 → 익일 매수/매도/유지와 이유 → 예상 현금·비중 → 실행 기록.
- API: 미존재 리소스 404에 긴 캐시가 붙던 문제를 수정(`no-store`, proxy 가드). v1 OPTIONS/쓰기 405.
  OpenAPI 예시를 공표된 id로 생성.
- 테스트: 공통 계약 오라클, 거부 사례 15개, 중복 검증기·TS 로더 통합.
- 거래소 달력: 2023~2027 KRX/NYSE 검증, 2026-07-17 KRX 휴장 추가, 수능일 마감 16:45 컷오프.

## Unreleased — 공통 실행 엔진 · 성과 의존도 진단 (2026-10-20)

- W/T/T- 시가 엔진을 분리해 W 전진 모의 계정과 공유. 시가 예산에 당일 파킹 수익을
  먼저 넣던 처리를 제거하고 KR→US 순서·전일 환율·매도 유입금 익일 파킹 반영을 적용했다.
- 모의 계정 v2: 최초 W 정책·관측 입력 동결, 실제 관측 이후 시가만 체결, v1 Bronze 보존.
- `/strategy#robustness`: 상위 수익 1·3·5종목 제외와 진입 1·3·5거래일 추가 지연을
  파라미터 재탐색 없이 전체 재실행. 사후 진단의 한계를 명시했다.

## Unreleased — 검토 · 체결 가정 · 백업 · 성능 · 모의 포트폴리오 (2026-10-20)

- `/developers/review`: 실제 파싱·QA 검토 목록과 선택 시 원문 근거 로드, 교정 제안 내보내기.
  CLI에서 원문·기존값·기존교정을 대조하고 잠금·원자 저장·변경 이력으로 Silver 반영.
- 장 시작 ATR 9지점을 전일 기준으로 변경하고 시가 결측의 종가 대체를 제거했다.
  튜닝 캐시를 무효화하고 백테스트·API·통계를 다시 생성했다.
- SHA-256 Bronze 백업·검증·전체/증분 복원. 실제 4.49GB 복원 검증과 선택적 S3 자동 보관 연결.
- 홈 JSON 전송량 65.3% 감소, 전용 검색 색인 지연 로드. 계보 범위·강조·이전 JSON 구조 비교.
- `/portfolio`: 기록 이후의 전진 모의 NAV·비중·손익, 다음 가용 종가 체결과 비용 반영.
  텔레그램 매일 20:00 KST 예약·중복 방지·dry-run. 실제 발송은 Secrets 등록 필요.

## Unreleased — 전체 재전사 · 재계산 · 아키텍처 색상 (2026-10-20)

- 새 추출기를 기본 파이프라인에 연결하고 원천 PDF 1,588건을 kordoc으로 재전사했다.
  표지·본문 선택 OCR, 페이지 순서 보존, 문서별 원자 저장과 CPU 제한을 적용했다.
- company 정답셋 224건: 전체 오류 19.4%→11.0%, 틀린 값 4.1%→2.4%.
  산업 보고서는 성과에서 제외하고 명시적 N/R은 본문 등급으로 덮지 않는다.
- 성과·백테스트·신호·API·통계·계보를 10월 19일 기준 재계산했다.
  시세는 완료된 일봉까지만 사용하며 오래된 벤치마크 캐시를 갱신한다.
- 아키텍처 지도는 구리·파랑·황금 계층, 보라 FK·청록 ETL과 블루·화이트 바탕으로 변경했다.
  다크모드와 SVG도 같은 색 체계를 사용한다.
- 기존 회계 작성기의 `pnl_krw`를 revision 계약에 명시하고 health 이후 메타데이터를 생성한다.
- main 병합·푸시 없음.

## Unreleased — REST API v2 · Medallion · 스키마·계보 지도 (2026-10-19)

- `feat/api-v2-medallion`은 kordoc 위에 쌓인 로컬 작업 브랜치. main 병합·푸시 없음.
- 리소스 중심 URI, OpenAPI 3.1·Zod 계약, 개발자 레퍼런스·요청 콘솔·Swagger UI.
  정적 파일보다 앞에서 메서드를 처리해 OPTIONS=204, 쓰기=405(problem+json)로 통일.
- Bronze/Silver/Gold 물리 재배치, 단일 경로 모듈, 시세 원천 기록·검증·격리·재생성,
  카탈로그 계보와 CI 커밋 정합 검증. Bronze 로그 재시도 후 파일 참조 보존 회귀 수정.
- 날짜별 판결일보·축쇄판·스냅샷 비교, 화면별 API 출처 링크, 전략 공유 URL.
  과거 지면은 first-seen 기준으로 리포트를 제한하고 부고는 당시 스냅샷으로 계산.
- 이동 후 깨질 1,462건의 전사본 링크를 `refresh_report_links.py`로 갱신하고 v2 재생성.
  수익률·파싱·source_file 등 연구 결과와 원천 식별자는 유지.
- `/developers/architecture`: React Flow·ELK, 계층 그룹·스키마 노드·FK/ETL 구분,
  검색·필터·확대축소·키보드 Sheet·상하류 계보·다크모드·벡터 SVG 내보내기.
- 선택적 FastAPI 메타데이터 서비스와 Next 프록시. 실제 파일 카탈로그 또는 SQLAlchemy DB
  reflection, 복합 PK/FK·뷰 지원. 서버 중단·재시작·실제 SQLite 통신 검증.
  실행과 배포 설정: `docs/METADATA.md`. 기본 파이프라인에 런타임 DB를 도입하지 않음.

---

## Unreleased — 2026-10 감사 P0 · 에이전트 규칙 · kordoc 엔진 (2026-10-19)

당시의 인수인계·감사 문서는 2026-12 정리 때 삭제했다(git 이력에 남아 있다).

### 감사 P0 (`8987a7af9`, 브랜치 `audit/2026-10-p0`)

- **백테스트 시점 정합**: T-·U 파킹 레짐 게이트가 당일 종가·당일 200MA로 당일 파킹 수익을 정하던
  look-ahead 제거(`_regime_risk_on`, 전일 기준). Q 시가 진입 유닛도 전일 종가. 통합·월요일 오라클 테스트.
  최초 수정 당시 공표 성과는 이전 결과였으며, 10월 20일 전체 재계산·헤드라인 재선정을 완료했다.
- **전략 페이지**: 자산곡선 납입금선·벤치마크 4종 소실 회귀 복구, 캔들/전략 상세 오류 상태 + 재시도
  (shadcn Alert/Skeleton), aria-live, `error.tsx`/`not-found.tsx`, 375px 내비 넘침 수정.
- **스키마·API 계약**: `src/lib/api-schemas.ts`(zod) 단일 계약, openapi가 모든 게시 경로·필드 문서화,
  계약 테스트(pytest + node), `signal_date` null 작성기 버그, 날짜 스냅샷·해시 자산 캐시 헤더.
- **릴리스 게이트**: `export_signals_api.py --check`(재생성 대신 검증), refresh 워크플로가 봇 커밋 전
  계약·pytest·`next build` 실행.

### AI 에이전트 규칙 (`5a8c380fc`)

- `AGENTS.md` 단일 원천(데이터 계약 · shadcn 우선 UI 정책 · 등락 색 토큰 · 검증 명령),
  `CLAUDE.md`·`.cursor/rules` 는 import. 공식 shadcn Skill(`.agents/skills`), shadcn MCP(Claude Code·Cursor).

### 파싱 엔진 kordoc 교체 (진행 중, 브랜치 `feat/kordoc-parsing`)

- 전사 엔진 opendataloader(Java) + winocr(Windows) → **kordoc 4.22.13**(`tools/kordoc` 고정), 내장 PP-OCRv5 한국어 OCR.
  CI(Linux)에서도 OCR 동작. `ocr_fallback.py`·관련 의존성 삭제.
- 후보-채점 추출기 `scripts/report_extract.py`, 평가 하네스 `scripts/eval_extraction.py`,
  PDF 표지를 직접 읽은 정답셋 240건(`tests/fixtures/parse_gold`).
- 정답셋(company 224건) 기준: 기존 방식 전체 오류 19.4% / 틀린 값 4.1% → **kordoc + 새 추출기 13.2% / 2.1%**.
- kordoc 성능 함정 수정: OCR 모델이 캐시돼 있으면 `--ocr` 없이도 이미지를 자동 OCR(40배 느림) →
  텍스트층 단계는 빈 `KORDOC_MODEL_CACHE` 사용.
- 파이프라인 적용·전체 재전사·재파싱은 미완 — 인수인계 §3.

---

## v1.3.0 — 회귀 게이트 · DSR · 전진 기록 · CI 소생 (2026-06-13)

새 전략 없음. 백테스트를 "믿을 수 있게" 만드는 검증 인프라 릴리스.
내부 버전 v23~v27 + CI 수정 2건 (`e03f3e0a` ~ `0d2b01b2`).

### v23 — 회귀 테스트 게이트 (`e03f3e0a`)

- **`tests/` 신설 (38개 테스트)**: 실데이터가 아닌 **고정 시드 합성 유니버스**에서
  실행 — 일일 데이터 갱신과 무관하게 코드 변경만 잡아낸다.
  - 회계 코어 단위 테스트: KRX 호가단위 라운딩(절대 위로 안 올림), FX 환산
    (`_fx`/`set_usdkrw`), asof 패스트패스 ≡ pandas 시맨틱, `_close_trade`/
    `_try_enter` KRW 손익, Kelly 사이징 경계.
  - **v22 FX 버그 회귀 테스트**: 가격·환율 상수인 US 포지션이 월간 리밸런스를
    거쳐도 NAV가 평탄해야 함 — 버그 재발 시 NAV 붕괴로 즉시 실패. zero-NAV
    가드 계약(−98%는 회계 버그 신호)도 고정.
  - 샹들리에 행동 테스트: ATR을 손계산할 수 있는 경로에서 "스탑 이탈 → 익일
    시가 체결" 검증.
  - **골든 스냅샷**: 대표 전략 3종(고정보유/샹들리에/HRP)의 지표·거래 로그를
    `tests/golden/strategies.json`과 비교. 의도된 변경은
    `UPDATE_GOLDEN=1 uv run pytest` 로 재생성 후 diff 확인하고 커밋.
- **`tests.yml` CI**: `scripts/**`/`tests/**`를 건드리는 모든 push/PR에서 실행
  (~30초, KRX/yfinance 불필요).
- **`pipeline_health.py`**: daily CI 마지막에 산출물 카운트(수집 PDF·전사·파싱·
  성과 행), 파싱 이슈 증가량(+15 임계), 신호 신선도(as_of ≤ 4일)를 직전 실행
  (`data/health.json`)과 비교 — 이상 시에만 Telegram 운영 알림.
- 신호 스냅샷 아카이빙은 v21부터 이미 구현돼 있었음을 확인
  (`signals/{YYYY-MM-DD}.json` append-only) — v25 채점기의 데이터 소스.

### v24 — 다중검정 보정 + 워크포워드 (`76aa6b5b`)

- **Deflated Sharpe Ratio** (Bailey & López de Prado 2014): N=26개 변형을 같은
  데이터에서 시도해 최고를 고르는 선택 편향을 정량화. SR0 = 무정보 N회 시도의
  기대 최대 샤프(시도 간 샤프 분산 기반), 왜도·첨도 보정 포함.
  - **정직성 공시**: 헤드라인 U 전략은 PSR 0.9998이지만 **DSR 0.87 < 0.95** —
    26개 중 골랐다는 사실을 감안하면 유의성 보류. /strategy 히어로에 그대로 게시.
- **워크포워드 일관성**: NAV를 달력 6개월 윈도로 잘라 윈도별 수익률·샤프·MDD·
  vs KOSPI 비교. 재적합 없음(파라미터 대부분 문헌 고정; D+/U Optuna 파라미터는
  IS 적합이므로 OOS 윈도가 진짜 검증 — 별도 집계).
- 연구 테이블에 DSR·WF OOS 컬럼(유의성 색상, 툴팁 상세), `strategies.json` API에
  `dsr`/`walkforward`/`walkforward_oos` 필드 추가.

### v25 — 전진 트랙 레코드 + 합의 팩터 (`9cd853f0`)

- **`/track` 페이지 + `build_forward_record.py` + `/api/v1/forward.json`**:
  커밋 시점에 박제된 일별 신호 스냅샷의 매수 신호를 이후 실현 시세로 채점.
  구조적으로 out-of-sample — 사후 수정 불가. 채점 규칙: 진입 = 신호일 익일
  시가, 로컬 통화 종가 수익률, 동일 티커 7일 내 중복 제외.
- **학회 합의 팩터** (통계 ⑤): 발간 직전 90일 내 같은 종목을 커버한 학회 수별
  성과 — 단독 738건 더블 도달률 34.0% vs **2개 학회 78건 43.6% (리프트 1.25×)**.
  합의 에피소드 명부 포함.
- **배거 스크리너 상시화**: `build_stats.py`가 daily CI에 편입 — v20 이후
  일회성으로 동결돼 있던 /stats 후보 테이블이 매일 갱신.

### v26 — 백테스트 모놀리스 분할 (`f0fb9da3`)

- 7,392줄 `backtest_momentum.py` → `scripts/backtest/` 패키지 7모듈 + 얇은 shim:
  `config`(경로·파라미터) / `fx`(USDKRW 상태) / `warehouse`(로더·지표·고속 조회) /
  `accounting`(진입·청산·틱·달력) / `metrics`(결과·DSR·워크포워드) /
  `strategies`(전체 run_* + Optuna) / `reporting`(CSV·요약).
- 순수 이동(pure move) — 골든 byte-identical + 전체 백테스트 재실행 deep-diff
  **IDENTICAL**(generated_at 제외)로 검증. 외부 호출부(spo_portfolio, 테스트,
  CI 명령) 변경 없음.
- 가변 전역 처리: FX 상태는 `backtest.fx`에 단일 거주(테스트는 live attribute를
  저장/복원), `FORCE_RETUNE`은 모듈 attribute로 설정.

### v27 — 내실 다지기 (4트랙 감사) (`e4ba1245`)

파이프라인/엔진/프런트엔드/보안 병렬 감사. 크리티컬 0건. 신규 기능 없이 수정만.

**버그 수정**
- `build_forward_record`: 채점 실패(가격 파일 부재)한 티커도 dedup 마킹되어
  이후 7일의 정상 신호를 침묵 삭제하던 결함 → 기록된 신호만 마킹.
- `collect_reports`: SHA256 중복제거 누락(smic/ewha/voera에는 있었음) —
  같은 PDF가 URL만 다르면 중복 저장되던 문제. manifest 기반 sha 인덱스 추가.
- `export_signals_api`: strategy-marks를 wipe-then-write → **write-then-prune**
  (중간에 죽어도 서빙 디렉터리가 비지 않음). OpenAPI base URL
  `smic-easy.vercel.app` → `verdict-archive.vercel.app` (layout.tsx와 통일,
  docs/API.md·README 동일 수정).
- /track 링크 텍스트·href 불일치, README·API.md의 "25개 전략"(실제 26개) 정정.

**엔진 경화 (출력 중립 — deep-diff IDENTICAL 재검증)**
- Optuna 캐시 키에 `OPTUNA_CODE_TAG` 추가 — 지표 로직 수정 시 스테일 튜닝
  캐시가 조용히 재생되는 구멍 차단 (S-weights에는 이미 있던 가드).
- 샹들리에 fold 샤프: 수치적 0 표준편차(1e-18)가 Inf 목적함수를 만드는 경로 차단.
- HRP 재귀 이분: NaN 클러스터 분산이 `<= 0` 가드를 통과하던 구멍 차단.

**죽은 코드 제거**
- `react-bits-lite.tsx`(임포터 0) 삭제, framer-motion·recharts 의존성 제거
  (recharts는 v22에서 UI 제거 후 의존성만 잔존).
- 대시보드 훅의 미소비 `kpis`/`chartPoints` 연산, `LEVERAGE_BORROW_RATE`
  고아 상수, HRP 미사용 지역변수, 무효한 `bt._USDKRW` 정리 라인.

**위생**
- `package.json`의 `"latest"` 8종 → 락파일 버전 핀 고정 (Python은 이미
  `uv sync --frozen`; JS가 보안 리뷰에서 지적된 구멍).
- `build_stats` base_rate 0 가드, `transcribe --shard` 입력 검증, 스테일
  docstring(--school 목록, 상장폐지 티커 출처) 정정.

**의도적으로 고치지 않은 것** (기록 차원)
- `rank_pct` min-rank 동점 처리: 리뷰어가 지적했으나 추적 결과 동점 0.0
  순위는 소비되지 않고 실수 수익률 동점은 사실상 발생하지 않음 — 변경 시
  O/Q 전략 결과만 의미 없이 변동.
- 수집기 4벌 중복 코드: 통합은 수집기 테스트가 먼저 필요한 큰 리팩터링 — 보류.
- 레코드별 manifest 저장(O(n²) I/O): 크래시 안전성을 위한 의도적 설계 — 유지.
- CORS 와일드카드: 공개 읽기 전용 API 설계 — 유지.
- L/M/E 계열 미사용 전략 함수: "시험했고 실패했다" 기록용 의도적 보존 — 유지.

### CI 소생 (`0d2b01b2`)

푸시 직후 발견: **refresh-daily는 역사상 2회 실행, 둘 다 45분 타임아웃 — 봇
커밋 0건.** 일일 자동 갱신 루프가 한 번도 작동한 적이 없었다. 독립 원인 2개:

1. **수집기 전수 재열거**: collect_yig가 매일 게시글 130개 전부, collect_star가
   목록 전 페이지 + 게시글 281개 전부를 2.5초 간격으로 재방문 (스텝 36분).
   → **증분 단락**: "manifest에 파일 AND 전사 markdown 존재"인 게시글은 요청
   생략 (PDF는 gitignore라 러너에 없음 — markdown까지 확인해야 전사 안 된
   게시글이 영구 누락되지 않는다). star는 목록 페이지 전체가 기수집분이면
   조기 종료. 측정: yig 0건, star 목록 1페이지. `--full` 플래그가 기존 전수
   순회를 복원하며 수동 full-sweep 워크플로에 명시 연결.
2. **커밋 스텝의 사산(死産) 버그**: `git add data/pdfs`는 처음부터 작동 불능 —
   `data/pdfs/`는 레포 첫 커밋부터 gitignore(추적 PDF 0개)이고, 전부 무시된
   pathspec에 대한 git add는 exit 1로 스텝을 죽인다. 양쪽 워크플로에서 제거.
   PDF는 설계상 로컬/일회성(재다운로드 가능, manifest에 URL 보존), 전사본만 커밋.

결과: **사상 첫 완주(30분 50초) + 사상 첫 봇 커밋**(`20fa4763`), 신호 as_of
2026-06-12 정상화, 타임아웃에 막혀 있던 신규 STAR 리포트 13건 수집·전사,
전진 기록 첫 9건 박제.

---

## v1.2.0 — 비교 랩 개편 · 회계 버그 수정 (2026-06-11, `ca8ffdd3`)

- S/V 패밀리 FX 회계 버그 수정 (보유 US 포지션 무환율 평가 → MDD −100% 유령의
  근본 원인). zero-NAV 가드 추가.
- 판정 칩을 실행 시점 수치에서 자동 생성 (하드코딩 제거).
- 비교 랩: 전 전략 26개 온/오프 토글, lightweight-charts v5 멀티 오버레이.
- 헤드라인 타이브레이크(IS 샤프 → OOS 샤프 → 부의 비율) 도입 — SOTA는
  U 샹들리에+과열 스케일아웃.

## v1.1.0 — 시그널 API · 통계 · Docker (2026-06-11, `80985561`)

- 일일 트레이딩 시그널 정적 JSON API (+ OpenAPI 스펙), 크로스 플랫폼 Docker.
- KRW 환산(USDKRW), 호가단위 라운딩 스탑, 본문 읽기(전사 마크다운 뷰어).
- /stats "배거의 관상" — 발간 시점 공통 요인 통계.
- 25x 빠른 백테스트(가격 창고 캐시·벡터화), Telegram 일일 다이제스트,
  종목 차트 SOTA 거래 마크, Verdict Daily 1면.

## v1.0.0 — 6개교 이중 판결 + 전략 랩 (2026-06-11, `7dd005d7`)

- 6개 대학 투자학회 리포트 1,569건 수집·전사·파싱, point-in-time 검증 아카이브.
- 이중 판결(현재/전성기), 증거의 서가, 전략 랩 초기 구축.
- 보안: KRX 자격증명 히스토리 세척 (상세는 [OPS.md](OPS.md)).
