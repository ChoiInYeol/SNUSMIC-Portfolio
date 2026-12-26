# 운영 가이드

구조와 하루의 흐름은 [ARCHITECTURE.md](ARCHITECTURE.md)에 있다. 여기에는 돌리고 고치는 방법만 적는다.

## 자동 실행

| 워크플로 | 시작 | 하는 일 |
|---|---|---|
| `refresh-daily` | Vercel Schedules 평일 18:30 KST, GitHub 예약(예비), 수동, 텔레그램 `/refresh` | 수집, 시세, 채점, 두 전략의 판단과 기록, 상태 검사, 빌드, 커밋, 배포 |
| `evening-message` | `refresh-daily`가 성공한 뒤, 수동 | 두 전략의 저녁 알림([STRATEGY.md](STRATEGY.md#저녁-알림)) |
| `refresh-market` | Vercel Schedules 매일 21시~2시와 6시(KST), 수동 | naver-stock의 새 적재를 확인하고, 있으면 시장 자료만 다시 계산해 배포 |
| `tests` | `main` push, PR | `uv run va check`와 같은 검사: pytest, 웹 테스트, ruff와 ESLint, 타입, 빌드 |
| `telegram-webhook-setup` | 수동. 봇의 명령을 바꾼 뒤에도 | 봇 주소, 명령 메뉴, Vercel 환경변수 등록 |
| `prune-deployments` | Vercel 배포 성공, 수동 | 라이브 배포 하나만 남김 |

- 예약은 `apps/web/vercel.json`의 `schedules`에 있다. 시각은 서울 기준이고 무료 요금제라 최대 15분 늦게 시작한다. 라우트 `/api/cron/[job]`이 워크플로를 시작하고,
  이미 도는 중이면 건너뛴다. 확인과 수동 실행: `npx vercel schedules list`, `npx vercel schedules invoke market`.
- 라우트는 Vercel 환경변수 `CRON_SECRET`이 있어야 동작한다. 없으면 503을 돌려주고 아무것도 시작하지 않는다. `telegram-webhook-setup`이 만들어 넣는다.
- GitHub 자체 예약은 몇 시간씩 늦어(2026-12 중앙값 14시간) 예비로만 둔다. 최근 18시간 안에 실행이 있었으면 건너뛴다.
- 러너는 `ubuntu-24.04`에 고정한다. `ubuntu-latest`가 바뀌면서 2026-11에 4주간 멈춘 적이 있다.
- 봇의 커밋은 `tests`를 시작하지 않는다. 게시 전 검증은 갱신 작업 안에서 한다.
- 반복되는 단계는 `.github/actions/setup`(파이썬, Node, 패키지)과 `.github/actions/publish`(빌드, 커밋, 배포)에 한 번만 적는다.

```bash
gh workflow run refresh-daily.yml                 # 새 글만
gh workflow run refresh-daily.yml -f full=true    # 모든 목록을 다시 훑음 (수집기를 고친 뒤, 누락이 의심될 때)
gh workflow run refresh-market.yml
gh run list --limit 10
```

### Secrets

| Secret | 용도 |
|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | 상태 경고, 실패 알림, 저녁 알림 |
| `TELEGRAM_ALLOWED_CHAT_IDS`, `TELEGRAM_ALLOWED_USER_ID` | 봇 명령을 받을 대상 |
| `TELEGRAM_ACTIONS_TOKEN` | 예약 라우트와 봇이 워크플로를 시작할 때 쓴다. 이 저장소의 Actions 쓰기 권한만 |
| `NAVER_STOCK_TOKEN` | 비공개 naver-stock 릴리스를 읽는다. 그 저장소의 Contents 읽기 권한만. 만료되면 시장 화면이 옛 값으로 남고 전략은 새로 판단하지 못한다. 상태 검사가 알린다 |
| `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` | CI에서 빌드하고 배포한다 |

## 게시를 막는 것

1. 파이프라인의 예외. 잘못된 파일은 쓰지 않는다.
2. 상태 검사의 차단 항목: 파일 형식 오류, PDF·전사·파싱·성과 행 수의 **감소**, 2거래일이 넘은 시세.
3. 화면 자료의 형식(zod). export 직후와 빌드에서 본다. 따로 확인하려면 `npm run check:data`.

텔레그램으로 알리기만 하는 것: 시세가 하루라도 늦음, 시장 자료나 업종 ETF 순위가 2거래일 이상 늦음(naver-stock은 이 검사 뒤에 적재하므로 하루는 늘 늦다), 수집 실패,
파싱 이슈 15행 이상 증가, 전략 종목의 시세 누락, 리밸런싱일이 지났는데 리밸런싱하지 못함.

```bash
uv run va health --dry-run     # 보내지 않고 기준선도 바꾸지 않는 진단
```

## 시세와 캐시

- `data/silver/prices`, `data/bronze/prices`, `data/gold/_cache`, `cache/marcap`은 git에 없고 **Actions 캐시에만** 있다. 7일 동안 아무도 읽지 않으면 지워지므로
  저녁과 밤의 갱신 작업은 캐시부터 복원한다. 캐시 키의 `path` 목록은 순서까지 키의 일부다. 바꾸면 기존 캐시를 찾지 못한다.
- `cache/marcap/`(2026-12-11까지의 연도별 파일과 그 뒤를 잇는 `recent.csv`)은 **다시 받을 수 없다**. 비공개 저장소에 백업이 있다.
  `gh release download marcap-2026-12-11 -R ChoiInYeol/marcap-backup -D cache/marcap --clobber`. KRX 자료라 공개하지 않는다.
- 지수 구성종목과 지수 값(`cache/naver/index.sqlite`)은 비공개 `naver-stock`의 릴리스 `index`가 정본이다.
- `cache/naver/history.parquet`는 `history.sqlite`에서 만든 사본이다. 지워도 된다.
- 캐시가 모두 없으면 약 1,000종목을 처음부터 받는다(약 20분). 결과는 같아야 한다.
- Yahoo는 2026-12-23부터 마지막으로 끝난 거래일이나 그 전날의 일봉을 비워 두곤 한다. 그날은 시간봉으로 만들어 쓰고(`verdict/prices/yahoo.py`),
  공식 일봉이 나오면 바꾼다. 종가는 Yahoo가 따로 알려 주는 공식 종가이고, 거래량은 마감 동시호가가 빠져 실제보다 적다. 배치 로그에 몇 종목을 그렇게 만들었는지 나온다.
  지수에서는 며칠 전 종가를 전일 종가로 알려 준 적이 있다. 그래서 이미 저장한 날은 다시 만들지 않고, 처음 만드는 날에 그런 값이 오면 마지막 체결가를 쓴다.
- 시간봉 요청이 거절되면 20초와 90초 뒤 다시 묻는다. 끝내 못 받은 종목은 그날을 비워 둔다. 직전 종가를 그날 가격으로 쓰지 않는다. 다음 실행이 종목마다
  마지막으로 가진 날부터 채우고, 전략의 종목이면 상태 경고에 이름이 나온다. 국내 거래정지는 KRX 목록의 거래량이 0일 때만 인정한다.
- Yahoo는 짧은 시간의 많은 요청을 막는다(약 2,000건에서 확인). 저녁마다 묻는 것은 국내 약 800종목과 미국 약 270종목이고, 마지막 일봉이 비어 있으면 한 번씩 더 묻는다.
  그래서 미국 지수의 구성 종목은 강한 종목만 받는다([STRATEGY.md](STRATEGY.md#자료가-모자란-날)). 지수를 먼저 받고, 국내 종목이 5% 넘게 빠지면 1분과 3분 뒤 다시 받는다. 그래도 안 되면 저장된
  시세를 유지하고 알린다. 국내는 상장 종목의 95%에 값이 있는 날만 쓴다. 일부만 섞지 않는다.

## 장애 대응

| 증상 | 확인 | 조치 |
|---|---|---|
| 기준일이 며칠째 그대로 | `gh run list --workflow refresh-daily.yml` | 실패한 단계의 로그를 보고 고친 뒤 수동 실행 |
| 텔레그램 "갱신 실패" | 알림의 `실패 단계` | 위와 같다 |
| "한국(미국) 시세 N거래일 지연" | 시세 배치 로그의 `KR prices:`, `US prices:`, `Yahoo left …`와 `::warning::` | Yahoo 제한이면 나중에 다시. `KRX listing … unavailable`이 이어지면 `fdr_krx_data_cache` 저장소가 살아 있는지 확인 |
| "전략 종목의 시세 누락" | 시세 배치 로그의 `Yahoo refused …` | `refresh-daily`를 다시 실행하면 빠진 종목만 채운다. 며칠 이어지면 그 종목이 거래정지인지 확인 |
| "리밸런싱일이 지났는데 아직 리밸런싱하지 않음" | 알림이 전략의 이름과 리밸런싱일을 적는다. 갱신 로그의 `nothing is decided …`에 무엇이 모자란지 있다 | 토큰이 만료됐으면 새로 등록. naver-stock이 늦었거나 Yahoo가 막았으면 나중에 `refresh-daily`를 다시 실행. 두어도 다음 저녁에 다시 판단하고, 그때도 원래 리밸런싱일의 종가를 쓴다([STRATEGY.md](STRATEGY.md#자료가-모자란-날)) |
| "RS와 업종 자료 N거래일 지연" | 갱신 로그의 `[market]` 줄, naver-stock의 `daily` 실행 | 토큰이 만료됐으면 새로 등록. 적재가 실패했으면 naver-stock에서 다시 실행 |
| "업종 ETF 순위 N거래일 지연" | 시세 배치 로그의 `sector fund` 줄 | Yahoo 제한이면 다음 저녁에 풀린다. 이름이 바뀌거나 상장폐지된 ETF가 여럿이면 `catalog.py`의 `SECTOR_FUNDS`를 고친다 |
| `marcap-…parquet is missing` | Actions 캐시가 지워짐 | 개발 PC에 백업을 복원하고 캐시를 다시 채운다 |
| "… 감소" | `data/gold/ops/health.json`과 비교 | 중복 제거처럼 의도한 감소면 새 값으로 커밋 |
| 수집기 경고가 며칠째 | 그 학회 사이트 | 수집기를 고치고 `full=true`로 한 번 실행 |
| 화면에 현재가가 안 뜸 | `/api/quotes?of=KOSPI` | Yahoo가 막은 것이다. 게시된 종가는 그대로 보인다. 계속되면 `vercel.json`의 `regions`를 바꿔 본다 |

## Vercel

| 항목 | 값 |
|---|---|
| 프로젝트 | `verdict-archive`, 루트 디렉터리 `apps/web` |
| 배포 | `main` push마다. `apps/web`, `packages`, 루트 패키지 파일이 그대로면 `ignoreCommand`가 건너뛴다 |
| 데이터 갱신 | CI가 `vercel build`로 만들고, 자료를 `main`에 먼저 올린 뒤 그 결과를 배포한다. 커밋의 `[prebuilt]`는 Vercel이 다시 빌드하지 않게 하는 표시다. 그사이 `main`이 움직였으면 표시 없이 올리고, 배포에 실패하면 빈 커밋을 올려 Vercel이 빌드한다. 올리다 충돌하면 배포하지 않고 실패로 끝난다 |
| 함수 | `/stocks/[ticker]`의 종목별 부분, `/api/quotes`, `/api/prices/[ticker]`, `/api/cron/[job]`, `/api/telegram/webhook`. 지역은 서울(`icn1`) |
| 한도(무료) | 한 달 함수 호출 100만, CPU 4시간, 전송 100GB. 넘으면 사이트가 멈춘다. 시세 응답은 CDN이 나눠 주고(장중 현재가 30초, 차트 2분), 함수도 한 종목을 20초에 한 번만 Yahoo에 묻는다. 배포 하나만 남겨 저장 용량을 줄인다. 누가 시세 주소를 일부러 많이 부르면 호출 한도는 줄어든다. 그런 일이 생기면 Vercel 방화벽에 횟수 제한을 건다 |

## 프로젝트를 보관할 때

순서대로 한다. 사이트는 마지막 자료로 계속 열리고, 현재가와 종목 차트도 Yahoo가 막지 않는 동안 나온다.

1. 저녁 갱신이 성공한 날에 멈춘다. 그날의 자료가 마지막 기록이 된다. 텔레그램의 명령 메뉴가 예전 것이면 `telegram-webhook-setup`을 먼저 한 번 돌린다. 저장소를 잠근 뒤에는 돌릴 수 없다.
2. 예약을 끈다. `npx vercel link`로 폴더를 `verdict-archive`에 연결한 뒤 `npx vercel schedules disable refresh`, `npx vercel schedules disable market`.
3. 워크플로를 끈다: `gh workflow disable`에 `refresh-daily.yml`, `refresh-market.yml`, `evening-message.yml`, `prune-deployments.yml`, `telegram-webhook-setup.yml`.
4. 저장소를 읽기 전용으로 바꾼다: `gh repo archive ChoiInYeol/verdict-archive`. 다시 열려면 `gh repo unarchive`.
5. 쓰지 않는 토큰을 없앤다: `TELEGRAM_ACTIONS_TOKEN`, `NAVER_STOCK_TOKEN`, `VERCEL_TOKEN`. 봇의 웹훅과 `TELEGRAM_BOT_TOKEN`은 두어도 된다.

- 화면과 봇은 일주일이 지나면 스스로 할 일과 수량을 내리고 마지막 기록이라고 적는다. 따로 고칠 것이 없다.
- 멈추는 것은 새 리포트 수집, 채점, 전략의 판단과 공개 뒤의 기록, 저녁 알림이다. 공개 뒤의 기록은 며칠치뿐이라 전략의 증거로는 모자란다.
- Actions 캐시의 시세는 7일 뒤 지워진다. 다시 시작하려면 `marcap` 백업을 복원하고 `uv run va refresh`로 처음부터 받는다(약 20분).
- naver-stock은 이 저장소의 `reports.json`을 계속 읽을 수 있지만 목록은 더 늘지 않는다.

## 이력

- 2026-06-11: 공개 기록에 `.env`가 노출돼 비밀번호를 바꾸고 모든 커밋에서 지웠다.
- 2026-12-23: 종목별 일별 시세 파일을 모든 커밋에서 지웠다. 두 번 모두 커밋 번호가 전부 바뀌었다.
- 브랜치는 `main` 하나다. 릴리스는 `v2.0.0`부터이고 `gh release create vX.Y.Z --target <sha> --latest`로 만든다.
