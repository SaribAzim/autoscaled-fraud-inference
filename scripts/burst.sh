#!/usr/bin/env bash
# Starts a replayer Job in the cluster. Env: RATE (msgs/s), DURATION (s), MODE (normal|shift), FLUSH (1 = reset Redis first).
set -euo pipefail
RATE="${RATE:-6000}"; DURATION="${DURATION:-90}"; MODE="${MODE:-normal}"
NAME="burst-$(date +%s)"
RUN_ID="$(( $(date +%s) % 100000 ))"
# Each run replays the same events with the same timestamps, so start from a clean feature
# store (Redis); otherwise a card's history from the previous run inflates its velocity counts.
if [ "${FLUSH:-1}" = "1" ]; then kubectl -n fraud exec deploy/redis -- redis-cli FLUSHALL >/dev/null; fi
kubectl -n fraud apply -f - <<YAML
apiVersion: batch/v1
kind: Job
metadata:
  name: ${NAME}
  namespace: fraud
spec:
  backoffLimit: 0
  ttlSecondsAfterFinished: 600
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: replayer
          image: fraud/replayer:local
          imagePullPolicy: Never
          env:
            - {name: KAFKA_BOOTSTRAP, value: "fraud-cluster-kafka-bootstrap.fraud.svc:9092"}
            - {name: RATE, value: "${RATE}"}
            - {name: DURATION, value: "${DURATION}"}
            - {name: LOOP, value: "1"}
            - {name: MODE, value: "${MODE}"}
            - {name: RUN_ID, value: "${RUN_ID}"}
          resources:
            requests: {cpu: 200m, memory: 256Mi}
            limits: {cpu: "1", memory: 768Mi}
YAML
echo "started job/${NAME}  (rate=${RATE}/s duration=${DURATION}s mode=${MODE})"
echo "follow:  kubectl -n fraud logs -f job/${NAME}"
