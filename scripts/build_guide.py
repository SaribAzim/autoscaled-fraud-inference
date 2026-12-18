#!/usr/bin/env python3
"""Builds documents/Project-Guide.pdf and docs/project-flow.pdf.

Figures and charts are read from ml/artifacts/meta.json and the website's replay files, so the
guide always matches the recorded results. Needs a Chromium or Chrome browser to print the pages:
set CHROME to its path if it is not found automatically.

Run from the repo root:  python scripts/build_guide.py
"""
import glob
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPLAY = ROOT / "frontend" / "public" / "replay"
BLUE, ORANGE, RED = "#1d5fc4", "#c2620e", "#b3261e"

CSS = """
@page { size: A4; margin: 18mm 18mm 20mm; @bottom-right { content: counter(page); font: 9pt sans-serif; color: #566272 } }
* { box-sizing: border-box }
body { font: 10.5pt/1.5 "IBM Plex Sans", "Noto Sans", "Liberation Sans", sans-serif; color: #17202b; margin: 0 }
h1 { font-size: 25pt; line-height: 1.15; margin: 0 0 8pt } h2 { font-size: 15pt; margin: 20pt 0 6pt; break-after: avoid }
h3 { font-size: 11pt; margin: 12pt 0 3pt; break-after: avoid } p { margin: 0 0 7pt } .lead { font-size: 12.5pt; color: #566272 }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; font-size: 9.5pt } tr { break-inside: avoid }
th, td { text-align: left; vertical-align: top; padding: 5pt 8pt 5pt 0; border-bottom: .6pt solid #dce1e7 }
th { font-weight: 600 } thead th { color: #566272; font-weight: 500 } .n { text-align: right; font-variant-numeric: tabular-nums }
li { margin-bottom: 4pt } ol, ul { margin: 0 0 8pt; padding-left: 16pt } .muted { color: #566272 }
code, pre { font-family: "IBM Plex Mono", "Liberation Mono", monospace; font-size: 9pt }
pre { background: #f5f7f9; border: .6pt solid #dce1e7; padding: 8pt; white-space: pre-wrap; break-inside: avoid }
figure { margin: 8pt 0 10pt; break-inside: avoid } figcaption { font-weight: 500; font-size: 9.5pt } svg { display: block; width: 100% }
"""


def pct(v):
    return f"{v * 100:.0f}%"


def round_axis(peak):
    """Smallest axis top at or above `peak` whose half is also a round number."""
    unit = 10 ** math.floor(math.log10(peak / 2))
    return next(2 * n * unit for n in (1, 1.5, 2, 3, 4, 5, 6, 8, 10) if 2 * n * unit >= peak)


def line_chart(times, series, title, fmt, limit=None, band=None, w=660, h=125):
    """A small line chart; `series` is [(name, color, values)]."""
    left, right, top, bottom = 58, 8, 8, 18
    end, peak = times[-1], max(v for _, _, vs in series for v in vs if v is not None)
    peak = round_axis(max(peak, limit or 0))

    def x(t):
        return left + t / end * (w - left - right)

    def y(v):
        return h - bottom - v / peak * (h - top - bottom)

    out = [f'<svg viewBox="0 0 {w} {h}" font-size="10" fill="#566272">']
    if band:
        out.append(f'<rect x="{x(band[0]):.1f}" y="{top}" width="{x(band[1]) - x(band[0]):.1f}" '
                   f'height="{h - top - bottom}" fill="#eef2f7"/>')
    for v in (0, peak / 2, peak):
        out.append(f'<line x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#dce1e7"/>'
                   f'<text x="{left - 6}" y="{y(v) + 3:.1f}" text-anchor="end">{fmt(v)}</text>')
    for t in range(0, int(end) + 1, 30):
        out.append(f'<text x="{x(t):.1f}" y="{h - 4}" text-anchor="middle">{t} s</text>')
    if limit:
        out.append(f'<line x1="{left}" x2="{w - right}" y1="{y(limit):.1f}" y2="{y(limit):.1f}" stroke="{RED}" '
                   f'stroke-dasharray="5 4"/><text x="{left + 5}" y="{y(limit) - 4:.1f}" fill="{RED}">alert line</text>')
    for _, color, values in series:
        d, pen = "", False
        for t, v in zip(times, values, strict=True):
            if v is not None:
                d += f"{'L' if pen else 'M'}{x(t):.1f} {y(v):.1f}"
            pen = v is not None
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8"/>')
    out.append("</svg>")
    key = "" if len(series) == 1 else " &nbsp; " + " &nbsp; ".join(
        f'<span style="color:{c}">&#9644;</span> <span class="muted">{n}</span>' for n, c, _ in series)
    return f"<figure><figcaption>{title}{key}</figcaption>{''.join(out)}</figure>"


def flow_svg():
    """The architecture: boxes, then arrows (dashed = scaling signals and metrics)."""
    boxes = [(10, 220, 150, 64, "Replayer", "transaction source"),
             (220, 220, 160, 64, "transactions", "Kafka, 12 partitions"),
             (450, 196, 170, 112, "Scoring pods", "1 to 12"), (450, 30, 170, 64, "KEDA", "autoscaler"),
             (450, 400, 170, 64, "Redis", "card history"), (700, 110, 150, 60, "scores", "every result"),
             (700, 222, 150, 60, "fraud-alerts", "score over limit"),
             (700, 334, 150, 60, "transactions.dlq", "malformed events"),
             (930, 110, 165, 60, "Drift monitor", "live vs reference"), (930, 222, 165, 60, "Alerts API", "FastAPI"),
             (930, 334, 165, 60, "PostgreSQL", "alert history"), (700, 430, 230, 60, "Prometheus + Grafana", "metrics")]
    solid = ["M160 252H218", "M380 252H448", "M535 308V398", "M620 225C660 225 660 140 698 140", "M620 252H698",
             "M620 279C660 279 660 364 698 364", "M850 140H928", "M850 252H928", "M1012 282V332"]
    dashed = ["M300 220V62H448", "M535 94V194", "M600 308V354H640V460H698"]
    out = ['<svg viewBox="0 0 1105 500" font-size="14"><defs><marker id="a" viewBox="0 0 10 10" refX="8" refY="5" '
           'markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#566272"/></marker></defs>']
    for d in solid + dashed:
        dash = ' stroke-dasharray="5 5"' if d in dashed else ""
        out.append(f'<path d="{d}" fill="none" stroke="#566272" stroke-width="1.4"{dash} marker-end="url(#a)"/>')
    for x, y, w, h, name, sub in boxes:
        topic = name in ("transactions", "scores", "fraud-alerts", "transactions.dlq")
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{"#f1f4f8" if topic else "#fff"}" '
                   f'stroke="#8792a1"/><text x="{x + w / 2}" y="{y + h / 2 - 3}" text-anchor="middle" font-size="16" '
                   f'font-weight="600" fill="#17202b">{name}</text><text x="{x + w / 2}" y="{y + h / 2 + 16}" '
                   f'text-anchor="middle" fill="#566272">{sub}</text>')
    for x, y, t in ((310, 140, "backlog and rate"), (545, 148, "sets pod count"), (648, 422, "metrics")):
        out.append(f'<text x="{x}" y="{y}" fill="#566272">{t}</text>')
    return "".join(out) + "</svg>"


def guide_html():
    meta = json.loads((ROOT / "ml/artifacts/meta.json").read_text())
    auto = json.loads((REPLAY / "autoscale.json").read_text())
    drift = json.loads((REPLAY / "drift.json").read_text())
    m, r, u = (meta["test_metrics"][k] for k in ("xgboost", "rules", "xgboost_unseen_cards"))
    s, rows = auto["summary"], auto["samples"]
    times, load_end = [x["t"] for x in rows], s["load_starts_at"] + s["burst_seconds"]
    band = (s["load_starts_at"], load_end)
    rate = f"{round(s['steady_throughput'], -2):,}"
    pods, lag = int(s["peak_pods"]), f"{int(s['max_lag']):,}"
    recover = int(s["lag_recovered_at"] - s["load_starts_at"])
    back = int(s["scale_in_complete_at"] - load_end)
    amount = [x["psi_amount"] for x in drift["samples"]]
    score = [x["psi_score"] for x in drift["samples"]]

    def whole(v):
        return f"{v:,.0f}"

    def chart(key, title):
        return line_chart(times, [(key, BLUE, [x[key] for x in rows])], title, whole, band=band)

    def result(name, x):
        return (f"<tr><th>{name}</th><td class=n>{x['precision']:.3f}</td><td class=n>{x['recall']:.3f}</td>"
                f"<td class=n>{x['tp']:,}</td><td class=n>{x['fn']:,}</td><td class=n>{x['fp']:,}</td></tr>")

    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Autoscaled Fraud Inference: Project Guide</title>
<style>{CSS}</style><body>
<h1>Autoscaled Fraud Inference on Kafka and Kubernetes</h1>
<p class="lead">A plain-language guide to what the project does, how it works and what was measured.</p>

<h2>1. The project in one minute</h2>
<p>This system scores card payments for fraud as they happen. Payments arrive as a stream of messages. A machine
learning model gives each one a risk score, and suspicious payments become alerts with reasons attached.</p>
<p>The system also resizes itself. When payments arrive faster than it can score them, it starts more scoring
workers. When traffic falls, it removes them. Kafka carries the payments, and Kubernetes runs and resizes the workers.</p>
<table><tbody>
<tr><th>{rate} payments per second</th><td>sustained during a load test on one laptop</td></tr>
<tr><th>{s['steady_p95_s']:.2f} seconds</th><td>95th-percentile delay from sending a payment to its score, once caught up</td></tr>
<tr><th>1 to {pods} workers</th><td>added and removed automatically</td></tr>
<tr><th>{pct(m['precision'])} of alerts were real fraud</th><td>while catching {pct(m['recall'])} of all fraud in the test month</td></tr>
</tbody></table>

<h2>2. The problem</h2>
<p>Many fraud checks run in batches, for example overnight. By then the money has moved. Scoring each payment on
arrival closes that gap, but traffic is uneven. A system sized for the busiest moment wastes money the rest of the
time, and one sized for quiet times falls behind when it is busy. The answer is a system that scales itself.</p>

<h2>3. The big picture</h2>
<figure>{flow_svg()}</figure>
<p class="muted">Solid arrows carry payments and results. Dashed arrows carry scaling signals and metrics. Shaded boxes
are Kafka topics, the named channels that messages travel through.</p>

<h2>4. The life of one payment</h2>
<ol>
<li><b>Sent.</b> The replayer publishes the payment to Kafka. Payments from one card always use the same channel partition, so they stay in order.</li>
<li><b>Checked.</b> A worker reads a batch of up to 200 payments. Malformed ones are set aside with the error attached.</li>
<li><b>Given context.</b> The worker loads the card's recent history from Redis and builds {len(meta['feature_names'])} inputs for the model, using the same code as training.</li>
<li><b>Scored.</b> The model returns a risk between 0 and 1.</li>
<li><b>Published.</b> Every score is published. At {meta['threshold']:.2f} or above, an alert is raised with its reasons.</li>
<li><b>Confirmed.</b> Only now does the worker tell Kafka the batch is done. If it crashes earlier, another worker repeats the batch.</li>
<li><b>Used.</b> Alerts are stored in PostgreSQL, and the drift monitor and dashboards update.</li>
</ol>

<h2>5. The parts</h2>
<table><thead><tr><th>Part</th><th>What it is</th><th>What it does here</th></tr></thead><tbody>
<tr><th>Apache Kafka</th><td>A durable, ordered message log</td><td>Carries payments, scores and alerts, and absorbs bursts</td></tr>
<tr><th>Strimzi</th><td>Runs Kafka on Kubernetes</td><td>Builds the Kafka cluster and topics from configuration files</td></tr>
<tr><th>Kubernetes, kind</th><td>Runs and restarts containers; kind runs it on a laptop</td><td>Runs every part of the system</td></tr>
<tr><th>KEDA</th><td>Scales workloads on outside signals</td><td>Sets the number of workers, from 1 to 12</td></tr>
<tr><th>XGBoost</th><td>A decision-tree model for table-shaped data</td><td>Produces the risk score</td></tr>
<tr><th>Redis</th><td>A fast in-memory store</td><td>Holds each card's recent history, so workers hold none</td></tr>
<tr><th>PostgreSQL, FastAPI</th><td>A database and a web framework</td><td>Store alerts without duplicates and serve them</td></tr>
<tr><th>Prometheus, Grafana</th><td>Metrics collection and charts</td><td>Show backlog, speed, delay, workers and drift</td></tr>
<tr><th>MLflow</th><td>Experiment tracking</td><td>Records each training run</td></tr>
</tbody></table>

<h2>6. The data and the model</h2>
<p>The data is real: 590,540 anonymized online payments from Vesta Corporation, released for the IEEE-CIS fraud
detection competition. They span 182 days, and 3.5% are fraud.</p>
<p>Card numbers are not included, so cards are <b>estimated</b> from anonymized fields. Many of the strongest inputs are
counters supplied by Vesta whose exact meaning is not published.</p>
<h3>Training and testing</h3>
<p>The model learned from the first 122 days and was tuned on the next 30. It was tested on the final 30, which it never
saw. It is compared with a set of fixed, hand-written rules.</p>
<table><thead><tr><th>Test month</th><th class=n>Precision</th><th class=n>Recall</th><th class=n>Caught</th><th class=n>Missed</th><th class=n>False alarms</th></tr></thead>
<tbody>{result("Model", m)}{result("Fixed rules", r)}{result("Model, unseen cards only", u)}</tbody></table>
<p class="muted">Precision is the share of alerts that were real fraud. Recall is the share of fraud that was caught.</p>
<p>The alert threshold favors alerts that can be trusted, so most fraud still passes. Lowering it would catch more
fraud and raise more false alarms. The model's overall ranking quality (PR-AUC) is {m['pr_auc']:.3f}; random ranking
would score about {meta['test_fraud_rate']:.3f}.</p>

<h2>7. How it scales</h2>
<p>The payment stream is split into 12 partitions, and each is read by one worker at a time, so up to 12 workers can
share the load. KEDA watches two signals: how many payments are waiting, and how fast new ones arrive. It follows
whichever asks for more workers.</p>
<p>The charts show a {s['burst_seconds']}-second load of {s['burst_rate_per_s']:,} payments per second (shaded).</p>
{chart("lag", "Payments waiting")}{chart("pods", "Workers")}{chart("throughput", "Payments scored per second")}
<p>The backlog peaked at {lag} and was nearly cleared {recover} seconds after the load began. The system then kept pace.
It returned to one worker about {back} seconds after the load ended. Scaling is not instant: while new workers were
starting, the delay rose to nearly 30 seconds.</p>

<h2>8. Watching for change</h2>
<p>A model becomes less reliable when payments stop resembling the data it learned from. The drift monitor measures that
difference with the population stability index (PSI). Zero means no difference, and above 0.25 it raises an alert.</p>
{line_chart([x["t"] for x in drift["samples"]], [("Payment amount", BLUE, amount), ("Model score", ORANGE, score)],
            "Difference from the reference data (PSI)", lambda v: f"{v:.1f}", limit=0.25)}
<p>In this test every amount was tripled partway through, and 40% of payments switched to another product type. The amount
index jumped to {max(amount):.1f}. The model's scores barely changed, so watching scores alone would have missed it.</p>

<h2>9. Reliability</h2>
<table><tbody>
<tr><th>A worker crashes</th><td>Unconfirmed batches are repeated by another worker, and repeated alerts are removed.</td></tr>
<tr><th>A malformed payment arrives</th><td>It is set aside with the error, and processing continues.</td></tr>
<tr><th>Workers are added or removed</th><td>Card history is in Redis, so nothing is lost.</td></tr>
<tr><th>Live and offline results differ</th><td>Checked directly: the same 263 alerts with identical scores in an 18,000-payment test.</td></tr>
</tbody></table>

<h2>10. What went wrong, and the fixes</h2>
<ol>
<li><b>Workers stalled when others joined.</b> A newer Kafka group protocol fixed it.</li>
<li><b>The system scaled in too early.</b> Watching the arrival rate as well as the backlog fixed it.</li>
<li><b>Explaining alerts was too slow.</b> It used about 60% of each worker's time. A faster approximation fixed it without changing any score.</li>
<li><b>The deployed model was not quite the tested one.</b> It kept extra trees from training. The saved model is now the one that is measured.</li>
<li><b>Drift alarms fired on normal data.</b> Better reference data and inputs that need no long history fixed it.</li>
</ol>

<h2>11. Limits</h2>
<ul>
<li>Cards are estimated, so some histories are split or merged.</li>
<li>The project's own card-history inputs add almost nothing to accuracy on this data, because Vesta's counters already cover it.</li>
<li>Everything ran on one laptop with a single Kafka broker. Losing the broker was not tested.</li>
<li>The demo services have no login and are meant for local use.</li>
</ul>

<h2>12. Running it</h2>
<p>Download <code>train_transaction.csv</code> from the IEEE-CIS competition on Kaggle into <code>data/raw/ieee/</code>,
then run the commands below. The README lists the dashboard, alerts and website addresses.</p>
<pre>uv sync
make up                             # build everything
make burst RATE=20000 DURATION=90   # send a traffic burst
make shift                          # send shifted data
make status                         # workers and autoscaler
make pause                          # stop the cluster (make resume starts it)
make down                           # delete the cluster</pre>
</body></html>"""


def flow_html():
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Autoscaled Fraud Inference: payment flow</title>
<style>{CSS} @page {{ size: A4 landscape; margin: 14mm }} h1 {{ font-size: 18pt }}</style><body>
<h1>How a payment flows from arrival to alert</h1>
<p class="muted">Solid arrows: payments and results. Dashed arrows: scaling signals and metrics. Shaded: Kafka topics.</p>
{flow_svg()}</body></html>"""


def find_browser():
    names = ["chromium", "chromium-browser", "google-chrome", "google-chrome-stable"]
    cached = sorted(glob.glob(str(Path.home() / ".cache/ms-playwright/chromium*/*/chrome*")))
    options = [os.environ.get("CHROME"), *map(shutil.which, names),
               *(c for c in cached if Path(c).name in ("chrome", "chrome-headless-shell"))]
    found = next((o for o in options if o), None)
    if not found:
        raise SystemExit("No Chromium or Chrome found. Set CHROME=/path/to/browser.")
    return found


def print_pdf(browser, html, out):
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(html)
        subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp}/profile",
                        f"--print-to-pdf={out}", page.as_uri()], check=True, capture_output=True, timeout=60)
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")


def main():
    browser = find_browser()
    print_pdf(browser, guide_html(), ROOT / "documents" / "Project-Guide.pdf")
    print_pdf(browser, flow_html(), ROOT / "docs" / "project-flow.pdf")


if __name__ == "__main__":
    main()
