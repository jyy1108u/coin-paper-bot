"""가상 매매 상태 관리. 실제 주문은 어디에도 보내지 않는다."""

import json
import os

from . import config as cfg
from . import engine, strategy


def new_state(markets, seed, now):
    alloc = seed / len(markets)
    return {
        "version": 1,
        "seed": seed,
        "started_at": now.isoformat(),
        "accounts": {
            m: {"cash": alloc, "qty": 0.0, "last_candle": None, "entry_cash": None}
            for m in markets
        },
        "benchmark": {},            # 처음에 사서 그냥 들고 있었을 때
        "last_summary_date": None,
        "trade_count": 0,
    }


def load_state(path, markets, seed, now):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return new_state(markets, seed, now)


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def init_benchmark(state, market, price):
    if market in state["benchmark"]:
        return
    alloc = state["seed"] / len(state["accounts"])
    qty, fill, _ = engine.buy(alloc, price, cfg.FEE_RATE, cfg.SLIPPAGE_RATE)
    state["benchmark"][market] = {"qty": qty, "entry_price": fill}


def step_market(state, market, closed, price):
    """
    새로 확정된 봉이 있으면 신호를 계산하고, 포지션이 바뀌어야 하면 현재가(price)로 가상 체결한다.
    같은 봉을 두 번 처리하지 않는다. 체결이 있으면 그 내역을, 없으면 None을 돌려준다.
    """
    acct = state["accounts"][market]
    if not closed:
        return None
    key = closed[-1]["t"].isoformat()
    if acct["last_candle"] == key:
        return None
    acct["last_candle"] = key

    closes = [c["c"] for c in closed[-cfg.WINDOW:]]
    tgt = strategy.target_position(closes, cfg.EMA_FAST, cfg.EMA_SLOW)
    if tgt is None:
        return None

    if tgt == 1 and acct["qty"] == 0 and acct["cash"] > 0:
        cash_before = acct["cash"]
        qty, fill, fee = engine.buy(cash_before, price, cfg.FEE_RATE, cfg.SLIPPAGE_RATE)
        acct.update(qty=qty, cash=0.0, entry_cash=cash_before)
        trade = {"side": "BUY", "market": market, "price": price, "fill_price": fill,
                 "qty": qty, "fee_krw": fee, "pnl_krw": "", "signal_candle": key}
    elif tgt == 0 and acct["qty"] > 0:
        qty = acct["qty"]
        cash, fill, fee = engine.sell(qty, price, cfg.FEE_RATE, cfg.SLIPPAGE_RATE)
        pnl = cash - (acct["entry_cash"] or 0.0)
        acct.update(qty=0.0, cash=cash, entry_cash=None)
        trade = {"side": "SELL", "market": market, "price": price, "fill_price": fill,
                 "qty": qty, "fee_krw": fee, "pnl_krw": pnl, "signal_candle": key}
    else:
        return None
    state["trade_count"] += 1
    return trade


def total_equity(state, prices):
    return sum(a["cash"] + a["qty"] * prices[m] for m, a in state["accounts"].items())


def bench_equity(state, prices):
    return sum(b["qty"] * prices[m] for m, b in state["benchmark"].items())
