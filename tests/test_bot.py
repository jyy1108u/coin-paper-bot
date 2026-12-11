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


def make_candles(n, seed, sigma=0.01, trend=0.0, minutes=240):
    """기대 수익이 0인(trend=0) 랜덤 가격. 시가는 직전 종가와 같다."""
    rng = random.Random(seed)
    span = timedelta(minutes=minutes)
    price, out = 100_000.0, []
    for i in range(n):
        o = price
        price = o * math.exp(rng.gauss(trend - sigma * sigma / 2, sigma))
        out.append({"t": T0 + span * i, "o": o, "h": max(o, price), "l": min(o, price), "c": price})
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
    """series[(종목, 봉 길이)] = 봉 목록. fetch.now 시점까지 확정된 봉과 막 시작된 봉을 돌려준다."""
    def fetch(market, unit, count):
        span = timedelta(minutes=unit)
        closed_n = int((fetch.now - T0) / span)
        closed = series[(market, unit)][:closed_n]
        cur = dict(series[(market, unit)][closed_n])
        cur["c"] = cur["o"]                            # 봉이 막 시작된 시점: 현재가 = 시가
        return (closed + [cur])[-count:]
    return fetch


def _series(trend, n4=700, base_seed=10):
    out = {}
    for b_i, bot in enumerate(cfg.BOTS):
        n = n4 * 240 // bot["minutes"]
        for m_i, m in enumerate(cfg.MARKETS):
            out[(m, bot["minutes"])] = make_candles(n, seed=base_seed + 10 * b_i + m_i,
                                                    trend=trend, minutes=bot["minutes"])
    return out


def test_paper_trading_matches_backtest(tmp_path):
    series = _series(trend=0.0002)
    fetch = _fake_fetch(series)
    sent = []
    start_h, hours = 300 * 4, 380 * 4                  # 300번째 4시간봉부터 380개 구간을 매시간 실행
    for k in range(hours):
        fetch.now = T0 + timedelta(hours=start_h + k, minutes=7)
        run_bot.run(now=fetch.now, fetch=fetch, data_dir=str(tmp_path / "data"),
                    docs_dir=str(tmp_path / "docs"), send=sent.append)

    alloc = cfg.SEED_KRW / len(cfg.MARKETS)
    total = 0
    for bot in cfg.BOTS:
        per = 240 // bot["minutes"]
        trades = dashboard.read_csv(str(tmp_path / "data" / bot["id"] / "trades.csv"))
        total += len(trades)
        for m in cfg.MARKETS:
            c = series[(m, bot["minutes"])][:(300 + 380) * per]
            bt = engine.backtest(c, ema_fn, alloc, cfg.FEE_RATE, cfg.SLIPPAGE_RATE, cfg.WINDOW, start=300 * per)
            paper_fills = [round(float(t["fill_price"]), 6) for t in trades if t["market"] == m]
            assert paper_fills == [round(t["fill"], 6) for t in bt["trades"]]
    assert total >= 8
    assert any("가상 매수 · 4시간봉" in s for s in sent)
    assert any("가상 매수 · 1시간봉" in s for s in sent)
    summaries = [s for s in sent if "일일 요약" in s]
    assert 60 <= len(summaries) <= 64                  # 하루에 한 번만
    assert all("4시간봉 봇" in s and "1시간봉 봇" in s for s in summaries)
    assert os.path.exists(tmp_path / "docs" / "index.html")


def test_same_candle_is_not_processed_twice(tmp_path):
    series = _series(trend=0.002, n4=400, base_seed=40)
    fetch = _fake_fetch(series)
    fetch.now = T0 + timedelta(hours=1200, minutes=7)
    kw = dict(fetch=fetch, data_dir=str(tmp_path / "d"), docs_dir=str(tmp_path / "o"), send=lambda s: None)
    run_bot.run(now=fetch.now, **kw)
    fetch.now += timedelta(minutes=30)                 # 같은 봉 안에서 한 번 더 실행
    second = run_bot.run(now=fetch.now, **kw)
    assert all(r["trades"] == [] for r in second)
    for bot in cfg.BOTS:
        assert len(dashboard.read_csv(str(tmp_path / "d" / bot["id"] / "equity.csv"))) == 2


def test_old_single_bot_records_are_migrated(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    series = _series(trend=0.0, n4=400, base_seed=70)
    fetch = _fake_fetch(series)
    fetch.now = T0 + timedelta(hours=1200, minutes=7)
    kw = dict(fetch=fetch, docs_dir=str(tmp_path / "o"), send=lambda s: None)
    run_bot.run(now=fetch.now, data_dir=str(d), **kw)
    first = cfg.BOTS[0]["id"]
    for name in ("state.json", "equity.csv"):          # 예전 배치로 되돌려 놓고
        os.replace(d / first / name, d / name)
    fetch.now += timedelta(hours=1)
    run_bot.run(now=fetch.now, data_dir=str(d), **kw)
    assert not (d / "state.json").exists()
    assert len(dashboard.read_csv(str(d / first / "equity.csv"))) == 2   # 기존 기록에 이어서 쌓였다
