FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir confluent-kafka==2.16.1
COPY ml/features.py .
COPY services/replayer/replayer.py .
COPY data/raw/test_scored.csv /data/test_scored.csv
CMD ["python", "-u", "replayer.py"]
