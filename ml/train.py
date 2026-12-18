"""Train the fraud model (XGBoost) with a time-based split and log to MLflow.

Data: real payments from the IEEE-CIS (Vesta) competition, prepared by ml/prepare_data.py.
Run from the repo root:  python ml/prepare_data.py && python ml/train.py
Outputs (committed, baked into the inference image):
  ml/artifacts/model.json     XGBoost model
  ml/artifacts/meta.json      feature order, decision threshold, metrics
  ml/artifacts/baseline.json  score/feature histograms for drift monitoring
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

sys.path.insert(0, str(Path(__file__).parent))
from features import FEATURE_NAMES, CardState, event_from_row, process, to_vector

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "ml" / "artifacts"
DATA = ROOT / "data" / "raw" / "transactions.csv"
TARGET_PRECISION = 0.80
DAY = 86400
# No feature here may depend on long card history: a replay starts with an empty Redis, which
# made secs_since_last report drift (PSI ~1) on normal data.
BASELINE_FEATURES = ["amount", "cnt_1h", "cnt_24h", "C13"]
# 182 days of data: about 4 months to train, 1 to tune, 1 to test.
TRAIN_DAYS, VAL_DAYS = 122, 30
SCORE_EDGES = [0.001, 0.01, 0.05, 0.2, 0.5, 0.9]


def build_features(path: Path) -> pd.DataFrame:
    """Replay the data in time order through the same code the inference pods run.

    Rows are parsed with event_from_row, exactly as the replayer turns them into Kafka events.
    """
    states: dict[str, CardState] = {}
    rows, meta = [], []
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            event = event_from_row(row)
            rows.append(to_vector(process(event, states.setdefault(event["card_id"], CardState()))))
            meta.append((event["txn_id"], event["ts"], event["card_id"], event["is_fraud"]))
    out = pd.DataFrame(rows, columns=FEATURE_NAMES, dtype="float32")
    out[["txn_id", "ts", "card_id", "is_fraud"]] = pd.DataFrame(meta)
    return out


def rules_predict(f: pd.DataFrame) -> np.ndarray:
    """Hand-written baseline, fixed before looking at results: velocity, amount spike,
    and a large purchase on a card first used that same day."""
    velocity = f["cnt_10m"] >= 3
    spike = (f["amount_zscore"] > 5) & (f["amount"] >= 200)
    new_card = (f["D1"] == 0) & (f["amount"] >= 300)
    return (velocity | spike | new_card).to_numpy().astype(int)


def metrics_at(y, score, thr) -> dict:
    pred = (score >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {"precision": float(precision_score(y, pred, zero_division=0)),
            "recall": float(recall_score(y, pred)), "f1": float(f1_score(y, pred)),
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)}


def pick_threshold(y, score) -> float:
    """Highest-recall threshold that still meets TARGET_PRECISION on validation."""
    prec, rec, thr = precision_recall_curve(y, score)
    ok = np.where(prec[:-1] >= TARGET_PRECISION)[0]
    if len(ok):
        return float(thr[ok[np.argmax(rec[:-1][ok])]])
    f1 = 2 * prec[:-1] * rec[:-1] / np.maximum(prec[:-1] + rec[:-1], 1e-9)
    return float(thr[np.argmax(f1)])


def histogram_baseline(values: np.ndarray, bins: int = 10, edges: list[float] | None = None) -> dict:
    """Bin edges + proportions, used later for PSI. Quantile bins unless fixed edges are given."""
    if edges is None:
        cuts = np.unique(np.quantile(values, np.linspace(0, 1, bins + 1)))
    else:
        cuts = np.array([-np.inf, *edges, np.inf])
    cuts[0], cuts[-1] = -np.inf, np.inf
    counts, _ = np.histogram(values, bins=cuts)
    props = counts / counts.sum()
    return {"edges": [None if np.isinf(e) else float(e) for e in cuts], "props": props.tolist()}


def main():
    if not DATA.exists():
        sys.exit(f"missing {DATA}: run `python ml/prepare_data.py` first")
    feats = build_features(DATA)
    day = (feats["ts"] - feats["ts"].min()) // DAY
    print(f"rows={len(feats):,}  fraud={feats.is_fraud.mean():.2%}  days={day.max() + 1}")
    split = np.select([day < TRAIN_DAYS, day < TRAIN_DAYS + VAL_DAYS], ["train", "val"], "test")
    tr, va, te = (feats[split == s] for s in ("train", "val", "test"))
    def X(f):
        return f[FEATURE_NAMES]

    print(f"train={len(tr):,} val={len(va):,} test={len(te):,}  fraud(test)={te.is_fraud.mean():.2%}")

    # Chosen on the validation period only. No class weighting: it lowered validation PR-AUC
    # (0.48 vs 0.52) and the threshold is tuned separately anyway.
    params = dict(n_estimators=2000, max_depth=8, learning_rate=0.05, subsample=0.8,
                  colsample_bytree=0.6, min_child_weight=5, tree_method="hist", eval_metric="aucpr",
                  early_stopping_rounds=60, random_state=42, n_jobs=8)
    model = xgb.XGBClassifier(**params)
    model.fit(X(tr), tr.is_fraud, eval_set=[(X(va), va.is_fraud)], verbose=False)

    # Keep only the trees up to the best round. Saving the whole booster would also keep the
    # early-stopping overshoot, which the inference pods (plain Booster.predict) would then use.
    booster = model.get_booster()[: model.best_iteration + 1]

    def score(f):  # scored exactly as services/inference does
        return booster.predict(xgb.DMatrix(X(f).to_numpy(np.float32), feature_names=FEATURE_NAMES))

    s_val = score(va)
    thr = pick_threshold(va.is_fraud.to_numpy(), s_val)
    s_te = score(te)
    y_te = te.is_fraud.to_numpy()

    model_m = {"pr_auc": float(average_precision_score(y_te, s_te)),
               "roc_auc": float(roc_auc_score(y_te, s_te)), **metrics_at(y_te, s_te, thr)}
    # Fraud labels in this data can repeat on the same card, so also score cards the model never saw.
    unseen = ~te["card_id"].isin(set(tr["card_id"])).to_numpy()
    unseen_m = {"rows": int(unseen.sum()), "fraud_rate": float(y_te[unseen].mean()),
                "pr_auc": float(average_precision_score(y_te[unseen], s_te[unseen])),
                **metrics_at(y_te[unseen], s_te[unseen], thr)}
    rules_m = metrics_at(y_te, rules_predict(te).astype(float), 0.5)
    importance = sorted(zip(FEATURE_NAMES, model.feature_importances_.tolist(), strict=True), key=lambda x: -x[1])

    print(f"\nthreshold (val, precision>={TARGET_PRECISION}): {thr:.4f}  best_iter={model.best_iteration}")
    print(f"{'':10}{'PR-AUC':>8}{'ROC-AUC':>9}{'prec':>7}{'recall':>8}{'F1':>7}")
    print(f"{'XGBoost':10}{model_m['pr_auc']:8.3f}{model_m['roc_auc']:9.3f}"
          f"{model_m['precision']:7.3f}{model_m['recall']:8.3f}{model_m['f1']:7.3f}")
    print(f"{'Rules':10}{'-':>8}{'-':>9}{rules_m['precision']:7.3f}{rules_m['recall']:8.3f}{rules_m['f1']:7.3f}")
    print(f"{'XGBoost, cards unseen in training':34} PR-AUC {unseen_m['pr_auc']:.3f}  precision "
          f"{unseen_m['precision']:.3f}  recall {unseen_m['recall']:.3f}  ({unseen_m['rows']:,} rows)")
    print("top features:", ", ".join(f"{n}={v:.3f}" for n, v in importance[:6]))

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(ARTIFACTS / "model.json"))
    meta = {"feature_names": FEATURE_NAMES, "threshold": thr, "target_precision": TARGET_PRECISION,
            "data": "IEEE-CIS (Vesta) real e-commerce payments; card_id is estimated",
            "split_days": {"train": f"0-{TRAIN_DAYS - 1}", "val": f"{TRAIN_DAYS}-{TRAIN_DAYS + VAL_DAYS - 1}",
                           "test": f"{TRAIN_DAYS + VAL_DAYS}-{int(day.max())}"},
            "best_iteration": int(model.best_iteration),
            "test_metrics": {"xgboost": model_m, "rules": rules_m, "xgboost_unseen_cards": unseen_m},
            "feature_importance": importance, "test_rows": len(te),
            "test_fraud_rate": float(y_te.mean())}
    (ARTIFACTS / "meta.json").write_text(json.dumps(meta, indent=2))
    # Baseline comes from the held-out validation period, not training data: a model scores
    # data it trained on more extremely than unseen data, which would show up as false drift.
    baseline = {"score": histogram_baseline(s_val, edges=SCORE_EDGES)}
    for name in BASELINE_FEATURES:
        baseline[name] = histogram_baseline(va[name].to_numpy())
    (ARTIFACTS / "baseline.json").write_text(json.dumps(baseline))

    # Held-out test events with precomputed scores, reused by tests and the replay recording.
    # Stays in git-ignored data/raw: these are competition rows and must not be republished.
    df = pd.read_csv(DATA, keep_default_na=False, dtype=str)
    assert (df["txn_id"].astype(int).to_numpy() == feats["txn_id"].to_numpy()).all()
    te_out = df[split == "test"].copy()
    te_out["score"] = s_te
    te_out.to_csv(ROOT / "data" / "raw" / "test_scored.csv", index=False)

    try:
        import mlflow
        mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
        mlflow.set_experiment("fraud-inference")
        with mlflow.start_run(run_name="xgboost-time-split"):
            mlflow.log_params({k: v for k, v in params.items() if k != "eval_metric"})
            mlflow.log_param("threshold", thr)
            mlflow.log_metrics({f"test_{k}": v for k, v in model_m.items() if isinstance(v, float)})
            mlflow.log_metrics({f"unseen_{k}": v for k, v in unseen_m.items() if isinstance(v, float)})
            mlflow.log_metrics({f"rules_{k}": v for k, v in rules_m.items() if isinstance(v, float)})
            mlflow.log_artifacts(str(ARTIFACTS), artifact_path="model_artifacts")
        print("logged run to MLflow (mlflow.db)")
    except Exception as exc:  # tracking is a nice-to-have; never block training on it
        print(f"MLflow logging skipped: {exc}")


if __name__ == "__main__":
    main()
