"""업비트 공개 시세 API에서 봉 데이터를 받는다. API 키가 필요 없다."""

import time
from datetime import datetime, timedelta, timezone

import requests

API = "https://api.upbit.com/v1/candles/minutes/{unit}"


def _parse(raw):
    t = datetime.strptime(raw["candle_date_time_utc"], "%Y-%m-%dT%H:%M:%S")
    return {
        "t": t.replace(tzinfo=timezone.utc),   # 봉 시작 시각 (UTC)
        "o": float(raw["opening_price"]),
        "h": float(raw["high_price"]),
        "l": float(raw["low_price"]),
        "c": float(raw["trade_price"]),         # 종가. 진행 중인 봉이면 현재가.
    }


def fetch_candles(market, unit, count=200, to=None):
    """최근 봉을 시간순(오래된 것 먼저)으로 돌려준다. 마지막 봉은 아직 진행 중일 수 있다."""
    params = {"market": market, "count": count}
    if to is not None:
        params["to"] = to.strftime("%Y-%m-%dT%H:%M:%SZ")
    for attempt in range(4):
        r = requests.get(
            API.format(unit=unit),
            params=params,
            headers={"accept": "application/json"},
            timeout=15,
        )
        if r.status_code == 429:               # 요청이 너무 잦음
            time.sleep(1 + attempt)
            continue
        r.raise_for_status()
        return sorted((_parse(x) for x in r.json()), key=lambda c: c["t"])
    raise RuntimeError("업비트 시세 요청이 계속 제한됨 (429)")


def split_closed(candles, unit, now):
    """확정된 봉들과 진행 중인 봉(없으면 None)으로 나눈다."""
    span = timedelta(minutes=unit)
    closed = [c for c in candles if c["t"] + span <= now]
    current = [c for c in candles if c["t"] + span > now]
    return closed, (current[-1] if current else None)


def fetch_history(market, unit, total, pause=0.15):
    """백테스트용. 과거로 거슬러 올라가며 total개까지 받는다."""
    out = {}
    to = None
    while len(out) < total:
        batch = fetch_candles(market, unit, 200, to)
        if not batch:
            break
        before = len(out)
        for c in batch:
            out[c["t"]] = c
        if len(out) == before:
            break
        to = batch[0]["t"]
        time.sleep(pause)
    return [out[k] for k in sorted(out)][-total:]
