# 운영 가이드 (OPS)

구조와 데이터 흐름은 [ARCHITECTURE.md](ARCHITECTURE.md), 알려진 결함과 미해결 항목은 [AUDIT-2026-12.md](AUDIT-2026-12.md)에 있다.

## 워크플로

| 워크플로 | 트리거 | 하는 일 |
|---|---|---|
| `refresh-daily` | Vercel Cron(평일 09:30 UTC = 18:30 KST), GitHub cron(같은 시각, 예비), 수동, Telegram `/refresh` | 수집 → 전사 → 파싱·시세·채점 → 백테스트 → 신호 스냅샷 → 통계 → `export_web` → 헬스 체크 → 빌드 → 봇 커밋 |
| `funded-orders` | `refresh-daily` 성공 후(`workflow_run`), 수동 | 저녁 알림: 모의 계좌의 다음 시가 주문과 보유, 매수 후보를 Telegram으로 전송 |
| `stop-watch` | Vercel Cron(평일 05:00 UTC = 14시대 KST), 수동 | 모의 계좌의 국내 보유 종목이 손절가 아래면 Telegram으로 알림. 없으면 보내지 않는다 |
| `tests` | main push, PR | pytest, `npm test`, lint, typecheck, build |
| `telegram-webhook-setup` | 수동 | Vercel 환경변수와 Telegram webhook 등록 |

- **정시 실행은 Vercel Cron이 맡는다.** `apps/web/vercel.json`이 평일 09:30 UTC에 `/api/cron/refresh`를 호출하고, 이 라우트가 `refresh-daily`를 dispatch한다(이미 실행 중이면 건너뜀). GitHub의 예약 실행은 지연이 2026-08 0.6시간에서 2026-12 14시간(중앙값)까지 늘어 예비로만 둔다. 예비 실행은 보통 다음 날 오전 KST에 돌아 미국 종가를 반영한다.
- Vercel Cron이 동작하려면 Vercel 프로덕션 환경에 `CRON_SECRET`이 있어야 한다. `telegram-webhook-setup` 워크플로가 Telegram용 변수와 함께 생성해 넣는다. 없으면 라우트는 503을 돌려주고 아무것도 실행하지 않는다. Hobby 플랜에서는 지정한 시각이 아니라 그 시(09:00~09:59 UTC) 안의 임의 시점에 호출된다.
- 모든 잡은 `ubuntu-24.04`에 고정한다. `ubuntu-latest`가 26.04로 바뀌면서 Playwright가 깨져 2026-11-17부터 4주간 갱신이 멈춘 적이 있다.
- 봇 커밋은 `GITHUB_TOKEN`으로 올라가 `tests.yml`을 트리거하지 않는다. 게시 전 검증은 `refresh-daily` 안의 헬스 체크와 `npm run build`가 맡는다.

### 수동 실행

```bash
gh workflow run refresh-daily.yml                 # 증분
gh workflow run refresh-daily.yml -f full=true    # 전체 스윕: 모든 소스 페이지 재순회 (수집기 복구·누락 의심 시)
gh run list --workflow refresh-daily.yml --limit 5
```

### Secrets

| Secret | 용도 |
|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | 헬스 경고, 실패 알림, 포트폴리오·주문 계획 전송 |
| `TELEGRAM_ALLOWED_CHAT_IDS`, `TELEGRAM_ALLOWED_USER_ID` | Telegram 봇 명령 허용 대상 |
| `NAVER_STOCK_TOKEN` | `refresh-daily`가 비공개 naver-stock 릴리스를 읽음 (fine-grained, 그 저장소 Contents 읽기 전용). 없으면 시장·실험 페이지가 이전 값으로 남는다 |
| `TELEGRAM_ACTIONS_TOKEN` | Telegram 명령으로 `refresh-daily`를 dispatch |
| `VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` | `telegram-webhook-setup` (Vercel 환경변수 `CRON_SECRET` 등 설정, 재배포) |

Repository variables는 쓰지 않는다.

## 게시 전 관문

실행을 실패시키는 것은 다음뿐이다.

1. 파이프라인 스크립트의 예외(잘못된 생성물은 쓰지 않는다).
2. `pipeline_health.py`의 차단 항목: 산출물 JSON 유효성과 형상, PDF·전사·파싱·성과 행 수의 **감소**, 완료 거래일 2세션 초과 누락.
3. `npm run build`: `apps/web/data`의 페이지 모델을 zod로 검증한다. 빌드 없이 확인하려면 `npm run check:data`.

다음은 Telegram 경고만 보내고 게시는 진행한다: 수집기 실패, 파싱 이슈 +15행 이상, 전략 수 변동. 이 셋은 "마지막으로 게시된 기준선"과 비교하므로, 차단하면 누군가 손으로 커밋할 때까지 매일 같은 이유로 실패한다.

```bash
uv run python scripts/pipeline_health.py --dry-run   # 전송·기준선 변경 없는 진단. 차단 항목이 있으면 nonzero
```

## 시세 레이크와 캐시

- `data/silver/prices/`, `data/bronze/prices/`, `data/gold/_cache/`는 git에 없고 **Actions 캐시에만** 있다. 캐시는 7일간 접근이 없으면 지워진다. 2026-11 장애 때 실제로 지워져 bronze 원본 조회 이력을 잃었다.
- 그래서 캐시 복원이 `refresh-daily`의 첫 스텝이다. 실패하는 실행도 캐시를 건드려 축출을 막는다.
- `cache/marcap/marcap-{연도}.parquet`(2026-12-11까지)과 그 뒤를 잇는 `recent.csv`는 원본 저장소가 삭제됐거나 소급 수정돼 **그대로 다시 받을 수 없다**. 비공개 저장소 `ChoiInYeol/marcap-backup`의 릴리스에 백업이 있다(`recent.csv`는 2026-12-16 시점). 복원: `gh release download marcap-2026-12-11 -R ChoiInYeol/marcap-backup -D cache/marcap --clobber`. KRX 데이터라 공개하지 않는다.
- 과거 지수 구성종목과 지수 값(`cache/naver/index.sqlite`)은 비공개 `naver-stock`의 릴리스 `index`가 정본이고 `naver_data.py`가 받는다. KRX 원문도 그 릴리스에 함께 있다.
- `cache/naver/history.parquet`는 `history.sqlite`에서 만드는 읽기용 사본이다. 지워도 다음에 다시 만든다.
- 캐시가 없으면 (marcap 파일을 복원한 뒤) 약 800종목을 처음부터 다시 받는다(약 20분). 결과는 같아야 한다. 증분 조회는 마지막 캐시 봉을 함께 다시 받아, 분할·배당으로 수정주가 기준이 바뀌었으면 그 종목 전체를 다시 받는다.
- 발간일과 첫 시세가 14일 넘게 벌어진 리포트는 채점하지 않는다.
- Yahoo는 짧은 시간에 많이 요청하면 막는다(약 2,000건에서 확인). 국내 배치가 약 700건이라 지수와 벤치마크를 먼저 받는다. 국내 종목의 5% 넘게 빠지면 1분, 3분 뒤 다시 받고, 그래도 안 되면 저장된 시세를 유지하며 헬스가 경고한다.

## 장애 대응

| 증상 | 확인 | 조치 |
|---|---|---|
| 페이지의 기준일이 며칠째 그대로 | `gh run list --workflow refresh-daily.yml` | 실패 스텝 로그 확인 후 원인 수정, 수동 실행 |
| Telegram "갱신 실패" 알림 | 알림의 `실패 단계` | 그 스텝 로그를 보고 원인 수정, 수동 실행 |
| 데이터 점검 "한국 시세 N거래일 지연" | 시세 배치 로그의 `KR prices:`와 `::warning::` | Yahoo 요청 제한이면 나중에 재실행. `KRX listing … unavailable`이 이어지면 `fdr_krx_data_cache` 저장소가 살아 있는지 확인 |
| 시세 배치가 `marcap-…parquet is missing`으로 실패 | Actions 캐시 삭제 | 개발 PC에 백업을 복원하고 캐시를 다시 채운다(위 참고) |
| 헬스 "지수 추세 판단일이 지났는데 시장 자료 미갱신" | `NAVER_STOCK_TOKEN` 등록 여부, `Market data from naver-stock` 로그 | 개발 PC에서 `va naver --publish` 뒤 `va refresh --from ideas --to export`를 돌리고 커밋 |
| `Rebuild strategy research and accounts` 실패 | 로그 마지막 Traceback | `sota_portfolio`·`funded_account` 불변식 위반이면 계좌 장부 문제(AUDIT OPS-4) |
| 헬스 "… 감소" | `data/gold/ops/health.json`과 비교 | 의도된 감소(중복 제거 등)면 `health.json`을 새 값으로 커밋 |
| 수집기 경고가 며칠째 | 해당 학회 사이트 | 수집기 수정 후 `full=true`로 1회 실행 |

## Vercel

| 항목 | 값 |
|---|---|
| 프로젝트 | `verdict-archive` |
| 프로덕션 | https://verdict-archive.vercel.app |
| Root Directory | `apps/web` (모노레포. 설치는 저장소 루트의 npm workspaces) |
| 트리거 | `main` push마다. 단 마지막 배포 이후 `apps/web`·`packages`·루트 패키지 파일이 그대로면 `vercel.json`의 `ignoreCommand`가 빌드를 건너뛴다(문서·파이프라인만 바뀐 커밋). 비교 기준을 못 찾으면 빌드한다 |
| 일일 갱신 배포 | `refresh-daily`가 CI에서 `vercel build`로 만든 결과를 `vercel deploy --prebuilt --prod`로 올리고 `prune_deployments.py`로 이전 배포를 지운다. 그 커밋은 메시지 끝에 `[prebuilt]`가 붙어 Vercel이 다시 빌드하지 않는다. CLI 빌드나 배포가 실패했거나 실행 중에 `main`이 움직였으면 표시를 붙이지 않아 Vercel이 평소대로 빌드한다 |

메뉴의 페이지와 학회 상세 6개는 빌드 때 정적으로 만든다. 리포트 목록(`/data/reports.json`)과 종목 순위(`/data/stocks.json`)는 `public/`의 정적 파일로 나가고 리포트 벽은 브라우저가 그린다.

배포 저장 용량(Deployment Storage)은 프로젝트에 남아 있는 배포의 빌드 산출물을 날마다 재서 누적한다. 지운 배포도 이미 잰 날의 기록은 그대로다. `prune-deployments`가 라이브 배포 하나만 남기므로 배포 한 개(정적 산출물 약 9MB)만 쌓인다. 요청 핸들러는 `/api/cron/[job]`과 `/api/telegram/webhook` 두 개뿐이다. 공개 REST API(`/api/v1`, `/api/v2`)는 2026-12 재구축 때 없앴다.

## 보안 이력

2026-06-11 이전 public 히스토리에 `.env`(KRX 계정)가 노출됐다. 비밀번호를 교체하고 `git filter-repo`로 전 히스토리에서 제거해 강제 푸시했다. 그때 모든 커밋 SHA가 바뀌었다.

## 릴리스

브랜치는 `main` 하나만 둔다. 릴리스는 2026-12-13 재구축본 `v2.0.0`부터이며 이전 태그·릴리스는 삭제했다. 새 릴리스는 `gh release create vX.Y.Z --target <sha> --latest`.
