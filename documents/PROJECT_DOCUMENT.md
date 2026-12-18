# Autoscaled Fraud Inference on Kafka and Kubernetes — Project Document

What the system does, how each module works, what was measured, and what went wrong along the way. Written for someone who did not build it.

## 1. The problem and the idea

**Problem.** Many fraud checks run in batches, so a fraudulent payment is flagged after the money has moved. To act sooner, every payment needs a risk score on arrival. Traffic is also uneven, so a fixed-size system either wastes capacity or falls behind when it matters most.

**Idea.** Treat payments as a stream. Kafka carries them in order per card, a model scores each one, and Kubernetes adds or removes scoring pods as the stream speeds up or slows down.

**Scope.** The payments are real and anonymized. The infrastructure is a local Kubernetes cluster (`kind`) on one laptop with one Kafka broker. All numbers were measured on that setup.

## 2. How a payment flows

1. The **replayer** publishes a payment (JSON, about 60 fields) to the topic `transactions`, keyed by card.
2. A **scoring pod** reads a batch of up to 200 payments.
3. Each payment is **validated**. Malformed ones go to `transactions.dlq` with the error attached.
4. The pod loads each card's **history from Redis**, builds the **features** and scores the batch with **XGBoost**.
5. Every result goes to `scores`. Results at or above the threshold (0.385) also go to `fraud-alerts`, with reasons.
6. Only after publishing does the pod **confirm the batch** to Kafka (at-least-once delivery).
7. The **alerts API** stores alerts in PostgreSQL. The **drift monitor** compares live data with reference data.
8. **Prometheus** collects metrics and **Grafana** charts them. **KEDA** reads the backlog and the incoming rate and sets the number of pods.

The diagram is in `docs/project-flow.pdf`.

## 3. Modules

### 3.1 Data — `ml/prepare_data.py`
Reads `train_transaction.csv` from the IEEE-CIS competition: 590,540 payments over 182 days, 3.5% of them fraud. Two things are missing from the source and are reconstructed:
- **Card identity.** No card number is published. Payments are grouped by the anonymized card fields, the billing region and the day the card was first used. This yields 222,452 estimated cards, and 62% of payments have an earlier payment on the same card. Grouping by `card1` alone mixed fraud and legitimate payments in 15% of groups; this key reduces that to 3.3%.
- **Dates.** Only seconds from an unpublished start are given, so a start date is assumed. Hour and weekday are consistent with each other but may be offset from the true ones.

The rows may not be redistributed. They stay in the git-ignored `data/raw/` folder.

### 3.2 Features — `ml/features.py`
One module used by **both** training and live scoring. It produces 60 inputs of two kinds:
- **Computed from the card's own history:** payments in the last 10 minutes, hour and day; amounts in the last hour and day; how unusual this amount is; time since the previous payment.
- **Arriving with the payment:** amount, product code, card type, email domains, region codes, distances, and Vesta's anonymized counters (`C1`–`C14`), time gaps (`D1`–`D15`) and match flags.

Missing values are passed to the model as missing. `event_from_row()` is the single parser used by training, the replayer and the website data builder. A test confirms that history kept in memory and history stored in Redis give identical features.

### 3.3 Training — `ml/train.py`
- **Split by time:** days 0–121 train, 122–151 tune, 152–181 test.
- **Choices made on the tuning period only:** weighting fraud cases more heavily lowered PR-AUC from 0.52 to 0.48, so it is not used. Adding the remaining `C`, `D`, card and region fields raised it from 0.52 to 0.59. Vesta's 339 `V` fields added only 0.007 for a much larger message, so they are left out.
- **Threshold:** the one that catches the most fraud while keeping at least 80% precision on the tuning period.
- **Baseline:** three fixed rules (rapid repeat payments, unusually large amount, large purchase on a new card).
- **Outputs:** `model.json`, `meta.json` (threshold, metrics) and `baseline.json` (reference data for drift) in `ml/artifacts/`. Runs are logged to MLflow.

### 3.4 Replayer — `services/replayer`
Publishes the test-period payments at a chosen rate. `MODE=shift` triples amounts and moves 40% of payments to product C. `BAD_RATIO` adds malformed events (0.1% by default). Started as a Kubernetes Job by `scripts/burst.sh`.

### 3.5 Scoring — `services/inference`
- **Stateless pods.** Card history lives in Redis, so partitions can move between pods.
- **Batched work.** One Redis read, one Redis write and one model call per batch.
- **Alert reasons.** Named signals are limited to those that clearly separated fraud in the training period: three or more earlier payments within 10 minutes (3.6 times the average fraud rate), product C (3.2 times) and matching email domains (2.6 times). Unusual amounts, new cards and long distances did not separate fraud, so they are not shown as reasons. Each alert also lists the three model factors that raised its score most.
- **Consumer protocol.** Kafka's broker-side group protocol (KIP-848).
- **CPU limit.** Each pod is limited to half a CPU, so a burst creates a real backlog.

### 3.6 Alerts API — `services/alerts-api`
Stores alerts in PostgreSQL, deduplicated by transaction id. Endpoints: `/alerts`, `/stats`, `/stream` (alerts as they happen), `/stream/scores` (about five scored payments per second, for the website's live view), `/healthz` and a status page at `/`. Browsers may call it only from the local website address.

### 3.7 Drift monitor — `services/drift-monitor`
Compares the last 3,000 payments with the reference data every 10 seconds using the population stability index (PSI). It watches the model score, the amount, two payment counts and the counter `C13`. Above 0.25 an alert gauge is raised.

### 3.8 Kubernetes — `k8s/`
A three-node `kind` cluster; Kafka and its four topics (Strimzi); Redis; PostgreSQL; the services with health checks and resource limits; Prometheus and Grafana. `scaledobject.yaml` configures KEDA with two triggers, and whichever asks for more pods wins: a backlog of 3,000 payments per pod, or 3,000 incoming payments per second per pod. Pods range from 1 to 12, the number of partitions.

### 3.9 Tooling — `Makefile`, `scripts/`
`make up` builds everything. `burst.sh` starts a load job, `record_run.py` records metrics during a run, `build_replay.py` produces the website's data, and `build_guide.py` produces the PDFs.

### 3.10 Website — `frontend/`
A static Next.js page with the architecture, scored transactions, the load test, model performance and drift. Charts can be read by mouse, touch or keyboard, and each has a data table. Its public data holds no original rows: amounts are rounded, and card names, ids and times are replaced. The sample shown was chosen for frequent alerts, with a precision close to the model's true precision. Run locally with `NEXT_PUBLIC_LIVE_API`, it can also show live payments.

## 4. What was measured

**Model, on the final 30 days (85,430 payments, 2,994 fraud):**

| | PR-AUC | Precision | Recall | Caught | Missed | False alarms |
|---|---|---|---|---|---|---|
| XGBoost | 0.525 | 0.713 | 0.389 | 1,165 | 1,829 | 468 |
| Fixed rules | – | 0.046 | 0.094 | 282 | 2,712 | 5,913 |
| XGBoost, unseen cards only | 0.533 | 0.699 | 0.413 | 1,037 | 1,472 | 447 |

PR-AUC was 0.59 on the tuning period and 0.525 a month later, a sign that fraud patterns change over time.

**What the threshold costs.** Each row uses a threshold chosen on the tuning period and measured on the test period:

| Precision target | Precision | Recall | Alerts per day |
|---|---|---|---|
| 0.9 | 0.870 | 0.264 | 30 |
| **0.8 (used)** | 0.713 | 0.389 | 54 |
| 0.7 | 0.609 | 0.443 | 72 |
| 0.6 | 0.504 | 0.515 | 102 |

**Live versus offline.** An 18,000-payment test raised the same 263 alerts live and offline, with identical scores. During the load test, the first 25,000 payments also matched exactly (391 alerts).

**Autoscaling.** 20,000 payments per second for 90 seconds: 1 → 12 pods, a peak backlog of 235,937, under 5,000 one minute after the load began, then about 20,000 payments per second at a 95th-percentile delay of 0.23 s. While pods were starting, the delay reached nearly 30 s. The system returned to one pod about 87 s after the load ended.

**Drift.** `amount` PSI stayed below 0.1 on normal data and reached about 1.6 on shifted data. The score PSI never exceeded 0.13.

## 5. Problems found and fixed

1. **Rebalancing stalls.** Kafka's classic group protocol paused all pods whenever one joined. Fixed with KIP-848.
2. **Oscillating autoscaler.** Scaling on backlog alone removed pods mid-burst. Fixed by adding the incoming-rate trigger.
3. **Busy pods restarted.** Health checks were too strict for pods at their CPU limit. Fixed with longer timeouts.
4. **Deployed model differed from the evaluated model.** The saved file kept 60 trees added after the best round, which changed scores. Training now saves only the best model and takes every metric from it.
5. **Explanations used most of the CPU.** Exact feature contributions took about 60% of each pod's time. At 20,000 payments per second, the backlog cleared only after the load ended. Approximate contributions are 9 times faster and name the same top factor for 82% of alerts. Scores are unaffected.
6. **False drift alarms.** Comparing against training data, and monitoring a feature that depends on card history, both raised alarms on normal data. The reference now comes from the tuning period, and the monitored inputs no longer need long history.

## 6. Ideas tested and not adopted

- **Averages per card and code frequencies:** no improvement on the tuning period.
- **Device data** (numeric fields only): an improvement of 0.003.
- **Earlier confirmed fraud on the same card**, known after 30 days: PR-AUC rose from 0.592 to 0.678. Not used, because the gain appears to come mostly from how the dataset was labeled. A bank would normally cancel such a card.

## 7. Limitations

- Cards are estimated, not known.
- The project's own card-history features add almost nothing to accuracy here, because Vesta's counters already capture that behavior. They remain for alert reasons and to demonstrate stateful streaming.
- Anonymized inputs limit how specific an alert reason can be.
- One broker, no replication; broker failure was not tested.
- At-least-once delivery can count one batch twice in a card's history after a crash.
- The replay starts with empty card history, so early payments have less context.
- Demo services have no authentication.

## 8. Technology

Apache Kafka 4.3.1 via Strimzi 1.3.0, Kubernetes (kind), KEDA 2.21.0, XGBoost 3.4, scikit-learn, pandas, MLflow, Redis 7, PostgreSQL 17, FastAPI, confluent-kafka (Python), Prometheus, Grafana, Next.js 16, React 19, Tailwind CSS 4, uv, ruff, pytest.
