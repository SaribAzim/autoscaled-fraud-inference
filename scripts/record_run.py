#!/usr/bin/env python3
"""Samples the running system every few seconds (via Prometheus, through the Kubernetes API
proxy) and writes a JSON timeline. Used to measure the autoscaling run and to produce the
recorded run that the public frontend replays.

  scripts/record_run.py --duration 300 --out data/runs/autoscale.json
"""
import argparse
import json
import subprocess
import time
import urllib.parse

PROM = "/api/v1/namespaces/fraud/services/prometheus:9090/proxy/api/v1/query?query="
QUERIES = {
    "lag": 'sum(kafka_consumergroup_lag{consumergroup="fraud-scorer",topic="transactions"})',
    "pods": 'count(up{job="pods",app="inference"} == 1)',
    "throughput": "sum(rate(fraud_events_processed_total[15s]))",
    "p50": "histogram_quantile(0.5, sum by (le) (rate(fraud_e2e_latency_seconds_bucket[15s])))",
    "p95": "histogram_quantile(0.95, sum by (le) (rate(fraud_e2e_latency_seconds_bucket[15s])))",
    "alerts_per_s": "sum(rate(fraud_alerts_total[15s]))",
    "dlq_per_s": "sum(rate(fraud_dlq_total[15s]))",
    "psi_score": 'fraud_drift_psi{feature="score"}',
    "psi_amount": 'fraud_drift_psi{feature="amount"}',
}


def query(expr):
    raw = subprocess.run(["kubectl", "get", "--raw", PROM + urllib.parse.quote(expr)],
                         capture_output=True, text=True, timeout=20)
    try:
        res = json.loads(raw.stdout)["data"]["result"]
        v = float(res[0]["value"][1]) if res else None
        return None if v is None or v != v else round(v, 4)
    except (ValueError, KeyError, IndexError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=int, default=300)
    ap.add_argument("--interval", type=float, default=3)
    ap.add_argument("--out", default="data/runs/run.json")
    args = ap.parse_args()
    t0, samples = time.time(), []
    while time.time() - t0 < args.duration:
        tick = time.time()
        row = {"t": round(tick - t0, 1)}
        row.update({name: query(expr) for name, expr in QUERIES.items()})
        samples.append(row)
        time.sleep(max(args.interval - (time.time() - tick), 0))
    out = {"interval_s": args.interval, "samples": samples}
    import pathlib
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(out))
    print(f"wrote {len(samples)} samples to {args.out}")


if __name__ == "__main__":
    main()
