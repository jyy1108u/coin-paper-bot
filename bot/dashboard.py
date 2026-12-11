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
:root{--bg:#f6f7fb;--card:#fff;--ink:#1c2333;--sub:#5a6478;--line:#e3e7f0;--c0:#2746a8;--c1:#a85a00;--c2:#0a7a3d;--hold:#8a93a6;--up:#0a7a3d;--down:#c2334a}
@media (prefers-color-scheme:dark){:root{--bg:#14161c;--card:#1e2129;--ink:#eef0f6;--sub:#a3abbd;--line:#30343f;--c0:#8fa8ff;--c1:#ffc46b;--c2:#5fd08f;--hold:#a3abbd;--up:#5fd08f;--down:#ff8b9c}}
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
th.l,td.l{text-align:left}
th{color:var(--sub);font-weight:600}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;margin-bottom:8px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.bot h2{display:flex;align-items:center;margin-bottom:10px}
</style>
</head>
<body>
<main>
<div>
<h1>가상 매매 봇</h1>
<p class="note">가상 매매 기록입니다. 실제 주문은 나가지 않습니다. 마지막 갱신 <span id="updated"></span></p>
</div>
<div id="bots" style="display:flex;flex-direction:column;gap:16px"></div>
<div class="card">
<h2>가상 잔고</h2>
<div class="legend" id="legend"></div>
<div style="position:relative;height:260px"><canvas id="chart" role="img" aria-label="봇별 가상 잔고와 단순 보유의 추이"></canvas></div>
</div>
<div class="card">
<h2>지금 상태</h2>
<div class="wrap"><table id="pos"><thead><tr><th class="l">봇</th><th class="l">종목</th><th class="l">상태</th><th>현재가</th></tr></thead><tbody></tbody></table></div>
</div>
<div class="card">
<h2>매매 내역 (최근 30건)</h2>
<div class="wrap"><table id="trades"><thead><tr><th class="l">시각</th><th class="l">봇</th><th class="l">종목</th><th class="l">구분</th><th>체결가</th><th>손익</th></tr></thead><tbody></tbody></table></div>
<p class="note" id="empty"></p>
</div>
</main>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>
const D = __DATA__;
const won = n => Math.round(n).toLocaleString("ko-KR") + "원";
const pct = n => (n >= 0 ? "+" : "") + (n * 100).toFixed(2) + "%";
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const css = getComputedStyle(document.documentElement);
const color = i => css.getPropertyValue("--c" + (i % 3)).trim();
document.getElementById("updated").textContent = D.updated;

const bots = document.getElementById("bots");
D.bots.forEach((b, i) => {
  const sec = el("section", "bot");
  const h = el("h2");
  const dot = el("span", "dot"); dot.style.background = color(i);
  h.append(dot, document.createTextNode(b.name + " 봇"));
  const grid = el("div", "grid");
  const cards = [
    ["가상 잔고", won(b.equity), pct(b.ret), b.ret],
    ["그냥 들고 있었다면", won(b.bench), pct(b.bench_ret), b.bench_ret],
    ["최대 낙폭", (b.mdd * 100).toFixed(2) + "%", "가장 많이 빠졌던 폭", null],
    ["매매 횟수", b.trade_count + "회", b.round_trips ? "수익으로 끝난 매매 " + b.wins + " / " + b.round_trips : "아직 청산 없음", null],
  ];
  for (const [k, v, s, sign] of cards) {
    const c = el("div", "card");
    c.append(el("div", "k", k), el("div", "v", v), el("div", "s" + (sign === null ? "" : sign >= 0 ? " up" : " down"), s));
    grid.append(c);
  }
  sec.append(h, grid);
  bots.append(sec);
});

const pb = document.querySelector("#pos tbody");
for (const b of D.bots) for (const p of b.positions) {
  const tr = el("tr");
  tr.append(el("td", "l", b.name), el("td", "l", p.market), el("td", "l", p.holding ? "보유 중" : "현금"), el("td", "", won(p.price)));
  pb.append(tr);
}
const tb = document.querySelector("#trades tbody");
for (const t of D.trades) {
  const tr = el("tr");
  const pnl = t.pnl === "" ? "" : (t.pnl >= 0 ? "+" : "") + won(t.pnl);
  tr.append(el("td", "l", t.ts), el("td", "l", t.bot), el("td", "l", t.market), el("td", "l", t.side === "BUY" ? "매수" : "매도"),
            el("td", "", won(t.fill)), el("td", t.pnl === "" ? "" : t.pnl >= 0 ? "up" : "down", pnl));
  tb.append(tr);
}
if (!D.trades.length) document.getElementById("empty").textContent = "아직 매매가 없습니다.";

const legend = document.getElementById("legend");
const DOT = D.labels.length < 3 ? 4 : 0;
const sets = D.bots.map((b, i) => {
  const item = el("span"); const d = el("span", "dot"); d.style.background = color(i);
  item.append(d, document.createTextNode(b.name + " 봇")); legend.append(item);
  return { label: b.name + " 봇", data: b.series, borderColor: color(i), backgroundColor: color(i), borderWidth: 2, pointRadius: DOT, tension: 0.15, spanGaps: true };
});
const hi = el("span"); const hd = el("span", "dot"); hd.style.background = css.getPropertyValue("--hold").trim();
hi.append(hd, document.createTextNode("그냥 들고 있었을 때")); legend.append(hi);
sets.push({ label: "단순 보유", data: D.hold_series, borderColor: css.getPropertyValue("--hold").trim(), borderWidth: 2, pointRadius: DOT, tension: 0.15, borderDash: [5, 4], spanGaps: true });
if (window.Chart) new Chart(document.getElementById("chart"), {
  type: "line",
  data: { labels: D.labels, datasets: sets },
  options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
    plugins: { legend: { display: false } },
    scales: { x: { ticks: { maxTicksLimit: 6, color: css.getPropertyValue("--sub").trim() }, grid: { display: false } },
              y: { ticks: { color: css.getPropertyValue("--sub").trim() }, grid: { color: css.getPropertyValue("--line").trim() } } } },
});
</script>
</body>
</html>
"""


def build(docs_dir, results, updated):
    """results: run_bot.run_one()이 돌려준 봇별 결과 목록."""
    per_bot, all_trades, label_set = [], [], set()
    for r in results:
        eq = read_csv(os.path.join(r["folder"], "equity.csv"))
        tr = read_csv(os.path.join(r["folder"], "trades.csv"))
        seed = float(r["state"]["seed"])
        by_label = {row["ts_kst"]: row for row in eq}
        label_set.update(by_label)
        equity_values = [float(row["equity"]) for row in eq]
        sells = [t for t in tr if t["side"] == "SELL"]
        per_bot.append({
            "name": r["bot"]["name"],
            "equity": r["equity"], "ret": r["equity"] / seed - 1,
            "bench": r["bench"], "bench_ret": r["bench"] / seed - 1,
            "mdd": engine.max_drawdown(equity_values) if equity_values else 0.0,
            "trade_count": len(tr), "round_trips": len(sells),
            "wins": sum(1 for t in sells if float(t["pnl_krw"]) > 0),
            "positions": [{"market": m, "holding": a["qty"] > 0, "price": r["prices"].get(m, 0)}
                          for m, a in r["state"]["accounts"].items()],
            "_rows": by_label,
        })
        for t in tr:
            all_trades.append({"sort": t["ts_utc"], "ts": t["ts_kst"][5:16], "bot": r["bot"]["name"],
                               "market": t["market"], "side": t["side"], "fill": float(t["fill_price"]),
                               "pnl": "" if t["pnl_krw"] == "" else float(t["pnl_krw"])})

    labels = sorted(label_set)
    for b in per_bot:
        rows = b.pop("_rows")
        b["series"] = [round(float(rows[k]["equity"]), 2) if k in rows else None for k in labels]
    first_rows = {row["ts_kst"]: row for row in read_csv(os.path.join(results[0]["folder"], "equity.csv"))}
    hold_series = [round(float(first_rows[k]["bench"]), 2) if k in first_rows else None for k in labels]

    all_trades.sort(key=lambda t: t["sort"], reverse=True)
    for t in all_trades:
        del t["sort"]
    payload = {
        "updated": updated,
        "bots": per_bot,
        "labels": [k[5:16] for k in labels],
        "hold_series": hold_series,
        "trades": all_trades[:30],
    }
    blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    os.makedirs(docs_dir, exist_ok=True)
    with open(os.path.join(docs_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(TEMPLATE.replace("__DATA__", blob))
    return payload
