"""Scores transactions from Kafka with XGBoost and publishes scores and alerts.

Pipeline per batch: consume -> validate (bad -> DLQ) -> load card state from Redis
-> compute features (shared ml/features.py) -> XGBoost score -> publish to
`scores` (all) and `fraud-alerts` (score >= threshold) -> save state -> commit offsets.
Offsets are committed only after results are published: at-least-once delivery.
The pods are stateless (card history lives in Redis), so KEDA can scale them freely.
"""
import json
import logging
import os
import signal
import socket
import time

import numpy as np
import redis
import xgboost as xgb
from confluent_kafka import Consumer, KafkaError, Producer
from features import CATEGORY_INDEX, FEATURE_NAMES, CardState, process, to_vector, validate
from prometheus_client import Counter, Gauge, Histogram, start_http_server

logging.basicConfig(level=logging.INFO, format="%(asctime)s inference %(message)s")
log = logging.getLogger()

BOOT = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
GROUP = os.environ.get("GROUP_ID", "fraud-scorer")
IN_TOPIC = os.environ.get("IN_TOPIC", "transactions")
MODEL_DIR = os.environ.get("MODEL_DIR", "/app/artifacts")
BATCH = int(os.environ.get("BATCH", "200"))
POD = os.environ.get("HOSTNAME", socket.gethostname())
STATE_TTL = 7 * 86400
# No feature here may depend on long card history: a replay starts with an empty Redis, which
# made secs_since_last report drift (PSI ~1) on normal data.
DRIFT_FEATURES = ["amount", "cnt_1h", "cnt_24h", "C13"]
TOP_FACTORS = 3

PROCESSED = Counter("fraud_events_processed_total", "Transactions scored")
ALERTS = Counter("fraud_alerts_total", "Transactions at or above the alert threshold")
DLQ = Counter("fraud_dlq_total", "Events sent to the dead-letter topic")
E2E = Histogram("fraud_e2e_latency_seconds", "Producer send to score published",
                buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60))
BATCH_T = Histogram("fraud_batch_seconds", "Time to process one batch",
                    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5))
ASSIGNED = Gauge("fraud_assigned_partitions", "Partitions assigned to this pod")

running = True
signal.signal(signal.SIGTERM, lambda *_: globals().update(running=False))
signal.signal(signal.SIGINT, lambda *_: globals().update(running=False))


def factor_label(name):
    if name[0] in "CD" and name[1:].isdigit():
        return f"Vesta {'counter' if name[0] == 'C' else 'day gap'} {name}"
    return name.replace("_", " ")


def top_factors(contribs, k=TOP_FACTORS):
    """Names of the features that pushed this payment's score up the most (approximate contributions)."""
    order = sorted(range(len(FEATURE_NAMES)), key=lambda i: -contribs[i])
    return [FEATURE_NAMES[i] for i in order[:k] if contribs[i] > 0]


def explain(f, factors=()):
    """Plain-language reasons for an alert. Only signals that raised the fraud rate clearly in the
    training period are named; the model's own top factors are always listed."""
    out = []
    if f["cnt_10m"] >= 3:
        out.append(f"velocity: {int(f['cnt_10m']) + 1} payments in 10 minutes")
    if f["category"] == CATEGORY_INDEX["C"]:
        out.append("product C (about 3x the average fraud rate)")
    if f["email_match"] == 1:
        out.append("same payer and recipient email domain")
    if factors:
        out.append("top model factors: " + ", ".join(factor_label(n) for n in factors))
    return out or ["model score only"]


def main():
    booster = xgb.Booster()
    booster.load_model(os.path.join(MODEL_DIR, "model.json"))
    meta = json.load(open(os.path.join(MODEL_DIR, "meta.json")))
    assert meta["feature_names"] == FEATURE_NAMES, "model/feature mismatch"
    threshold = meta["threshold"]
    log.info("model loaded, threshold=%.4f, pod=%s", threshold, POD)

    r = redis.Redis.from_url(REDIS_URL)
    consumer = Consumer({
        "bootstrap.servers": BOOT, "group.id": GROUP, "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
        # KIP-848 group protocol: the broker coordinates assignments, so adding pods does not
        # stop the whole group (the classic protocol stalled while KEDA added pods).
        "group.protocol": "consumer",
        "max.poll.interval.ms": 300000,
    })
    producer = Producer({"bootstrap.servers": BOOT, "linger.ms": 10, "compression.type": "lz4"})
    consumer.subscribe([IN_TOPIC],
                       on_assign=lambda c, p: ASSIGNED.set(len(c.assignment()) + len(p)),
                       on_revoke=lambda c, p: ASSIGNED.set(max(len(c.assignment()) - len(p), 0)))
    start_http_server(8000)

    while running:
        msgs = consumer.consume(num_messages=BATCH, timeout=0.5)
        if not msgs:
            continue
        t0 = time.time()
        txns = []
        for m in msgs:
            if m.error():
                if m.error().code() != KafkaError._PARTITION_EOF:
                    log.warning("kafka error: %s", m.error())
                continue
            try:
                txn = json.loads(m.value())
                err = validate(txn)
            except (ValueError, TypeError) as exc:
                txn, err = None, f"unparseable json: {exc}"
            if err:
                producer.produce("transactions.dlq", key=m.key(), value=json.dumps(
                    {"error": err, "raw": (m.value() or b"").decode("utf-8", "replace")[:500]}))
                DLQ.inc()
                continue
            txns.append(txn)

        if txns:
            keys = {t["card_id"]: f"card:{t['card_id']}" for t in txns}
            raws = r.mget(list(keys.values()))
            states = {cid: CardState.from_json(raw) for cid, raw in zip(keys, raws, strict=True)}
            feats = [process(t, states[t["card_id"]]) for t in txns]
            X = np.array([to_vector(f) for f in feats], dtype=np.float32)
            scores = booster.predict(xgb.DMatrix(X, feature_names=FEATURE_NAMES))
            flagged = [i for i, s in enumerate(scores) if s >= threshold]
            contribs = {}
            if flagged:  # per-alert explanations; only alerts pay this cost
                # Approximate contributions: exact SHAP took ~60% of a pod's CPU; this is ~9x faster and
                # names the same top factor for 82% of alerts. It never affects the score itself.
                c = booster.predict(xgb.DMatrix(X[flagged], feature_names=FEATURE_NAMES),
                                    pred_contribs=True, approx_contribs=True)
                contribs = {i: row for i, row in zip(flagged, c, strict=True)}
            now = time.time()
            for i, (t, f, s) in enumerate(zip(txns, feats, scores, strict=True)):
                s = float(s)
                alert = s >= threshold
                out = {"txn_id": t["txn_id"], "card_id": t["card_id"], "ts": t["ts"],
                       "amount": t["amount"], "category": t["category"], "score": round(s, 5),
                       "alert": alert, "label": t.get("is_fraud"), "sent_at": t.get("sent_at"),
                       "scored_at": now, "pod": POD,
                       "features": {k: round(float(f[k]), 3) for k in DRIFT_FEATURES}}
                producer.produce("scores", key=t["card_id"], value=json.dumps(out))
                if alert:
                    out["reasons"] = explain(f, top_factors(contribs[i]))
                    producer.produce("fraud-alerts", key=t["card_id"], value=json.dumps(out))
                    ALERTS.inc()
                if t.get("sent_at"):
                    E2E.observe(max(now - t["sent_at"], 0))
            pipe = r.pipeline()
            for cid, st in states.items():
                pipe.set(keys[cid], st.to_json(), ex=STATE_TTL)
            pipe.execute()
            PROCESSED.inc(len(txns))

        producer.flush(10)
        consumer.commit(asynchronous=False)
        BATCH_T.observe(time.time() - t0)

    log.info("shutting down")
    consumer.close()


if __name__ == "__main__":
    main()
