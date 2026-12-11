"""설정값. 전략 파라미터는 EMA_FAST, EMA_SLOW 두 개뿐이다."""

MARKETS = ["KRW-BTC", "KRW-ETH"]
CANDLE_MINUTES = 240          # 4시간봉

SEED_KRW = 10_000             # 가상 시드. 종목 수만큼 똑같이 나눈다.
FEE_RATE = 0.0005             # 거래 수수료 0.05% 가정
SLIPPAGE_RATE = 0.0005        # 체결가가 불리하게 밀리는 정도 0.05% 가정

EMA_FAST = 12
EMA_SLOW = 48

FETCH_COUNT = 200             # 한 번에 받아오는 봉 개수 (업비트 최대 200)
WINDOW = 180                  # 신호 계산에 쓰는 확정봉 개수. 백테스트와 가상 매매가 같은 값을 쓴다.

SUMMARY_HOUR_KST = 21         # 이 시각 이후 첫 실행에서 일일 요약을 보낸다

DATA_DIR = "data"
DOCS_DIR = "docs"
