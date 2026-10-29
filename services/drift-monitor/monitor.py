"""Watches the `scores` topic and reports data drift as PSI against the training baseline.

PSI (population stability index) compares the live distribution of the model score and
of a few key features with the histogram saved at training time. Rule of thumb:
< 0.1 stable, 0.1-0.25 moderate shift, > 0.25 significant shift (retrain / investigate).
"""
import bisect
import json
import logging
import math
import os
import signal
import time
from collections import deque

from confluent_kafka import Consumer
from prometheus_client import Gauge, start_http_server

logging.basicConfig(level=logging.INFO, format="%(asctime)s drift %(message)s")
log = logging.getLogger()
BOOT = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
BASELINE = os.environ.get("BASELINE_PATH", "/app/artifacts/baseline.json")
WINDOW = int(os.environ.get("WINDOW", "3000"))
MIN_EVENTS = int(os.environ.get("MIN_EVENTS", "500"))
INTERVAL = float(os.environ.get("INTERVAL", "10"))
THRESHOLD = 0.25

PSI = Gauge("fraud_drift_psi", "Population stability index vs training data", ["feature"])
SIZE = Gauge("fraud_drift_window_size", "Events in the drift window")
ALERT = Gauge("fraud_drift_alert", "1 when PSI exceeds 0.25", ["feature"])
running = True
signal.signal(signal.SIGTERM, lambda *_: globals().update(running=False))


def psi(values, base):
    inner = [e for e in base["edges"] if e is not None]
    counts = [0] * (len(inner) + 1)
    for v in values:
        counts[bisect.bisect_right(inner, v)] += 1
    total = max(len(values), 1)
    score = 0.0
    for c, e in zip(counts, base["props"], strict=True):
        a, e = max(c / total, 1e-4), max(e, 1e-4)
        score += (a - e) * math.log(a / e)
    return score


def main():
    base = json.load(open(BASELINE))
    start_http_server(8000)
    c = Consumer({"bootstrap.servers": BOOT, "group.id": "drift-monitor",
                  "auto.offset.reset": "latest", "enable.auto.commit": True})
    c.subscribe(["scores"])
    win = deque(maxlen=WINDOW)
    last = time.time()
    while running:
        for m in c.consume(num_messages=500, timeout=1.0):
            if not m.error():
                win.append(json.loads(m.value()))
        if time.time() - last >= INTERVAL and len(win) >= MIN_EVENTS:
            last = time.time()
            series = {"score": [w["score"] for w in win]}
            for name in base:
                if name != "score":
                    series[name] = [w["features"][name] for w in win]
            SIZE.set(len(win))
            report = {}
            for name, vals in series.items():
                p = psi(vals, base[name])
                PSI.labels(name).set(p)
                ALERT.labels(name).set(1 if p > THRESHOLD else 0)
                report[name] = round(p, 3)
            log.info("window=%d psi=%s", len(win), report)
    c.close()


if __name__ == "__main__":
    main()
