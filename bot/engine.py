"""체결 계산과 백테스트. 가상 매매(paper.py)도 같은 buy/sell을 쓴다."""


def buy(cash, price, fee, slip):
    """현금 전부로 매수. (수량, 체결가, 수수료)를 돌려준다."""
    fill = price * (1 + slip)
    qty = cash * (1 - fee) / fill
    return qty, fill, cash * fee


def sell(qty, price, fee, slip):
    """전량 매도. (받는 현금, 체결가, 수수료)를 돌려준다."""
    fill = price * (1 - slip)
    gross = qty * fill
    return gross * (1 - fee), fill, gross * fee


def max_drawdown(values):
    peak, mdd = None, 0.0
    for v in values:
        peak = v if peak is None else max(peak, v)
        if peak > 0:
            mdd = min(mdd, v / peak - 1)
    return mdd


def backtest(candles, strategy_fn, seed, fee, slip, window, start=0):
    """
    i번째 봉까지의 종가로 신호를 내고, i+1번째 봉의 시가에 체결한다.
    strategy_fn에는 candles[:i+1]의 종가만 넘기므로 미래 데이터를 볼 수 없다.
    start: 이 인덱스의 봉부터 체결을 허용한다 (구간 분리 검증용).
    """
    cash, qty, entry_cash = float(seed), 0.0, None
    hold_qty = None
    trades, curve, hold_curve = [], [], []
    for i in range(max(start - 1, 0), len(candles) - 1):
        closes = [c["c"] for c in candles[max(0, i + 1 - window): i + 1]]
        tgt = strategy_fn(closes)
        nxt = candles[i + 1]
        if tgt is not None:
            if hold_qty is None:
                hold_qty, _, _ = buy(float(seed), nxt["o"], fee, slip)
            if tgt == 1 and qty == 0 and cash > 0:
                entry_cash = cash
                qty, fill, f = buy(cash, nxt["o"], fee, slip)
                cash = 0.0
                trades.append({"i": i + 1, "t": nxt["t"], "side": "BUY", "fill": fill, "fee": f})
            elif tgt == 0 and qty > 0:
                cash, fill, f = sell(qty, nxt["o"], fee, slip)
                trades.append({"i": i + 1, "t": nxt["t"], "side": "SELL", "fill": fill,
                               "fee": f, "pnl": cash - entry_cash})
                qty, entry_cash = 0.0, None
        curve.append(cash + qty * nxt["c"])
        hold_curve.append(seed if hold_qty is None else hold_qty * nxt["c"])
    sells = [t for t in trades if t["side"] == "SELL"]
    return {
        "trades": trades,
        "curve": curve,
        "final": curve[-1] if curve else float(seed),
        "hold_final": hold_curve[-1] if hold_curve else float(seed),
        "mdd": max_drawdown(curve),
        "hold_mdd": max_drawdown(hold_curve),
        "round_trips": len(sells),
        "wins": sum(1 for t in sells if t["pnl"] > 0),
    }
