# 텔레그램 봇

봇은 사이트와 같은 자료로 답한다. 명령은 `POST /api/telegram/webhook`이 받는다. `/refresh`만 GitHub Actions의 `refresh-daily`를 시작한다.

## 명령과 권한

초대받은 참여자는 조회만, 갱신은 관리자만 할 수 있다.

| 보내는 말 | 답 | 참여자 |
|---|---|---|
| `3000만`, `/buy 3000만` | 전략이 보유한 종목과 그 금액으로 살 수량. 그림 한 장 | 명령만 |
| `삼성전자`, `/stock 삼성전자` | 그 종목의 수익률, RS, 학회 리포트. 전략이 보유한 종목이면 수량도 | 명령만 |
| `/help` | 쓸 수 있는 명령 | 허용 |
| `/refresh` | 시세와 리포트를 새로 받아 사이트에 올린다. 매일 저녁에 하는 갱신과 같다 | 차단 |
| `/chatid` | 새 공유 방의 ID | 차단 |

- 금액은 `3000만`, `3천만원`, `1억 5천`, `30,000,000`처럼 쓴다. `3000`은 3,000만원이고, 없으면 1억원으로 센다. 금액은 저장하지 않는다. 개인 대화의 버튼 글자에만 남는다.
- 명령 없이 보낸 글은 개인 대화에서만 읽는다. 단체방에서는 `/buy@봇이름`처럼 보낸다.
- 예전 명령과 버튼(`/holdings`, `/trades`, `/follow` 등)은 `/buy`로 답한다(`lib/telegram/orders.ts`의 `BUTTONS`, `MERGED`).
- 주수는 마지막 종가 기준의 정수 주식이고 매수 비용 0.3%를 뺀다. 계산은 `apps/web/lib/sizing.ts` 하나이며 사이트와 같다.
- 끝에 `텍스트`를 붙이면 글로 답한다. 그림을 그리지 못할 때도 같은 내용을 글로 보낸다.
- 새 자료가 늦으면 그렇다고 적는다. 사이트가 갱신을 완전히 멈춘 뒤에는 수량을 답하지 않는다.

## 연결

GitHub Actions secrets에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `VERCEL_TOKEN`, `VERCEL_PROJECT_ID`, `VERCEL_ORG_ID`와 이 저장소의 Actions 쓰기 권한만 있는 `TELEGRAM_ACTIONS_TOKEN`을 넣고 한 번 실행한다.

```bash
gh workflow run telegram-webhook-setup.yml                      # 조회만 연결하려면 -f read_only=true
```

사이트를 빌드해 배포하고, 주소가 동작하는 것을 확인한 뒤 웹훅과 명령 메뉴를 등록한다. 명령을 바꾼 뒤에도 다시 실행해야 메뉴가 바뀐다.
웹훅의 서명 값은 실행할 때마다 바뀐다. 중간에 실패하면 봇이 답하지 못할 수 있으니 다시 실행한다.

**공유 방**: 봇을 방에 넣고, 관리자가 `/chatid`를 보내 받은 ID를 `TELEGRAM_ALLOWED_CHAT_IDS`(쉼표로 구분)에 더한 뒤 위 명령을 다시 실행한다. 등록하지 않은 방에는 답하지 않는다.
알림 받을 곳을 방으로 바꾸려면 `TELEGRAM_CHAT_ID`에 방 ID를, `TELEGRAM_ALLOWED_USER_ID`에 관리자의 사용자 ID를 넣는다.

## 안전장치

- 웹훅의 서명을 확인하고 보낸 사람과 방을 검사한 뒤에만 답한다. 전달되거나 수정된 메시지, 익명 관리자는 받지 않는다.
- `/refresh`는 정해진 워크플로만 시작한다. 이미 도는 중이면 그 주소를 돌려주고, 10분이 지난 요청은 실행하지 않는다.
- 갱신을 마쳤다는 알림은 새 자료가 사이트에 올라간 뒤에만 간다. 실패하면 어느 단계에서 멈췄는지 알리고, 사이트에는 지난 자료가 그대로 남는다.

코드는 `verdict/telegram/`(알림, 웹훅 등록)과 `apps/web/lib/telegram/`(답), 테스트는 `apps/web/tests/telegram.test.ts`에 있다. 알림의 내용은 [STRATEGY.md](STRATEGY.md)에 있다.
