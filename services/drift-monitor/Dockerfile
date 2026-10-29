FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir confluent-kafka==2.16.1 prometheus-client==0.26.0
COPY ml/artifacts/baseline.json /app/artifacts/baseline.json
COPY services/drift-monitor/monitor.py .
CMD ["python", "-u", "monitor.py"]
