# Project Workflow

How the project goes from raw data to a running, self-scaling fraud scorer, and how you work with it day to day.

**Contents**
1. [The three workflows at a glance](#1-the-three-workflows-at-a-glance)
2. [Build workflow: data to model](#2-build-workflow-data-to-model)
3. [Deploy workflow: `make up`](#3-deploy-workflow-make-up)
4. [Runtime workflow: one payment, end to end](#4-runtime-workflow-one-payment-end-to-end)
5. [Autoscaling control loop](#5-autoscaling-control-loop)
6. [Monitoring and drift workflow](#6-monitoring-and-drift-workflow)
7. [Demo, recording and frontend workflow](#7-demo-recording-and-frontend-workflow)
8. [Development workflow](#8-development-workflow)
9. [Command cheat sheet](#9-command-cheat-sheet)
10. [Where things live](#10-where-things-live)

---

## 1. The three workflows at a glance

| Workflow | When it happens | Result |
|---|---|---|
| **Build** (offline) | Once, or whenever the model changes | A trained model and baseline files in `ml/artifacts/` |
| **Run** (online) | Continuously while the cluster is up | Payments are scored, alerts raised, pods scaled, metrics drawn |
| **Show** (website) | After a recorded run | A static website presenting the recorded runs, hosted anywhere |

```
 BUILD (offline)                 RUN (online, on Kubernetes)                     SHOW
 ───────────────                 ───────────────────────────                     ────
 prepare data                    replayer ─► Kafka ─► inference pods ─► alerts   record run
      │                                         ▲            │                       │
 features + train                         KEDA scales        ├─► drift monitor   build replay data
      │                                   the pods           └─► metrics              │
 model + baseline ──────────────► baked into images                              static website
```

---

## 2. Build workflow: data to model

Everything here runs on your machine with the project's Python (`uv`, Python 3.12). Download `train_transaction.csv` from the [IEEE-CIS competition](https://www.kaggle.com/competitions/ieee-fraud-detection) into `data/raw/ieee/` first. Then run `make data` (prepares and trains only if files are missing) or `make train`.

| Step | Code | Output |
|---|---|---|
| 1. Prepare | `ml/prepare_data.py` | `data/raw/transactions.csv`: 590,540 real payments, 222,452 estimated cards, 3.5% fraud |
| 2. Build features | `ml/features.py` | 60 inputs per payment, using the card's earlier payments |
| 3. Split by time | `ml/train.py` | days 0–121 train, 122–151 tune, 152–181 test |
| 4. Train | `ml/train.py` | XGBoost model, stopped at its best round |
| 5. Pick the threshold | `ml/train.py` | 0.385: the most fraud caught with at least 80% precision on the tuning period |
| 6. Evaluate | `ml/train.py` | metrics for the model, the fixed rules, and cards absent from training |
| 7. Save | `ml/train.py` | `ml/artifacts/` (model, metrics, drift reference), `data/raw/test_scored.csv`, `mlflow.db` |

Key rules of this workflow:
- **One feature module for training and scoring**, so the model sees the same inputs in both.
- **Split by time, never at random**, so the model is never tested on its own past.
- **Make choices on the tuning period only.** The test period is for the final measurement.
- **Evaluate the saved model**, so reported metrics describe what is deployed.
- **Never commit the payments.** `data/raw/` is git-ignored because the dataset may not be redistributed.

Results: PR-AUC 0.525, precision 0.71, recall 0.39 (fixed rules: 0.05 and 0.09).

---

## 3. Deploy workflow: `make up`

One command builds the whole system from nothing, in roughly ten minutes.

```
make up
 ├─ data          prepare data + train model if missing
 ├─ cluster       kind create cluster (1 control-plane + 2 workers, each a Docker container)
 ├─ operators     install Strimzi 1.3.0 (runs Kafka) and KEDA 2.21.0 (autoscaler)
 ├─ images        docker build 4 images, then load them into the cluster nodes
 ├─ deploy        apply k8s/base: Kafka + 4 topics, Redis, Postgres, 3 services; wait until Ready;
 │                then apply the KEDA ScaledObject
 └─ monitoring    apply k8s/monitoring: Prometheus + Grafana
```

| Piece | Source | Notes |
|---|---|---|
| Kafka cluster | `k8s/base/kafka.yaml` | Strimzi, KRaft mode, one combined controller/broker, 5 GiB volume |
| Topics | `k8s/base/topics.yaml` | `transactions` (12 partitions), `scores` (6), `fraud-alerts` (3), `transactions.dlq` (1) |
| Redis, Postgres | `k8s/base/redis.yaml`, `postgres.yaml` | Redis has no persistence (it is a rebuildable cache) |
| Services | `k8s/base/inference.yaml`, `alerts-api.yaml`, `drift-monitor.yaml` | Images are `fraud/<name>:local`, loaded into kind (no registry) |
| Autoscaler | `k8s/base/scaledobject.yaml` | Needs Prometheus for its rate trigger |
| Monitoring | `k8s/monitoring/` | Dashboard provisioned from `dashboards/fraud.json` |

Other lifecycle commands: `make status`, `make pause` / `make resume` (stop and start the nodes to free RAM), `make down` (delete the cluster).

---

## 4. Runtime workflow: one payment, end to end

```
replayer ─► [transactions] ─► inference pod ──► [scores] ───────► drift monitor ─► Prometheus
 (Kafka)     12 partitions      │    │  │
                                │    │  └───► [fraud-alerts] ──► alerts API ──► Postgres
                                │    └──────► [transactions.dlq]   (broken events)
                                └─ Redis: card history in, updated history out
```

1. **Send.** The replayer publishes a JSON payment to `transactions`, keyed by card id, so a card's payments always land in the same partition and stay in order.
2. **Read.** An inference pod reads a batch of up to 200 messages.
3. **Validate.** Missing or malformed fields go to `transactions.dlq` with the reason; the rest continue.
4. **Recall.** The pod loads each card's history from Redis (one `MGET` for the whole batch).
5. **Featurize.** `ml/features.py` computes the 60 features, then folds the payment into the card's history.
6. **Score.** One XGBoost call scores the whole batch.
7. **Publish.** Every result goes to `scores`. Results at or above the threshold also go to `fraud-alerts`, with readable reasons (rapid repeat payments, product C, matching email domains) and the three model factors that raised the score most.
8. **Save and commit.** Updated histories are written back to Redis, then the Kafka offsets are committed. Committing last gives **at-least-once** delivery: after a crash another pod redoes the batch.
9. **React downstream.** The alerts API stores each alert in Postgres (deduplicated by transaction id). The drift monitor adds scores to its window. Prometheus scrapes everything.

Why this is safe to scale: pods keep no state (history is in Redis), so Kafka can move partitions between pods freely.

---

## 5. Autoscaling control loop

```
        ┌──────────────────────────────────────────────────────────────┐
        ▼                                                              │
 Kafka lag + incoming rate ──► KEDA ──► HPA ──► Deployment ──► more / fewer pods
 (every ~15 s)                  (max of two triggers, 1 to 12 pods)     │
                                                                        ▼
                                                  new pods join the consumer group;
                                                  Kafka (KIP-848) hands them partitions
                                                  without stopping the group ──► lag falls
```

| Setting | Value | Why |
|---|---|---|
| Trigger 1: consumer lag | 3,000 messages per pod | reacts to a backlog |
| Trigger 2: incoming rate | 3,000 messages/s per pod (from Prometheus) | sizes steady load; lag alone made KEDA scale in mid-burst |
| Min / max pods | 1 / 12 | 12 = number of partitions (one consumer per partition) |
| Scale-in wait | 60 s | stops flapping after a brief lull |
| Pod CPU limit | 500m | deliberate: a burst creates lag, so the autoscaler has work to do |

Recorded result (20,000 events/s for 90 s): 1 → 12 pods, lag peaked at 235,937 and was back under 5,000 one minute after the load began, then about 20,000 events/s at p95 0.23 s, then back to 1 pod about 87 s after the load ended.

---

## 6. Monitoring and drift workflow

**Metrics.** Prometheus scrapes every 5 s: annotated pods (inference, drift monitor) and the Strimzi Kafka exporter. Grafana's "Autoscaled Fraud Inference" dashboard shows lag, pods, throughput, p50/p95 latency, alerts and dead letters per second, and drift.

**Drift.** The drift monitor keeps the last 3,000 scores and four inputs (amount, one-hour count, one-day count, counter `C13`). Every 10 s it computes the **PSI** of each against `baseline.json`. Under 0.1 is stable, over 0.25 raises the `fraud_drift_alert` gauge.

Access (after `make resume`):
```bash
kubectl -n fraud port-forward svc/grafana 3000:3000      # http://localhost:3000/d/fraud
kubectl -n fraud port-forward svc/alerts-api 8080:8080   # http://localhost:8080
```

---

## 7. Demo, recording and frontend workflow

```
make burst RATE=20000 DURATION=90   ┐
make shift                          ├─► scripts/record_run.py ─► data/runs/*.json   (real recordings)
                                    ┘                                   │
                                          scripts/build_replay.py ◄─────┘
                                                   │
                                  frontend/public/replay/*.json   (stream, autoscale, drift, model)
                                                   │
                                         npm run build  ─►  frontend/out/  (static site)
```

- `scripts/burst.sh` starts a replayer Job in the cluster. It flushes Redis first and gives each run a unique `RUN_ID`, so repeated replays do not pollute each other.
- `scripts/record_run.py` samples Prometheus every 3 s while a run is happening.
- `scripts/build_replay.py` turns the recordings and the test scores into the files the site presents. Scores and measurements are real; amounts are rounded and card names, ids and times replaced, because the original rows may not be republished.
- The public site (Next.js static export) never calls the backend, so any static host can serve it. Started locally with `NEXT_PUBLIC_LIVE_API=http://localhost:8080`, it also offers a live view of the cluster.

Frontend commands (in `frontend/`):
```bash
npm run dev -- -p 3001   # development server with live reload, http://localhost:3001
npm run build            # static site in out/
npm run lint
```
Deployment: `.github/workflows/deploy-frontend.yml` publishes to GitHub Pages (needs a public repo and Settings → Pages → Source "GitHub Actions"). A private repo can use Vercel, Netlify or Cloudflare Pages instead (root `frontend`, output `out`).

---

## 8. Development workflow

```
edit code ─► make lint ─► make test ─► (rebuild image + redeploy if a service changed) ─► git commit ─► git push ─► CI
```

- **Python:** `uv` manages the environment (`pyproject.toml`, `uv.lock`). Lint with `ruff`, test with `pytest` (`make lint`, `make test`).
- **Changing a service:** rebuild its image and restart it, for example
  ```bash
  docker build -q -f services/inference/Dockerfile -t fraud/inference:local .
  kind load docker-image fraud/inference:local --name fraud
  kubectl -n fraud rollout restart deploy/inference
  ```
- **Changing the model:** `make train`, then rebuild the `inference` and `drift-monitor` images (they bake in `ml/artifacts/`), then rebuild the replay data with `python scripts/build_replay.py`.
- **CI** (`.github/workflows/ci.yml`): ruff and pytest for Python; lint and build for the website. Runs on every push.
- **Daily routine:** `make resume` to start the cluster, `make pause` to stop it. The nodes are set not to auto-start at boot; recreating the cluster resets that, so re-run `docker update --restart=no fraud-control-plane fraud-worker fraud-worker2`.

---

## 9. Command cheat sheet

| Goal | Command |
|---|---|
| Build everything from scratch | `make up` |
| Start / stop the cluster nodes | `make resume` / `make pause` |
| Delete the cluster | `make down` |
| Pods and autoscaler state | `make status` |
| Send a traffic burst | `make burst RATE=20000 DURATION=90` |
| Replay drifted data | `make shift` |
| Tail a service's logs | `make logs-inference` |
| Retrain the model | `make train` |
| Unit tests / lint | `make test` / `make lint` |
| Record a run | `.venv/bin/python scripts/record_run.py --duration 300 --out data/runs/x.json` |
| Rebuild frontend replay data | `.venv/bin/python scripts/build_replay.py` |
| Frontend dev server | `cd frontend && npm run dev -- -p 3001` |
| Rebuild the PDFs | `.venv/bin/python scripts/build_guide.py` |

Environment note: `. ~/Dependencies/env.sh` puts `uv`, Python 3.12 and Node on your PATH. The Makefile adds `tools/bin` (kubectl, kind) itself. Quote paths: the parent folder is `Kafka Kubernetes`.

---

## 10. Where things live

```
ml/              prepare_data.py, features.py, train.py, tests, artifacts/ (model, meta, baseline)
services/        replayer/  inference/  alerts-api/  drift-monitor/   (app code + Dockerfile each)
k8s/             kind-config.yaml, base/ (Kafka, topics, Redis, Postgres, services, KEDA), monitoring/
scripts/         burst.sh, record_run.py, build_replay.py, build_guide.py
data/            raw/ (dataset, git-ignored), runs/ (recordings, committed)
frontend/        Next.js site; public/replay/ holds the recorded data it presents
documents/       this file, PROJECT_DOCUMENT.md, Project-Guide.pdf
docs/            original plan notes and the flow diagram (project-flow.pdf)
.github/         CI and Pages deployment workflows
Makefile         every command above
```
