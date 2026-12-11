"""전략. 확정된 종가 목록만 받는다. 미래 봉은 애초에 넘겨받지 않는다."""


def ema(values, period):
    k = 2 / (period + 1)
    e = values[0]
    for v in values[1:]:
        e = v * k + e * (1 - k)
    return e


def target_position(closes, fast, slow):
    """1이면 보유, 0이면 현금. 봉이 부족하면 None."""
    if len(closes) < slow * 3:
        return None
    return 1 if ema(closes, fast) > ema(closes, slow) else 0
