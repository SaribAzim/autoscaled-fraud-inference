"""Replays the held-out test transactions into Kafka at a controllable rate.

Env: KAFKA_BOOTSTRAP, TOPIC, DATA_PATH, RATE (msgs/s, 0 = as fast as possible),
DURATION (seconds, 0 = one pass), LOOP (1 = repeat the data, advancing event time),
MODE (normal | shift), RUN_ID, BAD_RATIO (fraction of malformed events, to exercise the DLQ).
MODE=shift distorts amounts and categories so the drift monitor has something to detect.
"""
import csv
import json
import logging
import os
import random
import signal
import time

from confluent_kafka import Producer

logging.basicConfig(level=logging.INFO, format="%(asctime)s replayer %(message)s")
log = logging.getLogger()

BOOT = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
TOPIC = os.environ.get("TOPIC", "transactions")
DATA = os.environ.get("DATA_PATH", "/data/test_scored.csv")
RATE = float(os.environ.get("RATE", "100"))
DURATION = float(os.environ.get("DURATION", "0"))
LOOP = os.environ.get("LOOP", "0") == "1"
MODE = os.environ.get("MODE", "normal")
BAD_RATIO = float(os.environ.get("BAD_RATIO", "0.001"))
RUN_ID = int(os.environ.get("RUN_ID", "0"))  # keeps txn_ids unique across separate replay runs

running = True
signal.signal(signal.SIGTERM, lambda *_: globals().update(running=False))
signal.signal(signal.SIGINT, lambda *_: globals().update(running=False))


def load(path):
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            rows.append({
                "txn_id": int(r["txn_id"]), "ts": int(r["ts"]), "card_id": r["card_id"],
                "merchant_id": r["merchant_id"], "category": r["category"],
                "amount": float(r["amount"]), "lat": float(r["lat"]), "lon": float(r["lon"]),
                "home_lat": float(r["home_lat"]), "home_lon": float(r["home_lon"]),
                "age": int(r["age"]), "is_fraud": int(r["is_fraud"]),
            })
    rows.sort(key=lambda r: (r["ts"], r["txn_id"]))
    return rows


def main():
    rows = load(DATA)
    span = rows[-1]["ts"] - rows[0]["ts"] + 3600
    log.info("loaded %d rows, mode=%s rate=%s loop=%s duration=%s", len(rows), MODE, RATE, LOOP, DURATION)
    p = Producer({"bootstrap.servers": BOOT, "linger.ms": 20, "batch.num.messages": 10000,
                  "compression.type": "lz4", "queue.buffering.max.messages": 500000})
    errors = [0]

    def on_delivery(err, _msg):
        if err:
            errors[0] += 1

    sent, start, last_log, loop_i = 0, time.time(), time.time(), 0
    while running:
        for r in rows:
            if not running:
                break
            msg = dict(r)
            msg["ts"] += loop_i * span
            msg["txn_id"] += loop_i * 10_000_000 + RUN_ID * 10_000_000_000
            if MODE == "shift":
                msg["amount"] = round(msg["amount"] * 3.0, 2)
                if random.random() < 0.4:
                    msg["category"] = "electronics"
            msg["sent_at"] = time.time()
            value = json.dumps(msg)
            if random.random() < BAD_RATIO:
                value = json.dumps({"txn_id": msg["txn_id"], "card_id": "bad", "amount": "oops"})
            while True:
                try:
                    p.produce(TOPIC, key=msg["card_id"], value=value, on_delivery=on_delivery)
                    break
                except BufferError:
                    p.poll(0.2)
            sent += 1
            if sent % 200 == 0:
                p.poll(0)
                if RATE > 0:
                    ahead = sent / RATE - (time.time() - start)
                    if ahead > 0:
                        time.sleep(ahead)
                now = time.time()
                if now - last_log >= 5:
                    log.info("sent=%d rate=%.0f/s errors=%d", sent, sent / (now - start), errors[0])
                    last_log = now
                if DURATION and now - start >= DURATION:
                    globals()["running"] = False
        if not LOOP:
            break
        loop_i += 1
    p.flush(30)
    elapsed = time.time() - start
    log.info("done: sent=%d in %.1fs (%.0f/s) delivery_errors=%d", sent, elapsed, sent / max(elapsed, 1e-9), errors[0])


if __name__ == "__main__":
    main()
