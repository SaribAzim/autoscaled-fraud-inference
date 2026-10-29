"""Train the fraud model (XGBoost) with a time-based split and log to MLflow.

Run from the repo root:  python ml/train.py
Outputs (committed, baked into the inference image):
  ml/artifacts/model.json     XGBoost model
  ml/artifacts/meta.json      feature order, decision threshold, metrics
  ml/artifacts/baseline.json  score/feature histograms for drift monitoring
"""
from __future__ import annotations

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
from features import FEATURE_NAMES, CardState, process, to_vector

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "ml" / "artifacts"
DATA = ROOT / "data" / "raw" / "transactions.csv"
TARGET_PRECISION = 0.80
DAY = 86400
BASELINE_FEATURES = ["amount", "cnt_1h", "dist_home_km", "speed_kmh"]
SCORE_EDGES = [0.001, 0.01, 0.05, 0.2, 0.5, 0.9]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Replay the data in time order through the same code the inference pods run."""
    states: dict[str, CardState] = {}
    rows = []
    for rec in df.to_dict("records"):
        st = states.setdefault(rec["card_id"], CardState())
        rows.append(to_vector(process(rec, st)))
    out = pd.DataFrame(rows, columns=FEATURE_NAMES)
    out["is_fraud"] = df["is_fraud"].to_numpy()
    out["ts"] = df["ts"].to_numpy()
    return out


def rules_predict(f: pd.DataFrame) -> np.ndarray:
    """Hand-written baseline: velocity, amount spike, impossible travel."""
    velocity = f["cnt_10m"] >= 5
    spike = (f["amount_zscore"] > 5) & (f["amount"] >= 200)
    travel = (f["speed_kmh"] > 900) & (f["dist_last_km"] > 50)
    return (velocity | spike | travel).to_numpy().astype(int)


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
    df = pd.read_csv(DATA).sort_values(["ts", "txn_id"]).reset_index(drop=True)
    t0 = df["ts"].min()
    day = (df["ts"] - t0) // DAY
    print(f"rows={len(df):,}  fraud={df.is_fraud.mean():.2%}  days={day.max() + 1}")
    feats = build_features(df)
    split = np.select([day < 40, day < 50], ["train", "val"], "test")
    tr, va, te = (feats[split == s] for s in ("train", "val", "test"))
    def X(f):
        return f[FEATURE_NAMES]

    print(f"train={len(tr):,} val={len(va):,} test={len(te):,}  fraud(test)={te.is_fraud.mean():.2%}")

    params = dict(n_estimators=400, max_depth=6, learning_rate=0.08, subsample=0.9,
                  colsample_bytree=0.9, tree_method="hist", eval_metric="aucpr",
                  scale_pos_weight=float((tr.is_fraud == 0).sum() / max(tr.is_fraud.sum(), 1)),
                  early_stopping_rounds=30, random_state=42, n_jobs=8)
    model = xgb.XGBClassifier(**params)
    model.fit(X(tr), tr.is_fraud, eval_set=[(X(va), va.is_fraud)], verbose=False)

    s_val = model.predict_proba(X(va))[:, 1]
    thr = pick_threshold(va.is_fraud.to_numpy(), s_val)
    s_te = model.predict_proba(X(te))[:, 1]
    y_te = te.is_fraud.to_numpy()

    model_m = {"pr_auc": float(average_precision_score(y_te, s_te)),
               "roc_auc": float(roc_auc_score(y_te, s_te)), **metrics_at(y_te, s_te, thr)}
    rules_m = metrics_at(y_te, rules_predict(te).astype(float), 0.5)
    importance = sorted(zip(FEATURE_NAMES, model.feature_importances_.tolist(), strict=True), key=lambda x: -x[1])

    print(f"\nthreshold (val, precision>={TARGET_PRECISION}): {thr:.4f}  best_iter={model.best_iteration}")
    print(f"{'':10}{'PR-AUC':>8}{'ROC-AUC':>9}{'prec':>7}{'recall':>8}{'F1':>7}")
    print(f"{'XGBoost':10}{model_m['pr_auc']:8.3f}{model_m['roc_auc']:9.3f}"
          f"{model_m['precision']:7.3f}{model_m['recall']:8.3f}{model_m['f1']:7.3f}")
    print(f"{'Rules':10}{'-':>8}{'-':>9}{rules_m['precision']:7.3f}{rules_m['recall']:8.3f}{rules_m['f1']:7.3f}")
    print("top features:", ", ".join(f"{n}={v:.3f}" for n, v in importance[:6]))

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    model.get_booster().save_model(str(ARTIFACTS / "model.json"))
    meta = {"feature_names": FEATURE_NAMES, "threshold": thr, "target_precision": TARGET_PRECISION,
            "split_days": {"train": "0-39", "val": "40-49", "test": "50-59"},
            "test_metrics": {"xgboost": model_m, "rules": rules_m},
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
            mlflow.log_metrics({f"rules_{k}": v for k, v in rules_m.items() if isinstance(v, float)})
            mlflow.log_artifacts(str(ARTIFACTS), artifact_path="model_artifacts")
        print("logged run to MLflow (mlflow.db)")
    except Exception as exc:  # tracking is a nice-to-have; never block training on it
        print(f"MLflow logging skipped: {exc}")


if __name__ == "__main__":
    main()
