"""기록 파일(CSV)을 읽어 폰에서도 볼 수 있는 대시보드 한 장(docs/index.html)을 만든다."""

import csv
import json
import os

from . import engine


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


TEMPLATE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>가상 매매 봇 대시보드</title>
<style>
:root{--bg:#f6f7fb;--card:#fff;--ink:#1c2333;--sub:#5a6478;--line:#e3e7f0;--bot:#2746a8;--hold:#c2334a;--up:#0a7a3d;--down:#c2334a}
@media (prefers-color-scheme:dark){:root{--bg:#14161c;--card:#1e2129;--ink:#eef0f6;--sub:#a3abbd;--line:#30343f;--bot:#8fa8ff;--hold:#ff8b9c;--up:#5fd08f;--down:#ff8b9c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,"Noto Sans KR",sans-serif;line-height:1.5}
main{max-width:860px;margin:0 auto;padding:20px 16px 48px;display:flex;flex-direction:column;gap:16px}
h1{font-size:22px;margin:0}
h2{font-size:15px;margin:0 0 10px}
.note{font-size:13px;color:var(--sub);margin:0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.k{font-size:12px;color:var(--sub)}
.v{font-size:22px;font-weight:700;font-variant-numeric:tabular-nums}
.s{font-size:13px;font-variant-numeric:tabular-nums}
.up{color:var(--up)}.down{color:var(--down)}
.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}
#trades th:nth-child(3),#trades td:nth-child(3){text-align:left}
th{color:var(--sub);font-weight:600}
.legend{display:flex;gap:16px;font-size:13px;margin-bottom:8px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
</style>
</head>
<body>
<main>
<div>
<h1>가상 매매 봇</h1>
<p class="note">가상 매매 기록입니다. 실제 주문은 나가지 않습니다. 마지막 갱신 <span id="updated"></span></p>
</div>
<div class="grid" id="cards"></div>
<div class="card">
<h2>가상 잔고</h2>
<div class="legend"><span><span class="dot" style="background:var(--bot)"></span>봇</span><span><span class="dot" style="background:var(--hold)"></span>그냥 들고 있었을 때</span></div>
<div style="position:relative;height:260px"><canvas id="chart" role="img" aria-label="봇과 단순 보유의 가상 잔고 추이"></canvas></div>
</div>
<div class="card">
<h2>지금 상태</h2>
<div class="wrap"><table id="pos"><thead><tr><th>종목</th><th>상태</th><th>현재가</th></tr></thead><tbody></tbody></table></div>
</div>
<div class="card">
<h2>매매 내역 (최근 30건)</h2>
<div class="wrap"><table id="trades"><thead><tr><th>시각</th><th>종목</th><th>구분</th><th>체결가</th><th>손익</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="empty"></p>
</div>
</main>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>
const D = __DATA__;
const won = n => Math.round(n).toLocaleString("ko-KR") + "원";
const pct = n => (n >= 0 ? "+" : "") + (n * 100).toFixed(2) + "%";
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
document.getElementById("updated").textContent = D.updated;
const cards = [
  ["봇 가상 잔고", won(D.equity), pct(D.ret), D.ret],
  ["그냥 들고 있었다면", won(D.bench), pct(D.bench_ret), D.bench_ret],
  ["최대 낙폭", (D.mdd * 100).toFixed(2) + "%", "가장 많이 빠졌던 폭", null],
  ["매매 횟수", D.trade_count + "회", D.round_trips ? "수익으로 끝난 매매 " + D.wins + " / " + D.round_trips : "아직 청산 없음", null],
];
const box = document.getElementById("cards");
for (const [k, v, s, sign] of cards) {
  const c = el("div", "card");
  c.append(el("div", "k", k), el("div", "v", v), el("div", "s" + (sign === null ? "" : sign >= 0 ? " up" : " down"), s));
  box.append(c);
}
const pb = document.querySelector("#pos tbody");
for (const p of D.positions) {
  const tr = el("tr");
  tr.append(el("td", "", p.market), el("td", "", p.holding ? "보유 중" : "현금"), el("td", "", won(p.price)));
  pb.append(tr);
}
const tb = document.querySelector("#trades tbody");
for (const t of D.trades) {
  const tr = el("tr");
  const pnl = t.pnl === "" ? "" : (t.pnl >= 0 ? "+" : "") + won(t.pnl);
  const td = el("td", t.pnl === "" ? "" : t.pnl >= 0 ? "up" : "down", pnl);
  tr.append(el("td", "", t.ts), el("td", "", t.market), el("td", "", t.side === "BUY" ? "매수" : "매도"), el("td", "", won(t.fill)), td);
  tb.append(tr);
}
if (!D.trades.length) document.getElementById("empty").textContent = "아직 매매가 없습니다.";
const css = getComputedStyle(document.documentElement);
const DOT = D.labels.length < 3 ? 4 : 0;
if (window.Chart) new Chart(document.getElementById("chart"), {
  type: "line",
  data: { labels: D.labels, datasets: [
    { label: "봇", data: D.equity_series, borderColor: css.getPropertyValue("--bot").trim(), borderWidth: 2, pointRadius: DOT, tension: 0.15 },
    { label: "단순 보유", data: D.bench_series, borderColor: css.getPropertyValue("--hold").trim(), borderWidth: 2, pointRadius: DOT, tension: 0.15, borderDash: [5, 4] },
  ]},
  options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
    plugins: { legend: { display: false } },
    scales: { x: { ticks: { maxTicksLimit: 6, color: css.getPropertyValue("--sub").trim() }, grid: { display: false } },
              y: { ticks: { color: css.getPropertyValue("--sub").trim() }, grid: { color: css.getPropertyValue("--line").trim() } } } },
});
</script>
</body>
</html>
"""


def build(data_dir, docs_dir, state, prices, updated):
    eq = read_csv(os.path.join(data_dir, "equity.csv"))
    tr = read_csv(os.path.join(data_dir, "trades.csv"))
    seed = float(state["seed"])
    equity_series = [round(float(r["equity"]), 2) for r in eq]
    bench_series = [round(float(r["bench"]), 2) for r in eq]
    equity = equity_series[-1] if equity_series else seed
    bench = bench_series[-1] if bench_series else seed
    sells = [t for t in tr if t["side"] == "SELL"]
    payload = {
        "updated": updated,
        "equity": equity,
        "ret": equity / seed - 1,
        "bench": bench,
        "bench_ret": bench / seed - 1,
        "mdd": engine.max_drawdown(equity_series) if equity_series else 0.0,
        "trade_count": len(tr),
        "round_trips": len(sells),
        "wins": sum(1 for t in sells if float(t["pnl_krw"]) > 0),
        "labels": [r["ts_kst"][5:16] for r in eq],
        "equity_series": equity_series,
        "bench_series": bench_series,
        "positions": [
            {"market": m, "holding": a["qty"] > 0, "price": prices.get(m, 0)}
            for m, a in state["accounts"].items()
        ],
        "trades": [
            {"ts": t["ts_kst"][5:16], "market": t["market"], "side": t["side"],
             "fill": float(t["fill_price"]),
             "pnl": "" if t["pnl_krw"] == "" else float(t["pnl_krw"])}
            for t in reversed(tr[-30:])
        ],
    }
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    os.makedirs(docs_dir, exist_ok=True)
    with open(os.path.join(docs_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__DATA__", blob))
    return payload
