"""4시간마다 한 번 실행한다. 시세 확인 → 신호 계산 → 가상 체결 기록 → 대시보드 갱신 → 알림."""

import csv
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone

from bot import config as cfg
from bot import dashboard, data, notify, paper

KST = timezone(timedelta(hours=9))
TRADE_FIELDS = ["ts_utc", "ts_kst", "market", "side", "price", "fill_price", "qty",
                "fee_krw", "pnl_krw", "equity_after", "signal_candle"]


def _append(path, fields, row):
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerow(row)


def _won(n):
    return f"{n:,.0f}원"


def _pct(n):
    return f"{n * 100:+.2f}%"


def _week_change(equity_path, now, equity):
    rows = dashboard.read_csv(equity_path)
    cutoff = (now - timedelta(days=7)).isoformat()
    past = [r for r in rows if r["ts_utc"] <= cutoff]
    if not past:
        return None
    base = float(past[-1]["equity"])
    return equity / base - 1 if base else None


def run(now=None, fetch=None, data_dir=None, docs_dir=None, send=None):
    now = now or datetime.now(timezone.utc)
    fetch = fetch or data.fetch_candles
    data_dir = data_dir or cfg.DATA_DIR
    docs_dir = docs_dir or cfg.DOCS_DIR
    send = send or notify.send
    os.makedirs(data_dir, exist_ok=True)

    state_path = os.path.join(data_dir, "state.json")
    trades_path = os.path.join(data_dir, "trades.csv")
    equity_path = os.path.join(data_dir, "equity.csv")
    state = paper.load_state(state_path, cfg.MARKETS, cfg.SEED_KRW, now)
    kst = now.astimezone(KST)
    stamp = {"ts_utc": now.isoformat(), "ts_kst": kst.strftime("%Y-%m-%d %H:%M")}

    prices, trades = {}, []
    for m in cfg.MARKETS:
        candles = fetch(m, cfg.CANDLE_MINUTES, cfg.FETCH_COUNT)
        closed, current = data.split_closed(candles, cfg.CANDLE_MINUTES, now)
        if not closed:
            raise RuntimeError(f"{m}: 확정된 봉이 없음")
        price = current["c"] if current else closed[-1]["c"]
        prices[m] = price
        paper.init_benchmark(state, m, price)
        t = paper.step_market(state, m, closed, price)
        if t:
            trades.append(t)

    equity = paper.total_equity(state, prices)
    bench = paper.bench_equity(state, prices)
    seed = state["seed"]

    for t in trades:
        _append(trades_path, TRADE_FIELDS, {**stamp, **t, "equity_after": equity})
    eq_fields = ["ts_utc", "ts_kst", "equity", "bench"]
    row = {**stamp, "equity": equity, "bench": bench}
    for m in cfg.MARKETS:
        eq_fields += [f"{m}_price", f"{m}_pos"]
        row[f"{m}_price"] = prices[m]
        row[f"{m}_pos"] = 1 if state["accounts"][m]["qty"] > 0 else 0
    _append(equity_path, eq_fields, row)

    for t in trades:
        if t["side"] == "BUY":
            msg = (f"🟢 가상 매수 · {t['market']}\n"
                   f"체결가 {_won(t['fill_price'])} (수수료 {t['fee_krw']:,.1f}원)\n")
        else:
            msg = (f"🔴 가상 매도 · {t['market']}\n"
                   f"체결가 {_won(t['fill_price'])} · 이번 매매 손익 {t['pnl_krw']:+,.0f}원\n")
        send(msg + f"가상 잔고 {_won(equity)} ({_pct(equity / seed - 1)})")

    today = kst.date().isoformat()
    if kst.hour >= cfg.SUMMARY_HOUR_KST and state["last_summary_date"] != today:
        holding = " / ".join(
            f"{m.split('-')[1]} {'보유' if state['accounts'][m]['qty'] > 0 else '현금'}"
            for m in cfg.MARKETS)
        lines = [f"📊 일일 요약 · {kst.strftime('%m/%d')}",
                 f"봇 {_won(equity)} ({_pct(equity / seed - 1)})",
                 f"그냥 들고 있었다면 {_won(bench)} ({_pct(bench / seed - 1)})",
                 f"상태: {holding} · 누적 매매 {state['trade_count']}회"]
        if kst.weekday() == 6:
            wk = _week_change(equity_path, now, equity)
            if wk is not None:
                lines.append(f"이번 주 변화 {_pct(wk)}")
        send("\n".join(lines))
        state["last_summary_date"] = today

    paper.save_state(state_path, state)
    dashboard.build(data_dir, docs_dir, state, prices, stamp["ts_kst"])
    return {"equity": equity, "bench": bench, "trades": trades}


def main():
    try:
        out = run()
        print(f"완료: 가상 잔고 {out['equity']:,.0f}원, 이번 실행 매매 {len(out['trades'])}건")
    except Exception:
        err = traceback.format_exc()
        try:
            notify.send("⚠️ 봇 실행 실패\n```\n" + err[-1200:] + "\n```")
        except Exception:
            pass
        print(err, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
