"""디스코드 웹훅 알림. 웹훅 주소가 없으면 화면에만 출력한다."""

import os

import requests


def send(text):
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    link = os.environ.get("DASHBOARD_URL", "").strip()
    if link:
        text = f"{text}\n대시보드 보기 → {link}"
    print(text)
    print("-" * 40)
    if not url:
        return False
    r = requests.post(url, json={"content": text[:1900]}, timeout=15)
    r.raise_for_status()
    return True
