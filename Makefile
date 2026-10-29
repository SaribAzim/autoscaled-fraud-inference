# One-command setup for the local kind cluster. Run `make help` for targets.
SHELL := /bin/bash
export PATH := $(CURDIR)/tools/bin:$(HOME)/Dependencies/bin:$(PATH)

CLUSTER      := fraud
NS           := fraud
STRIMZI_VER  := 1.3.0
KEDA_VER     := 2.21.0
IMAGES       := replayer inference alerts-api drift-monitor
NODES        := $(CLUSTER)-control-plane $(CLUSTER)-worker $(CLUSTER)-worker2
RATE         ?= 6000
DURATION     ?= 90

.PHONY: help up down pause resume cluster operators images deploy monitoring status data train test lint \
        burst shift logs-inference

help:  ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

up: data cluster operators images deploy monitoring  ## create the whole system from scratch

cluster:  ## create the kind cluster if it does not exist
	@kind get clusters | grep -qx $(CLUSTER) || kind create cluster --name $(CLUSTER) --config k8s/kind-config.yaml
	@kubectl config use-context kind-$(CLUSTER) >/dev/null

operators:  ## install Strimzi (Kafka operator) and KEDA (autoscaler)
	kubectl apply -f k8s/base/namespace.yaml
	curl -sfL https://github.com/strimzi/strimzi-kafka-operator/releases/download/$(STRIMZI_VER)/strimzi-cluster-operator-$(STRIMZI_VER).yaml \
	  | sed 's/namespace: .*/namespace: $(NS)/' | kubectl apply -n $(NS) -f -
	kubectl apply --server-side -f https://github.com/kedacore/keda/releases/download/v$(KEDA_VER)/keda-$(KEDA_VER).yaml
	kubectl -n $(NS) rollout status deploy/strimzi-cluster-operator --timeout=180s
	kubectl -n keda rollout status deploy/keda-operator --timeout=180s

images: data  ## build the service images and load them into kind
	@for s in $(IMAGES); do \
	  docker build -q -f services/$$s/Dockerfile -t fraud/$$s:local . && \
	  kind load docker-image fraud/$$s:local --name $(CLUSTER) || exit 1; \
	done

deploy:  ## apply manifests and wait until the stack is ready
	kubectl apply -k k8s/base
	kubectl -n $(NS) wait kafka/fraud-cluster --for=condition=Ready --timeout=600s
	kubectl -n $(NS) wait kafkatopic --all --for=condition=Ready --timeout=120s
	kubectl -n $(NS) rollout status deploy/redis deploy/inference deploy/alerts-api deploy/drift-monitor --timeout=240s
	kubectl apply -f k8s/base/scaledobject.yaml

monitoring:  ## Prometheus + Grafana
	kubectl apply -k k8s/monitoring
	kubectl -n $(NS) rollout status deploy/prometheus deploy/grafana --timeout=240s

status:  ## pods, autoscaler and consumer lag
	@kubectl -n $(NS) get pods -o wide
	@kubectl -n $(NS) get scaledobject,hpa

data:  ## generate the synthetic dataset and train the model if missing
	@[ -f data/raw/transactions.csv ] || (cd ml && ../.venv/bin/python generate_data.py --out ../data/raw/transactions.csv)
	@[ -f data/raw/test_scored.csv ] || .venv/bin/python ml/train.py

train:  ## retrain the model
	.venv/bin/python ml/train.py

test:  ## unit tests
	.venv/bin/python -m pytest ml services -q

lint:  ## ruff
	.venv/bin/ruff check .

burst:  ## traffic burst:  make burst RATE=6000 DURATION=90
	RATE=$(RATE) DURATION=$(DURATION) scripts/burst.sh

shift:  ## replay drifted data so the drift monitor fires
	MODE=shift RATE=300 DURATION=120 scripts/burst.sh

logs-inference:
	kubectl -n $(NS) logs -l app=inference --tail=20 --prefix

pause:  ## stop the kind nodes (frees RAM; `make resume` brings the cluster back)
	docker stop $(NODES)

resume:  ## start the kind nodes again
	docker start $(NODES)

down:  ## delete the cluster completely
	kind delete cluster --name $(CLUSTER)
