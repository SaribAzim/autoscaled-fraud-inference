FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN pip install --no-cache-dir confluent-kafka==2.16.1 redis==8.1.0 xgboost-cpu==3.4.1 \
    numpy==2.5.4 prometheus-client==0.26.0
COPY ml/features.py .
COPY ml/artifacts/ /app/artifacts/
COPY services/inference/app.py .
CMD ["python", "-u", "app.py"]
