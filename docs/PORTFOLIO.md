# 모델 포트폴리오와 저녁 알림

자금을 실제처럼 넣어 가며 주문을 미리 정하는 모의 계좌(`funded-w50-v2`)는 별도다: [FUNDED-ACCOUNT.md](FUNDED-ACCOUNT.md).

## 저녁 알림

평일 `refresh-daily`가 끝나면 `funded-orders`가 `uv run va orders`로 하루 한 번 보낸다(19시 10분쯤, 두 시장의 시가 전). 그림 두 장이다.

1. **매수 후보**: `ideas.json`의 목록을 목록별 1,000만원 기준으로 보낸다. 새로 판단한 날에는 팔 종목과 살 종목을 맨 위에 적는다.
2. **오늘의 주문**: 모의 계좌의 한국과 미국 다음 시가 주문, 보유 종목과 손절가. 한 시장의 계획이 없으면 "주문 보류"라고 적는다.

매수 후보는 그날 종가로 만든 것만 그날 저녁에 보낸다. 새 판단은 놓치면 다음 국내 개장 전까지 다시 보낸다.
새 종가가 없는 날에는 보낼 것이 없어 조용하다. 주문 계획이 개정되면 그 시장만 다시 보낸다.
보낸 것은 영수증(수신자와 계획의 해시, Actions 캐시)에 남겨 두 번 보내지 않는다. 캐시가 지워지거나 전송 도중 끊기면 같은 알림이 다시 갈 수 있다.

보내지 않고 미리 보려면 `uv run va orders --dry-run`, 지난날을 보려면 `--now 2026-12-23T19:10`을 붙인다.

## 모델 포트폴리오

`/portfolio`의 모델 포트폴리오와 봇의 `/holdings`, `/trades`는 대표 전략의 **백테스트 보유 상태**다. 시작 자금 1억원으로 소수점 주식까지 사는
모델이며 실계좌나 모의 계좌의 잔고가 아니다.

- 백테스트가 끝날 때 `verdict/portfolio/book.py`가 엔진의 주식 수, 비용, 환율, 대기자금을 그대로 옮겨 `portfolio/sota.json`을 쓴다.
  체결마다 현금 흐름과 실현 손익, 마지막 보유 수량이 맞는지 맞춰 보고, 어긋나면 어제 파일을 두고 화면에 갱신되지 않았다고 적는다.
- **매수 대기와 "자금 없음"**: 엔진은 종목당 5%씩 사고, 남은 돈이 그 절반이 안 되면 사지 않는다. 신호가 나왔지만 살 돈이 없는 종목은
  화면과 봇, 저녁 알림에 "자금 없음"으로 적는다. 판단은 엔진과 같은 함수 하나로 한다(`backtest/parking.py`의 `purchase`).
- 웹과 봇은 `verdict/site/export.py`가 옮긴 `apps/web/data/strategy.json`의 `portfolio`를 읽는다. 끝난 매매 전부는 `public/data/trades.json`에 있다.

## 알림 설정

GitHub 저장소 Settings → Secrets and variables → Actions에 `TELEGRAM_BOT_TOKEN`(BotFather에서 받은 봇 토큰)과 `TELEGRAM_CHAT_ID`(받을 채팅)를 등록한다.
받을 사람이 먼저 봇과 대화를 시작해야 한다. 값은 소스, 로그, 채팅에 남기지 않는다. 등록한 뒤 `funded-orders`를 `dry_run`을 끄고 한 번 실행해 확인한다.
명령과 공유 방의 권한은 [TELEGRAM-COMMANDS.md](TELEGRAM-COMMANDS.md)에 있다.
