# Autoscaled Fraud Inference on Kafka and Kubernetes

Real-time fraud scoring for payment transactions: a machine learning model scores every transaction as it arrives on a Kafka stream, and Kubernetes adds or removes scoring workers automatically as traffic changes.

> **Status: in progress.** The design is done and the build has just started. This README describes the planned system. Nothing below is claimed as built or measured until it's marked done in the roadmap.

## The problem

Many fraud checks run in batches, so fraud is flagged after the money has moved. Catching it means scoring each transaction within milliseconds. Payment traffic is also uneven, with spikes during sales and evenings. A fixed-size system either wastes resources or falls behind when volume jumps.

## The solution

- **Kafka** carries every transaction, score and alert as an ordered stream, partitioned by card so each card's events stay in order.
- **Inference pods** consume the stream, build per-card behavioral features (velocity, amount spikes, impossible travel), score each transaction with an **XGBoost** model and publish the result.
- **Kubernetes** runs all of it. **KEDA** scales the inference pods based on Kafka consumer lag, so the system keeps up during a spike and shrinks afterwards.
- **Monitoring** tracks lag, latency, throughput, replica count and model drift (PSI).

The full flow is in [docs/project-flow.pdf](docs/project-flow.pdf), and a plain-language summary is in [docs/project-overview.txt](docs/project-overview.txt).

## Planned stack

| Area | Tools |
|---|---|
| Streaming | Apache Kafka (Strimzi operator, KRaft mode) |
| Orchestration | Kubernetes (kind locally), KEDA for autoscaling |
| ML | XGBoost, scikit-learn, pandas, MLflow |
| Services | Python, `confluent-kafka`, FastAPI, Redis, Postgres |
| Observability | Prometheus, Grafana |
| Data | Sparkov simulated credit-card transactions, replayed through Kafka |

## Roadmap

- [ ] **Phase 0:** Repo and tooling setup
- [ ] **Phase 1:** Offline ML (features, XGBoost training, rules baseline, MLflow)
- [ ] **Phase 2:** Streaming pipeline with docker-compose
- [ ] **Phase 3:** Move to Kubernetes (kind, Strimzi)
- [ ] **Phase 4:** Autoscaling with KEDA and load testing
- [ ] **Phase 5:** Observability and drift monitoring
- [ ] **Phase 6:** Polish, CI and a recorded demo

Planned results (PR-AUC, precision and recall against a rules baseline, p95 latency, throughput per pod, scale-up and recovery time) will be added here as they're measured.

## Running it

Instructions will be added once there's something to run. The goal is a single `make up` that creates a local kind cluster and deploys everything.

## Repository layout

```
docs/    design documents and the flow diagram
tools/   local Kubernetes binaries (not committed; see .gitignore)
```

More folders (`ml/`, `services/`, `k8s/`) will appear as each phase is built.

## About the data

The dataset is synthetic (simulated transactions), so results show how the system and model behave on realistic patterns. They don't show performance on real bank data.
