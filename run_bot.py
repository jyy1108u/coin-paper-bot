"""매시간 한 번 실행한다. 봇마다: 시세 확인 → 신호 계산 → 가상 체결 기록. 끝나면 대시보드 갱신과 알림."""

import csv
import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone

from bot import config as cfg
from bot import dashboard, data, notify, paper

KST = timezone(timedelta(hours=9))
TRADE_FIELDS = ["ts_utc", "ts_kst", "market", "side", "price", "fill_price", "qty",
                "fee_krw", "pnl_krw", "equity_after", "signal_candle"]
RECORD_FILES = ("state.json", "trades.csv", "equity.csv")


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


def _migrate(data_dir):
    """봇이 하나뿐이던 때의 기록(data/ 바로 아래)을 첫 번째 봇 폴더로 옮긴다."""
    if not os.path.exists(os.path.join(data_dir, "state.json")):
        return
    target = os.path.join(data_dir, cfg.BOTS[0]["id"])
    os.makedirs(target, exist_ok=True)
    for name in RECORD_FILES:
        src = os.path.join(data_dir, name)
        if os.path.exists(src) and not os.path.exists(os.path.join(target, name)):
            os.replace(src, os.path.join(target, name))


def _load_meta(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"last_summary_date": None}


def _week_change(equity_path, now, equity):
    rows = dashboard.read_csv(equity_path)
    cutoff = (now - timedelta(days=7)).isoformat()
    past = [r for r in rows if r["ts_utc"] <= cutoff]
    if not past:
        return None
    base = float(past[-1]["equity"])
    return equity / base - 1 if base else None


def run_one(bot, now, fetch, data_dir, stamp):
    folder = os.path.join(data_dir, bot["id"])
    os.makedirs(folder, exist_ok=True)
    state_path = os.path.join(folder, "state.json")
    state = paper.load_state(state_path, cfg.MARKETS, cfg.SEED_KRW, now)

    prices, trades = {}, []
    for m in cfg.MARKETS:
        candles = fetch(m, bot["minutes"], cfg.FETCH_COUNT)
        closed, current = data.split_closed(candles, bot["minutes"], now)
        if not closed:
            raise RuntimeError(f"{bot['name']} {m}: 확정된 봉이 없음")
        price = current["c"] if current else closed[-1]["c"]
        prices[m] = price
        paper.init_benchmark(state, m, price)
        t = paper.step_market(state, m, closed, price)
        if t:
            trades.append(t)

    equity = paper.total_equity(state, prices)
    bench = paper.bench_equity(state, prices)
    for t in trades:
        _append(os.path.join(folder, "trades.csv"), TRADE_FIELDS, {**stamp, **t, "equity_after": equity})
    eq_fields = ["ts_utc", "ts_kst", "equity", "bench"]
    row = {**stamp, "equity": equity, "bench": bench}
    for m in cfg.MARKETS:
        eq_fields += [f"{m}_price", f"{m}_pos"]
        row[f"{m}_price"] = prices[m]
        row[f"{m}_pos"] = 1 if state["accounts"][m]["qty"] > 0 else 0
    _append(os.path.join(folder, "equity.csv"), eq_fields, row)
    paper.save_state(state_path, state)
    return {"bot": bot, "folder": folder, "state": state, "prices": prices,
            "equity": equity, "bench": bench, "trades": trades}


def run(now=None, fetch=None, data_dir=None, docs_dir=None, send=None):
    now = now or datetime.now(timezone.utc)
    fetch = fetch or data.fetch_candles
    data_dir = data_dir or cfg.DATA_DIR
    docs_dir = docs_dir or cfg.DOCS_DIR
    send = send or notify.send
    os.makedirs(data_dir, exist_ok=True)
    _migrate(data_dir)

    kst = now.astimezone(KST)
    stamp = {"ts_utc": now.isoformat(), "ts_kst": kst.strftime("%Y-%m-%d %H:%M")}
    results = [run_one(bot, now, fetch, data_dir, stamp) for bot in cfg.BOTS]

    for r in results:
        seed = r["state"]["seed"]
        for t in r["trades"]:
            if t["side"] == "BUY":
                msg = (f"🟢 가상 매수 · {r['bot']['name']} · {t['market']}\n"
                       f"체결가 {_won(t['fill_price'])} (수수료 {t['fee_krw']:,.1f}원)\n")
            else:
                msg = (f"🔴 가상 매도 · {r['bot']['name']} · {t['market']}\n"
                       f"체결가 {_won(t['fill_price'])} · 이번 매매 손익 {t['pnl_krw']:+,.0f}원\n")
            send(msg + f"{r['bot']['name']} 봇 잔고 {_won(r['equity'])} ({_pct(r['equity'] / seed - 1)})")

    meta_path = os.path.join(data_dir, "meta.json")
    meta = _load_meta(meta_path)
    today = kst.date().isoformat()
    if kst.hour >= cfg.SUMMARY_HOUR_KST and meta.get("last_summary_date") != today:
        lines = [f"📊 일일 요약 · {kst.strftime('%m/%d')}"]
        for r in results:
            seed = r["state"]["seed"]
            holding = " / ".join(
                f"{m.split('-')[1]} {'보유' if r['state']['accounts'][m]['qty'] > 0 else '현금'}"
                for m in cfg.MARKETS)
            line = (f"{r['bot']['name']} 봇 {_won(r['equity'])} ({_pct(r['equity'] / seed - 1)}) · "
                    f"그냥 들고 있었다면 {_pct(r['bench'] / seed - 1)}\n"
                    f"  {holding} · 누적 매매 {r['state']['trade_count']}회")
            if kst.weekday() == 6:
                wk = _week_change(os.path.join(r["folder"], "equity.csv"), now, r["equity"])
                if wk is not None:
                    line += f" · 이번 주 {_pct(wk)}"
            lines.append(line)
        send("\n".join(lines))
        meta["last_summary_date"] = today
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    dashboard.build(docs_dir, results, stamp["ts_kst"])
    return results


def main():
    try:
        for r in run():
            print(f"{r['bot']['name']} 봇: 가상 잔고 {r['equity']:,.0f}원, 이번 실행 매매 {len(r['trades'])}건")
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
