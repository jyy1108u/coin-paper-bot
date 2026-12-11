"""엔진과 가상 매매가 믿을 만한지 확인하는 테스트. 실행: python -m pytest -q"""

import math
import os
import random
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import run_bot  # noqa: E402
from bot import config as cfg  # noqa: E402
from bot import dashboard, engine, strategy  # noqa: E402

T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
SPAN = timedelta(minutes=cfg.CANDLE_MINUTES)


def make_candles(n, seed, sigma=0.01, trend=0.0):
    """기대 수익이 0인(trend=0) 랜덤 가격. 시가는 직전 종가와 같다."""
    rng = random.Random(seed)
    price, out = 100_000.0, []
    for i in range(n):
        o = price
        price = o * math.exp(rng.gauss(trend - sigma * sigma / 2, sigma))
        out.append({"t": T0 + SPAN * i, "o": o, "h": max(o, price), "l": min(o, price), "c": price})
    return out


def ema_fn(closes):
    return strategy.target_position(closes, cfg.EMA_FAST, cfg.EMA_SLOW)


def test_buy_then_sell_costs_money():
    qty, fill, fee = engine.buy(10_000, 100.0, 0.0005, 0.0005)
    cash, _, _ = engine.sell(qty, 100.0, 0.0005, 0.0005)
    assert fill > 100.0 and fee == 5.0
    assert 9_975 < cash < 9_985          # 왕복 비용 약 0.2%


def test_future_candles_do_not_change_past_trades():
    a = make_candles(600, seed=1)
    b = [dict(c) for c in a]
    k = 400
    for c in b[k + 1:]:                   # k 이후의 미래만 완전히 다르게 바꾼다
        c["o"] *= 3
        c["c"] *= 3
    ra = engine.backtest(a, ema_fn, 10_000, 0.0005, 0.0005, cfg.WINDOW)
    rb = engine.backtest(b, ema_fn, 10_000, 0.0005, 0.0005, cfg.WINDOW)
    past = lambda r: [(t["i"], t["side"], t["fill"]) for t in r["trades"] if t["i"] <= k]
    assert past(ra) == past(rb)
    assert len(past(ra)) > 0


def test_higher_fee_means_lower_result():
    c = make_candles(1500, seed=3)
    low = engine.backtest(c, ema_fn, 10_000, 0.0005, 0.0005, cfg.WINDOW)
    high = engine.backtest(c, ema_fn, 10_000, 0.0010, 0.0005, cfg.WINDOW)
    assert len(low["trades"]) >= 4
    assert high["final"] < low["final"]


def test_random_signals_make_no_money():
    def run(fee, slip):
        finals = []
        for s in range(300):
            rng = random.Random(1000 + s)
            pos = [0]

            def fn(closes, rng=rng, pos=pos):
                if rng.random() < 0.05:
                    pos[0] = 1 - pos[0]
                return pos[0]

            r = engine.backtest(make_candles(500, seed=s), fn, 10_000, fee, slip, cfg.WINDOW)
            finals.append(r["final"] / 10_000)
        return sum(finals) / len(finals)

    free = run(0.0, 0.0)
    costly = run(0.0005, 0.0005)
    assert abs(free - 1.0) < 0.04         # 비용이 없으면 본전 근처
    assert costly < free - 0.01           # 비용이 있으면 그만큼 깎인다
    assert costly < 1.0


def _fake_fetch(series):
    def fetch(market, unit, count, now_holder=None):
        now = fetch.now
        closed_n = int((now - T0) / SPAN)             # 확정된 봉 개수
        closed = series[market][:closed_n]
        cur = dict(series[market][closed_n])
        cur["c"] = cur["o"]                            # 봉이 막 시작된 시점: 현재가 = 시가
        return (closed + [cur])[-count:]
    return fetch


def test_paper_trading_matches_backtest(tmp_path):
    series = {m: make_candles(700, seed=10 + i, trend=0.0002) for i, m in enumerate(cfg.MARKETS)}
    fetch = _fake_fetch(series)
    sent = []
    start, steps = 300, 380
    for k in range(steps):
        fetch.now = T0 + SPAN * (start + k) + timedelta(minutes=7)
        run_bot.run(now=fetch.now, fetch=fetch, data_dir=str(tmp_path / "data"),
                    docs_dir=str(tmp_path / "docs"), send=sent.append)

    trades = dashboard.read_csv(str(tmp_path / "data" / "trades.csv"))
    alloc = cfg.SEED_KRW / len(cfg.MARKETS)
    for m in cfg.MARKETS:
        bt = engine.backtest(series[m][:start + steps], ema_fn, alloc,
                             cfg.FEE_RATE, cfg.SLIPPAGE_RATE, cfg.WINDOW, start=start)
        paper_fills = [round(float(t["fill_price"]), 6) for t in trades if t["market"] == m]
        bt_fills = [round(t["fill"], 6) for t in bt["trades"]]
        assert paper_fills == bt_fills
    assert len(trades) >= 4
    assert any("가상 매수" in s for s in sent)
    assert any("일일 요약" in s for s in sent)
    assert os.path.exists(tmp_path / "docs" / "index.html")


def test_same_candle_is_not_processed_twice(tmp_path):
    series = {m: make_candles(400, seed=20 + i, trend=0.002) for i, m in enumerate(cfg.MARKETS)}
    fetch = _fake_fetch(series)
    fetch.now = T0 + SPAN * 300 + timedelta(minutes=7)
    kw = dict(fetch=fetch, data_dir=str(tmp_path / "d"), docs_dir=str(tmp_path / "o"), send=lambda s: None)
    first = run_bot.run(now=fetch.now, **kw)
    fetch.now += timedelta(minutes=30)                 # 같은 봉 안에서 한 번 더 실행
    second = run_bot.run(now=fetch.now, **kw)
    assert second["trades"] == []
    assert len(dashboard.read_csv(str(tmp_path / "d" / "equity.csv"))) == 2
    assert isinstance(first["trades"], list)
