"""과거 데이터로 전략을 검증한다. 돈도 API 키도 필요 없다.

    python run_backtest.py            # 최근 2년치
    python run_backtest.py 365        # 일수 지정

전략 파라미터는 미리 정해둔 값을 그대로 쓰고, 뒤쪽 30% 구간 성적을 따로 본다.
"""

import sys

from bot import config as cfg
from bot import data, engine, strategy


def _fn(closes):
    return strategy.target_position(closes, cfg.EMA_FAST, cfg.EMA_SLOW)


def _line(name, r, seed):
    wr = f"{r['wins']}/{r['round_trips']}" if r["round_trips"] else "-"
    return (f"| {name} | {(r['final'] / seed - 1) * 100:+.1f}% | {(r['hold_final'] / seed - 1) * 100:+.1f}% "
            f"| {r['mdd'] * 100:.1f}% | {r['hold_mdd'] * 100:.1f}% | {len(r['trades'])} | {wr} |")


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 730
    seed = cfg.SEED_KRW / len(cfg.MARKETS)
    out = ["# 백테스트 결과", "",
           f"전략: EMA{cfg.EMA_FAST} / EMA{cfg.EMA_SLOW} 교차, 수수료 {cfg.FEE_RATE * 100:.2f}%, "
           f"슬리피지 {cfg.SLIPPAGE_RATE * 100:.2f}%", ""]
    for bot in cfg.BOTS:
        total = days * 24 * 60 // bot["minutes"]
        for m in cfg.MARKETS:
            print(f"{bot['name']} {m} 데이터 받는 중...")
            candles = data.fetch_history(m, bot["minutes"], total)
            split = int(len(candles) * 0.7)
            args = (_fn, seed, cfg.FEE_RATE, cfg.SLIPPAGE_RATE, cfg.WINDOW)
            full = engine.backtest(candles, *args)
            head = engine.backtest(candles[:split], *args)
            tail = engine.backtest(candles, *args, start=split)
            out += [f"## {bot['name']} · {m}", "",
                    f"기간: {candles[0]['t']:%Y-%m-%d} ~ {candles[-1]['t']:%Y-%m-%d} ({len(candles)}봉)", "",
                    "| 구간 | 봇 수익률 | 단순 보유 | 봇 최대 낙폭 | 보유 최대 낙폭 | 매매 수 | 수익 매매 |",
                    "|---|---|---|---|---|---|---|",
                    _line("전체", full, seed), _line("앞 70%", head, seed), _line("뒤 30%", tail, seed), ""]
    out += ["읽는 법: 뒤 30% 구간에서 봇이 단순 보유보다 못하면, 이 전략은 그냥 들고 있는 것보다 나을 게 없다는 뜻이다.", ""]
    text = "\n".join(out)
    print(text)
    with open("backtest_result.md", "w", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
