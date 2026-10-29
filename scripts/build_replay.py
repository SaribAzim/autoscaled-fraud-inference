#!/usr/bin/env python3
"""Builds the JSON files the public frontend replays, from REAL outputs of this project:
  - stream.json     scored test transactions (model scores + reasons) from data/raw/test_scored.csv
  - autoscale.json  the recorded KEDA run         (data/runs/autoscale.json)
  - drift.json      the recorded drift run        (data/runs/drift.json)
  - model.json      training metrics and feature importance (ml/artifacts/meta.json)
Nothing here is invented: the frontend only plays back what the system actually produced.
Run from the repo root:  python scripts/build_replay.py
"""
import csv
import importlib.util
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml"))
from features import CardState, process  # noqa: E402

OUT = ROOT / "frontend" / "public" / "replay"
WINDOW = 360


def load_explain():
    spec = importlib.util.spec_from_file_location("inference_app", ROOT / "services" / "inference" / "app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.explain


def build_stream(threshold, explain):
    scored = {}
    with open(ROOT / "data/raw/test_scored.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            scored[int(r["txn_id"])] = float(r["score"])
    states, rows = {}, []
    with open(ROOT / "data/raw/transactions.csv", newline="") as fh:   # full history, as in training
        for r in csv.DictReader(fh):
            for k in ("amount", "lat", "lon", "home_lat", "home_lon"):
                r[k] = float(r[k])
            r["ts"], r["age"], r["txn_id"] = int(r["ts"]), int(r["age"]), int(r["txn_id"])
            feats = process(r, states.setdefault(r["card_id"], CardState()))
            if r["txn_id"] in scored:
                score = scored[r["txn_id"]]
                rows.append({"id": r["txn_id"], "ts": r["ts"], "card": r["card_id"], "amount": r["amount"],
                             "category": r["category"], "score": round(score, 4), "alert": score >= threshold,
                             "fraud": int(r["is_fraud"]), "reasons": explain(feats) if score >= threshold else []})
    # choose the window with the most alerts (and a fair share of true fraud) so the demo is lively
    best, best_i = -1, 0
    for i in range(0, len(rows) - WINDOW, 20):
        w = rows[i:i + WINDOW]
        val = sum(1 for x in w if x["alert"]) + 2 * sum(1 for x in w if x["alert"] and x["fraud"])
        if val > best:
            best, best_i = val, i
    return rows[best_i:best_i + WINDOW]


def build_autoscale():
    run = json.loads((ROOT / "data/runs/autoscale.json").read_text())
    s = run["samples"]
    first_load = next(x["t"] for x in s if (x["throughput"] or 0) > 500 or (x["lag"] or 0) > 1000)
    peak = max(s, key=lambda x: x["pods"] or 0)
    max_lag = max(s, key=lambda x: x["lag"] or 0)
    # steady state = at peak pod count and still serving the full burst rate
    stable = [x for x in s if x["pods"] == peak["pods"] and 19000 < (x["throughput"] or 0) < 21000
              and (x["lag"] or 1e9) < 2000]
    recovered = next(x["t"] for x in s if x["t"] > max_lag["t"] and (x["lag"] or 1e9) < 5000)
    loaded = [x for x in s if (x["throughput"] or 0) > 15000]
    after = loaded[-1]["t"] if loaded else 0
    scale_in_end = next((x["t"] for x in s if x["t"] > after and x["pods"] == 1), None)
    summary = {
        "burst_rate_per_s": 20000, "burst_seconds": 90, "load_starts_at": first_load,
        "peak_pods": peak["pods"], "peak_pods_at": peak["t"],
        "max_lag": max_lag["lag"], "lag_recovered_at": recovered,
        "steady_throughput": round(sum(x["throughput"] for x in stable) / len(stable)) if stable else None,
        "steady_p95_s": round(statistics.median([x["p95"] for x in stable if x["p95"]] or [0]), 3),
        "max_lag_at": max_lag["t"],
        "scale_in_complete_at": scale_in_end,
    }
    return {"interval_s": run["interval_s"], "samples": s, "summary": summary}


def build_drift():
    run = json.loads((ROOT / "data/runs/drift.json").read_text())
    s = run["samples"]
    shift_at = next(x["t"] for x in s if (x["psi_amount"] or 0) > 0.25)
    return {"interval_s": run["interval_s"], "samples": s, "shift_detected_at": shift_at, "threshold": 0.25}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((ROOT / "ml/artifacts/meta.json").read_text())
    explain = load_explain()
    stream = build_stream(meta["threshold"], explain)
    (OUT / "stream.json").write_text(json.dumps({"threshold": meta["threshold"], "events": stream}))
    (OUT / "autoscale.json").write_text(json.dumps(build_autoscale()))
    (OUT / "drift.json").write_text(json.dumps(build_drift()))
    (OUT / "model.json").write_text(json.dumps({
        "threshold": meta["threshold"], "test_rows": meta["test_rows"], "test_fraud_rate": meta["test_fraud_rate"],
        "xgboost": meta["test_metrics"]["xgboost"], "rules": meta["test_metrics"]["rules"],
        "importance": meta["feature_importance"][:8]}))
    a = json.loads((OUT / "autoscale.json").read_text())["summary"]
    print(f"stream: {len(stream)} events, {sum(e['alert'] for e in stream)} alerts, "
          f"{sum(e['alert'] and e['fraud'] for e in stream)} true")
    print("autoscale summary:", a)


if __name__ == "__main__":
    main()
