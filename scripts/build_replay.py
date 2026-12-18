#!/usr/bin/env python3
"""Builds the JSON files the public frontend replays, from REAL outputs of this project:
  - stream.json     scored test transactions (model scores + reasons) from data/raw/test_scored.csv
  - autoscale.json  the recorded KEDA run         (data/runs/autoscale.json)
  - drift.json      the recorded drift run        (data/runs/drift.json)
  - model.json      training metrics and feature importance (ml/artifacts/meta.json)
The scores, alerts, reasons and measurements are what the system actually produced.

The payments come from a Kaggle competition and must not be republished, so stream.json never
holds a source row: amounts are rounded to whole dollars, cards are renamed card-001, card-002...,
ids and times are replaced by a counter, and product, email, card and region fields are left out.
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
import numpy as np  # noqa: E402
import xgboost as xgb  # noqa: E402
from features import FEATURE_NAMES, CardState, event_from_row, process, to_vector  # noqa: E402

OUT = ROOT / "frontend" / "public" / "replay"
WINDOW = 360


def load_inference():
    spec = importlib.util.spec_from_file_location("inference_app", ROOT / "services" / "inference" / "app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pick_window(rows, precision):
    """The liveliest stretch whose alert precision is close to the model's real test precision,
    so the counter on the site does not look better (or worse) than the model is."""
    best, best_i = -1, None
    for i in range(0, len(rows) - WINDOW, 20):
        alerts = [x for x in rows[i:i + WINDOW] if x["alert"]]
        if not alerts or abs(sum(x["fraud"] for x in alerts) / len(alerts) - precision) > 0.05:
            continue
        if len(alerts) > best:
            best, best_i = len(alerts), i
    if best_i is None:
        raise SystemExit("no representative window found")
    return rows[best_i:best_i + WINDOW]


def build_stream(meta, app):
    threshold = meta["threshold"]
    with open(ROOT / "data/raw/test_scored.csv", newline="") as fh:
        scored = {int(r["txn_id"]): float(r["score"]) for r in csv.DictReader(fh)}
    states, rows = {}, []
    with open(ROOT / "data/raw/transactions.csv", newline="") as fh:   # full history, as in training
        for r in csv.DictReader(fh):
            e = event_from_row(r)
            feats = process(e, states.setdefault(e["card_id"], CardState()))
            if e["txn_id"] in scored:
                score = scored[e["txn_id"]]
                rows.append({"card": e["card_id"], "amount": e["amount"], "score": score,
                             "alert": score >= threshold, "fraud": e["is_fraud"], "feats": feats})
    window = pick_window(rows, meta["test_metrics"]["xgboost"]["precision"])
    booster = xgb.Booster()
    booster.load_model(str(ROOT / "ml/artifacts/model.json"))
    cards, out = {}, []
    for i, x in enumerate(window):
        reasons = []
        if x["alert"]:
            d = xgb.DMatrix(np.array([to_vector(x["feats"])], dtype=np.float32), feature_names=FEATURE_NAMES)
            assert abs(float(booster.predict(d)[0]) - x["score"]) < 1e-4, "stored score does not match the model"
            contribs = booster.predict(d, pred_contribs=True, approx_contribs=True)[0]
            reasons = app.explain(x["feats"], app.top_factors(contribs))
        out.append({"id": i, "ts": i, "card": cards.setdefault(x["card"], f"card-{len(cards) + 1:03d}"),
                    "amount": round(x["amount"]), "category": "online payment", "score": round(x["score"], 2),
                    "alert": x["alert"], "fraud": x["fraud"], "reasons": reasons})
    return out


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
    stream = build_stream(meta, load_inference())
    (OUT / "stream.json").write_text(json.dumps({"threshold": meta["threshold"], "events": stream}))
    (OUT / "autoscale.json").write_text(json.dumps(build_autoscale()))
    (OUT / "drift.json").write_text(json.dumps(build_drift()))
    (OUT / "model.json").write_text(json.dumps({
        "threshold": meta["threshold"], "test_rows": meta["test_rows"], "test_fraud_rate": meta["test_fraud_rate"],
        "xgboost": meta["test_metrics"]["xgboost"], "rules": meta["test_metrics"]["rules"],
        "unseen_cards": meta["test_metrics"]["xgboost_unseen_cards"],
        "split_days": meta["split_days"], "importance": meta["feature_importance"][:8]}))
    a = json.loads((OUT / "autoscale.json").read_text())["summary"]
    print(f"stream: {len(stream)} events, {sum(e['alert'] for e in stream)} alerts, "
          f"{sum(e['alert'] and e['fraud'] for e in stream)} true")
    print("autoscale summary:", a)


if __name__ == "__main__":
    main()
