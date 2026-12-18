# Autoscaled Fraud Inference on Kafka and Kubernetes

**Live site:** https://autoscaled-fraud-inference.vercel.app

Real-time fraud scoring for card payments. A machine learning model scores every payment as it arrives on a Kafka stream, and Kubernetes (with KEDA) adds or removes scoring pods as traffic changes.

The model is trained and tested on **590,540 real, anonymized e-commerce payments** from the [IEEE-CIS Fraud Detection](https://www.kaggle.com/competitions/ieee-fraud-detection) dataset, provided by Vesta Corporation.

## The problem

Many fraud checks run in batches, so fraud is flagged after the money has moved. Catching it earlier means scoring each payment on arrival. Payment traffic is also uneven: a fixed-size system either wastes resources or falls behind during a spike.

## How it works

```
replayer ──► Kafka: transactions (12 partitions, key = card)
                    │
                    ▼
        scoring pods ×1..12  ◄── KEDA (backlog + incoming rate)
        │ validate → card history in Redis → XGBoost → publish
        ├──► scores ───────► drift monitor (PSI vs reference data)
        ├──► fraud-alerts ─► alerts API ─► PostgreSQL
        └──► transactions.dlq (malformed events)
Prometheus + Grafana track backlog, throughput, delay, pod count and drift.
```

- **Kafka** (Strimzi operator, KRaft) carries every event. Partitioning by card keeps each card's payments in order.
- **Scoring pods** keep no state of their own, so partitions can move between pods at any time.
- **KEDA** scales on the Kafka backlog *and* the incoming message rate.
- **One feature module** (`ml/features.py`) serves both training and live scoring, so the two cannot diverge.
- **Every alert explains itself** with readable reasons and the model factors that raised its score most.
- **The website** (`frontend/`) presents recorded runs, and can stream live payments from a local cluster.

More detail: [project document](documents/PROJECT_DOCUMENT.md) · [workflow](documents/WORKFLOW.md) · [plain-language guide (PDF)](documents/Project-Guide.pdf)

## Measured results

Everything below was measured on one laptop (12 cores, 15 GB RAM) with a local `kind` cluster and a single Kafka broker. Recordings are in `data/runs/`.

### Model

Trained on 122 days, tuned on the next 30, tested on the final 30 days (85,430 payments, 3.5% fraud).

| | PR-AUC | Precision | Recall | Caught / missed / false alarms |
|---|---|---|---|---|
| XGBoost | 0.525 | 0.713 | 0.389 | 1,165 / 1,829 / 468 |
| Fixed rules | – | 0.046 | 0.094 | 282 / 2,712 / 5,913 |
| XGBoost, only cards absent from training | 0.533 | 0.699 | 0.413 | 1,037 / 1,472 / 447 |

Random ranking would score a PR-AUC of about 0.035. The alert threshold favors trustworthy alerts, so most fraud still passes; a lower threshold catches more at the cost of more false alarms.

### Autoscaling

A 90-second load of 20,000 payments per second, starting from one pod:

| Measure | Value |
|---|---|
| Pods | 1 → 12 at peak, back to 1 about 87 s after the load ended |
| Peak backlog | 235,937 payments, back under 5,000 one minute after the load began |
| Once caught up | about 20,000 payments/s with a 95th-percentile delay of 0.23 s |
| While pods were starting | the 95th-percentile delay rose to nearly 30 s |

### Correctness

- **Live scoring matches offline scoring exactly.** In an 18,000-payment test, both raised the same 263 alerts with identical scores. The first 25,000 payments of the load test also matched (391 alerts), while pods were being added.
- **No events were lost.** Across 3.66 million events, every one was either scored or sent to the dead-letter topic.

### Drift

Tripling amounts and switching 40% of payments to another product type moved the `amount` PSI from below 0.1 to about 1.6 (alert line: 0.25). The distribution of model scores barely moved, so watching scores alone would have missed it.

## Run it

Needs Docker, `kind`, `kubectl`, Node.js and [`uv`](https://docs.astral.sh/uv/).

**1. Get the data.** The payments cannot be redistributed, so they are not in this repository. Join the [competition](https://www.kaggle.com/competitions/ieee-fraud-detection), download `train_transaction.csv` and place it in `data/raw/ieee/`.

**2. Build and run.**

```bash
uv sync
make up                             # prepare data, train, create the cluster, deploy everything
make burst RATE=20000 DURATION=90   # send a traffic burst and watch the pods scale
make shift                          # send shifted data and watch the drift monitor react
make status                         # pods and autoscaler
make pause                          # stop the cluster nodes (make resume starts them again)
make down                           # delete the cluster
make test lint                      # unit tests and code style
```

**3. Open the interfaces.**

```bash
kubectl -n fraud port-forward svc/grafana 3000:3000      # dashboard: http://localhost:3000
kubectl -n fraud port-forward svc/alerts-api 8080:8080   # alerts:    http://localhost:8080

cd frontend && npm install
npm run dev -- -p 3001                                              # recorded runs
NEXT_PUBLIC_LIVE_API=http://localhost:8080 npm run dev -- -p 3001   # adds the live view
```

## Lessons from measuring

1. **Classic consumer-group rebalancing stalled the pipeline** whenever pods were added. Kafka's broker-side group protocol (KIP-848) removed the stalls.
2. **Scaling on backlog alone oscillates.** Once enough pods ran, the backlog looked small and KEDA scaled in mid-burst. A second trigger on the incoming rate fixed it.
3. **Exact model explanations were too expensive.** Computing them for each alert used about 60% of a pod's CPU, and the system could not catch up during a burst. Approximate contributions are 9 times faster and name the same top factor for 82% of alerts.
4. **The saved model was not the evaluated model.** The file included trees added after the best training round. Training now saves and evaluates exactly the model that is deployed.
5. **Drift checks must not depend on card history.** A replay starts with empty history, which looked like drift on normal data.

## Limitations

- Card numbers are not in the dataset, so cards are **estimated** from anonymized fields. One card may be split in two, or two merged.
- The project's own card-history features add almost nothing to accuracy on this data, because Vesta's anonymized counters already capture that behavior. They are kept for alert reasons and to demonstrate stateful stream processing.
- Most influential inputs are anonymized, which limits how specific an alert reason can be.
- One Kafka broker without replication; broker failure was not tested.
- Delivery is at-least-once: a crash between saving card history and confirming the batch can count that batch twice. Alerts are deduplicated.
- The demo API and dashboards have no authentication and are meant for local use.

## Repository layout

```
ml/          data preparation, shared features, training, tests, model files
services/    replayer, inference, alerts-api, drift-monitor (each with a Dockerfile)
k8s/         cluster configuration, base manifests, monitoring
scripts/     load job, run recorder, website data builder, PDF guide builder
frontend/    website (Next.js, static export)
data/runs/   recorded autoscaling and drift runs
documents/   project document, workflow, PDF guide
docs/        original design notes
```
