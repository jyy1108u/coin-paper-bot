# coin-paper-bot

BTC, ETH 4시간봉으로 가상 매매를 기록하는 봇. **실제 주문은 어디에도 보내지 않는다.** 거래소 가입도 API 키도 필요 없다.

"AI 트레이딩 봇이 진짜 되긴 하는 걸까?"를 돈 안 넣고 확인하는 용도다.

## 하는 일

4시간마다 GitHub Actions가 `run_bot.py`를 실행한다.

1. 업비트 공개 시세에서 최근 4시간봉을 받는다
2. 확정된 봉으로 신호를 계산한다 (EMA12가 EMA48 위면 보유, 아래면 현금)
3. 포지션이 바뀌어야 하면 현재가로 가상 체결하고 `data/trades.csv`에 적는다
4. 가상 잔고와 "그냥 들고 있었을 때"를 `data/equity.csv`에 적는다
5. `docs/index.html` 대시보드를 다시 만든다
6. 매매가 있으면 디스코드로 알리고, 밤 9시 실행 때 일일 요약을 보낸다

가상 시드는 1만 원이고 BTC와 ETH에 5천 원씩 나눈다. 수수료 0.05%와 슬리피지 0.05%를 매번 뺀다.

## 설치

1. 이 폴더의 파일을 전부 GitHub 저장소(Public)에 올린다
2. 저장소 **Settings → Secrets and variables → Actions → New repository secret**
   - 이름 `DISCORD_WEBHOOK_URL`, 값은 디스코드 웹후크 URL
3. **Settings → Pages → Build and deployment**
   - Source: Deploy from a branch, Branch: `main`, 폴더: `/docs`
4. 같은 화면(Secrets and variables → Actions)의 **Variables 탭 → New repository variable**
   - 이름 `DASHBOARD_URL`, 값은 `https://내아이디.github.io/저장소이름/`
   - 넣어두면 디스코드 알림 끝에 대시보드 링크가 붙는다
5. **Actions 탭 → paper-bot → Run workflow**로 첫 실행을 직접 돌린다
   - 초록 체크가 뜨고 디스코드에 알림이 오면 성공. 이후로는 4시간마다 알아서 돈다

## 내 컴퓨터에서 돌려보기

```
pip install -r requirements.txt pytest
python -m pytest -q          # 엔진 테스트
python run_backtest.py       # 최근 3년치로 전략 검증, backtest_result.md 생성
python run_bot.py            # 한 번 실행 (웹후크가 없으면 화면에만 출력)
```

## 파일

| 파일 | 내용 |
|---|---|
| `bot/config.py` | 종목, 시드, 수수료, EMA 기간 |
| `bot/strategy.py` | 전략. 여기만 바꾸면 다른 전략을 시험할 수 있다 |
| `bot/engine.py` | 체결 계산과 백테스트 |
| `bot/paper.py` | 가상 매매 상태 |
| `bot/dashboard.py` | 대시보드 생성 |
| `data/` | 봇이 쌓는 기록. 손으로 고치지 않는다 |
| `docs/index.html` | 대시보드. 봇이 매번 다시 만든다 |

## 테스트가 확인하는 것

- 사고팔면 비용만큼 줄어든다
- 미래 봉을 바꿔도 과거 매매가 달라지지 않는다 (미래 참조 없음)
- 수수료를 올리면 결과가 나빠진다
- 랜덤으로 사고팔면 비용 없이는 본전, 비용이 있으면 손해
- 가상 매매의 체결가가 같은 데이터의 백테스트와 일치한다
- 같은 봉을 두 번 처리하지 않는다

## 알아둘 점

- GitHub Actions 예약 실행은 몇 분에서 십몇 분 늦게 돌 수 있다. 봇은 실행 시점의 현재가로 체결하므로 지연도 결과에 반영된다.
- 백테스트는 다음 봉 시가로, 가상 매매는 실행 시점 현재가로 체결한다. 그래서 둘의 결과가 조금 다를 수 있다.
- 업비트 최소 주문 금액은 5천 원이다. 가상 매매에는 상관없지만, 나중에 실제 주문으로 바꾸면 손실 뒤에 주문이 거절될 수 있다.
- 전략을 바꿀 때는 결과를 보고 조건을 계속 깎아내지 말 것. 과거에만 맞는 전략이 된다.
- 실제 주문 기능은 없다. 붙이려면 주문용 API 키와 허용 IP 등록이 필요하고, 그 단계부터는 GitHub Actions 대신 고정 IP가 있는 곳에서 돌려야 한다.
