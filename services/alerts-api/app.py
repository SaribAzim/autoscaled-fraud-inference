"""Stores fraud alerts in Postgres and serves them over HTTP.

Two Kafka consumers run in background threads:
  - `fraud-alerts` -> Postgres (deduplicated by txn_id, so redeliveries are harmless)
  - `scores`       -> in-memory counters for the live statistics endpoint
Endpoints: /healthz, /alerts, /stats, /stream (alerts as server-sent events),
/stream/scores (a sample of all scored payments, for the frontend's live mode), / (status page).
CORS allows only the local frontend dev server (FRONTEND_ORIGINS), for local use.
"""
import asyncio
import json
import logging
import os
import random
import threading
import time
from collections import deque

import psycopg
from confluent_kafka import Consumer
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s alerts-api %(message)s")
log = logging.getLogger()
BOOT = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
DSN = os.environ.get("DATABASE_URL", "postgresql://fraud:fraud@localhost:5432/fraud")

ORIGINS = os.environ.get("FRONTEND_ORIGINS", "http://localhost:3001,http://127.0.0.1:3001").split(",")
SAMPLE_PER_SEC = float(os.environ.get("SAMPLE_PER_SEC", "5"))

app = FastAPI(title="Fraud alerts API")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET"], allow_headers=[])
# Recent scored payments for /stream/scores: (sequence number, event). At 20,000 events/s only a
# small random sample is kept, enough for a readable feed.
recent_scores: deque = deque(maxlen=500)
score_seq = [0]
stats = {"scored": 0, "labeled_fraud": 0, "alerts": 0, "true_alerts": 0,
         "scored_per_sec": 0.0, "started_at": time.time()}
stats_lock = threading.Lock()
stop = threading.Event()


def connect(retries=60):
    for _ in range(retries):
        try:
            return psycopg.connect(DSN, autocommit=True)
        except psycopg.OperationalError as exc:
            log.info("waiting for postgres (%s)", str(exc).splitlines()[0])
            time.sleep(2)
    raise RuntimeError("postgres unavailable")


def init_db():
    with connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS alerts (
            id BIGSERIAL PRIMARY KEY, txn_id BIGINT UNIQUE, card_id TEXT, ts BIGINT,
            amount DOUBLE PRECISION, category TEXT, score DOUBLE PRECISION,
            reasons JSONB, label SMALLINT, pod TEXT, created_at TIMESTAMPTZ DEFAULT now())""")


def consumer(group, topic):
    return Consumer({"bootstrap.servers": BOOT, "group.id": group, "auto.offset.reset": "earliest",
                     "enable.auto.commit": True})


def alerts_worker():
    c = consumer("alerts-api", "fraud-alerts")
    c.subscribe(["fraud-alerts"])
    conn = connect()
    while not stop.is_set():
        batch = c.consume(num_messages=200, timeout=1.0)
        rows = []
        for m in batch:
            if m.error():
                continue
            a = json.loads(m.value())
            rows.append((a["txn_id"], a["card_id"], a["ts"], a["amount"], a.get("category"),
                         a["score"], json.dumps(a.get("reasons", [])), a.get("label"), a.get("pod")))
        if rows:
            with conn.cursor() as cur:
                cur.executemany("""INSERT INTO alerts (txn_id, card_id, ts, amount, category, score,
                    reasons, label, pod) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s)
                    ON CONFLICT (txn_id) DO NOTHING""", rows)
            with stats_lock:
                stats["alerts"] += len(rows)
                stats["true_alerts"] += sum(1 for r in rows if r[7] == 1)
    c.close()


def scores_worker():
    c = consumer("alerts-api-stats", "scores")
    c.subscribe(["scores"])
    window_start, window_n = time.time(), 0
    while not stop.is_set():
        batch = c.consume(num_messages=500, timeout=1.0)
        n = fraud = 0
        keep = SAMPLE_PER_SEC / max(stats["scored_per_sec"], SAMPLE_PER_SEC)  # sampling probability
        for m in batch:
            if m.error():
                continue
            n += 1
            ev = json.loads(m.value())
            if ev.get("label") == 1:
                fraud += 1
            if random.random() < keep:
                score_seq[0] += 1
                recent_scores.append((score_seq[0], {k: ev.get(k) for k in (
                    "txn_id", "card_id", "ts", "amount", "category", "score", "alert", "label", "pod")}))
        window_n += n
        now = time.time()
        with stats_lock:
            stats["scored"] += n
            stats["labeled_fraud"] += fraud
            if now - window_start >= 3:
                stats["scored_per_sec"] = round(window_n / (now - window_start), 1)
                window_start, window_n = now, 0
    c.close()


@app.on_event("startup")
def startup():
    init_db()
    for fn in (alerts_worker, scores_worker):
        threading.Thread(target=fn, daemon=True).start()


@app.on_event("shutdown")
def shutdown():
    stop.set()


@app.get("/healthz")
def healthz():
    return {"ok": True}


def alert_rows(limit, after_id=0):
    with connect() as conn:
        cur = conn.execute("""SELECT id, txn_id, card_id, ts, amount, category, score, reasons, label, pod
            FROM alerts WHERE id > %s ORDER BY id DESC LIMIT %s""", (after_id, limit))
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


@app.get("/alerts")
def alerts(limit: int = Query(50, ge=1, le=500)):
    return alert_rows(limit)


@app.get("/stats")
def get_stats():
    with stats_lock:
        s = dict(stats)
    s["alert_precision"] = round(s["true_alerts"] / s["alerts"], 4) if s["alerts"] else None
    s["alert_recall"] = round(s["true_alerts"] / s["labeled_fraud"], 4) if s["labeled_fraud"] else None
    return s


@app.get("/stream")
async def stream():
    async def gen():
        last = (alert_rows(1) or [{"id": 0}])[0]["id"]
        while True:
            for row in reversed(await asyncio.to_thread(alert_rows, 100, last)):
                last = max(last, row["id"])
                yield f"data: {json.dumps(row)}\n\n"
            yield ": keepalive\n\n"
            await asyncio.sleep(1)
    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/stream/scores")
async def stream_scores():
    async def gen():
        last = score_seq[0]
        while True:
            for seq, ev in list(recent_scores):
                if seq > last:
                    last = seq
                    yield f"data: {json.dumps(ev)}\n\n"
            yield ": keepalive\n\n"
            await asyncio.sleep(0.2)
    return StreamingResponse(gen(), media_type="text/event-stream")


PAGE = (
    "<!doctype html><title>Fraud alerts</title>"
    '<body style="font:14px system-ui;background:#0b1020;color:#e6e9f2;padding:24px">'
    "<h2>Fraud alerts (live)</h2><pre id=s></pre><pre id=a></pre><script>"
    "async function t(){"
    "const s=await (await fetch('/stats')).json();"
    "document.getElementById('s').textContent=JSON.stringify(s,null,1);"
    "const a=await (await fetch('/alerts?limit=15')).json();"
    "document.getElementById('a').textContent=a.map(x=>"
    "`#${x.txn_id} ${x.card_id} $${x.amount} score=${x.score} ${x.reasons.join('; ')}`).join('\\n')}"
    "t();setInterval(t,2000)</script>"
)


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE
