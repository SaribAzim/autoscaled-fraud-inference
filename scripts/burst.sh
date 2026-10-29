#!/usr/bin/env bash
# Starts a replayer Job in the cluster. Env: RATE (msgs/s), DURATION (s), MODE (normal|shift).
set -euo pipefail
RATE="${RATE:-6000}"; DURATION="${DURATION:-90}"; MODE="${MODE:-normal}"
NAME="burst-$(date +%s)"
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
          resources:
            requests: {cpu: 200m, memory: 256Mi}
            limits: {cpu: "1", memory: 768Mi}
YAML
echo "started job/${NAME}  (rate=${RATE}/s duration=${DURATION}s mode=${MODE})"
echo "follow:  kubectl -n fraud logs -f job/${NAME}"
