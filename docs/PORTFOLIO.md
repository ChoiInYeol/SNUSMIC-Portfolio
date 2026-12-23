# 전략 모의 포트폴리오와 텔레그램

> 초기 5천만원·체증식 월 납입·정수 주식·익일 시가 주문 계획 계정(`funded-w50-v2`)은 별도 계정이다.
> [FUNDED-ACCOUNT.md](FUNDED-ACCOUNT.md) 참조. 1억원 전진 모의 계좌(`execution-v2`)는 2026-12-22에 삭제했다.

## 저녁 알림

평일 `refresh-daily`가 끝나면 `funded-orders`가 `scripts/send_telegram_orders.py`로 하루 한 번 보낸다(19시 10분쯤, 두 시장의 시가 전).

1. **매수 후보**: `ideas.json`의 목록을 목록별 1,000만원 기준으로. 새로 판단한 날에는 팔 종목과 살 종목을 맨 위에 적는다.
2. **오늘의 주문**: 모의 계좌의 한국과 미국 다음 시가 주문, 보유 종목과 손절가. 한 시장의 계획이 없으면 "주문 보류"라고 적는다.
   매수 후보는 그날 종가로 만든 것만 그날 저녁에 보낸다. 새 판단은 놓치면 다음 국내 개장 전까지 다시 보낸다.

새 종가가 없는 날에는 보낼 것이 없어 조용하다. 주문 계획이 개정되면 그 시장만 다시 보낸다.

## 모델 포트폴리오

`/portfolio`의 모델 포트폴리오와 봇의 `/holdings`, `/trades`는 대표 전략의 **백테스트 보유 상태**다. 시작자금 1억원의 소수 주식 모델이며
실계좌나 모의 계좌의 잔고가 아니다.

Python writer `sota_portfolio.py`가 `lake.GOLD_SOTA_PORTFOLIO`(Gold `portfolio/sota.json`, 스키마 2.0)를 만든다.
매 백테스트에서 선정된 결과의 원시 `shares`·비용·환율·파킹 잔액을 직접 사용한다. 파일의 `source_sha256`은
공표 백테스트 전체의 canonical JSON 해시다. 발행·발송 전에 종목 평가액/손익/비중 합계와 원본 해시를 검증하며
다른 실행의 파일로 바뀌면 실패한다. 정합성 오류를 기존 현금 메시지로 대체하지 않는다.

```powershell
uv run python scripts/sota_portfolio.py --check
```

기존 공표 결과에서 최초 생성할 때는 `uv run python scripts/sota_portfolio.py`를 쓴다. 네트워크·재최적화 없이
캐시 입력으로 parking 계열 SOTA만 재생하고 공표 지표와 일치할 때만 쓴다. 이후 모든 헤드라인은
`backtest_momentum.py`의 원시 결과 훅에서 생성한다.

`fills`는 원시 엔진의 모든 실제 매수/매도 체결이며, 작성기가 체결별 현금흐름, 실현손익, 최종 보유 수량을 대사한다.
`export_web.py`가 보유·매수 후보·최근 60건 체결을 `apps/web/data/strategy.json`의 `portfolio`로 옮기고,
웹과 Telegram 봇(`apps/web/lib/telegram/ledger.ts`)이 같은 값을 쓴다.

## 알림 설정

텔레그램 조회·갱신 명령과 공유 방 권한은 [TELEGRAM-COMMANDS.md](TELEGRAM-COMMANDS.md) 참조.
공유 방 참여자는 조회 전용이며 `/refresh`는 관리자만 실행한다.

GitHub 저장소 **Settings → Secrets and variables → Actions**에 다음 Secrets를 등록한다.

- `TELEGRAM_BOT_TOKEN`: BotFather에서 받은 봇 토큰.
- `TELEGRAM_CHAT_ID`: 수신 채팅 ID. 사용자가 먼저 봇과 대화를 시작해야 한다.

비밀값은 소스·브라우저 환경 변수·채팅에 넣지 않는다. 구현 당시 로컬·GitHub 모두 미설정이었다.
등록 이후 `funded-orders`를 수동 실행해(`dry_run` 끄기) 수신을 확인한다.

```powershell
uv run python scripts/send_telegram_orders.py --dry-run
```

전송 성공 후 수신자와 주문 계획(또는 후보 목록 날짜)의 해시를 영수증에 저장한다. 워크플로는 이 파일을 Actions cache에 보관한다.
비밀값·원래 채팅 ID는 영수증에 쓰지 않는다. API 오류·미설정은 실패 처리하며 토큰 포함 URL은 로그에 쓰지 않는다.
캐시 삭제, 일부 메시지 전송 뒤 실패, 서버 수신 후 연결 단절의 경우 완전한 exactly-once 보장은 없다.
API 사용: [Telegram sendMessage](https://core.telegram.org/bots/api#sendmessage).
